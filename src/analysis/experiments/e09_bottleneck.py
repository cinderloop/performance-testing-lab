"""Experiment 09: bottleneck hunt (docs/experiments/09-bottleneck-hunt.md).

uv run python -m analysis.experiments.e09_bottleneck

Server-side figures come from the lab's Prometheus (127.0.0.1:9090, 10 s samples) while it still
holds the runs' time range; otherwise they're read back from the data file written earlier.
"""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Sequence
from typing import Any

from analysis import plan as plan_mod
from analysis.inference import mean
from analysis.raw import Request, load
from analysis.stats import percentile
from analysis.warmup import WARMUP_S
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DOCS = ROOT / "docs" / "experiments"
DATA = DOCS / "data" / "09-bottleneck-hunt.json"
CHART = DOCS / "img" / "09-bottleneck-hunt.png"
TRACES = DOCS / "data" / "09-evidence" / "run1-traces-570s.json"
PROMETHEUS = "http://127.0.0.1:9090"

BASELINE = ("20261211T164829Z-stress-dead", "20261211T174318Z-stress-01c1")
RAISED = ("20261211T171553Z-stress-3296", "20261211T181046Z-stress-f4b4")
STEP = 10
END = 1510
SERVING = ("frontend-proxy", "frontend", "product-catalog", "checkout", "cart", "astronomy-db")
CATALOGUE = {
    "api_product",
    "api_products_list",
    "api_recommendations",
    "api_cart_get",
    "api_cart_add",
    "api_checkout",
}

Series = list[float | None]  # one value per 10 s, the first at t = 0 s into the run


def prom(query: str, t0: float) -> Series:
    params = urllib.parse.urlencode({"query": query, "start": t0, "end": t0 + END, "step": STEP})
    with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/query_range?{params}", timeout=20) as r:
        result = json.load(r)["data"]["result"]
    if len(result) > 1:
        raise ValueError(f"more than one series for {query}")
    got = {round(float(t) - t0): float(v) for t, v in result[0]["values"]} if result else {}
    values = (got.get(t) for t in range(0, END + 1, STEP))
    return [None if v is None or math.isnan(v) else v for v in values]


def server_side(t0: float) -> dict[str, Series]:
    out: dict[str, Series] = {}
    for c in SERVING:
        sel = f'{{container_name="{c}"}}'
        out[f"{c}_memory_pct"] = prom(f"max(container_memory_percent_ratio{sel})", t0)
        out[f"{c}_restarts"] = prom(f"max(container_restarts_total{sel})", t0)
    for c in ("product-catalog", "astronomy-db"):
        sel = f'{{container_name="{c}"}}[30s]'
        for mode, name in (("usage", "cpu"), ("usage_kernelmode", "kernel_cpu")):
            out[f"{c}_{name}_cores"] = prom(
                f"sum(rate(container_cpu_{mode}_nanoseconds_total{sel})) / 1e9", t0
            )
    db = '{container_name="astronomy-db"}'
    out["db_file_mib"] = prom(f"max(container_memory_file_bytes{db}) / 2^20", t0)
    out["db_used_mib"] = prom(f"max(container_memory_usage_total_bytes{db}) / 2^20", t0)
    out["backends"] = prom("sum(postgresql_backends)", t0)
    out["vm_cpu_pct"] = prom('100 * (1 - avg(system_cpu_utilization_ratio{state="idle"}))', t0)
    out["closed_per_s"] = prom("sum(rate(db_sql_connection_closed_max_idle_total[1m]))", t0)
    return out


def first_at(values: Series, limit: float) -> int | None:
    for i, v in enumerate(values):
        if i * STEP >= WARMUP_S and v is not None and v >= limit:
            return i * STEP
    return None


def first_restart(values: Series) -> int | None:
    last: float | None = None
    for i, v in enumerate(values):
        if v is None:
            continue
        if last is not None and v > last and i * STEP >= WARMUP_S:
            return i * STEP
        last = v
    return None


def between(values: Series, start: float, end: float) -> list[float]:
    return [v for i, v in enumerate(values) if start <= i * STEP < end and v is not None]


def run_data(run: str, saved: dict[str, Any]) -> dict[str, Any]:
    d = RESULTS / run
    manifest = json.loads((d / "manifest.json").read_text())
    overlays = [o["path"] for o in manifest["experiment_config"]["overlays"]]
    if not manifest["valid"]:
        raise ValueError(f"{run} is not a valid run")
    if overlays != (["demo/experiments/db-memory-256m.yaml"] if run in RAISED else []):
        raise ValueError(f"{run}: unexpected overlays {overlays}")
    p = plan_mod.load(d / "scenario-plan.json")
    if p is None or p.t0 is None:
        raise ValueError(f"{run}: no scenario plan with a start time")
    t0 = p.t0
    raw = load(d / "samples.csv.gz")

    n = END // STEP
    total, bad = [0] * n, [0] * n
    failed: list[Counter[str]] = [Counter() for _ in range(n)]
    phases: dict[str, list[Request]] = {ph.name: [] for ph in p.phases}
    for r in raw.requests:
        t = r.start - t0
        i = int(t // STEP)
        if not 0 <= i < n:
            continue
        total[i] += 1
        if not r.ok:
            bad[i] += 1
            failed[i][r.name] += 1
        phases[next(ph.name for ph in p.phases if ph.start_s <= t < ph.end_s)].append(r)

    h2_start = next(
        (
            i
            for i in range(int(WARMUP_S // STEP), n - 2)
            if all(total[j] and bad[j] / total[j] >= 0.01 for j in range(i, i + 3))
        ),
        None,
    )
    h2 = None
    if h2_start is not None:
        names = sum((failed[j] for j in range(h2_start, h2_start + 3)), Counter[str]())
        h2 = {
            "start_s": h2_start * STEP,
            "failed_by_endpoint": dict(names.most_common()),
            "catalogue_share": sum(v for k, v in names.items() if k in CATALOGUE) / names.total(),
            "catalogue_share_of_traffic": sum(r.name in CATALOGUE for r in phases["baseline"])
            / len(phases["baseline"]),
        }

    try:
        server = server_side(t0)
    except OSError:
        server = {}
    if not between(server.get("backends", []), 0, END):
        server = saved["server"]  # Prometheus is down, or no longer holds this range

    first = {}
    for c in SERVING:
        times = (
            first_restart(server[f"{c}_restarts"]),
            first_at(server[f"{c}_memory_pct"], 95),
        )
        first[c] = {"restart_s": times[0], "memory_95pct_s": times[1]}
    reached = {
        c: min(t for t in v.values() if t is not None)
        for c, v in first.items()
        if any(t is not None for t in v.values())
    }
    restart = first["astronomy-db"]["restart_s"]
    baseline_backends = mean(between(server["backends"], 60, 300))
    h3 = None
    if restart is not None:
        last = between(server["backends"], 0, restart)[-1]
        h3 = {
            "baseline_mean": baseline_backends,
            "last_before_restart": last,
            "ratio": last / baseline_backends,
        }
    at_1b = p.phase("at_1.0B")
    assert at_1b is not None
    server_1b = {
        k: mean(between(v, at_1b.start_s, at_1b.end_s))
        for k, v in server.items()
        if between(v, at_1b.start_s, at_1b.end_s)
    }
    restarts = [v for v in server["astronomy-db_restarts"] if v is not None]

    def level(name: str, reqs: Sequence[Request]) -> dict[str, float | None]:
        ph = p.phase(name)
        assert ph is not None
        closed = between(server["closed_per_s"], ph.start_s, ph.end_s)
        catalogue_cpu = between(server["product-catalog_cpu_cores"], ph.start_s, ph.end_s)
        kernel = between(server["product-catalog_kernel_cpu_cores"], ph.start_s, ph.end_s)
        vm = between(server["vm_cpu_pct"], ph.start_s, ph.end_s)
        return {
            "requests": len(reqs),
            "error_rate": sum(not r.ok for r in reqs) / len(reqs),
            "ok_p95_ms": percentile([r.duration_ms for r in reqs if r.ok], 95),
            "connections_closed_per_s": mean(closed) if closed else None,
            "product_catalog_cpu_cores": mean(catalogue_cpu) if catalogue_cpu else None,
            "product_catalog_kernel_cores": mean(kernel) if kernel else None,
            "vm_cpu_pct": mean(vm) if vm else None,
        }

    return {
        "run": run,
        "raised": run in RAISED,
        "first": first,
        "first_container": min(reached, key=lambda c: reached[c]),
        "reached_s": dict(sorted(reached.items(), key=lambda kv: kv[1])),
        "db_restarts": restarts[-1] - restarts[0],
        "first_error_window_s": next((i * STEP for i in range(15, n) if bad[i]), None),
        "h2": h2,
        "h3": h3,
        "h4_vm_cpu_max_pct": max(between(server["vm_cpu_pct"], WARMUP_S, restart))
        if restart
        else None,
        "server_at_1.0B": server_1b,
        "phases": {k: level(k, v) for k, v in phases.items()},
        "windows": {"requests": total, "failed": bad},
        "server": server,
    }


def deepest_error_services() -> list[str]:
    """For each captured trace, the service of the error span furthest from the root."""
    out = []
    for t in json.loads(TRACES.read_text())["data"]:
        spans = {s["spanID"]: s for s in t["spans"]}

        def depth(s: dict[str, Any], spans: dict[str, Any] = spans) -> int:
            parent = next((r["spanID"] for r in s["references"] if r["spanID"] in spans), None)
            return 0 if parent is None else 1 + depth(spans[parent])

        errors = [
            s
            for s in t["spans"]
            if any(tag["key"] == "error" and tag["value"] is True for tag in s["tags"])
        ]
        out.append(t["processes"][max(errors, key=depth)["processID"]]["serviceName"])
    return out


def main() -> None:
    saved: dict[str, Any] = {}
    if DATA.exists():
        saved = {r["run"]: r for r in json.loads(DATA.read_text())["runs"]}
    order = [x for pair in zip(BASELINE, RAISED, strict=True) for x in pair]
    runs = [run_data(r, saved.get(r, {})) for r in order]
    base = [r for r in runs if not r["raised"]]
    raised = [r for r in runs if r["raised"]]
    traces = deepest_error_services()
    verdicts = {
        "H1": [r["first_container"] == "astronomy-db" for r in base],
        "H2": [r["h2"] is not None and r["h2"]["catalogue_share"] >= 0.9 for r in base],
        "H3": [r["h3"] is not None and r["h3"]["ratio"] >= 2 for r in base],
        "H4": [r["h4_vm_cpu_max_pct"] is not None and r["h4_vm_cpu_max_pct"] < 70 for r in base],
        "H5": [bool(traces) and all(s == "product-catalog" for s in traces)],
        "H6": [
            (r["first"]["astronomy-db"]["restart_s"] or END) > 720
            and r["phases"]["at_1.0B"]["error_rate"] < 0.001
            for r in raised
        ],
        "H7": [
            r["phases"]["at_1.25B"]["error_rate"] >= 0.01
            and r["first_container"] in ("frontend", "frontend-proxy")
            for r in raised
        ],
    }
    DATA.write_text(
        json.dumps(
            {
                "warmup_excluded_s": WARMUP_S,
                "verdicts_per_run": verdicts,
                "h5_deepest_error_service": traces,
                "runs": runs,
            },
            indent=1,
        )
        + "\n"
    )
    chart(runs)
    print(json.dumps(verdicts), traces)
    for r in runs:
        print({k: v for k, v in r.items() if k not in ("windows", "server", "phases", "first")})
        for name, v in r["phases"].items():
            print(" ", name, {k: round(x, 4) if x is not None else None for k, x in v.items()})


def chart(runs: list[dict[str, Any]]) -> None:
    import matplotlib  # noqa: PLC0415 (only the chart needs it)

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    blue, orange, muted = "#2a78d6", "#eb6834", "#52514e"
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.6), sharex=True, facecolor="#fcfcfb")
    for ax in axes.flat:
        ax.set_facecolor("#fcfcfb")
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=muted)
        ax.grid(axis="y", color="0.9")
        ax.set_axisbelow(True)
        for a, b in ((330, 510), (750, 930)):
            ax.axvspan(a, b, color="0.95", lw=0)
    seen: set[bool] = set()
    for r in runs:
        label = None
        if r["raised"] not in seen:
            seen.add(r["raised"])
            label = "database at 256 MiB" if r["raised"] else "database at 80 MiB (baseline)"
        colour = orange if r["raised"] else blue
        w, s = r["windows"], r["server"]
        rate = [
            100 * b / t if t else math.nan for b, t in zip(w["failed"], w["requests"], strict=True)
        ]
        for ax, ys in (
            (axes[0, 0], rate),
            (axes[0, 1], s["astronomy-db_restarts"]),
            (axes[1, 0], s["closed_per_s"]),
            (axes[1, 1], s["product-catalog_cpu_cores"]),
        ):
            xs = [i * STEP for i in range(len(ys))]
            ax.plot(xs, [math.nan if y is None else y for y in ys], color=colour, lw=1.4,
                    label=label)  # fmt: skip
    axes[0, 0].set(ylabel="% of requests")
    axes[0, 0].set_title("Failed requests", loc="left")
    axes[0, 1].set(ylabel="restarts so far")
    axes[0, 1].set_title("Database restarts", loc="left")
    axes[1, 0].set(ylabel="per second", xlabel="seconds since the run began")
    axes[1, 0].set_title("Database connections product-catalog threw away", loc="left")
    axes[1, 1].set(ylabel="cores", xlabel="seconds since the run began")
    axes[1, 1].set_title("product-catalog's CPU use", loc="left")
    for x, name in ((180, "L"), (420, "0.75 B"), (630, "1.0 B"), (840, "1.25 B"), (1050, "1.5 B"),
                    (1330, "L")):  # fmt: skip
        for ax in axes[0]:
            ax.annotate(name, (x, 1), xycoords=("data", "axes fraction"), ha="center", va="top",
                        fontsize=8, color=muted)  # fmt: skip
    axes[0, 0].legend(fontsize=8, frameon=False, loc="center left")
    fig.tight_layout()
    fig.savefig(CHART, dpi=130)


if __name__ == "__main__":
    main()
