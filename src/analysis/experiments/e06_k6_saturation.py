"""Experiment 06: load generator saturation (docs/experiments/06-load-generator-saturation.md).

uv run python -m analysis.experiments.e06_k6_saturation

Server-side figures come from the lab's Prometheus (127.0.0.1:9090, 10 s samples) while it still
holds the runs' time range; otherwise they're read back from the data file written earlier.
"""

from __future__ import annotations

import csv
import json
import math
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any

from analysis import plan as plan_mod
from analysis.inference import mean
from analysis.raw import Request, load
from analysis.stats import percentile
from analysis.warmup import WARMUP_S
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DATA = ROOT / "docs" / "experiments" / "data" / "06-load-generator-saturation.json"
CHART = ROOT / "docs" / "experiments" / "img" / "06-load-generator-saturation.png"
PROMETHEUS = "http://127.0.0.1:9090"

LIMITED = (
    "20261210T185904Z-k6-saturation-91a3",
    "20261210T192649Z-k6-saturation-267b",
    "20261210T195421Z-k6-saturation-c3cf",
)
CONTROL = (
    "20261210T191305Z-k6-saturation-9926",
    "20261210T194037Z-k6-saturation-f404",
    "20261210T200807Z-k6-saturation-c2de",
)
K6_CPUS = 0.25
B_PER_MIN = 2966
STEP = 10  # seconds per window
END = 720  # the ramp's end
START_WINDOW = (WARMUP_S, 240.0)  # H2's starting value
BURST_MS = 10
SERVICES = ("frontend-proxy", "frontend", "product-catalog")

Series = list[float | None]


def planned_per_min(t: float) -> float:
    """Planned session rate t seconds into the ramp."""
    quarter = round(0.25 * B_PER_MIN)
    if t <= 120:
        return quarter * t / 120
    return quarter + (B_PER_MIN - quarter) * (t - 120) / 600


def first_sustained(
    values: Series, test: Callable[[float], bool], start_s: float = WARMUP_S
) -> int | None:
    """Start (s) of the first of three consecutive windows passing `test`, after the warm-up."""
    hits = [v is not None and test(v) for v in values]
    for i in range(int(start_s // STEP), len(hits) - 2):
        if all(hits[i : i + 3]):
            return i * STEP
    return None


def window_mean(values: Series, start: float, end: float) -> float | None:
    xs = [v for i, v in enumerate(values) if start <= i * STEP < end and v is not None]
    return mean(xs) if xs else None


def prom(query: str, t0: float) -> Series:
    """The query at the end of each window plus 10 s (the metric export delay)."""
    params = urllib.parse.urlencode(
        {"query": query, "start": t0 + STEP + 10, "end": t0 + END + 10, "step": STEP}
    )
    with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/query_range?{params}", timeout=20) as r:
        result = json.load(r)["data"]["result"]
    if len(result) > 1:
        raise ValueError(f"more than one series for {query}")
    got = {round(float(t) - t0): float(v) for t, v in result[0]["values"]} if result else {}
    out: Series = []
    for i in range(END // STEP):
        v = got.get((i + 1) * STEP + 10)
        out.append(None if v is None or math.isnan(v) else v)
    return out


def server_side(run: str, t0: float) -> dict[str, Series]:
    out: dict[str, Series] = {}
    spans = "traces_span_metrics_duration_milliseconds"
    for svc in SERVICES:
        sel = f'{{service_name="{svc}",span_kind="SPAN_KIND_SERVER"}}[30s]'
        out[f"{svc}_mean_ms"] = prom(
            f"sum(rate({spans}_sum{sel})) / sum(rate({spans}_count{sel}))", t0
        )
    sel = '{service_name="frontend-proxy",span_kind="SPAN_KIND_SERVER"}[30s]'
    out["frontend-proxy_p95_ms"] = prom(
        f"histogram_quantile(0.95, sum by (le) (rate({spans}_bucket{sel})))", t0
    )
    k6 = f'{{container_name="k6-{run}"}}[30s]'
    thr = "container_cpu_throttling_data"
    out["k6_throttled_share"] = prom(
        f"sum(rate({thr}_throttled_periods_total{k6})) / (sum(rate({thr}_periods_total{k6})) > 0)",
        t0,
    )
    out["prometheus_cpu_cores"] = prom(
        "sum(rate(container_cpu_usage_nanoseconds_total{container_name='prometheus'}[30s])) / 1e9",
        t0,
    )
    out["db_restarts"] = prom('sum(container_restarts_total{container_name="astronomy-db"})', t0)
    return out


def burstiness(requests: Sequence[Request], t0: float, start: float, end: float) -> dict[str, Any]:
    """How unevenly requests start: counts per 10 ms bin.

    Variance / mean is 1 for independent arrivals at a steady rate, higher for bursts.
    """
    bins = [0] * int((end - start) * 1000 / BURST_MS)
    for r in requests:
        i = int((r.start - t0 - start) * 1000 // BURST_MS)
        if 0 <= i < len(bins):
            bins[i] += 1
    m = mean(bins)
    return {
        "variance_over_mean": sum((b - m) ** 2 for b in bins) / len(bins) / m,
        "max_per_bin": max(bins),
        "empty_share": sum(b == 0 for b in bins) / len(bins),
    }


def run_data(run: str, saved: dict[str, Any]) -> dict[str, Any]:
    d = RESULTS / run
    manifest = json.loads((d / "manifest.json").read_text())
    report = json.loads((d / "report.json").read_text())
    if not manifest["valid"]:
        raise ValueError(f"{run} is not a valid run")
    if manifest["experiment_config"]["k6_cpus"] != (K6_CPUS if run in LIMITED else None):
        raise ValueError(f"{run}: unexpected k6 CPU limit")
    p = plan_mod.load(d / "scenario-plan.json")
    if p is None or p.t0 is None:
        raise ValueError(f"{run}: no scenario plan with a start time")
    t0 = p.t0
    raw = load(d / "samples.csv.gz")

    n = END // STEP
    ok: list[list[float]] = [[] for _ in range(n)]
    total, server_errors = [0] * n, [0] * n
    for r in raw.requests:
        i = int((r.start - t0) // STEP)
        if 0 <= i < n:
            total[i] += 1
            server_errors[i] += r.status.startswith("5")
            if r.ok:
                ok[i].append(r.duration_ms)

    k6_start = datetime.fromisoformat(manifest["k6_started_at"]).timestamp()
    cpu: list[list[float]] = [[] for _ in range(n)]
    with (d / "k6-resources.csv").open() as fh:
        for row in csv.DictReader(fh):
            i = int((k6_start + float(row["elapsed_s"]) - t0) // STEP)
            if row["cpu_cores"] and 0 <= i < n:
                cpu[i].append(float(row["cpu_cores"]))

    try:
        server = server_side(run, t0)
    except OSError:
        server = {}
    if not any(v is not None for s in server.values() for v in s):
        server = saved["server"]  # Prometheus is down, or no longer holds this range

    k6_mean: Series = [mean(x) if x else None for x in ok]
    k6_cpu: Series = [mean(x) if x else None for x in cpu]
    envoy = server["frontend-proxy_mean_ms"]
    ratio: Series = [
        a / b if a is not None and b else None for a, b in zip(k6_mean, envoy, strict=True)
    ]
    start_ratio = window_mean(ratio, *START_WINDOW)
    assert start_ratio is not None
    diverges = first_sustained(ratio, lambda v: v > 1.5 * start_ratio)
    at_limit = first_sustained(k6_cpu, lambda v: v >= 0.95 * K6_CPUS)
    restarts = [v for v in server["db_restarts"] if v is not None]
    return {
        "run": run,
        "limited": run in LIMITED,
        "cpu_at_95pct_of_limit_s": at_limit,
        "cpu_at_95pct_of_limit_x_b": planned_per_min(at_limit) / B_PER_MIN if at_limit else None,
        "ratio_at_start": start_ratio,
        "ratio_max_after_warmup": max(v for v in ratio[int(WARMUP_S // STEP) :] if v is not None),
        "diverges_s": diverges,
        "sessions_completed": report["sessions_completed"],
        "dropped": report["dropped_iterations"],
        "errors": report["overall"]["failures_by_status_and_error"],
        "error_rate": report["overall"]["error_rate"],
        "db_restarts": restarts[-1] - restarts[0] if restarts else None,
        "first_5xx_window_s": next((i * STEP for i, e in enumerate(server_errors) if e), None),
        "burstiness_start": burstiness(raw.requests, t0, *START_WINDOW),
        "burstiness_mid": burstiness(raw.requests, t0, 360.0, 450.0),
        "windows": {
            "requests": total,
            "errors_5xx": server_errors,
            "k6_mean_ms": k6_mean,
            "k6_p95_ms": [percentile(x, 95) if x else None for x in ok],
            "k6_cpu_cores": k6_cpu,
            "ratio": ratio,
        },
        "server": server,
    }


def main() -> None:
    saved: dict[str, Any] = {}
    if DATA.exists():
        saved = {r["run"]: r for r in json.loads(DATA.read_text())["runs"]}
    order = [x for pair in zip(LIMITED, CONTROL, strict=True) for x in pair]
    runs = [run_data(r, saved.get(r, {})) for r in order]

    def level(run: dict[str, Any], start: float, end: float) -> dict[str, float | None]:
        keys = ("k6_mean_ms", "k6_p95_ms", "k6_cpu_cores", "ratio")
        out = {k: window_mean(run["windows"][k], start, end) for k in keys}
        for k in run["server"]:
            if k != "db_restarts":
                out[k] = window_mean(run["server"][k], start, end)
        n = slice(int(start // STEP), int(end // STEP))
        out["error_5xx_rate"] = sum(run["windows"]["errors_5xx"][n]) / sum(
            run["windows"]["requests"][n]
        )
        return out

    spans = ((150, 240), (360, 450), (510, 600), (630, 720))
    levels = {
        f"{a}-{b}": {
            "x_b": planned_per_min((a + b) / 2) / B_PER_MIN,
            "runs": [{"run": r["run"], "limited": r["limited"], **level(r, a, b)} for r in runs],
        }
        for a, b in spans
    }
    result = {"warmup_excluded_s": WARMUP_S, "k6_cpus": K6_CPUS, "levels": levels, "runs": runs}
    DATA.write_text(json.dumps(result, indent=1) + "\n")
    chart(runs)

    for r in runs:
        print({k: v for k, v in r.items() if k not in ("windows", "server")})
    for name, lv in levels.items():
        print(f"\n{name} s (about {lv['x_b']:.2f} B)")
        for row in lv["runs"]:  # type: ignore[attr-defined]
            print(
                {
                    k: round(v, 4) if isinstance(v, float) else v
                    for k, v in row.items()
                    if k != "run"
                }
            )


def chart(runs: list[dict[str, Any]]) -> None:
    import matplotlib  # noqa: PLC0415 (only the chart needs it)

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    blue, orange, muted = "#2a78d6", "#eb6834", "#52514e"
    xs = [i * STEP + STEP / 2 for i in range(END // STEP)]
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.6), sharex=True, facecolor="#fcfcfb")
    for ax in axes.flat:
        ax.set_facecolor("#fcfcfb")
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=muted)
        ax.grid(axis="y", color="0.9")
        ax.set_axisbelow(True)
        ax.axvspan(0, WARMUP_S, color="0.94", lw=0)

    def line(ax: Any, r: dict[str, Any], ys: Series, label: str, **kw: Any) -> None:
        colour = orange if r["limited"] else blue
        first = r["run"] in (LIMITED[0], CONTROL[0])
        data = [math.nan if y is None else y for y in ys]
        ax.plot(xs, data, color=colour, lw=1.4, label=label if first else None, **kw)

    for r in runs:
        who = f"k6 at {K6_CPUS} cores" if r["limited"] else "k6 unlimited"
        w = r["windows"]
        line(axes[0, 0], r, w["k6_cpu_cores"], who)
        line(axes[0, 1], r, w["k6_mean_ms"], f"{who}: k6's timing")
        line(axes[0, 1], r, r["server"]["frontend-proxy_mean_ms"], f"{who}: Envoy's timing", ls=":")
        line(axes[1, 0], r, r["server"]["db_restarts"], who)
        rate = [100 * e / n if n else None for e, n in zip(w["errors_5xx"], w["requests"],
                                                           strict=True)]  # fmt: skip
        line(axes[1, 1], r, rate, who)
    axes[0, 0].axhline(K6_CPUS, color=muted, lw=1, ls="--")
    axes[0, 0].annotate("k6's limit", (10, K6_CPUS), xytext=(0, 3),
                        textcoords="offset points", fontsize=8, color=muted)  # fmt: skip
    axes[0, 0].set(ylabel="cores", ylim=(0, 0.42))
    axes[0, 0].set_title("k6's CPU use", loc="left")
    axes[0, 1].set(ylabel="ms (log)", yscale="log")
    axes[0, 1].set_title("Mean response time, by who measured it", loc="left")
    axes[1, 0].set(ylabel="restarts so far", xlabel="seconds since the ramp began")
    axes[1, 0].set_title("Database (astronomy-db) restarts", loc="left")
    axes[1, 1].set(ylabel="% of requests", xlabel="seconds since the ramp began")
    axes[1, 1].set_title("Server errors (5xx)", loc="left")
    for ax in axes.flat:
        ax.legend(fontsize=8, frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(CHART, dpi=130)


if __name__ == "__main__":
    main()
