"""Experiments 01 and 02: open vs closed models, coordinated omission.

docs/experiments/01-open-vs-closed.md and 02-coordinated-omission.md use the same runs.

uv run python -m analysis.experiments.e01_open_vs_closed

astronomy-db restarts come from the lab's Prometheus (127.0.0.1:9090, 1-minute steps) while it
still holds the runs' time range; otherwise they're read back from the data file written earlier.
"""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Any

from analysis import charts
from analysis import plan as plan_mod
from analysis.inference import compare, mean
from analysis.raw import Request, _epoch, _open, load
from analysis.stats import percentile
from analysis.warmup import WARMUP_S
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DATA = ROOT / "docs" / "experiments" / "data" / "01-open-vs-closed.json"
CHART = ROOT / "docs" / "experiments" / "img" / "01-open-vs-closed.png"
PROMETHEUS = "http://127.0.0.1:9090"

OPEN = (
    "20261202T211546Z-degrade-open-3c6d",
    "20261202T214409Z-degrade-open-e51e",
    "20261202T221233Z-degrade-open-0130",
    "20261202T224052Z-degrade-open-e19a",
    "20261202T230914Z-degrade-open-1642",
)
CLOSED = (
    "20261202T212957Z-degrade-closed-0456",
    "20261202T215821Z-degrade-closed-e3d1",
    "20261202T222643Z-degrade-closed-f3f4",
    "20261202T225507Z-degrade-closed-2404",
    "20261202T232324Z-degrade-closed-b47d",
)
CATALOGUE = ("api_product", "api_products_list")  # served by product-catalog directly
STALL = (240.0, 270.0)
STALL_AND_AFTER = (240.0, 300.0)  # experiment 02, H2
SLOW_MS = 1000.0
# `docker update --cpus 0` at 570 s didn't remove the limit (ADR 0012 amendment), so 570-750 s is
# "limit still on", not recovery. Whole-run figures are also given up to 570 s, the planned
# slowdown's end: the warm-up end to 570 s holds the same steady, stall and slowdown in every run.
PLANNED_END_S = 570.0
BIN_S = 10


@dataclass
class Run:
    run_id: str
    model: str
    t0: float
    phases: dict[str, tuple[float, float]]
    requests: list[Request]  # start is seconds since t0
    session_starts: list[float] = field(default_factory=list)
    vus: list[tuple[float, float]] = field(default_factory=list)
    dropped: list[float] = field(default_factory=list)


def read(run_id: str, model: str) -> Run:
    p = plan_mod.load(RESULTS / run_id / "scenario-plan.json")
    if p is None or p.t0 is None:
        raise ValueError(f"{run_id}: no scenario plan with a start time")
    raw = load(RESULTS / run_id / "samples.csv.gz")
    reqs = [replace(r, start=r.start - p.t0) for r in raw.requests]
    reqs.sort(key=lambda r: r.start)
    run = Run(
        run_id,
        model,
        p.t0,
        {ph.name: (ph.start_s, ph.end_s) for ph in p.phases},
        reqs,
        dropped=[t - p.t0 for t in raw.dropped_at],
    )
    keys = ('"metric":"vus","type":"Point"', '"metric":"iteration_duration","type":"Point"')
    with _open(RESULTS / run_id / "k6-raw.json.gz") as fh:
        for line in fh:
            if not any(k in line for k in keys):
                continue
            pt = json.loads(line)
            t = _epoch(pt["data"]["time"]) - p.t0
            v = float(pt["data"]["value"])
            if pt["metric"] == "vus":
                run.vus.append((t, v))
            else:
                run.session_starts.append(t - v / 1000)
    run.vus.sort()
    run.session_starts.sort()
    return run


def started_in(rs: list[Request], a: float, b: float) -> list[Request]:
    return [r for r in rs if a <= r.start < b]


def p(xs: list[float], q: float) -> float | None:
    return None if not xs else percentile(xs, q)


def window(run: Run, a: float, b: float) -> dict[str, Any]:
    """Everything measured over requests and sessions *started* in [a, b) s since t0."""
    rs = started_in(run.requests, a, b)
    ok = [r.duration_ms for r in rs if r.ok]
    cat = [r.duration_ms for r in rs if r.ok and r.name in CATALOGUE]
    gauge = [v for t, v in run.vus if a <= t < b]
    length = b - a
    return {
        "window_s": [a, b],
        "session_starts_per_min": sum(1 for t in run.session_starts if a <= t < b) / length * 60,
        "requests_per_s": len(rs) / length,
        "requests": len(rs),
        "error_rate": (sum(1 for r in rs if not r.ok) / len(rs)) if rs else None,
        "success_p95_ms": p(ok, 95),
        "catalogue_success_p95_ms": p(cat, 95),
        "combined_p99_ms": p([r.duration_ms for r in rs], 99),
        "combined_p90_ms": p([r.duration_ms for r in rs], 90),
        "failed_or_slow": sum(1 for r in rs if not r.ok or r.duration_ms >= SLOW_MS),
        "vus_mean": mean(gauge) if gauge else None,
        "vus_max": max(gauge) if gauge else None,
        "dropped": sum(1 for t in run.dropped if a <= t < b),
    }


def stall_outcomes(run: Run) -> dict[str, Any]:
    """Experiment 02, H5: how requests started during the stall ended."""
    rs = started_in(run.requests, *STALL)
    kinds: Counter[str] = Counter()
    failed_names: Counter[str] = Counter()
    for r in rs:
        if r.ok:
            kinds["slow success (>= 1 s)" if r.duration_ms >= SLOW_MS else "success"] += 1
        else:
            kinds[f"failure {r.status}/{r.error_code or '-'}"] += 1
            failed_names[r.name] += 1
    return {"outcomes": dict(kinds), "failed_by_endpoint": dict(failed_names.most_common())}


def restarts(run: Run, cached: dict[str, Any]) -> dict[str, Any] | None:
    """astronomy-db restarts during the run, per minute since t0 (Prometheus, 1-minute steps)."""
    q = urllib.parse.urlencode(
        {
            "query": 'max(container_restarts_total{container_name="astronomy-db"})',
            "start": run.t0,
            "end": run.t0 + 780,
            "step": 60,
        }
    )
    try:
        with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/query_range?{q}", timeout=10) as resp:
            body = json.load(resp)
        values = body["data"]["result"][0]["values"]
    except OSError, KeyError, IndexError, ValueError:
        return cached.get(run.run_id)
    series = [(round(float(t) - run.t0), int(float(v))) for t, v in values]
    base = series[0][1]
    total = max(v for _, v in series) - base
    first = next((t for t, v in series if v > base), None)
    return {"cumulative_by_minute": series, "total": total, "first_seen_after_s": first}


def per_run(run: Run, cached: dict[str, Any]) -> dict[str, Any]:
    phases = dict(run.phases)
    phases["steady"] = (max(WARMUP_S, phases["steady"][0]), phases["steady"][1])
    after = [r for r in run.requests if r.start >= WARMUP_S]
    planned = [r for r in after if r.start < PLANNED_END_S]
    out: dict[str, Any] = {
        "run": run.run_id,
        "model": run.model,
        "phases": {name: window(run, a, b) for name, (a, b) in phases.items()},
        "stall_and_after": window(run, *STALL_AND_AFTER),
        "stall_outcomes": stall_outcomes(run),
        "whole_run_after_warmup": {
            "requests": len(after),
            "error_rate": sum(1 for r in after if not r.ok) / len(after),
            "success_p95_ms": percentile([r.duration_ms for r in after if r.ok], 95),
            "combined_p99_ms": percentile([r.duration_ms for r in after], 99),
        },
        "whole_run_to_570s": {
            "requests": len(planned),
            "error_rate": sum(1 for r in planned if not r.ok) / len(planned),
            "success_p95_ms": percentile([r.duration_ms for r in planned if r.ok], 95),
            "combined_p99_ms": percentile([r.duration_ms for r in planned], 99),
        },
        "dropped_total": len(run.dropped),
        "astronomy_db_restarts": restarts(run, cached),
    }
    st = out["phases"]["steady"]
    for name in ("stall", "recovery_1", "slowdown", "recovery_2"):
        ph = out["phases"][name]
        ph["session_rate_vs_steady"] = ph["session_starts_per_min"] / st["session_starts_per_min"]
        ph["request_rate_vs_steady"] = ph["requests_per_s"] / st["requests_per_s"]
        if ph["catalogue_success_p95_ms"] and st["catalogue_success_p95_ms"]:
            ph["catalogue_p95_vs_steady"] = (
                ph["catalogue_success_p95_ms"] / st["catalogue_success_p95_ms"]
            )
    return out


def bins(run: Run) -> dict[str, list[float | None]]:
    """10 s bins by start time: requests/s, error rate, success p95, mean active VUs."""
    n = math.ceil(max(e for _, e in run.phases.values()) / BIN_S)
    by: list[list[Request]] = [[] for _ in range(n)]
    for r in run.requests:
        i = int(r.start // BIN_S)
        if 0 <= i < n:
            by[i].append(r)
    vus: list[list[float]] = [[] for _ in range(n)]
    for t, v in run.vus:
        i = int(t // BIN_S)
        if 0 <= i < n:
            vus[i].append(v)
    return {
        "requests_per_s": [len(b) / BIN_S for b in by],
        "error_rate": [(sum(1 for r in b if not r.ok) / len(b)) if b else None for b in by],
        "success_p95_ms": [p([r.duration_ms for r in b if r.ok], 95) for b in by],
        "vus": [mean(v) if v else None for v in vus],
    }


def summary(runs: list[dict[str, Any]], path: tuple[str, ...]) -> list[float]:
    out = []
    for r in runs:
        v: Any = r
        for k in path:
            v = v[k]
        out.append(v)
    return out


MEASURES: dict[str, tuple[str, ...]] = {
    # experiment 01
    "slowdown session rate / steady": ("phases", "slowdown", "session_rate_vs_steady"),
    "slowdown request rate / steady": ("phases", "slowdown", "request_rate_vs_steady"),
    "slowdown error rate": ("phases", "slowdown", "error_rate"),
    "slowdown catalogue p95 / steady": ("phases", "slowdown", "catalogue_p95_vs_steady"),
    "slowdown mean VUs": ("phases", "slowdown", "vus_mean"),
    "recovery_1 error rate": ("phases", "recovery_1", "error_rate"),
    "whole-run error rate": ("whole_run_after_warmup", "error_rate"),
    "whole-run success p95 (ms)": ("whole_run_after_warmup", "success_p95_ms"),
    "to-570 s error rate": ("whole_run_to_570s", "error_rate"),
    "to-570 s success p95 (ms)": ("whole_run_to_570s", "success_p95_ms"),
    "to-570 s combined p99 (ms)": ("whole_run_to_570s", "combined_p99_ms"),
    # experiment 02
    "requests started in stall": ("phases", "stall", "requests"),
    "combined p99 240-300 s (ms)": ("stall_and_after", "combined_p99_ms"),
    "stall max VUs": ("phases", "stall", "vus_max"),
    "whole-run combined p99 (ms)": ("whole_run_after_warmup", "combined_p99_ms"),
    "dropped sessions": ("dropped_total",),
    # exploratory, not pre-registered (added after the results: p99 hit the 10 s timeout in both)
    "failed or slow, started 240-300 s": ("stall_and_after", "failed_or_slow"),
    "combined p90 240-300 s (ms)": ("stall_and_after", "combined_p90_ms"),
    "astronomy-db restarts": ("astronomy_db_restarts", "total"),
}


def main() -> None:
    cached: dict[str, Any] = {}
    if DATA.exists():
        old = json.loads(DATA.read_text())
        cached = {r["run"]: r["astronomy_db_restarts"] for r in old["runs"]}
    results: list[dict[str, Any]] = []
    series: dict[str, list[dict[str, list[float | None]]]] = {"open": [], "closed": []}
    for model, ids in (("open", OPEN), ("closed", CLOSED)):
        for run_id in ids:
            run = read(run_id, model)
            results.append(per_run(run, cached))
            series[model].append(bins(run))
            del run
    o = [r for r in results if r["model"] == "open"]
    c = [r for r in results if r["model"] == "closed"]
    comparisons: dict[str, dict[str, Any]] = {}
    for name, path in MEASURES.items():
        a, b = summary(o, path), summary(c, path)
        cmp = compare(a, b)
        comparisons[name] = {
            "open": a,
            "closed": b,
            "open_mean": cmp.mean_a,
            "closed_mean": cmp.mean_b,
            "diff_open_minus_closed": cmp.diff,
            "ci95": list(cmp.ci),
            "permutation_p": cmp.permutation_p,
            "mann_whitney_p": cmp.mann_whitney_p,
        }
    averaged = {
        m: {
            k: [
                mean(vals) if (vals := [x for s in ss if (x := s[k][i]) is not None]) else None
                for i in range(len(ss[0][k]))
            ]
            for k in ss[0]
        }
        for m, ss in series.items()
    }
    result = {
        "experiments": ["01-open-vs-closed", "02-coordinated-omission"],
        "warmup_excluded_s": WARMUP_S,
        "catalogue_endpoints": list(CATALOGUE),
        "runs": results,
        "comparisons": comparisons,
        "bins_10s_mean_of_runs": averaged,
    }
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(result, indent=2) + "\n")
    chart(result)

    for name, v in comparisons.items():
        digits = 4 if abs(v["open_mean"]) < 10 else 1
        print(
            f"{name:34} open {v['open_mean']:9.{digits}f} closed {v['closed_mean']:9.{digits}f}"
            f"  perm p={v['permutation_p']:.3f}  open={[round(x, 3) for x in v['open']]}"
            f" closed={[round(x, 3) for x in v['closed']]}"
        )
    for r in results:
        rs = r["astronomy_db_restarts"]
        print(
            r["run"][-12:],
            "restarts",
            rs and rs["total"],
            "first seen",
            rs and rs["first_seen_after_s"],
            "stall outcomes",
            r["stall_outcomes"]["outcomes"],
        )


def chart(result: dict[str, Any]) -> None:
    fig, axes = charts.figure(4, row_height_in=2.1, sharex=True)
    b = result["bins_10s_mean_of_runs"]
    panels = (
        ("requests_per_s", "requests\nstarted/s", None),
        ("error_rate", "error rate", None),
        ("success_p95_ms", "success p95\n(ms, log)", "log"),
        ("vus", "active VUs", None),
    )
    phases = result["runs"][0]["phases"]
    spans = (
        ((0, WARMUP_S), charts.BAND, None, "warm-up"),
        (phases["slowdown"]["window_s"], "#e3e2df", None, "catalogue at 0.24 cores"),
        (phases["stall"]["window_s"], "#cfcdc9", None, "paused"),
        ((PLANNED_END_S, 750), charts.BAND, "//", "limit stayed on"),
    )
    for ax, (key, label, scale) in zip(axes, panels, strict=True):
        for model, colour in (("open", charts.BLUE), ("closed", charts.ORANGE)):
            ys = b[model][key]
            xs = [i * BIN_S + BIN_S / 2 for i in range(len(ys))]
            ax.plot(xs, [math.nan if y is None else y for y in ys], color=colour, label=model)
        for (a, e), colour, hatch, _ in spans:
            edge = "#c9c7c2" if hatch else colour
            ax.axvspan(a, e, facecolor=colour, edgecolor=edge, lw=0, hatch=hatch, zorder=0)
        ax.set_ylabel(label)
        charts.grid(ax)
        if scale:
            ax.set_yscale(scale)
    top = axes[0]
    for (a, e), _, _, name in spans[1:3]:
        top.annotate(
            name,
            ((a + e) / 2, 1.0),
            xycoords=("data", "axes fraction"),
            ha="center",
            va="bottom",
            fontsize=charts.SMALL,
            color=charts.MUTED,
        )
    top.legend(loc="lower left", ncols=2)
    top.set_title("Open vs closed: mean of 5 runs each, 10 s bins", pad=18)
    axes[-1].set_xlabel("seconds since k6 started")
    fig.tight_layout()
    charts.save(
        fig,
        CHART,
        [*OPEN, *CLOSED],
        note="Light grey: warm-up; dark: product-catalog paused (the stall); mid-grey:"
        " product-catalog at 0.24 cores; hatched: that limit stayed on after its planned end"
        " (see Deviations).",
    )


if __name__ == "__main__":
    main()
