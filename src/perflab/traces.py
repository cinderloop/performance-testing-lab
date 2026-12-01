"""Save the Jaeger traces of a run's failed and slowest requests (ADR 0011).

k6 gives every request its own trace ID, and `traces.csv.gz` lists those of failed requests and of
each endpoint's slowest 1%. Jaeger keeps only the latest 25,000 traces in memory, which at a few
hundred requests per second is the last minute or two of a run. So right after a run the runner
looks those IDs up, newest first, and saves what Jaeger still holds to `traces/<trace_id>.json.gz`.
`traces/index.json` records every lookup, including the evicted ones.
"""

from __future__ import annotations

import csv
import gzip
import json
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from analysis.compact import TRACES_FILE
from perflab.reset import SHOP, _http

JAEGER_API = f"{SHOP}/jaeger/ui/api/traces"
JAEGER_UI = "http://localhost:8080/jaeger/ui/trace"
TRACES_DIR = "traces"
PER_REASON = 25  # traces saved per reason (failed, slow)
MAX_LOOKUPS = 400  # stop early on long runs, where almost everything is evicted


def read_candidates(path: Path) -> list[dict[str, str]]:
    """Rows of traces.csv.gz, newest first (k6 writes RFC 3339 UTC, which sorts as text)."""
    with gzip.open(path, "rt", newline="") as fh:
        rows = list(csv.DictReader(fh))
    return sorted(rows, key=lambda r: r["time"], reverse=True)


def choose(
    candidates: Iterable[dict[str, str]],
    fetch: Callable[[str], dict[str, Any] | None],
    per_reason: int = PER_REASON,
    max_lookups: int = MAX_LOOKUPS,
) -> tuple[list[tuple[dict[str, str], dict[str, Any]]], list[dict[str, Any]]]:
    """Look candidates up in order until each reason has `per_reason` traces or lookups run out.

    Returns the found (row, trace) pairs and an index entry for every lookup.
    """
    found: list[tuple[dict[str, str], dict[str, Any]]] = []
    index: list[dict[str, Any]] = []
    saved = {"failed": 0, "slow": 0}
    for row in candidates:
        if len(index) >= max_lookups or all(n >= per_reason for n in saved.values()):
            break
        reason = row["reason"]
        if saved.get(reason, per_reason) >= per_reason:
            continue
        trace = fetch(row["trace_id"])
        index.append(
            {**row, "in_jaeger": trace is not None, "url": f"{JAEGER_UI}/{row['trace_id']}"}
        )
        if trace is not None:
            found.append((row, trace))
            saved[reason] += 1
    return found, index


def fetch_from_jaeger(trace_id: str) -> dict[str, Any] | None:
    status, body = _http(f"{JAEGER_API}/{trace_id}")
    if status != 200:
        return None
    data = json.loads(body).get("data") or []
    return data[0] if data else None


def save(run_dir: Path) -> dict[str, Any]:
    src = run_dir / TRACES_FILE
    if not src.exists():
        return {"looked_up": 0, "saved": {"failed": 0, "slow": 0}, "note": f"no {TRACES_FILE}"}
    found, index = choose(read_candidates(src), fetch_from_jaeger)
    out = run_dir / TRACES_DIR
    out.mkdir(exist_ok=True)
    for row, trace in found:
        with gzip.open(out / f"{row['trace_id']}.json.gz", "wt") as fh:
            json.dump(trace, fh)
    summary = {
        "looked_up": len(index),
        "saved": {r: sum(1 for row, _ in found if row["reason"] == r) for r in ("failed", "slow")},
        "evicted": sum(1 for e in index if not e["in_jaeger"]),
    }
    (out / "index.json").write_text(json.dumps({**summary, "lookups": index}, indent=2) + "\n")
    return summary
