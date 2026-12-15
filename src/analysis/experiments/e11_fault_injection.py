"""Experiment 11: fault injection (docs/experiments/11-fault-injection.md).

uv run python -m analysis.experiments.e11_fault_injection

Applies the pre-registered detectors to each fault run, and to the five tracing-on runs of
experiment 10 (no fault) with the same fault time, to count false alarms:
- D1: k6's SLO thresholds (k6-summary.json).
- D2: k6's raw data in 10 s buckets: an endpoint's error rate > 1%, or its success p95 > 2x its
  value before the fault, for 3 buckets in a row.
- D3: RED from span metrics, as the "Lab: RED per service" dashboard computes it: a service's
  error-span share > 1%, or its span p95 > 2x before, for 3 samples (30 s) in a row.
- D4: USE, as "Lab: USE per container" computes it: CPU > 2x before and at least +0.1 cores, or
  memory up 20 points of its limit, for 3 samples in a row; or any restart.
- D5: the saved traces of failed and slowest requests: any error span or span over 1 s.

"Before" is 150-360 s into the run. A signal that already met its rule before the fault is a
standing alarm, not a detection, and is reported separately. Times to detect are from the flag
being in effect to the start of the first bucket or sample of the run of three.

Server-side series come from the lab's Prometheus (127.0.0.1:9090) while it still holds the runs;
otherwise they're read back from the data file written earlier.
"""

from __future__ import annotations

import gzip
import itertools
import json
import math
import urllib.parse
import urllib.request
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from analysis import charts
from analysis import plan as plan_mod
from analysis.raw import Request, load
from analysis.stats import percentile
from analysis.warmup import WARMUP_S
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DOCS = ROOT / "docs" / "experiments"
DATA = DOCS / "data" / "11-fault-injection.json"
CHART = DOCS / "img" / "11-fault-injection.png"
PROMETHEUS = "http://127.0.0.1:9090"

FAULTS = {  # run -> (flag, variant, faulty services)
    "20261215T141504Z-load-d653": ("paymentFailure", "25%", ("payment",)),
    "20261215T142840Z-load-9587": (
        "productCatalogLockContention",
        "on",
        ("product-catalog", "astronomy-db"),
    ),
    "20261215T144233Z-load-5fe2": ("adHighCpu", "on", ("ad",)),
    "20261215T145611Z-load-4ed0": ("recommendationCacheFailure", "on", ("recommendation",)),
    "20261215T152353Z-load-74cd": ("kafkaQueueProblems", "on", ("kafka", "fraud-detection")),
}
INVALID = {
    "20261215T151000Z-load-d907": "a macOS process (PerfPowerService) at 42% CPU after the run"
}
REFERENCE = (  # experiment 10, tracing on, no fault
    "20261214T220920Z-load-449f",
    "20261214T223632Z-load-abe4",
    "20261214T230345Z-load-6b98",
    "20261214T233055Z-load-793f",
    "20261214T235806Z-load-5c06",
)
FAULT_S = 360.0
END_S = 720
STEP = 10
SUSTAIN = 3
ERR_SHARE = 0.01
P95_FACTOR = 2.0
CPU_FACTOR, CPU_MIN_RISE = 2.0, 0.1
MEM_POINTS = 20.0
SLOW_SPAN_US = 1_000_000

SERVER = 'span_kind=~"SPAN_KIND_SERVER|SPAN_KIND_CONSUMER"'
W = "30s"
SPAN_RATE = f"sum by (service_name) (rate(traces_span_metrics_calls_total{{{SERVER}}}[{W}]))"
QUERIES = {
    "span_rate": (SPAN_RATE, "service_name"),
    "span_err": (
        f"(sum by (service_name) (rate(traces_span_metrics_calls_total{{{SERVER}, "
        f'status_code="STATUS_CODE_ERROR"}}[{W}])) or {SPAN_RATE} * 0) / ({SPAN_RATE} > 1)',
        "service_name",
    ),
    "span_p95": (
        "histogram_quantile(0.95, sum by (le, service_name) "
        f"(rate(traces_span_metrics_duration_milliseconds_bucket{{{SERVER}}}[{W}])))",
        "service_name",
    ),
    "cpu": (
        "sum by (container_name) "
        f'(rate(container_cpu_usage_nanoseconds_total{{container_name!~"k6-.*"}}[{W}])) / 1e9',
        "container_name",
    ),
    "mem_pct": (
        'max by (container_name) (container_memory_percent_ratio{container_name!~"k6-.*"})',
        "container_name",
    ),
    # Not on any lab dashboard: the Kafka consumer lag, for the blind-spot check (exploratory).
    "kafka_lag": ("max by (group) (kafka_consumer_group_lag_sum_ratio)", "group"),
    "restarts": (
        'max by (container_name) (container_restarts_total{container_name!~"k6-.*"})',
        "container_name",
    ),
}

Series = dict[str, list[float | None]]  # name -> one value per 10 s from t = 0


# ---------- data -----------------------------------------------------------------------------


def prom(query: str, label: str, t0: float) -> Series:
    params = urllib.parse.urlencode({"query": query, "start": t0, "end": t0 + END_S, "step": STEP})
    with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/query_range?{params}", timeout=30) as r:
        result = json.load(r)["data"]["result"]
    out: Series = {}
    for s in result:
        got = {round(float(t) - t0): float(v) for t, v in s["values"]}
        vals = [got.get(t) for t in range(0, END_S + 1, STEP)]
        out[s["metric"].get(label, "")] = [None if v is None or math.isnan(v) else v for v in vals]
    return out


def server_side(run: str, t0: float) -> dict[str, Series]:
    try:
        got = {k: prom(q, label, t0) for k, (q, label) in QUERIES.items()}
        if got["cpu"]:
            return got
    except OSError:
        pass
    if DATA.exists():
        for r in json.loads(DATA.read_text())["runs"]:
            if r["run"] == run:
                saved: dict[str, Series] = r["series"]
                return saved
    raise ValueError(f"{run}: no server-side data")


def fault_time(manifest: dict[str, Any]) -> float:
    """Seconds after t0 when the flag was in effect (the planned time for reference runs)."""
    for iv in manifest["experiment_config"]["interventions"]:
        if iv["action"] == "flag" and not iv["cleanup"]:
            if not iv["ok"]:
                raise ValueError("the flag intervention failed")
            return float(iv["after_t0_s"]) + float(iv["in_effect_after_s"])
    return FAULT_S


# ---------- detectors ------------------------------------------------------------------------


def first_sustained(flags: Sequence[bool], times: Sequence[float], after: float) -> float | None:
    """Start time of the first run of SUSTAIN true values that starts at or after `after`."""
    for i in range(len(flags) - SUSTAIN + 1):
        if times[i] >= after and all(flags[i : i + SUSTAIN]):
            return times[i]
    return None


def standing(flags: Sequence[bool], times: Sequence[float], fault: float) -> bool:
    """The rule already held for SUSTAIN in a row in the "before" window."""
    for i in range(len(flags) - SUSTAIN + 1):
        if times[i] >= WARMUP_S and times[i + SUSTAIN - 1] < fault and all(flags[i : i + SUSTAIN]):
            return True
    return False


def evaluate(signals: dict[str, tuple[list[bool], list[float]]], fault: float) -> dict[str, Any]:
    """For each named signal: detection time after the fault, or standing alarm."""
    fired, stand = {}, []
    for name, (flags, times) in signals.items():
        if standing(flags, times, fault):
            stand.append(name)
            continue
        t = first_sustained(flags, times, fault)
        if t is not None:
            fired[name] = round(t - fault, 1)
    order = sorted(fired, key=lambda n: fired[n])
    return {
        "detected": bool(fired),
        "first": order[0] if order else None,
        "time_to_detect_s": fired[order[0]] if order else None,
        "fired": {n: fired[n] for n in order},
        "standing_alarms": sorted(stand),
    }


def d2(requests: Sequence[Request], t0: float, fault: float) -> dict[str, Any]:
    by_ep: dict[str, list[Request]] = defaultdict(list)
    for r in requests:
        by_ep[r.name].append(r)
    signals = {}
    for ep, rs in by_ep.items():
        before = [r.duration_ms for r in rs if r.ok and WARMUP_S <= r.start - t0 < fault]
        if not before:
            continue
        base = percentile(before, 95)
        buckets: dict[int, list[Request]] = defaultdict(list)
        for r in rs:
            buckets[int((r.start - t0) // STEP)].append(r)
        times: list[float] = []
        err: list[bool] = []
        slow: list[bool] = []
        for b in range(int(WARMUP_S // STEP), END_S // STEP):
            got = buckets.get(b, [])
            ok = [r.duration_ms for r in got if r.ok]
            times.append(float(b * STEP))
            err.append(bool(got) and sum(not r.ok for r in got) / len(got) > ERR_SHARE)
            slow.append(bool(ok) and percentile(ok, 95) > P95_FACTOR * base)
        signals[f"{ep} errors"] = (err, times)
        signals[f"{ep} p95"] = (slow, times)
    return evaluate(signals, fault)


def before_mean(vals: Sequence[float | None], fault: float) -> float | None:
    xs = [v for i, v in enumerate(vals) if v is not None and WARMUP_S <= i * STEP < fault]
    return sum(xs) / len(xs) if xs else None


def d3(series: dict[str, Series], fault: float) -> dict[str, Any]:
    times = [float(t) for t in range(0, END_S + 1, STEP)]
    signals = {}
    for svc, vals in series["span_err"].items():
        signals[f"{svc} errors"] = ([v is not None and v > ERR_SHARE for v in vals], times)
    for svc, vals in series["span_p95"].items():
        base = before_mean(vals, fault)
        if base:
            signals[f"{svc} p95"] = ([v is not None and v > P95_FACTOR * base for v in vals], times)
    return evaluate(signals, fault)


def d4(series: dict[str, Series], fault: float) -> dict[str, Any]:
    times = [float(t) for t in range(0, END_S + 1, STEP)]
    signals = {}
    for c, vals in series["cpu"].items():
        base = before_mean(vals, fault)
        if base is not None:
            signals[f"{c} CPU"] = (
                [
                    v is not None and v > CPU_FACTOR * base and v - base >= CPU_MIN_RISE
                    for v in vals
                ],
                times,
            )
    for c, vals in series["mem_pct"].items():
        base = before_mean(vals, fault)
        if base is not None:
            signals[f"{c} memory"] = (
                [v is not None and v - base >= MEM_POINTS for v in vals],
                times,
            )
    out = evaluate(signals, fault)
    restarts: dict[str, list[float]] = {}
    for c, vals in series["restarts"].items():
        seen = [(i * STEP, v) for i, v in enumerate(vals) if v is not None]
        for (_, a), (t, b) in itertools.pairwise(seen):
            if b > a and t >= WARMUP_S:
                restarts.setdefault(c, []).append(t - fault)
    out["restarts_s_after_fault"] = restarts
    first_restart = min(((ts[0], c) for c, ts in restarts.items() if ts[0] >= 0), default=None)
    if first_restart and (
        out["time_to_detect_s"] is None or first_restart[0] < out["time_to_detect_s"]
    ):
        out["detected"] = True
        out["first"] = f"{first_restart[1]} restart"
        out["time_to_detect_s"] = first_restart[0]
    return out


def d5(run_dir: Path) -> dict[str, Any]:
    """Error and slow spans in the saved traces; blame is the deepest such span's service."""
    blame: dict[str, int] = defaultdict(int)
    n_traces = with_finding = 0
    examples: list[dict[str, Any]] = []
    for f in sorted((run_dir / "traces").glob("*.json.gz")):
        with gzip.open(f) as fh:
            t = json.load(fh)
        n_traces += 1
        spans = {s["spanID"]: s for s in t["spans"]}
        procs = t["processes"]

        def depth(s: dict[str, Any], _spans: dict[str, Any] = spans) -> int:
            d = 0
            while True:
                parents = [
                    r["spanID"] for r in s.get("references", []) if r["refType"] == "CHILD_OF"
                ]
                if not parents or parents[0] not in _spans:
                    return d
                s, d = _spans[parents[0]], d + 1

        def is_error(s: dict[str, Any]) -> bool:
            tags = {x["key"]: x["value"] for x in s.get("tags", [])}
            return tags.get("error") in (True, "true") or tags.get("otel.status_code") == "ERROR"

        found = [s for s in spans.values() if is_error(s) or s["duration"] > SLOW_SPAN_US]
        if not found:
            continue
        with_finding += 1
        deepest = max(found, key=depth)
        svc = procs[deepest["processID"]]["serviceName"]
        blame[f"{svc}: {deepest['operationName']}"] += 1
        if len(examples) < 3:
            examples.append(
                {
                    "trace": t["traceID"],
                    "service": svc,
                    "operation": deepest["operationName"],
                    "duration_ms": deepest["duration"] / 1000,
                    "error": is_error(deepest),
                }
            )
    return {
        "traces_saved": n_traces,
        "with_error_or_slow_span": with_finding,
        "detected": with_finding > 0,
        "deepest_span_by_count": dict(sorted(blame.items(), key=lambda kv: -kv[1])),
        "examples": examples,
    }


def d1(run_dir: Path) -> dict[str, Any]:
    summary = json.loads((run_dir / "k6-summary.json").read_text())
    failed = [
        f"{metric} {cond}"
        for metric, m in summary["metrics"].items()
        for cond, res in (m.get("thresholds") or {}).items()
        if not res["ok"]
    ]
    return {"failed": failed, "detected": bool(failed)}


def analyse(run: str) -> dict[str, Any]:
    run_dir = RESULTS / run
    manifest = json.loads((run_dir / "manifest.json").read_text())
    if not manifest["valid"]:
        raise ValueError(f"{run} is not valid")
    p = plan_mod.load(run_dir / "scenario-plan.json")
    if p is None or p.t0 is None:
        raise ValueError(f"{run}: no t0")
    fault = fault_time(manifest)
    raw = load(run_dir / "samples.csv.gz").requests
    series = server_side(run, p.t0)
    report = json.loads((run_dir / "report.json").read_text())
    return {
        "run": run,
        "flag": FAULTS[run][0] if run in FAULTS else None,
        "variant": FAULTS[run][1] if run in FAULTS else None,
        "faulty": list(FAULTS[run][2]) if run in FAULTS else [],
        "fault_after_t0_s": round(fault, 2),
        "error_rate_after_warmup": report["overall"]["error_rate"],
        "failures": report["overall"]["failures_by_status_and_error"],
        "d1": d1(run_dir),
        "d2": d2(raw, p.t0, fault),
        "d3": d3(series, fault),
        "d4": d4(series, fault),
        "d5": d5(run_dir),
        "series": series,
    }


def main() -> None:
    runs = [analyse(r) for r in FAULTS]
    refs = [analyse(r) for r in REFERENCE]
    result = {
        "warmup_excluded_s": WARMUP_S,
        "invalid_runs": INVALID,
        "runs": runs,
        "reference": refs,
        "false_alarms": {
            d: [r["run"] for r in refs if r[d]["detected"]] for d in ("d1", "d2", "d3", "d4", "d5")
        },
    }
    DATA.write_text(json.dumps(result, indent=1) + "\n")
    chart(runs)
    for r in [*runs, *refs]:
        print(f"\n== {r['run']} {r['flag']} {r['variant']} fault at {r['fault_after_t0_s']} s")
        print("  D1", r["d1"])
        for d in ("d2", "d3", "d4"):
            print(" ", d.upper(), {k: v for k, v in r[d].items()})
        print("  D5", {k: v for k, v in r["d5"].items() if k != "examples"})


def chart(runs: list[dict[str, Any]]) -> None:
    style = {  # detector: colour, marker, legend, offset within the fault's row
        "d2": (charts.BLUE, "o", "D2 k6 over time (an endpoint)", 0.27),
        "d3": (charts.ORANGE, "s", "D3 RED per service", 0.0),
        "d4": (charts.GREEN, "D", "D4 USE per container", -0.27),
    }
    xmax = 60
    fig, ax = charts.figure(1, row_height_in=1.25 * len(runs))
    for y, r in enumerate(reversed(runs)):
        if y % 2:
            ax.axhspan(y - 0.45, y + 0.45, color=charts.BAND, lw=0, zorder=0)
        for d, (colour, marker, label, dy) in style.items():
            t = r[d]["time_to_detect_s"]
            if t is None:
                ax.annotate(
                    "missed", (0, y + dy), va="center", fontsize=charts.SMALL, color=charts.MUTED
                )
                continue
            ax.scatter(
                t,
                y + dy,
                s=50,
                color=colour,
                marker=marker,
                label=label,
                zorder=3,
                edgecolors=charts.SURFACE,
                linewidths=1.5,
            )
            ax.annotate(
                r[d]["first"],
                (t, y + dy),
                xytext=(7, 0),
                textcoords="offset points",
                va="center",
                fontsize=charts.SMALL,
                color=charts.INK,
            )
    labels = []
    for r in reversed(runs):
        gate = "SLO gate fails" if r["d1"]["detected"] else "SLO gate passes"
        traces = "traces show it" if r["d5"]["detected"] else "traces: nothing"
        labels.append(f"{r['flag']} {r['variant']}\n{gate}\n{traces}")
    ax.set_yticks(range(len(runs)), labels, fontsize=charts.SMALL)
    ax.set_xlim(-1, xmax)
    ax.set_ylim(-0.5, len(runs) - 0.5)
    ax.set_xticks(range(0, xmax + 1, 10))
    ax.set_xlabel("seconds after the fault started")
    ax.set_title("First detection by each detector, and what it named")
    handles, names = ax.get_legend_handles_labels()
    keep = dict(zip(names, handles, strict=True))
    order = [style[d][2] for d in style if style[d][2] in keep]
    ax.legend(
        [keep[n] for n in order], order, loc="upper center", bbox_to_anchor=(0.35, -0.1), ncols=2
    )
    fig.tight_layout()
    charts.save(
        fig,
        CHART,
        [r["run"] for r in runs],
        note="Server-side signals are 10 s samples: times are good to about 10 s.",
    )


if __name__ == "__main__":
    main()
