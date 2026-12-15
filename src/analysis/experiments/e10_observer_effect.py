"""Experiment 10: observer effect (docs/experiments/10-observer-effect.md).

uv run python -m analysis.experiments.e10_observer_effect

Latency comes from each run's report.json (after the 150 s warm-up). CPU and span rates come from
the lab's Prometheus (127.0.0.1:9090, 10 s samples) while it still holds the runs' time range;
otherwise they're read back from the data file written earlier.

Server-side figures are means of 30 s rates sampled every 10 s from 180 s to 720 s into the run,
so together they cover 150 s to 720 s. Short rates summed across series are used because the
collector's own counters change series partway through some runs, which breaks a single long
rate().
"""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from collections.abc import Sequence
from typing import Any

from analysis.inference import compare, cv, mean
from analysis.warmup import WARMUP_S
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DATA = ROOT / "docs" / "experiments" / "data" / "10-observer-effect.json"
CHART = ROOT / "docs" / "experiments" / "img" / "10-observer-effect.png"
PROMETHEUS = "http://127.0.0.1:9090"

# In the order they ran: on, reduced, on, reduced ...
ON = (
    "20261214T220920Z-load-449f",
    "20261214T223632Z-load-abe4",
    "20261214T230345Z-load-6b98",
    "20261214T233055Z-load-793f",
    "20261214T235806Z-load-5c06",
)
REDUCED = (
    "20261214T222257Z-load-bdf6",
    "20261214T225010Z-load-2bb2",
    "20261214T231720Z-load-924b",
    "20261214T234432Z-load-c2a0",
    "20261215T001144Z-load-578b",
)
PIPELINE = ("otel-collector", "jaeger")
NOT_APPLICATION = (*PIPELINE, "prometheus", "grafana", "opensearch")
END_S = 720
STEP = 10
RATE = 30
# A span-metric rate needs at least this share of its samples to count (see Deviations).
MIN_COVERAGE = 0.9


def prom(query: str, t0: float) -> tuple[float | None, float]:
    """Mean of the query's values from 150 s to 720 s into the run, and the share present."""
    start = t0 + WARMUP_S + RATE
    params = urllib.parse.urlencode(
        {"query": query, "start": start, "end": t0 + END_S, "step": STEP}
    )
    with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/query_range?{params}", timeout=20) as r:
        result = json.load(r)["data"]["result"]
    if len(result) > 1:
        raise ValueError(f"more than one series for {query}")
    values = [float(v) for _, v in result[0]["values"]] if result else []
    values = [v for v in values if not math.isnan(v)]
    expected = (t0 + END_S - start) // STEP + 1
    return (mean(values) if values else None), len(values) / expected


def server_side(t0: float, containers: Sequence[str]) -> dict[str, Any]:
    cores = {}
    for c in containers:
        sel = f'{{container_name="{c}"}}[{RATE}s]'
        got, coverage = prom(f"sum(rate(container_cpu_usage_nanoseconds_total{sel})) / 1e9", t0)
        if got is None or coverage < MIN_COVERAGE:
            raise ValueError(f"CPU for {c} is incomplete ({coverage:.0%} of samples)")
        cores[c] = got
    spans, spans_cov = prom(f"sum(rate(otelcol_receiver_accepted_spans_total[{RATE}s]))", t0)
    proxy, proxy_cov = prom(
        f'sum(rate(traces_span_metrics_calls_total{{service_name="frontend-proxy"}}[{RATE}s]))',
        t0,
    )
    return {
        "cores": cores,
        "collector_spans_per_s": spans if spans_cov >= MIN_COVERAGE else None,
        "proxy_span_metric_calls_per_s": proxy if proxy_cov >= MIN_COVERAGE else None,
        "proxy_span_metric_coverage": proxy_cov,
    }


def server_side_or_saved(run: str, t0: float, containers: Sequence[str]) -> dict[str, Any]:
    try:
        return server_side(t0, containers)
    except OSError, ValueError:
        if not DATA.exists():
            raise
    for r in json.loads(DATA.read_text())["runs"]:  # Prometheus no longer holds this range
        if r["run"] == run:
            saved: dict[str, Any] = r["server"]
            return saved
    raise ValueError(f"{run}: no server-side data in Prometheus or {DATA.name}")


def run_row(run: str) -> dict[str, Any]:
    report = json.loads((RESULTS / run / "report.json").read_text())
    manifest = json.loads((RESULTS / run / "manifest.json").read_text())
    plan = json.loads((RESULTS / run / "scenario-plan.json").read_text())
    if not manifest["valid"] or manifest["experiment"] != "observer-effect":
        raise ValueError(f"{run} is not a valid observer-effect run")
    ratio = manifest["k6"]["env"]["TRACE_SAMPLE_RATIO"]
    if ratio != ("0" if run in REDUCED else "1"):
        raise ValueError(f"{run}: TRACE_SAMPLE_RATIO is {ratio}")
    containers = sorted(manifest["demo"]["images"])
    return {
        "run": run,
        "config": "reduced" if run in REDUCED else "on",
        "requests": report["overall"]["requests"],
        "error_rate": report["overall"]["error_rate"],
        "api_p50": report["by_group"]["api"]["success_ms"]["median"],
        "api_p95": report["by_group"]["api"]["success_ms"]["p95"],
        "page_p95": report["by_group"]["page"]["success_ms"]["p95"],
        "k6_cpu_cores_mean": manifest["k6"]["process_resources"]["cpu_cores_mean"],
        "server": server_side_or_saved(run, plan["t0Ms"] / 1000, containers),
    }


def reduced_minus_on(on: Sequence[float], reduced: Sequence[float]) -> dict[str, Any]:
    c = compare(reduced, on)  # compare() reports first - second
    return {
        "mean_on": c.mean_b,
        "mean_reduced": c.mean_a,
        "diff": c.diff,
        "diff_pct_of_on": c.diff / c.mean_b,
        "ci": list(c.ci),
        "ci_pct_of_on": [x / c.mean_b for x in c.ci],
        "permutation_p": c.permutation_p,
        "mann_whitney_p": c.mann_whitney_p,
    }


def main() -> None:
    rows = [run_row(r) for pair in zip(ON, REDUCED, strict=True) for r in pair]
    on = [r for r in rows if r["config"] == "on"]
    red = [r for r in rows if r["config"] == "reduced"]
    containers = sorted(rows[0]["server"]["cores"])
    application = [c for c in containers if c not in NOT_APPLICATION]

    def key(rs: Sequence[dict[str, Any]], k: str) -> list[float]:
        return [r[k] for r in rs]

    def cores(rs: Sequence[dict[str, Any]], cs: Sequence[str]) -> list[float]:
        return [sum(r["server"]["cores"][c] for c in cs) for r in rs]

    def present(rs: Sequence[dict[str, Any]], k: str) -> list[float]:
        return [r["server"][k] for r in rs if r["server"][k] is not None]

    per_container = {c: reduced_minus_on(cores(on, [c]), cores(red, [c])) for c in containers}
    drops = sorted(application, key=lambda c: per_container[c]["diff"])
    h1 = reduced_minus_on(key(on, "api_p95"), key(red, "api_p95"))
    h2 = reduced_minus_on(cores(on, application), cores(red, application))
    h3 = reduced_minus_on(cores(on, PIPELINE), cores(red, PIPELINE))
    proxy_on = present(on, "proxy_span_metric_calls_per_s")
    proxy_red = present(red, "proxy_span_metric_calls_per_s")
    h5_fall = 1 - mean(proxy_red) / mean(proxy_on)
    spans_on, spans_red = (
        present(on, "collector_spans_per_s"),
        present(red, "collector_spans_per_s"),
    )

    result = {
        "warmup_excluded_s": WARMUP_S,
        "window_s": [WARMUP_S, END_S],
        "application_containers": application,
        "runs": rows,
        "h1": {
            **h1,
            "cv_on": cv(key(on, "api_p95")),
            "cv_reduced": cv(key(red, "api_p95")),
            "held": -0.05 < h1["diff_pct_of_on"] <= 0,
        },
        "h2": {
            **h2,
            "held": -0.20 <= h2["diff_pct_of_on"] <= -0.05 and h2["permutation_p"] <= 0.05,
        },
        "h3": {**h3, "held": h3["diff_pct_of_on"] <= -0.40 and h3["permutation_p"] <= 0.05},
        "h4": {
            "largest_drops_cores": [[c, per_container[c]["diff"]] for c in drops[:5]],
            "held": drops[0] == "frontend",
        },
        "h5": {
            "runs_with_data": {"on": len(proxy_on), "reduced": len(proxy_red)},
            "mean_on": mean(proxy_on),
            "mean_reduced": mean(proxy_red),
            "fall": h5_fall,
            "held": h5_fall >= 0.95,
        },
        "secondary": {
            "api_p50": reduced_minus_on(key(on, "api_p50"), key(red, "api_p50")),
            "page_p95": reduced_minus_on(key(on, "page_p95"), key(red, "page_p95")),
        },
        "exploratory": {
            "all_containers": reduced_minus_on(cores(on, containers), cores(red, containers)),
            "k6_cpu_cores": reduced_minus_on(
                key(on, "k6_cpu_cores_mean"), key(red, "k6_cpu_cores_mean")
            ),
            "collector_spans_per_s": {
                "on": mean(spans_on),
                "reduced": mean(spans_red),
                "reduced_share": mean(spans_red) / mean(spans_on),
            },
            "cores_per_1000_spans_per_s": (
                mean(cores(on, containers)) - mean(cores(red, containers))
            )
            / ((mean(spans_on) - mean(spans_red)) / 1000),
        },
        "per_container": per_container,
    }
    DATA.write_text(json.dumps(result, indent=2) + "\n")
    chart(result)
    print(
        json.dumps(
            {k: v for k, v in result.items() if k not in ("runs", "per_container")}, indent=1
        )
    )
    for c in sorted(containers, key=lambda c: per_container[c]["diff"]):
        v = per_container[c]
        print(
            f"{c:16} on {v['mean_on']:.3f} reduced {v['mean_reduced']:.3f}"
            f" {v['diff']:+.3f} ({v['diff_pct_of_on']:+6.1%}) p={v['permutation_p']:.3f}"
        )


def chart(result: dict[str, Any]) -> None:
    import matplotlib  # noqa: PLC0415 (only the chart needs it)

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    style = {"on": ("#2a78d6", "o", "Tracing on"), "reduced": ("#eb6834", "s", "Tracing reduced")}
    ink, muted, surface = "#0b0b0b", "#52514e", "#fcfcfb"
    rows = result["runs"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.6), width_ratios=(1, 1), facecolor=surface)
    for ax in (ax1, ax2):
        ax.set_facecolor(surface)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=muted)

    for c, (colour, marker, label) in style.items():
        pts = [(i + 1, r["api_p95"]) for i, r in enumerate(rows) if r["config"] == c]
        m = mean([y for _, y in pts])
        ax1.axhline(m, color=colour, lw=1, ls="--", alpha=0.7)
        ax1.scatter(*zip(*pts, strict=True), s=70, color=colour, marker=marker, label=label)
        ax1.annotate(
            f"mean {m:.2f}", (0.45, m), xytext=(0, 3), textcoords="offset points",
            fontsize=8, color=muted,
        )  # fmt: skip
    ax1.set_xticks(range(1, 11), [str(i) for i in range(1, 11)])
    ax1.set(xlim=(0.4, 10.6), ylim=(6, 7.8), xlabel="run, in the order they ran")
    ax1.set_ylabel("API success p95 per run (ms)")
    ax1.set_title("Each run's API p95", loc="left", color=ink)
    ax1.grid(axis="y", color="0.9")
    ax1.set_axisbelow(True)
    ax1.legend(fontsize=8, loc="center right", frameon=False)

    pc = result["per_container"]
    top = sorted(pc, key=lambda c: pc[c]["diff"])[:7][::-1]
    y = range(len(top))
    h = 0.36
    for offset, (c, (colour, _, label)) in zip((h / 2, -h / 2), style.items(), strict=True):
        vals = [pc[n][f"mean_{c}"] for n in top]
        ax2.barh([i + offset for i in y], vals, height=h - 0.04, color=colour, label=label)
    for i, n in enumerate(top):
        v = pc[n]
        ax2.annotate(
            f"{v['diff']:+.3f} ({v['diff_pct_of_on']:+.0%})",
            (max(v["mean_on"], v["mean_reduced"]), i), xytext=(4, 0),
            textcoords="offset points", va="center", fontsize=8, color=ink,
        )  # fmt: skip
    ax2.set_yticks(list(y), top)
    ax2.set_xlim(0, max(pc[n]["mean_on"] for n in top) * 1.35)
    ax2.set_xlabel("mean CPU from 150 s to 720 s (cores)")
    ax2.set_title("The seven largest CPU drops", loc="left", color=ink)
    ax2.grid(axis="x", color="0.9")
    ax2.set_axisbelow(True)
    ax2.legend(fontsize=8, loc="lower right", frameon=False)
    fig.tight_layout()
    fig.savefig(CHART, dpi=130)


if __name__ == "__main__":
    main()
