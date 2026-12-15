"""Experiment 12: a soak test catching a leak (docs/experiments/12-leak-soak.md).

uv run python -m analysis.experiments.e12_leak_soak

Memory and restarts come from the lab's Prometheus (127.0.0.1:9090, 10 s samples) while it still
holds the runs; otherwise they're read back from the data file written earlier. Latency comes from
each run's raw k6 data and report.json.
"""

from __future__ import annotations

import itertools
import json
import math
import urllib.parse
import urllib.request
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from analysis import plan as plan_mod
from analysis.criteria import SOAK_EDGE_S, slower_than_usual
from analysis.raw import load
from analysis.stats import percentile
from analysis.warmup import WARMUP_S
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DOCS = ROOT / "docs" / "experiments"
DATA = DOCS / "data" / "12-leak-soak.json"
CHART = DOCS / "img" / "12-leak-soak.png"
PROMETHEUS = "http://127.0.0.1:9090"

SHORT = "20261215T164547Z-load-09db"
SOAK = "20261215T165923Z-soak-9e80"
BASELINE_SOAK = "20261201T154911Z-soak-7fc7"  # no leak; Prometheus no longer holds it
NEAR_LIMIT_MIB = 90.0
STEP = 10
LIMIT_MIB = 100.0
EMAIL = '{container_name="email"}'
QUERIES = {
    "mem_mib": f"max(container_memory_usage_total_bytes{EMAIL}) / 2^20",
    "mem_pct": f"max(container_memory_percent_ratio{EMAIL})",
    "restarts": f"max(container_restarts_total{EMAIL})",
    "cpu": f"sum(rate(container_cpu_usage_nanoseconds_total{EMAIL}[30s])) / 1e9",
}

Series = list[float | None]  # one value per 10 s, the first at t = 0 s into the run


def prom(query: str, t0: float, end_s: int) -> Series:
    params = urllib.parse.urlencode({"query": query, "start": t0, "end": t0 + end_s, "step": STEP})
    with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/query_range?{params}", timeout=30) as r:
        result = json.load(r)["data"]["result"]
    if len(result) > 1:
        raise ValueError(f"more than one series for {query}")
    got = {round(float(t) - t0): float(v) for t, v in result[0]["values"]} if result else {}
    vals = (got.get(t) for t in range(0, end_s + 1, STEP))
    return [None if v is None or math.isnan(v) else v for v in vals]


def server_side(run: str, t0: float, end_s: int) -> dict[str, Series]:
    try:
        got = {k: prom(q, t0, end_s) for k, q in QUERIES.items()}
        if any(v is not None for v in got["mem_mib"]):
            return got
    except OSError:
        pass
    if DATA.exists():
        for r in json.loads(DATA.read_text())["runs"]:
            if r["run"] == run:
                saved: dict[str, Series] = r["series"]
                return saved
    raise ValueError(f"{run}: no server-side data")


def restarts_at(series: Series) -> list[float]:
    """Seconds into the run at which the restart counter went up."""
    seen = [(i * STEP, v) for i, v in enumerate(series) if v is not None]
    return [float(t) for (_, a), (t, b) in itertools.pairwise(seen) if b > a]


def slope_mib_per_min(series: Series, start_s: float, end_s: float) -> float | None:
    """Least-squares slope of memory over [start_s, end_s)."""
    pts = [(i * STEP / 60, v) for i, v in enumerate(series) if v is not None]
    pts = [(t, v) for t, v in pts if start_s / 60 <= t < end_s / 60]
    if len(pts) < 3:
        return None
    mt = sum(t for t, _ in pts) / len(pts)
    mv = sum(v for _, v in pts) / len(pts)
    den = sum((t - mt) ** 2 for t, _ in pts)
    return sum((t - mt) * (v - mv) for t, v in pts) / den


def checkout_by_minute(run: str, t0: float, end_s: float) -> list[float | None]:
    """Success p95 of checkout per whole minute of the run, up to the end of the steady phase."""
    raw = load(RESULTS / run / "samples.csv.gz").requests
    by_min: dict[int, list[float]] = defaultdict(list)
    for r in raw:
        if r.ok and r.name == "api_checkout":
            by_min[int((r.start - t0) // 60)].append(r.duration_ms)
    last = int(end_s // 60) - 1
    return [
        percentile(by_min[m], 95) if len(by_min.get(m, [])) >= 20 else None for m in range(last + 1)
    ]


def edge_p95(run: str, t0: float, start_s: float, end_s: float, name: str) -> dict[str, float]:
    raw = load(RESULTS / run / "samples.csv.gz").requests
    first = [
        r.duration_ms
        for r in raw
        if r.ok and r.name == name and start_s <= r.start - t0 < start_s + SOAK_EDGE_S
    ]
    last = [
        r.duration_ms
        for r in raw
        if r.ok and r.name == name and end_s - SOAK_EDGE_S <= r.start - t0 < end_s
    ]
    a, b = percentile(first, 95), percentile(last, 95)
    return {"first_10_min_ms": a, "last_10_min_ms": b, "ratio": b / a}


def analyse(run: str) -> dict[str, Any]:
    run_dir = RESULTS / run
    manifest = json.loads((run_dir / "manifest.json").read_text())
    if not manifest["valid"] or manifest["experiment"] != "leak-soak":
        raise ValueError(f"{run} is not a valid leak-soak run")
    flag = [i for i in manifest["experiment_config"]["interventions"] if not i["cleanup"]]
    if not (flag and flag[0]["ok"] and flag[0]["value"] == "1x"):
        raise ValueError(f"{run}: the leak flag wasn't in effect")
    p = plan_mod.load(run_dir / "scenario-plan.json")
    if p is None or p.t0 is None:
        raise ValueError(f"{run}: no t0")
    steady = p.phase("steady")
    if steady is None:
        raise ValueError(f"{run}: no steady phase")
    end_s = int(steady.end_s) + 20
    series = server_side(run, p.t0, end_s)
    restarts = [t for t in restarts_at(series["restarts"]) if t > 0]
    slope_end = restarts[0] if restarts else steady.end_s
    begin = max(steady.start_s, WARMUP_S)
    report = json.loads((run_dir / "report.json").read_text())
    summary = json.loads((run_dir / "k6-summary.json").read_text())
    failed = [
        f"{metric} {cond}"
        for metric, m in summary["metrics"].items()
        for cond, res in (m.get("thresholds") or {}).items()
        if not res["ok"]
    ]
    mem = [v for v in series["mem_mib"] if v is not None]
    near = next(
        (
            i * STEP
            for i, v in enumerate(series["mem_mib"])
            if v is not None and v >= NEAR_LIMIT_MIB
        ),
        None,
    )
    pct = [v for v in series["mem_pct"] if v is not None]
    return {
        "run": run,
        "scenario": manifest["scenario"],
        "flag_after_t0_s": flag[0]["after_t0_s"],
        "steady_s": [steady.start_s, steady.end_s],
        "slope_mib_per_min": slope_mib_per_min(series["mem_mib"], steady.start_s, slope_end),
        "slope_window_s": [steady.start_s, slope_end],
        "memory_mib_first_last_max": [mem[0], mem[-1], max(mem)],
        "first_at_90_mib_s": near,
        # Exploratory: the slope until memory first reached 90 MiB, before it levelled off.
        "slope_to_90_mib_per_min": slope_mib_per_min(series["mem_mib"], steady.start_s, near)
        if near
        else None,
        "memory_pct_max": max(pct),
        "restarts_s": restarts,
        "slo_failed": failed,
        "error_rate_after_warmup": report["overall"]["error_rate"],
        "failures": report["overall"]["failures_by_status_and_error"],
        "slower_than_usual": slower_than_usual(report),
        "soak_trend": report.get("soak_trend"),
        "checkout_edges": edge_p95(run, p.t0, begin, steady.end_s, "api_checkout")
        if steady.end_s - begin >= 3 * SOAK_EDGE_S
        else None,
        "checkout_p95_by_minute": checkout_by_minute(run, p.t0, steady.end_s),
        "series": series,
    }


def main() -> None:
    runs = [analyse(r) for r in (SHORT, SOAK)]
    base = plan_mod.load(RESULTS / BASELINE_SOAK / "scenario-plan.json")
    if base is None or base.t0 is None:
        raise ValueError("baseline soak has no t0")
    result = {
        "warmup_excluded_s": WARMUP_S,
        "runs": runs,
        "baseline_soak": {
            "run": BASELINE_SOAK,
            "checkout_edges": edge_p95(BASELINE_SOAK, base.t0, WARMUP_S, 3720, "api_checkout"),
        },
        "email_cgroup_after_soak": "data/12-evidence/email-cgroup-after-soak.txt",
    }
    DATA.write_text(json.dumps(result, indent=1) + "\n")
    chart(runs)
    for r in runs:
        print(
            json.dumps(
                {k: v for k, v in r.items() if k not in ("series", "checkout_p95_by_minute")},
                indent=1,
            )
        )


def chart(runs: Sequence[dict[str, Any]]) -> None:
    import matplotlib  # noqa: PLC0415 (only the chart needs it)

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    ink, muted, surface = "#0b0b0b", "#52514e", "#fcfcfb"
    colour = {SOAK: "#eb6834", SHORT: "#2a78d6"}
    label = {SOAK: "Soak (62 min)", SHORT: "Load test (12 min)"}
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True, facecolor=surface)
    for ax in (ax1, ax2):
        ax.set_facecolor(surface)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=muted)
        ax.grid(axis="y", color="0.9")
        ax.set_axisbelow(True)
    for r in sorted(runs, key=lambda r: r["run"] != SOAK):
        c = colour[r["run"]]
        mem = r["series"]["mem_mib"]
        xs = [i * STEP / 60 for i, v in enumerate(mem) if v is not None]
        ax1.plot(xs, [v for v in mem if v is not None], color=c, lw=2, label=label[r["run"]])
        for t in r["restarts_s"]:
            ax1.axvline(t / 60, color=c, lw=1, ls=":", alpha=0.8)
        p95 = r["checkout_p95_by_minute"]
        pts = [(m + 0.5, v) for m, v in enumerate(p95) if v is not None]
        if pts:
            ax2.plot(
                *zip(*pts, strict=True), color=c, lw=2, marker="o", ms=3, label=label[r["run"]]
            )
    ax1.axhline(LIMIT_MIB, color=muted, lw=1, ls="--")
    ax1.annotate("email's memory limit (100 MiB)", (0.5, LIMIT_MIB), xytext=(0, 4),
                 textcoords="offset points", fontsize=8, color=muted)  # fmt: skip
    ax1.set_ylim(0, LIMIT_MIB * 1.15)
    ax1.set_ylabel("email memory (MiB)")
    ax1.set_title("email's memory with the leak on (swap not included)", loc="left", color=ink)
    ax1.legend(fontsize=8, frameon=False, loc="lower right")
    ax2.set_ylim(bottom=0)
    ax2.set_ylabel("checkout success p95 (ms)")
    ax2.set_xlabel("minutes since k6 started")
    ax2.set_title("Checkout latency, per minute", loc="left", color=ink)
    fig.tight_layout()
    fig.savefig(CHART, dpi=130)


if __name__ == "__main__":
    main()
