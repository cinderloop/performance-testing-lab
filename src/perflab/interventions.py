"""Timed changes to the system during a run, applied and recorded by the runner (ADR 0012).

`perflab run --intervene 180:cpus:product-catalog:0.2 --intervene 360:cpus:product-catalog:0`
limits product-catalog to 0.2 cores 180 s after k6's container starts and removes the limit at
360 s. `--intervene 360:flag:paymentFailure:25%` sets a demo feature flag (a fault) to that
variant at 360 s. Every intervention lands in manifest.json with when it actually happened and
whether it worked; a failed one makes the run invalid. Whatever is still applied when k6 ends
is undone, and the next reset recreates the containers and restores the flags anyway.

"Worked" means `docker inspect` shows the change in effect afterwards, not just exit code 0:
`docker update --cpus 0` exits 0 and changes nothing (Docker 29.8.2 reads 0 as "not given"), so
a value of 0 is sent as Docker's full CPU count, which is no limit in effect.
For a flag, "worked" means flagd itself resolves the flag to the new variant, read through the
shop's /flagservice route as the services and k6 see it. The flag file is the pinned upstream one;
the reset restores it from the upstream git checkout.
"""

from __future__ import annotations

import json
import subprocess
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from perflab.compose import APP_TIER
from perflab.paths import FLAGS_FILE, UPSTREAM_DIR
from perflab.reset import SHOP

ACTIONS = ("cpus", "pause", "unpause", "flag")
FLAG_OFF = "off"
FLAG_WAIT_S = 10.0


@dataclass(frozen=True)
class Intervention:
    at_s: float
    action: str
    service: str
    value: str | None = None

    def cpus(self, host_cpus: int) -> float:
        """The CPU limit to set: 0 means no limit, which Docker only accepts as the full count."""
        v = float(self.value or 0)
        return float(host_cpus) if v == 0 else v

    def command(self, container: str, host_cpus: int) -> list[str]:
        if self.action == "cpus":
            return ["docker", "update", "--cpus", f"{self.cpus(host_cpus):g}", container]
        return ["docker", self.action, container]

    def check(self, host_cpus: int) -> tuple[str, str]:
        """A `docker inspect --format` template and the value it shows once this is in effect."""
        if self.action == "cpus":
            return "{{.HostConfig.NanoCpus}}", str(round(self.cpus(host_cpus) * 1e9))
        return "{{.State.Paused}}", "true" if self.action == "pause" else "false"


def flag_variants(path: Path | None = None) -> dict[str, list[str]]:
    """Each flag in the demo's flag file and the variants it accepts."""
    raw = json.loads((path or UPSTREAM_DIR / FLAGS_FILE).read_text())
    return {name: sorted(f["variants"]) for name, f in raw["flags"].items()}


def set_flag(name: str, variant: str, path: Path | None = None) -> None:
    """Point the flag's defaultVariant at `variant`; flagd watches the file and reloads it."""
    p = path or UPSTREAM_DIR / FLAGS_FILE
    raw = json.loads(p.read_text())
    raw["flags"][name]["defaultVariant"] = variant
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(raw, indent=2) + "\n")
    tmp.replace(p)


def resolved_flag(name: str) -> str | None:
    """The variant flagd serves for `name` right now."""
    req = urllib.request.Request(
        f"{SHOP}/flagservice/flagd.evaluation.v1.Service/ResolveAll",
        data=b"{}",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=5) as r:
        variant: str | None = json.load(r)["flags"].get(name, {}).get("variant")
    return variant


def host_cpus() -> int:
    """CPUs available to Docker (the VM's count on macOS)."""
    out = subprocess.run(
        ["docker", "info", "--format", "{{.NCPU}}"], capture_output=True, text=True, check=True
    )
    return int(out.stdout.strip())


def parse(spec: str, flags: dict[str, list[str]] | None = None) -> Intervention:
    """SECONDS:ACTION:SERVICE[:VALUE], e.g. 180:cpus:product-catalog:0.2 or 450:pause:cart.

    For `flag`, SERVICE is the flag's name and VALUE one of its variants: 360:flag:adHighCpu:on.
    """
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
    if action == "flag":
        known = flag_variants() if flags is None else flags
        if service not in known:
            raise ValueError(f"{spec!r}: {service!r} isn't a flag in the demo's flag file")
        if value not in known[service]:
            raise ValueError(f"{spec!r}: {service} accepts {', '.join(known[service])}")
        return Intervention(at_s, action, service, value)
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
        flags = [iv for iv in mine if iv.action == "flag"]
        if flags and flags[-1].value != FLAG_OFF:
            out.append(Intervention(0, "flag", service, FLAG_OFF))
    return out


class Scheduler(threading.Thread):
    """Applies interventions at their offsets from `start` (time.monotonic())."""

    def __init__(
        self, plan: list[Intervention], containers: dict[str, str], host_cpus: int
    ) -> None:
        super().__init__(daemon=True)
        self.plan = sorted(plan, key=lambda iv: iv.at_s)
        self.containers = containers
        self.host_cpus = host_cpus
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
        if iv.action == "flag":
            self._apply_flag(iv, cleanup)
            return
        container = self.containers.get(iv.service, iv.service)
        cmd = iv.command(container, self.host_cpus)
        at = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        template, expected = iv.check(self.host_cpus)
        seen = subprocess.run(
            ["docker", "inspect", "--format", template, container],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        error = proc.stderr.strip() or None
        if proc.returncode == 0 and seen != expected:
            error = f"not in effect: inspect shows {seen or 'nothing'}, expected {expected}"
        self.records.append(
            {
                **self._describe(iv),
                "cleanup": cleanup,
                "command": cmd,
                "at_epoch": round(at, 3),
                "after_k6_start_s": round(at - self.start_epoch, 3),
                "in_effect": seen,
                "ok": proc.returncode == 0 and seen == expected,
                "error": error,
            }
        )

    def _apply_flag(self, iv: Intervention, cleanup: bool) -> None:
        at = time.time()
        seen: str | None = None
        error: str | None = None
        try:
            set_flag(iv.service, iv.value or FLAG_OFF)
            while True:
                seen = resolved_flag(iv.service)
                if seen == iv.value or time.time() - at > FLAG_WAIT_S:
                    break
                time.sleep(0.1)
        except (OSError, ValueError, KeyError) as e:
            error = str(e)
        ok = error is None and seen == iv.value
        if error is None and not ok:
            error = f"not in effect after {FLAG_WAIT_S:g} s: flagd serves {seen}"
        self.records.append(
            {
                **self._describe(iv),
                "cleanup": cleanup,
                "command": ["set_flag", iv.service, iv.value],
                "at_epoch": round(at, 3),
                "after_k6_start_s": round(at - self.start_epoch, 3),
                "in_effect": seen,
                "in_effect_after_s": round(time.time() - at, 3),
                "ok": ok,
                "error": error,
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
