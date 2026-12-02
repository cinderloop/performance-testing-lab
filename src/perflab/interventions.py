"""Timed changes to the system during a run, applied and recorded by the runner (ADR 0012).

`perflab run --intervene 180:cpus:product-catalog:0.2 --intervene 360:cpus:product-catalog:0`
limits product-catalog to 0.2 cores 180 s after k6's container starts and removes the limit at
360 s. Every intervention lands in manifest.json with when it actually happened and whether it
worked; a failed one makes the run invalid. Whatever is still applied when k6 ends is undone, and
the next reset recreates the containers anyway.
"""

from __future__ import annotations

import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any

from perflab.compose import APP_TIER

ACTIONS = ("cpus", "pause", "unpause")


@dataclass(frozen=True)
class Intervention:
    at_s: float
    action: str
    service: str
    value: str | None = None

    def command(self, container: str) -> list[str]:
        if self.action == "cpus":
            return ["docker", "update", "--cpus", str(self.value), container]
        return ["docker", self.action, container]


def parse(spec: str) -> Intervention:
    """SECONDS:ACTION:SERVICE[:VALUE], e.g. 180:cpus:product-catalog:0.2 or 450:pause:cart."""
    parts = spec.split(":")
    if len(parts) not in {3, 4}:
        raise ValueError(f"{spec!r}: expected SECONDS:ACTION:SERVICE[:VALUE]")
    at, action, service = parts[0], parts[1], parts[2]
    value = parts[3] if len(parts) == 4 else None
    try:
        at_s = float(at)
    except ValueError:
        raise ValueError(f"{spec!r}: {at!r} isn't a number of seconds") from None
    if at_s < 0:
        raise ValueError(f"{spec!r}: time must be >= 0")
    if action not in ACTIONS:
        raise ValueError(f"{spec!r}: action must be one of {', '.join(ACTIONS)}")
    if service not in APP_TIER:
        raise ValueError(f"{spec!r}: {service!r} isn't an app-tier service")
    if action == "cpus":
        if value is None:
            raise ValueError(f"{spec!r}: cpus needs a value (0 removes the limit)")
        try:
            if float(value) < 0:
                raise ValueError
        except ValueError:
            raise ValueError(f"{spec!r}: cpus value must be a number >= 0") from None
    elif value is not None:
        raise ValueError(f"{spec!r}: {action} takes no value")
    return Intervention(at_s, action, service, value)


def undo(applied: list[Intervention]) -> list[Intervention]:
    """What restores the services an intervention list leaves changed at its end."""
    out: list[Intervention] = []
    for service in sorted({iv.service for iv in applied}):
        mine = [iv for iv in applied if iv.service == service]
        pauses = [iv for iv in mine if iv.action in {"pause", "unpause"}]
        if pauses and pauses[-1].action == "pause":
            out.append(Intervention(0, "unpause", service))
        limits = [iv for iv in mine if iv.action == "cpus"]
        if limits and float(limits[-1].value or 0) != 0:
            out.append(Intervention(0, "cpus", service, "0"))
    return out


class Scheduler(threading.Thread):
    """Applies interventions at their offsets from `start` (time.monotonic())."""

    def __init__(self, plan: list[Intervention], containers: dict[str, str]) -> None:
        super().__init__(daemon=True)
        self.plan = sorted(plan, key=lambda iv: iv.at_s)
        self.containers = containers
        self.records: list[dict[str, Any]] = []
        self.start_mono = 0.0
        self.start_epoch = 0.0
        self._stop_event = threading.Event()

    def begin(self) -> None:
        self.start_mono = time.monotonic()
        self.start_epoch = time.time()
        self.start()

    def run(self) -> None:
        for iv in self.plan:
            delay = iv.at_s - (time.monotonic() - self.start_mono)
            if self._stop_event.wait(max(0.0, delay)):
                self.records.append({**self._describe(iv), "ok": False, "error": "run ended first"})
                continue
            self._apply(iv)

    def stop(self) -> None:
        """Stop scheduling (k6 has ended) and undo whatever is still applied."""
        self._stop_event.set()
        self.join(timeout=30)
        applied = [
            iv
            for iv, r in zip(self.plan, self.records, strict=False)
            if r.get("ok") and not r.get("cleanup")
        ]
        for iv in undo(applied):
            self._apply(iv, cleanup=True)

    def _describe(self, iv: Intervention) -> dict[str, Any]:
        return {
            "planned_s": iv.at_s,
            "action": iv.action,
            "service": iv.service,
            "value": iv.value,
        }

    def _apply(self, iv: Intervention, cleanup: bool = False) -> None:
        cmd = iv.command(self.containers.get(iv.service, iv.service))
        at = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        self.records.append(
            {
                **self._describe(iv),
                "cleanup": cleanup,
                "command": cmd,
                "at_epoch": round(at, 3),
                "after_k6_start_s": round(at - self.start_epoch, 3),
                "ok": proc.returncode == 0,
                "error": proc.stderr.strip() or None,
            }
        )


def failures(records: list[dict[str, Any]]) -> list[str]:
    """Invalid-run reasons: every planned intervention must have been applied."""
    return [
        f"intervention failed: {r['planned_s']}s {r['action']} {r['service']}"
        f" ({r.get('error') or 'no error text'})"
        for r in records
        if not r.get("ok")
    ]
