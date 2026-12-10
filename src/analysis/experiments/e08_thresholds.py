"""Experiment 08: where the thresholds come from (docs/experiments/08-slo-thresholds.md).

uv run python -m analysis.experiments.e08_thresholds

Needs no new runs. Checks the limits against every valid load-type run in the repo.
"""

from __future__ import annotations

import json
from typing import Any

from analysis import criteria, report
from analysis.inference import cv, mean
from perflab.paths import ROOT

RESULTS = ROOT / "results"
DATA = ROOT / "docs" / "experiments" / "data" / "08-slo-thresholds.json"

BASELINE = (
    "20261128T230521Z-load-82b7",
    "20261202T153214Z-warmup-613a",
    "20261202T154355Z-warmup-d594",
    "20261202T155533Z-warmup-cb0f",
    "20261202T160708Z-warmup-bf1f",
    "20261202T161843Z-warmup-4023",
    "20261210T121209Z-load-5611",
    "20261210T125335Z-load-c698",
    "20261210T132049Z-load-b272",
    "20261210T134801Z-load-21b6",
    "20261210T141522Z-load-db19",
)
SLO_P95_MS = {"page": 300.0, "api": 200.0, "flags": 100.0, "api_checkout": 1000.0}
SLO_ERROR_RATE = 0.001
OTHERS = ("soak", "smoke", "load", "degrade-open", "degrade-closed", "k6-saturation", "stress",
          "spike")  # fmt: skip


def p95s(run: str) -> tuple[dict[str, float], float, dict[str, Any]]:
    r = report.build(RESULTS / run)
    stats = {**r["by_group"], **r["by_endpoint"]}
    return {k: stats[k]["success_ms"]["p95"] for k in SLO_P95_MS}, r["overall"]["error_rate"], r


def main() -> None:
    runs = {r: p95s(r) for r in BASELINE}
    limits = {}
    for k, slo in SLO_P95_MS.items():
        xs = [v[0][k] for v in runs.values()]
        limits[k] = {
            "mean_ms": mean(xs),
            "worst_ms": max(xs),
            "cv": cv(xs),
            "mean_plus_25pct_ms": 1.25 * mean(xs),
            "warn_ms": criteria.WARN_P95_MS[k],
            "slo_ms": slo,
            "slo_over_mean": slo / mean(xs),
            "baseline_runs_warned": sum(x > criteria.WARN_P95_MS[k] for x in xs),
        }
    checked = []
    for d in sorted(RESULTS.iterdir()):
        manifest = d / "manifest.json"
        if d.name in BASELINE or not manifest.exists():
            continue
        m = json.loads(manifest.read_text())
        kind = m["scenario"].split("/")[-1].removesuffix(".ts")
        if not m["valid"] or kind not in OTHERS or not (d / "samples.csv.gz").exists():
            continue
        values, error_rate, r = p95s(d.name)
        fails = [k for k, v in values.items() if v >= SLO_P95_MS[k]]
        if error_rate >= SLO_ERROR_RATE:
            fails.append("errors")
        checked.append(
            {
                "run": d.name,
                "error_rate": error_rate,
                "p95_ms": values,
                "fails": fails,
                "warns": [w["name"] for w in r.get("slower_than_usual", [])],
            }
        )
    result = {"baseline_runs": list(BASELINE), "limits": limits, "other_runs": checked}
    DATA.write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(limits, indent=1))
    for c in checked:
        print(c["run"], f"err={c['error_rate']:.3%}", c["p95_ms"], "FAIL", c["fails"],
              "WARN", c["warns"])  # fmt: skip


if __name__ == "__main__":
    main()
