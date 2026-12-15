"""Experiment 05: warm-up (docs/experiments/05-warm-up.md).

uv run python -m analysis.experiments.e05_warm_up RUN [RUN ...]
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from typing import Any

from analysis import charts
from analysis import plan as plan_mod
from analysis.inference import mser
from analysis.raw import load
from analysis.stats import percentile
from analysis.windows import WINDOW_S, windows
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DATA = ROOT / "docs" / "experiments" / "data" / "05-warm-up.json"
CHART = ROOT / "docs" / "experiments" / "img" / "05-warm-up.png"
STEADY_FROM_S = 300  # steady reference: window p95s over 300-600 s (pre-registered)
BAND = 0.25  # cross-check: rolling 30 s p95 within ±25% of the steady median
ROUND_TO_S = 30
GROUPS = ("page", "api", "flags")


def _clean(xs: list[float]) -> list[float | None]:
    return [None if math.isnan(x) else round(x, 3) for x in xs]


def rolling_settle(series: list[float], reference: float, run: int = 3) -> int | None:
    """First window from which the rolling `run`-window mean stays within ±BAND of reference."""
    roll = [statistics.fmean(series[i : i + run]) for i in range(len(series) - run + 1)]
    for i in range(len(roll)):
        if all(abs(r / reference - 1) <= BAND for r in roll[i:]):
            return i
    return None


def analyse(run: str) -> dict[str, Any]:
    run_dir = RESULTS / run
    raw = load(run_dir / "samples.csv.gz")
    p = plan_mod.load(run_dir / "scenario-plan.json")
    t0 = json.loads((run_dir / "scenario-plan.json").read_text())["t0Ms"] / 1000
    assert p is not None
    ws = windows(raw.requests, t0, p.total_s)
    p95 = [w.p95() for w in ws]
    med = [percentile(w.ok_ms, 50) for w in ws]
    k = int(STEADY_FROM_S / WINDOW_S)
    steady = statistics.median([x for x in p95[k:] if not math.isnan(x)])
    steady_med = statistics.median([x for x in med[k:] if not math.isnan(x)])
    d = mser(p95, max_fraction=0.5)
    settle = rolling_settle(p95, steady)
    groups = {}
    for g in GROUPS:
        gp = [w.p95(g) for w in ws]
        valid = [x for x in gp if not math.isnan(x)]
        gs = statistics.median([x for x in gp[k:] if not math.isnan(x)])
        groups[g] = {
            "mser_s": mser(valid, max_fraction=0.5) * WINDOW_S,
            "first_window_ratio": gp[0] / gs,
            "steady_p95_ms": gs,
        }
    first_min = [w for w in ws[:6]]
    return {
        "run": run,
        "windows": len(ws),
        "p95_ms": _clean(p95),
        "median_ms": _clean(med),
        "steady_p95_ms": steady,
        "steady_median_ms": steady_med,
        "mser_s": d * WINDOW_S,
        "rolling_settle_s": None if settle is None else settle * WINDOW_S,
        "first_window_p95_ratio": p95[0] / steady,
        "first_window_median_ratio": med[0] / steady_med,
        "first_minute_error_rate": sum(w.failed for w in first_min)
        / max(1, sum(w.requests for w in first_min)),
        "steady_error_rate": sum(w.failed for w in ws[k:])
        / max(1, sum(w.requests for w in ws[k:])),
        "groups": groups,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("runs", nargs="+")
    args = ap.parse_args()
    per_run = [analyse(r) for r in args.runs]
    worst = max(r["mser_s"] for r in per_run)
    window = math.ceil(worst / ROUND_TO_S) * ROUND_TO_S if worst else 0
    result = {"runs": per_run, "max_mser_s": worst, "warmup_window_s": window}
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(result, indent=2) + "\n")
    chart(per_run, window)
    for r in per_run:
        print(
            r["run"],
            f"mser={r['mser_s']:.0f}s settle={r['rolling_settle_s']}s",
            f"first/steady p95={r['first_window_p95_ratio']:.2f}",
            f"median={r['first_window_median_ratio']:.2f}",
            f"steady p95={r['steady_p95_ms']:.2f}ms err1m={r['first_minute_error_rate']:.4f}",
            {g: (v["mser_s"], round(v["first_window_ratio"], 2)) for g, v in r["groups"].items()},
        )
    print("warm-up window:", window, "s (max MSER", worst, "s)")


def chart(per_run: list[dict[str, Any]], window: int) -> None:
    fig, axes = charts.figure(2, row_height_in=3.0, sharex=True)
    for ax, key, steady, what in (
        (axes[0], "p95_ms", "steady_p95_ms", "p95"),
        (axes[1], "median_ms", "steady_median_ms", "median"),
    ):
        ax.axvspan(0, window, color=charts.BAND, lw=0)
        ax.axhline(1, color=charts.MUTED, lw=1)
        series = []
        for r in per_run:
            xs = [k * WINDOW_S for k in range(len(r[key]))]
            norm = [math.nan if v is None else v / r[steady] for v in r[key]]
            series.append(norm)
            ax.plot(xs, norm, lw=0.8, color="#b9b7b2")
        n = min(len(s) for s in series)
        mean = [sum(s[k] for s in series) / len(series) for k in range(n)]
        ax.plot([k * WINDOW_S for k in range(n)], mean, color=charts.BLUE, lw=2.2)
        ax.set(ylabel="× steady", xlim=(0, 600))
        ax.set_title(f"Success {what} per 10 s window ÷ steady {what}")
        charts.grid(ax)
    axes[1].annotate(
        f"warm-up\nexcluded ({window} s)",
        (window * 0.6, 0.72),
        xycoords=("data", "axes fraction"),
        xytext=(0, 0),
        textcoords="offset points",
        ha="center",
        fontsize=charts.SMALL,
        color=charts.MUTED,
    )
    axes[0].plot([], [], color="#b9b7b2", lw=0.8, label="each of 5 runs")
    axes[0].plot([], [], color=charts.BLUE, lw=2.2, label="mean of the runs")
    axes[0].legend(loc="lower right", ncols=2)
    axes[1].set_xlabel("seconds since k6 started")
    fig.tight_layout()
    charts.save(fig, CHART, [r["run"] for r in per_run])


if __name__ == "__main__":
    main()
