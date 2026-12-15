"""`perflab` command line: one command each to fetch, start, stop and reset the demo, and to run."""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

from analysis import report
from perflab import compose, dashboards, interventions, phase_marks, traces
from perflab.paths import K6_DIR, RESULTS_DIR, ROOT, UPSTREAM_DIR, load_pin
from perflab.ports import port_violations, published_ports
from perflab.reset import reset
from perflab.runner import RunOptions, run


def cmd_fetch(_: argparse.Namespace) -> int:
    """Clone the pinned demo into demo/.upstream (not committed) and verify the commit."""
    pin = load_pin()
    if not UPSTREAM_DIR.exists():
        subprocess.run(
            [
                "git",
                "clone",
                "--quiet",
                "--depth",
                "1",
                "--branch",
                pin.tag,
                pin.repo,
                str(UPSTREAM_DIR),
            ],
            check=True,
        )
    head = subprocess.run(
        ["git", "-C", str(UPSTREAM_DIR), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if head != pin.commit:
        print(
            f"demo/.upstream is at {head}, expected {pin.commit} (tag {pin.tag})", file=sys.stderr
        )
        return 1
    print(f"opentelemetry-demo {pin.tag} at {head}")
    return 0


def cmd_ports(_: argparse.Namespace) -> int:
    """Fail if any published port isn't bound to 127.0.0.1 (ground rule 4)."""
    config = compose.resolved_config()
    problems = port_violations(config)
    for line in published_ports(config):
        print(f"published {line}")
    for p in problems:
        print(f"VIOLATION {p}", file=sys.stderr)
    if "load-generator" in config.get("services", {}):
        print("VIOLATION load-generator is part of the default configuration", file=sys.stderr)
        return 1
    return 1 if problems else 0


SCRIPT_DIRS = ("scenarios", "experiments")
GUARD_PROBE_URL = "https://example.com"


def cmd_inspect(_: argparse.Namespace) -> int:
    """`k6 inspect` every script, then prove the guard fires inside real k6 at init.

    Runs with `--network none`, so nothing can leave the container even if the guard failed.
    """
    image = load_pin().k6_image
    base = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "-e",
        "K6_NO_USAGE_REPORT=true",
        "-v",
        f"{K6_DIR}:/k6:ro",
    ]
    # Entry scripts only: modules that declare k6 options (helpers like common.ts don't).
    scripts = sorted(
        p
        for d in SCRIPT_DIRS
        for p in (K6_DIR / d).rglob("*.ts")
        if "export const options" in p.read_text()
    )
    failed = 0
    for script in scripts:
        rel = script.relative_to(K6_DIR)
        r = subprocess.run(
            [*base, image, "inspect", f"/k6/{rel}"], capture_output=True, text=True, check=False
        )
        print(f"{'ok  ' if r.returncode == 0 else 'FAIL'} k6 inspect {rel}")
        if r.returncode != 0:
            failed += 1
            print(r.stderr or r.stdout, file=sys.stderr)
    for script in scripts:
        rel = script.relative_to(K6_DIR)
        r = subprocess.run(
            [*base, image, "inspect", "-e", f"BASE_URL={GUARD_PROBE_URL}", f"/k6/{rel}"],
            capture_output=True,
            text=True,
            check=False,
        )
        blocked = r.returncode != 0 and "refusing non-local target" in (r.stderr + r.stdout)
        print(f"{'ok  ' if blocked else 'FAIL'} guard blocks BASE_URL={GUARD_PROBE_URL} in {rel}")
        failed += 0 if blocked else 1
    if not scripts:
        print("no k6 scripts found", file=sys.stderr)
        return 1
    return 1 if failed else 0


def cmd_up(_: argparse.Namespace) -> int:
    if cmd_ports(_) != 0:
        return 1
    compose.run("up", "--detach", "--wait", "--wait-timeout", "600")
    print(
        "Shop http://localhost:8080  Grafana http://localhost:8080/grafana/  "
        "Jaeger http://localhost:8080/jaeger/ui/  Prometheus http://localhost:9090"
    )
    return 0


def cmd_down(_: argparse.Namespace) -> int:
    compose.run("down", "--volumes", "--remove-orphans")
    return 0


def cmd_reset(args: argparse.Namespace) -> int:
    report = reset()
    if args.json:
        print(json.dumps(report.to_json(), indent=2))
    return 0 if report.passed else 1


def cmd_report(args: argparse.Namespace) -> int:
    """Rebuild report.json for a run from its raw data."""
    run_dir = Path(args.run_dir)
    if not any((run_dir / f).exists() for f in ("samples.csv.gz", "k6-raw.json.gz")):
        print(f"no samples.csv.gz or k6-raw.json.gz in {run_dir}", file=sys.stderr)
        return 2
    print(report.text(report.write(run_dir)), end="")
    return 0


def cmd_traces(args: argparse.Namespace) -> int:
    """Save the traces of a run's failed and slowest requests that Jaeger still holds."""
    run_dir = Path(args.run_dir)
    summary = traces.save(run_dir)
    print(json.dumps(summary, indent=2))
    index = run_dir / traces.TRACES_DIR / "index.json"
    if index.exists():
        for e in json.loads(index.read_text())["lookups"]:
            if e["in_jaeger"]:
                print(f"{e['reason']:6} {e['name']:22} {float(e['value']):9.1f} ms  {e['url']}")
    return 0


PROFILING_SERVICES = ("otel-ebpf-profiler", "firepit")


def _profiling_args() -> list[str]:
    return [
        *compose.base_args(),
        "-f",
        str(UPSTREAM_DIR / "compose.profiling.yaml"),
        "-f",
        str(ROOT / "demo" / "compose.profiling.lab.yaml"),
    ]


def cmd_profiling(args: argparse.Namespace) -> int:
    """Start or stop the opt-in eBPF profiler and its UI (never during a measured run)."""
    if args.action == "up":
        cmd = [*_profiling_args(), "up", "-d", "--no-deps", *PROFILING_SERVICES]
    else:
        cmd = [*_profiling_args(), "rm", "-fsv", *PROFILING_SERVICES]
    code = subprocess.run(cmd, check=False).returncode
    if code == 0 and args.action == "up":
        print("profiles: http://localhost:8080/profiles/")
        print("measured runs are invalid until: uv run perflab profiling down")
    return code


def cmd_annotate(args: argparse.Namespace) -> int:
    """(Re)post a run's phase annotations to Grafana."""
    print(f"posted {phase_marks.post(Path(args.run_dir))} phase annotations")
    return 0


def cmd_dashboards(args: argparse.Namespace) -> int:
    """Write the lab's Grafana dashboards, or (--check) fail if the committed JSON is stale."""
    if args.check:
        stale = dashboards.stale()
        for name in stale:
            print(f"stale: demo/grafana/dashboards/{name} (run: uv run perflab dashboards)")
        return 1 if stale else 0
    for path in dashboards.write():
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    try:
        planned = [interventions.parse(i) for i in args.intervene]
        compose.use_overlays([Path(o) for o in args.overlay])  # validated before anything starts
    except ValueError as e:
        print(f"perflab run: {e}", file=sys.stderr)
        return 2
    if args.k6_cpus is not None and args.k6_cpus <= 0:
        print("perflab run: --k6-cpus must be > 0", file=sys.stderr)
        return 2
    return run(
        RunOptions(
            scenario=args.scenario,
            experiment=args.experiment,
            skip_reset=args.skip_reset,
            require_valid=args.require_valid,
            k6_args=args.k6_args,
            env=dict(kv.split("=", 1) for kv in args.env),
            overlays=[Path(o) for o in args.overlay],
            interventions=planned,
            k6_cpus=args.k6_cpus,
        )
    )


def replay_args(manifest: dict[str, Any]) -> list[str]:
    """The `perflab run …` arguments a run was made with, from its manifest."""
    args = list(manifest["command"]["perflab"][1:])  # [0] is the perflab executable's path
    if not args or args[0] != "run":
        raise ValueError("the manifest doesn't record a `perflab run` command")
    return args


def cmd_rerun(args: argparse.Namespace) -> int:
    path = RESULTS_DIR / args.run_id / "manifest.json"
    if not path.is_file():
        print(f"perflab rerun: no {path}", file=sys.stderr)
        return 2
    manifest = json.loads(path.read_text())
    try:
        replay = replay_args(manifest)
    except ValueError as e:
        print(f"perflab rerun: {e}", file=sys.stderr)
        return 2
    recorded = manifest["git"]["commit"]
    head = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip()
    print("perflab " + " ".join(shlex.quote(a) for a in replay))
    if head != recorded:
        print(
            f"note: {args.run_id} ran at commit {recorded[:7]}; HEAD is {head[:7]}. For an exact"
            f" replay of the scripts, run this from `git checkout {recorded[:7]}`.",
            file=sys.stderr,
        )
    if args.dry_run:
        return 0
    return main(replay)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="perflab", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch", help="clone the pinned demo into demo/.upstream").set_defaults(
        f=cmd_fetch
    )
    sub.add_parser("ports", help="check that every published port is loopback-only").set_defaults(
        f=cmd_ports
    )
    sub.add_parser("inspect", help="k6 inspect every script and check the guard").set_defaults(
        f=cmd_inspect
    )
    sub.add_parser("up", help="start the demo (load generator never started)").set_defaults(
        f=cmd_up
    )
    sub.add_parser("down", help="stop the demo and delete its volumes").set_defaults(f=cmd_down)
    r = sub.add_parser("reset", help="run the reset protocol and verify the start state")
    r.add_argument("--json", action="store_true", help="print the full reset report")
    r.set_defaults(f=cmd_reset)
    rep = sub.add_parser("report", help="(re)build report.json for a run from its raw data")
    rep.add_argument("run_dir", help="results/<run-id>")
    rep.set_defaults(f=cmd_report)
    prof = sub.add_parser(
        "profiling", help="start/stop the opt-in eBPF profiler (not for baselines)"
    )
    prof.add_argument("action", choices=["up", "down"])
    prof.set_defaults(f=cmd_profiling)
    ann = sub.add_parser("annotate", help="post a run's scenario phases to Grafana as annotations")
    ann.add_argument("run_dir", help="results/<run-id>")
    ann.set_defaults(f=cmd_annotate)
    dash = sub.add_parser("dashboards", help="generate the lab's Grafana dashboards")
    dash.add_argument("--check", action="store_true", help="fail if the committed JSON is stale")
    dash.set_defaults(f=cmd_dashboards)
    tr = sub.add_parser(
        "traces", help="save Jaeger traces of a run's failed and slowest requests (run on idle)"
    )
    tr.add_argument("run_dir", help="results/<run-id>")
    tr.set_defaults(f=cmd_traces)
    run_p = sub.add_parser(
        "run", help="reset, run a k6 scenario in a container, write results/<run-id>/"
    )
    run_p.add_argument("scenario", help="script under k6/, e.g. scenarios/smoke.ts")
    run_p.add_argument("--experiment", default=None, help="experiment name for the manifest")
    run_p.add_argument(
        "--skip-reset", action="store_true", help="don't reset (the run is marked invalid)"
    )
    run_p.add_argument(
        "--require-valid",
        action="store_true",
        help="abort before sending load if pre-run conditions make the run invalid",
    )
    run_p.add_argument(
        "--env",
        "-e",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="extra environment for the k6 script (recorded in the manifest)",
    )
    run_p.add_argument(
        "--overlay",
        action="append",
        default=[],
        metavar="FILE",
        help="experiment compose overlay from demo/experiments/ (ADR 0012; not for baselines)",
    )
    run_p.add_argument(
        "--intervene",
        action="append",
        default=[],
        metavar="S:ACTION:SERVICE[:VALUE]",
        help=(
            "change a service mid-run, e.g. 180:cpus:product-catalog:0.2, 450:pause:cart"
            " or 360:flag:paymentFailure:25%%"
        ),
    )
    run_p.add_argument(
        "--k6-cpus", type=float, default=None, help="limit k6's own container CPU (experiment 06)"
    )
    run_p.add_argument("k6_args", nargs=argparse.REMAINDER, help="extra k6 arguments after --")
    run_p.set_defaults(f=cmd_run)
    rr = sub.add_parser("rerun", help="run again with the exact command a run's manifest records")
    rr.add_argument("run_id", help="a directory name under results/")
    rr.add_argument("--dry-run", action="store_true", help="print the command, don't run it")
    rr.set_defaults(f=cmd_rerun)
    args = p.parse_args(argv)
    if getattr(args, "k6_args", None) and args.k6_args[0] == "--":
        args.k6_args = args.k6_args[1:]
    code: int = args.f(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
