"""Experiment 03: percentile pitfalls (docs/experiments/03-percentile-pitfalls.md).

uv run python -m analysis.experiments.e03_percentiles
"""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from analysis import charts
from analysis import plan as plan_mod
from analysis.inference import cv, mean, mean_of_percentiles, pooled_percentile
from analysis.raw import load
from analysis.stats import percentile
from analysis.warmup import after_warmup
from analysis.windows import windows
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DATA = ROOT / "docs" / "experiments" / "data" / "03-percentile-pitfalls.json"
CHART = ROOT / "docs" / "experiments" / "img" / "03-percentile-pitfalls.png"
RUNS = (
    "20261202T153214Z-warmup-613a",
    "20261202T154355Z-warmup-d594",
    "20261202T155533Z-warmup-cb0f",
    "20261202T160708Z-warmup-bf1f",
    "20261202T161843Z-warmup-4023",
)
SPIKE = "20261201T153458Z-spike-4907"
HIGH_VOLUME = 10_000  # requests per run (pre-registered)


def gap(a: float, b: float) -> float:
    """Relative difference of a from b."""
    return a / b - 1


def run_data(run: str, exclude_warmup: bool = True) -> tuple[Any, list[Any], float]:
    p = plan_mod.load(RESULTS / run / "scenario-plan.json")
    if p is None or p.t0 is None:
        raise ValueError(f"{run}: no scenario plan with a start time")
    rs = load(RESULTS / run / "samples.csv.gz").requests
    if exclude_warmup:
        rs = after_warmup(rs, p.t0)
    return p, [r for r in rs if r.ok], p.t0


def main() -> None:
    per_run: dict[str, list[list[float]]] = defaultdict(list)  # endpoint -> runs -> durations
    overall: list[list[float]] = []
    window_means: list[dict[str, Any]] = []
    for run in RUNS:
        p, ok, t0 = run_data(run)
        by: dict[str, list[float]] = defaultdict(list)
        for r in ok:
            by[r.name].append(r.duration_ms)
        for name, xs in by.items():
            per_run[name].append(xs)
        overall.append([r.duration_ms for r in ok])
        ws = [w for w in windows(ok, t0, p.total_s) if w.start_s >= 150 and w.ok_ms]
        window_means.append(
            {
                "run": run,
                "mean_of_window_p95": mean([w.p95() for w in ws]),
                "pooled_p95": percentile([r.duration_ms for r in ok], 95),
            }
        )

    endpoints = {}
    for name, runs in sorted(per_run.items()):
        n = mean([len(x) for x in runs])
        row: dict[str, Any] = {"requests_per_run": round(n)}
        for q in (95, 99):
            pooled = pooled_percentile(runs, q)
            averaged = mean_of_percentiles(runs, q)
            row[f"p{q}"] = {
                "pooled_ms": pooled,
                "mean_of_runs_ms": averaged,
                "gap": gap(averaged, pooled),
                "per_run_ms": [percentile(x, q) for x in runs],
                "cv_across_runs": cv([percentile(x, q) for x in runs]),
            }
        endpoints[name] = row

    # H3: per-endpoint p95s averaged vs the overall p95 (pooled over all five runs)
    overall_p95 = pooled_percentile(overall, 95)
    endpoint_p95s = {k: v["p95"]["pooled_ms"] for k, v in endpoints.items()}
    across_endpoints = {
        "overall_p95_ms": overall_p95,
        "mean_of_endpoint_p95s_ms": mean(list(endpoint_p95s.values())),
        "gap": gap(mean(list(endpoint_p95s.values())), overall_p95),
        "endpoint_p95s_ms": endpoint_p95s,
    }

    # H4: non-stationary run, whole timeline
    p, ok, t0 = run_data(SPIKE, exclude_warmup=False)
    ws = [w for w in windows(ok, t0, p.total_s) if w.ok_ms]
    spike_pooled = percentile([r.duration_ms for r in ok], 95)
    spike_windows = [w.p95() for w in ws]
    spike = {
        "run": SPIKE,
        "pooled_p95_ms": spike_pooled,
        "mean_of_window_p95_ms": mean(spike_windows),
        "ratio_pooled_over_mean": spike_pooled / mean(spike_windows),
        "windows": len(ws),
        "window_p95_ms": [round(x, 3) for x in spike_windows],
    }
    stationary = [{**w, "gap": gap(w["mean_of_window_p95"], w["pooled_p95"])} for w in window_means]

    result = {
        "runs": list(RUNS),
        "warmup_excluded_s": 150,
        "across_runs": endpoints,
        "across_endpoints": across_endpoints,
        "across_windows": {"stationary": stationary, "spike": spike},
    }
    DATA.write_text(json.dumps(result, indent=2) + "\n")
    chart(result)

    print("endpoint            n/run   p95 gap   p99 gap   cv(p95)  cv(p99)")
    for k, v in endpoints.items():
        print(
            f"{k:20} {v['requests_per_run']:6}  {v['p95']['gap']:+7.2%}  {v['p99']['gap']:+7.2%}"
            f"  {v['p95']['cv_across_runs']:6.2%}  {v['p99']['cv_across_runs']:6.2%}"
        )
    a = across_endpoints
    print(
        f"overall p95 {a['overall_p95_ms']:.2f} vs mean of endpoint p95s "
        f"{a['mean_of_endpoint_p95s_ms']:.2f} ({a['gap']:+.1%})"
    )
    for w in stationary:
        print(f"stationary {w['run'][-4:]}: mean of window p95 vs pooled {w['gap']:+.2%}")
    print(
        f"spike: pooled p95 {spike_pooled:.1f} vs mean of window p95 {mean(spike_windows):.1f}"
        f" (x{spike['ratio_pooled_over_mean']:.2f})"
    )


def chart(result: dict[str, Any]) -> None:
    fig, (ax1, ax2) = charts.figure(2, row_height_in=3.3)
    eps = result["across_runs"]
    names = sorted(eps, key=lambda k: eps[k]["requests_per_run"])
    ns = [eps[k]["requests_per_run"] for k in names]
    for q, colour, marker in (("p95", charts.BLUE, "o"), ("p99", charts.ORANGE, "^")):
        gaps = [abs(eps[k][q]["gap"]) * 100 for k in names]
        ax1.scatter(ns, gaps, s=42, color=colour, marker=marker, label=q, zorder=3)
    for k, n in zip(names, ns, strict=True):
        gap = max(abs(eps[k]["p95"]["gap"]), abs(eps[k]["p99"]["gap"])) * 100
        if gap >= 1.0:  # label only the endpoints with a visible gap
            ax1.annotate(
                k.replace("api_", ""),
                (n, gap),
                xytext=(5, 2),
                textcoords="offset points",
                fontsize=charts.SMALL,
                color=charts.INK,
            )
    ax1.set(xscale="log", xlabel="requests per run (log)", ylabel="|gap| (%)")
    ax1.set_title("Mean of 5 per-run percentiles vs pooled, per endpoint")
    charts.grid(ax1)
    ax1.legend(loc="upper right")

    sp = result["across_windows"]["spike"]
    xs = [i * 10 for i in range(len(sp["window_p95_ms"]))]
    ax2.plot(xs, sp["window_p95_ms"], lw=1.5, color=charts.BLUE)
    ax2.annotate(
        "p95 of each 10 s window",
        (xs[38], sp["window_p95_ms"][38]),
        xytext=(8, -2),
        textcoords="offset points",
        fontsize=charts.SMALL,
        color=charts.INK,
    )
    for value, style, text in (
        (sp["pooled_p95_ms"], "-", f"pooled p95: {sp['pooled_p95_ms']:.0f} ms"),
        (
            sp["mean_of_window_p95_ms"],
            "--",
            f"mean of window p95s: {sp['mean_of_window_p95_ms']:.0f} ms",
        ),
    ):
        ax2.axhline(value, color=charts.INK, lw=1.2, ls=style)
        ax2.annotate(
            text,
            (xs[-1], value),
            xytext=(0, 4),
            textcoords="offset points",
            ha="right",
            fontsize=charts.SMALL,
            color=charts.INK,
        )
    ax2.set(yscale="log", xlabel="seconds since k6 started", ylabel="success p95 (ms, log)")
    ax2.set_title("Spike run: pooled p95 vs the mean of window p95s")
    charts.grid(ax2)
    fig.tight_layout()
    charts.save(fig, CHART, [*RUNS, SPIKE])


if __name__ == "__main__":
    main()
