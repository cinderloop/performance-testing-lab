"""The warm-up window every steady-state result excludes (experiment 05).

After the reset protocol, the success median at normal load starts about 20% above its steady
value and settles within about two minutes; p95 shows no transient above its noise. The window is
the largest MSER truncation point of the 10 s-window p95 series over five runs (140 s), rounded up
to 30 s, as pre-registered in docs/experiments/05-warm-up.md.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from analysis.raw import Request

WARMUP_S = 150.0
SOURCE = "docs/experiments/05-warm-up.md"


def after_warmup(
    requests: Sequence[Request], t0: float, warmup_s: float = WARMUP_S
) -> list[Request]:
    """Requests sent at or after t0 + warmup_s (by start time)."""
    return [r for r in requests if r.start - t0 >= warmup_s]


def record(excluded: int, warmup_s: float = WARMUP_S) -> dict[str, Any]:
    """How a result states its exclusion (report.json, manifest.json)."""
    return {"from_s": 0.0, "to_s": warmup_s, "requests_excluded": excluded, "source": SOURCE}
