"""Experiment 05: warm-up (docs/experiments/05-warm-up.md).

uv run python -m analysis.experiments.e05_warm_up RUN [RUN ...]
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from typing import Any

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
    import matplotlib  # noqa: PLC0415 (only the chart needs it)

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2))
    for i, r in enumerate(per_run):
        xs = [k * WINDOW_S for k in range(len(r["p95_ms"]))]
        norm = [None if v is None else v / r["steady_p95_ms"] for v in r["p95_ms"]]
        ax1.plot(xs, norm, lw=1, label=f"run {i + 1}")
        ax1.axvline(r["mser_s"], color=f"C{i}", ls=":", lw=1)
        normm = [None if v is None else v / r["steady_median_ms"] for v in r["median_ms"]]
        ax2.plot(xs, normm, lw=1)
    for ax, what in ((ax1, "p95"), (ax2, "median")):
        ax.axvspan(0, window, color="0.88", label=f"warm-up window ({window} s)")
        ax.axhline(1, color="0.4", lw=0.8)
        ax.set(
            title=f"Success {what} per 10 s window / steady {what}",
            xlabel="seconds since k6 start",
            ylabel="× steady",
            xlim=(0, 600),
        )
    ax1.legend(fontsize=8, loc="upper right")
    fig.tight_layout()
    CHART.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(CHART, dpi=130)


if __name__ == "__main__":
    main()
