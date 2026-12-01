from typing import Any

from perflab.traces import choose


def row(t: str, reason: str, tid: str) -> dict[str, str]:
    return {"time": t, "reason": reason, "trace_id": tid, "name": "api_x", "value": "1"}


def test_choose_fills_each_reason_and_records_every_lookup() -> None:
    in_jaeger = {"f1", "s1", "s2"}

    def fetch(tid: str) -> dict[str, Any] | None:
        return {"traceID": tid} if tid in in_jaeger else None

    rows = [
        row("t9", "failed", "f1"),
        row("t8", "slow", "s1"),
        row("t7", "slow", "s2"),  # slow quota (2) is full after this one
        row("t6", "slow", "s3"),  # skipped without a lookup
        row("t5", "failed", "f2"),  # evicted: looked up, not found
    ]
    found, index = choose(rows, fetch, per_reason=2)
    assert [r["trace_id"] for r, _ in found] == ["f1", "s1", "s2"]
    assert [(e["trace_id"], e["in_jaeger"]) for e in index] == [
        ("f1", True),
        ("s1", True),
        ("s2", True),
        ("f2", False),
    ]
    assert index[0]["url"].endswith("/jaeger/ui/trace/f1")


def test_choose_stops_at_the_lookup_cap() -> None:
    rows = [row(str(i), "failed", f"t{i}") for i in range(10)]
    _, index = choose(rows, lambda _tid: None, max_lookups=3)
    assert len(index) == 3
