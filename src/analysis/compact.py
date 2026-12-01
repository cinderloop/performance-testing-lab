"""Compact per-sample file derived from k6's raw JSON output (ADR 0005, amended).

k6 `--out json` writes about ten metric lines per request (blocked, connecting, sending, waiting …),
roughly 140 bytes compressed per request. Analysis needs one line per request plus session-end and
dropped-session events. `samples.csv.gz` keeps exactly those, with the fields unchanged
(timestamps to the microsecond, durations as k6 wrote them). It's committed. The full raw file
stays local and is published as a GitHub Release asset, verified by the SHA-256 in
`raw_archive.json`.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from analysis.raw import COLUMNS, KINDS, iter_points
from analysis.stats import percentile

COMPACT_FILE = "samples.csv.gz"

# Trace IDs of the requests worth opening in Jaeger (ADR 0011). A trace ID for every request would
# more than double samples.csv.gz (16 incompressible bytes against about 12 per row), so only
# failed requests and each endpoint's slowest successful 1% keep theirs.
TRACES_FILE = "traces.csv.gz"
SLOW_PERCENTILE = 99.0
TRACE_COLUMNS = (
    "time",
    "value",
    "expected_response",
    "name",
    "endpoint_group",
    "status",
    "error_code",
    "journey",
    "step",
    "reason",  # failed | slow
    "trace_id",
)


def write(raw_path: Path, out_path: Path) -> int:
    """Write the compact file; returns the number of rows."""
    rows = 0
    with gzip.open(out_path, "wt", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        for p in iter_points(raw_path):
            kind = KINDS.get(p["metric"])
            if kind is None:
                continue
            data = p["data"]
            tags = data.get("tags", {})
            w.writerow([kind, data["time"], data["value"], *(tags.get(c, "") for c in COLUMNS[3:])])
            rows += 1
    return rows


def slow_thresholds(compact_path: Path, q: float = SLOW_PERCENTILE) -> dict[str, float]:
    """Per endpoint (`name`), the q-th percentile of successful durations (compact file)."""
    durations: dict[str, list[float]] = defaultdict(list)
    with gzip.open(compact_path, "rt", newline="") as fh:
        for row in csv.DictReader(fh):
            if row["kind"] == "request" and row["expected_response"] == "true":
                durations[row["name"]].append(float(row["value"]))
    return {name: percentile(v, q) for name, v in durations.items()}


def select_traces(
    points: Iterable[dict[str, Any]], slow_ms: dict[str, float]
) -> Iterator[list[str]]:
    """TRACE_COLUMNS rows: failed requests, and successes at or above their endpoint's threshold."""
    for p in points:
        if p["metric"] != "http_req_duration":
            continue
        data = p["data"]
        trace_id = data.get("metadata", {}).get("trace_id")
        if not trace_id:
            continue
        tags = data.get("tags", {})
        if tags.get("expected_response") == "false":
            reason = "failed"
        elif data["value"] >= slow_ms.get(tags.get("name", ""), float("inf")):
            reason = "slow"
        else:
            continue
        yield [
            data["time"],
            str(data["value"]),
            *(tags.get(c, "") for c in TRACE_COLUMNS[2:9]),
            reason,
            trace_id,
        ]


def write_traces(raw_path: Path, compact_path: Path, out_path: Path) -> dict[str, int]:
    slow_ms = slow_thresholds(compact_path)
    counts = {"failed": 0, "slow": 0}
    with gzip.open(out_path, "wt", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(TRACE_COLUMNS)
        for row in select_traces(iter_points(raw_path), slow_ms):
            w.writerow(row)
            counts[row[9]] += 1
    return counts


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def archive_record(raw_path: Path) -> dict[str, Any]:
    return {
        "file": raw_path.name,
        "bytes": raw_path.stat().st_size,
        "sha256": sha256(raw_path),
        "committed": False,
        "where": "GitHub Release asset for the phase (see docs/scenarios.md); local copy kept",
    }


def finalize(run_dir: Path, raw_name: str = "k6-raw.json.gz") -> dict[str, Any]:
    """Write samples.csv.gz and raw_archive.json for a run directory."""
    raw = run_dir / raw_name
    rows = write(raw, run_dir / COMPACT_FILE)
    traces = write_traces(raw, run_dir / COMPACT_FILE, run_dir / TRACES_FILE)
    record = {
        **archive_record(raw),
        "compact_file": COMPACT_FILE,
        "compact_rows": rows,
        "traces_file": TRACES_FILE,
        "trace_ids": traces,
        "slow_percentile": SLOW_PERCENTILE,
    }
    (run_dir / "raw_archive.json").write_text(json.dumps(record, indent=2) + "\n")
    return record
