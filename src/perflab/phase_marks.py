"""Mark a run's scenario phases on the lab dashboards as Grafana annotations (Phase 3).

After k6 finishes, the runner reads `scenario-plan.json` (phase boundaries and k6's start time,
t0) and posts one region annotation per phase, tagged `k6` and with the run ID, so every lab
dashboard shows "baseline", "surge", "recovery" … on its time axis. Grafana keeps them until
`make down`; the plan file stays in the run directory, so `perflab annotate` can re-post them.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any

from perflab.reset import SHOP

GRAFANA_API = f"{SHOP}/grafana/api/annotations"
TAG = "k6"


def from_plan(plan_file: dict[str, Any], run_id: str) -> list[dict[str, Any]]:
    """One Grafana region annotation per phase. Empty when the scenario has no plan (smoke)."""
    plan = plan_file.get("plan")
    t0 = plan_file.get("t0Ms")
    if not plan or t0 is None:
        return []
    out = []
    for ph in plan["phases"]:
        rate = (
            f"{ph['targetPerMin']}/min"
            if ph["startPerMin"] == ph["targetPerMin"]
            else f"{ph['startPerMin']}→{ph['targetPerMin']}/min"
        )
        out.append(
            {
                "time": int(t0 + ph["startS"] * 1000),
                "timeEnd": int(t0 + ph["endS"] * 1000),
                "tags": [TAG, run_id, plan["scenario"]],
                "text": f"{plan['scenario']} · {ph['name']} · {rate} sessions ({run_id})",
            }
        )
    return out


def post(run_dir: Path) -> int:
    """Post the run's phase annotations; returns how many were accepted."""
    plan_path = run_dir / "scenario-plan.json"
    if not plan_path.exists():
        return 0
    accepted = 0
    for a in from_plan(json.loads(plan_path.read_text()), run_dir.name):
        req = urllib.request.Request(
            GRAFANA_API,
            data=json.dumps(a).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            accepted += resp.status == 200
    return accepted
