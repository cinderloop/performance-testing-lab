"""Experiment 07: run-to-run variance (docs/experiments/07-run-to-run-variance.md).

uv run python -m analysis.experiments.e07_variance

Prometheus's own CPU use and product-catalog's throttling come from the lab's Prometheus
(127.0.0.1:9090, 1-minute scrapes) while it still holds the runs' time range; otherwise they're
read back from the data file written earlier.
"""

from __future__ import annotations

import json
import math
import random
import urllib.parse
import urllib.request
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from analysis import plan as plan_mod
from analysis.inference import (
    bootstrap_diff_ci,
    compare,
    cv,
    mean,
    minimum_detectable_difference,
    sample_sd,
)
from analysis.raw import load
from analysis.stats import percentile
from analysis.warmup import WARMUP_S, after_warmup
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DATA = ROOT / "docs" / "experiments" / "data" / "07-run-to-run-variance.json"
CHART = ROOT / "docs" / "experiments" / "img" / "07-run-to-run-variance.png"
PROMETHEUS = "http://127.0.0.1:9090"

# In the order they ran: A1 B1 A2 B2 ...
A = (
    "20261210T121209Z-load-5611",
    "20261210T125335Z-load-c698",
    "20261210T132049Z-load-b272",
    "20261210T134801Z-load-21b6",
    "20261210T141522Z-load-db19",
)
B = (
    "20261210T123956Z-load-f758",
    "20261210T130713Z-load-45f2",
    "20261210T133424Z-load-b0eb",
    "20261210T140143Z-load-f1a3",
    "20261210T142900Z-load-70f4",
)
# Runs during which Prometheus was using most of a core (post hoc; see the doc's Deviations).
DISTURBED = (A[-1], B[-1])
B_CPUS = 0.28
CATALOGUE = ("api_product", "api_products_list", "api_recommendations", "api_checkout")
RESAMPLES = 10_000


def naive_interval(values: Sequence[float], q: float, seed: int = 0) -> tuple[float, float]:
    """95% bootstrap interval for a percentile, treating every request as independent.

    Resampling n sorted values and taking the h-th smallest is the same as taking
    x[floor(n * U)], with U the h-th smallest of n uniforms, which is Beta(h, n - h + 1).
    That makes 10,000 resamples of about 800,000 requests cheap. Between-rank interpolation is
    ignored, which doesn't matter at this n.
    """
    xs = sorted(values)
    n = len(xs)
    h = math.floor((n - 1) * q / 100) + 1
    rng = random.Random(seed)
    draws = [xs[min(n - 1, int(n * rng.betavariate(h, n - h + 1)))] for _ in range(RESAMPLES)]
    return percentile(draws, 2.5), percentile(draws, 97.5)


def run_level_interval(xs: Sequence[float]) -> tuple[float, float]:
    """95% percentile bootstrap interval for the mean of per-run values."""
    return bootstrap_diff_ci(xs, [0.0], resamples=RESAMPLES)


def compare_b_minus_a(a: Sequence[float], b: Sequence[float]) -> dict[str, Any]:
    c = compare(b, a)  # compare() reports first - second, so B goes first
    return {
        "mean_a": c.mean_b,
        "mean_b": c.mean_a,
        "diff": c.diff,
        "diff_pct_of_a": c.diff / c.mean_b,
        "ci": list(c.ci),
        "ci_pct_of_a": [x / c.mean_b for x in c.ci],
        "permutation_p": c.permutation_p,
        "mann_whitney_u": c.mann_whitney_u,
        "mann_whitney_p": c.mann_whitney_p,
    }


def mdd(a: Sequence[float], n: int) -> dict[str, float]:
    d = minimum_detectable_difference(sample_sd(a), n)
    return {"ms": d, "pct_of_a": d / mean(a)}


def epoch(iso: str) -> float:
    return datetime.fromisoformat(iso).timestamp()


def series_mean(query: str, start: float, end: float) -> float | None:
    params = urllib.parse.urlencode({"query": query, "start": start, "end": end, "step": 60})
    with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/query_range?{params}", timeout=10) as r:
        result = json.load(r)["data"]["result"]
    values = [float(v) for s in result for _, v in s["values"]]
    return mean(values) if values else None


def server_side(run: str, manifest: dict[str, Any]) -> dict[str, float | None]:
    """Means over the run after the warm-up. Rates look back 2 minutes, so start 2 min later."""
    start = epoch(manifest["k6_started_at"]) + WARMUP_S + 120
    end = epoch(manifest["k6_finished_at"])
    cpu = "rate(container_cpu_usage_nanoseconds_total{container_name='prometheus'}[2m]) / 1e9"
    pc = "{container_name='product-catalog'}[2m]"
    throttled = (
        f"rate(container_cpu_throttling_data_throttled_periods_total{pc})"
        f" / (rate(container_cpu_throttling_data_periods_total{pc}) > 0)"
    )
    return {
        "prometheus_cpu_cores": series_mean(cpu, start, end),
        "catalogue_throttled_share": series_mean(throttled, start, end),
    }


def run_row(run: str) -> dict[str, Any]:
    report = json.loads((RESULTS / run / "report.json").read_text())
    manifest = json.loads((RESULTS / run / "manifest.json").read_text())
    if not manifest["valid"]:
        raise ValueError(f"{run} is not a valid run")
    cpus = manifest["resource_limits"]["product-catalog"]["cpus"]
    if cpus != (B_CPUS if run in B else None):
        raise ValueError(f"{run}: product-catalog CPU limit is {cpus}")
    return {
        "run": run,
        "config": "B" if run in B else "A",
        "requests": report["overall"]["requests"],
        "error_rate": report["overall"]["error_rate"],
        "api_p50": report["by_group"]["api"]["success_ms"]["median"],
        "api_p95": report["by_group"]["api"]["success_ms"]["p95"],
        "api_p99": report["by_group"]["api"]["success_ms"]["p99"],
        "page_p95": report["by_group"]["page"]["success_ms"]["p95"],
        "flags_p50": report["by_group"]["flags"]["success_ms"]["median"],
        "overall_p50": report["overall"]["success_ms"]["median"],
        "overall_p95": report["overall"]["success_ms"]["p95"],
        "endpoint_p95": {k: v["success_ms"]["p95"] for k, v in report["by_endpoint"].items()},
        "server": server_side_or_none(run, manifest),
    }


def server_side_or_none(run: str, manifest: dict[str, Any]) -> dict[str, float | None] | None:
    try:
        got = server_side(run, manifest)
    except OSError:
        got = {}
    if any(v is not None for v in got.values()):
        return got
    if DATA.exists():  # Prometheus is down, or no longer holds this range
        for r in json.loads(DATA.read_text())["runs"]:
            if r["run"] == run:
                kept: dict[str, float | None] | None = r["server"]
                return kept
    return None


def api_durations(run: str) -> list[float]:
    p = plan_mod.load(RESULTS / run / "scenario-plan.json")
    if p is None or p.t0 is None:
        raise ValueError(f"{run}: no scenario plan with a start time")
    rs = after_warmup(load(RESULTS / run / "samples.csv.gz").requests, p.t0)
    return [r.duration_ms for r in rs if r.ok and r.group == "api"]


def main() -> None:
    rows = [run_row(r) for pair in zip(A, B, strict=True) for r in pair]
    by_run = {r["run"]: r for r in rows}

    def values(runs: Sequence[str], key: str) -> list[float]:
        return [by_run[r][key] for r in runs]

    def endpoint(runs: Sequence[str], name: str) -> list[float]:
        return [by_run[r]["endpoint_p95"][name] for r in runs]

    a, b = values(A, "api_p95"), values(B, "api_p95")
    pooled = [x for run in A for x in api_durations(run)]
    naive = naive_interval(pooled, 95)
    run_ci = run_level_interval(a)

    a4 = [r for r in A if r not in DISTURBED]
    b4 = [r for r in B if r not in DISTURBED]
    measures = ("api_p50", "api_p99", "overall_p50", "overall_p95", "page_p95", "flags_p50")
    result = {
        "warmup_excluded_s": WARMUP_S,
        "runs": rows,
        "h1": {
            "api_p95_a": a,
            "cv_a": cv(a),
            "cv_b": cv(b),
            "page_p95_cv_a": cv(values(A, "page_p95")),
            "page_p95_a": values(A, "page_p95"),
        },
        "h2": {f"n{n}": mdd(a, n) for n in (3, 5, 10, 20)},
        "h3": compare_b_minus_a(a, b),
        "h4": {
            "requests_pooled": len(pooled),
            "pooled_p95": percentile(pooled, 95),
            "naive_ci": list(naive),
            "naive_width": naive[1] - naive[0],
            "run_level_ci": list(run_ci),
            "run_level_width": run_ci[1] - run_ci[0],
            "ratio": (run_ci[1] - run_ci[0]) / (naive[1] - naive[0]),
        },
        "secondary": {m: compare_b_minus_a(values(A, m), values(B, m)) for m in measures},
        "endpoints": {
            e: {
                "catalogue_backed": e in CATALOGUE,
                "cv_a": cv(endpoint(A, e)),
                **compare_b_minus_a(endpoint(A, e), endpoint(B, e)),
            }
            for e in rows[0]["endpoint_p95"]
        },
        "exploratory_without_disturbed": {
            "excluded": list(DISTURBED),
            "cv_a": cv(values(a4, "api_p95")),
            "cv_b": cv(values(b4, "api_p95")),
            "page_p95_cv_a": cv(values(a4, "page_p95")),
            "mdd_n5": mdd(values(a4, "api_p95"), 5),
            "comparison": compare_b_minus_a(values(a4, "api_p95"), values(b4, "api_p95")),
        },
        "exploratory_pairs": [
            {"a": x, "b": y, "b_minus_a_pct": y / x - 1} for x, y in zip(a, b, strict=True)
        ],
        "exploratory_disturbed_vs_rest": {
            c: {
                m: by_run[last][m] / mean(values(rest, m)) - 1
                for m in ("api_p50", "api_p95", "flags_p50")
            }
            for c, last, rest in (("A", A[-1], a4), ("B", B[-1], b4))
        },
    }
    DATA.write_text(json.dumps(result, indent=2) + "\n")
    chart(result)
    print(json.dumps({k: v for k, v in result.items() if k != "endpoints"}, indent=1))
    for e, v in result["endpoints"].items():  # type: ignore[attr-defined]
        print(
            f"{e:20} A {v['mean_a']:6.2f} B {v['mean_b']:6.2f} {v['diff_pct_of_a']:+6.1%}"
            f"  p={v['permutation_p']:.3f}  cv(A)={v['cv_a']:.1%}"
        )


def chart(result: dict[str, Any]) -> None:
    import matplotlib  # noqa: PLC0415 (only the chart needs it)

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    style = {"A": ("#2a78d6", "o"), "B": ("#eb6834", "s")}
    names = {"A": "A: baseline", "B": f"B: catalogue at {B_CPUS} cores"}
    ink, muted = "#0b0b0b", "#52514e"
    rows = result["runs"]
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(12, 4.4), width_ratios=(3, 2), facecolor="#fcfcfb"
    )
    for ax in (ax1, ax2):
        ax.set_facecolor("#fcfcfb")
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=muted)

    ax1.axvspan(8.5, 10.5, color="0.92", lw=0)
    ax1.annotate(
        "Prometheus using\nmost of a core",
        (9.5, 9.72),
        ha="center",
        va="top",
        fontsize=8,
        color=muted,
    )
    for c in ("A", "B"):
        colour, marker = style[c]
        pts = [(i + 1, r["api_p95"]) for i, r in enumerate(rows) if r["config"] == c]
        m = mean([y for _, y in pts])
        ax1.axhline(m, color=colour, lw=1, ls="--", alpha=0.7)
        ax1.scatter(*zip(*pts, strict=True), s=70, color=colour, marker=marker, label=names[c])
        ax1.annotate(
            f"mean {m:.2f}", (0.45, m), xytext=(0, 3), textcoords="offset points",
            fontsize=8, color=muted,
        )  # fmt: skip
    ax1.set_xticks(range(1, 11), [f"{i}\n{r['config']}" for i, r in enumerate(rows, 1)])
    ax1.set(xlim=(0.4, 10.6), ylim=(6.8, 9.8), xlabel="run, in the order they ran")
    ax1.set_ylabel("API success p95 per run (ms)")
    ax1.set_title("Each run's API p95", loc="left", color=ink)
    ax1.grid(axis="y", color="0.9")
    ax1.set_axisbelow(True)
    ax1.legend(fontsize=8, loc="upper left", frameon=False)

    h4 = result["h4"]
    bars = [
        ("Runs as the unit\n(5 values)", h4["run_level_ci"], "#2a78d6"),
        (f"Requests as the unit\n({h4['requests_pooled']:,} values)", h4["naive_ci"], "#52514e"),
    ]
    for y, (_, (lo, hi), colour) in enumerate(bars):
        ax2.plot([lo, hi], [y, y], color=colour, lw=5, solid_capstyle="butt")
        ax2.annotate(
            f"{lo:.2f} to {hi:.2f} ms", ((lo + hi) / 2, y), xytext=(0, 9),
            textcoords="offset points", ha="center", fontsize=8, color=ink,
        )  # fmt: skip
    ax2.scatter(result["h1"]["api_p95_a"], [-0.45] * 5, s=45, color="#2a78d6")
    ax2.set_yticks([0, 1, -0.45], [*(x[0] for x in bars), "The five A runs"])
    ax2.set(ylim=(-0.8, 1.5), xlabel="A's API success p95 (ms)")
    ax2.set_title("95% interval for A's p95, two ways", loc="left", color=ink)
    ax2.grid(axis="x", color="0.9")
    ax2.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(CHART, dpi=130)


if __name__ == "__main__":
    main()
