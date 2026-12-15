"""Experiment 04: Little's Law (docs/experiments/04-littles-law.md).

uv run python -m analysis.experiments.e04_littles_law [--load RUN] [--soak RUN] [--stress RUN]

Defaults are the Phase 2 baselines the doc uses. Each run needs its k6-raw.json.gz (attached to
the phase-2-baselines release).
"""

from __future__ import annotations

import argparse
import json
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from analysis import charts
from analysis.inference import littles_law, mean, mean_concurrency
from analysis.raw import _epoch, _open
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DATA = ROOT / "docs" / "experiments" / "data" / "04-littles-law.json"
CHART = ROOT / "docs" / "experiments" / "img" / "04-littles-law.png"

LOAD = "20261128T230521Z-load-82b7"
SOAK = "20261201T154911Z-soak-7fc7"
STRESS = "20261129T010819Z-stress-555a"
PHASE_SKIP_S = 30  # stress plateaus: the first 30 s of each are excluded (pre-registered)
METRICS = ("vus", "iteration_duration", "http_req_duration", "dropped_iterations")


@dataclass
class Series:
    """What one run's raw output contributes, in seconds since t0."""

    t0: float
    vus: list[tuple[float, float]] = field(default_factory=list)  # (time, active VUs)
    sessions: list[tuple[float, float]] = field(default_factory=list)  # (start, end)
    requests: list[tuple[float, float]] = field(default_factory=list)  # (start, end)
    dropped: list[float] = field(default_factory=list)


def read(run: str) -> Series:
    plan = json.loads((RESULTS / run / "scenario-plan.json").read_text())
    s = Series(t0=plan["t0Ms"] / 1000)
    keys = tuple(f'"metric":"{m}","type":"Point"' for m in METRICS)
    with _open(RESULTS / run / "k6-raw.json.gz") as fh:
        for line in fh:
            if not any(k in line for k in keys):
                continue
            p = json.loads(line)
            d = p["data"]
            t = _epoch(d["time"]) - s.t0
            v = float(d["value"])
            m = p["metric"]
            if m == "vus":
                s.vus.append((t, v))
            elif m == "iteration_duration":
                s.sessions.append((t - v / 1000, t))
            elif m == "http_req_duration":
                s.requests.append((t - v / 1000, t))
            else:
                s.dropped.extend([t] * int(v))
    s.vus.sort()  # by time
    s.sessions.sort(key=lambda x: x[1])  # by end, for _ending_in
    s.requests.sort(key=lambda x: x[1])
    s.dropped.sort()
    return s


def _ending_in(xs: Sequence[tuple[float, float]], a: float, b: float) -> list[tuple[float, float]]:
    ends = [x[1] for x in xs]
    return list(xs[bisect_left(ends, a) : bisect_left(ends, b)])


def window(s: Series, a: float, b: float, offered_per_s: float | None = None) -> dict[str, Any]:
    """Little's Law for sessions and for requests over [a, b) seconds since t0."""
    length = b - a
    done = _ending_in(s.sessions, a, b)
    lam = len(done) / length
    w = mean([e - st for st, e in done])
    gauge = [v for t, v in s.vus if a <= t < b]
    reqs = _ending_in(s.requests, a, b)
    lam_r = len(reqs) / length
    w_r = mean([e - st for st, e in reqs])
    out: dict[str, Any] = {
        "window_s": [a, b],
        "sessions": {
            "completed_per_s": lam,
            "mean_s": w,
            "predicted_L": littles_law(lam, w),
            "measured_L_vus_gauge": mean(gauge),
            "measured_L_overlap": mean_concurrency(s.sessions, a, b),
            "ratio_gauge": mean(gauge) / littles_law(lam, w),
            "peak_vus": max(gauge),
        },
        "requests": {
            "per_s": lam_r,
            "mean_ms": w_r * 1000,
            "predicted_L": littles_law(lam_r, w_r),
            "measured_L_overlap": mean_concurrency(s.requests, a, b),
        },
    }
    out["requests"]["share_of_session_L"] = out["requests"]["predicted_L"] / mean(gauge)
    if offered_per_s is not None:
        dropped = sum(1 for t in s.dropped if a <= t < b)
        out["offered"] = {
            "offered_per_s": offered_per_s,
            "predicted_L_offered": littles_law(offered_per_s, w),
            "ratio_gauge_offered": mean(gauge) / littles_law(offered_per_s, w),
            "dropped": dropped,
            "offered_minus_completed": offered_per_s * length - len(done),
        }
    return out


def plan_phases(run: str) -> dict[str, dict[str, Any]]:
    plan = json.loads((RESULTS / run / "scenario-plan.json").read_text())["plan"]
    return {p["name"]: p for p in plan["phases"]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--load", default=LOAD)
    ap.add_argument("--soak", default=SOAK)
    ap.add_argument("--stress", default=STRESS)
    args = ap.parse_args()
    result: dict[str, Any] = {"runs": {"load": args.load, "soak": args.soak, "stress": args.stress}}

    load = read(args.load)
    result["load_steady"] = window(load, 120, 720)
    del load

    soak = read(args.soak)
    result["soak_steady"] = window(soak, 120, 3720)
    result["soak_minutes"] = [
        {
            "start_s": a,
            "ratio_gauge": (w := window(soak, a, a + 60))["sessions"]["ratio_gauge"],
            "ratio_overlap": w["sessions"]["measured_L_overlap"] / w["sessions"]["predicted_L"],
        }
        for a in range(120, 3720, 60)
    ]
    del soak

    stress = read(args.stress)
    phases = plan_phases(args.stress)
    result["stress"] = {
        name: window(
            stress,
            phases[name]["startS"] + (0 if name == "baseline" else PHASE_SKIP_S),
            phases[name]["endS"],
            offered_per_s=phases[name]["targetPerMin"] / 60,
        )
        for name in ("baseline", "at_1.0B", "at_1.25B", "at_1.5B")
    }
    result["stress_vus_series"] = [(round(t, 1), v) for t, v in stress.vus]
    result["stress_phases"] = {n: [p["startS"], p["endS"]] for n, p in phases.items()}

    DATA.parent.mkdir(parents=True, exist_ok=True)
    series = result.pop("stress_vus_series")
    DATA.write_text(json.dumps(result, indent=2) + "\n")
    chart(result, series)
    print(json.dumps({k: v for k, v in result.items() if k != "soak_minutes"}, indent=2))


def chart(result: dict[str, Any], vus: list[tuple[float, float]]) -> None:
    fig, (ax1, ax2) = charts.figure(2, row_height_in=3.2)
    mins = result["soak_minutes"]
    xs = [m["start_s"] / 60 for m in mins]
    ax1.axhspan(0.95, 1.05, color=charts.BAND, lw=0)
    ax1.annotate(
        "pre-registered ±5%",
        (xs[-1], 1.05),
        xytext=(0, -12),
        textcoords="offset points",
        ha="right",
        fontsize=charts.SMALL,
        color=charts.MUTED,
    )
    ax1.plot(xs, [m["ratio_gauge"] for m in mins], color=charts.BLUE, label="VU gauge")
    ax1.plot(
        xs, [m["ratio_overlap"] for m in mins], color=charts.ORANGE, lw=1.4, label="session overlap"
    )
    ax1.set(xlabel="minutes since k6 started", ylabel="ratio", ylim=(0.85, 1.15))
    ax1.set_title("Soak, each minute: measured L ÷ (λ × W)")
    charts.grid(ax1)
    ax1.legend(loc="lower left", ncols=2)

    ax2.plot([t / 60 for t, _ in vus], [v for _, v in vus], lw=1.2, color=charts.MUTED)
    ax2.annotate(
        "active VUs",
        (20.3, 160),
        xytext=(4, 6),
        textcoords="offset points",
        fontsize=charts.SMALL,
        color=charts.MUTED,
    )
    for name, w in result["stress"].items():
        a, b = w["window_s"]
        ax2.hlines(w["sessions"]["predicted_L"], a / 60, b / 60, color=charts.BLUE, lw=3)
        ax2.hlines(
            w["offered"]["predicted_L_offered"],
            a / 60,
            b / 60,
            color=charts.ORANGE,
            lw=1.8,
            ls="--",
        )
        ax2.annotate(
            name.replace("at_", ""),
            (a / 60, w["offered"]["predicted_L_offered"]),
            xytext=(0, 5),
            textcoords="offset points",
            fontsize=charts.SMALL,
            color=charts.INK,
        )
    ax2.plot([], [], color=charts.BLUE, lw=3, label="λ completed × W")
    ax2.plot([], [], color=charts.ORANGE, lw=1.8, ls="--", label="λ offered × W")
    ax2.set(xlabel="minutes since k6 started", ylabel="VUs")
    ax2.set_title("Stress: active VUs vs Little's Law")
    charts.grid(ax2)
    ax2.legend(loc="upper left")
    fig.tight_layout()
    charts.save(fig, CHART, [SOAK, STRESS])


if __name__ == "__main__":
    main()
