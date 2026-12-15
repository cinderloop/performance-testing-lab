# ADR 0017: CI never sends load; a manual smoke workflow on a GitHub runner

- Status: **Accepted** (CI since Phase 1; smoke workflow tried and accepted on 2026-12-16)
- Evidence: [`ci.yml`](../../.github/workflows/ci.yml), [`smoke.yml`](../../.github/workflows/smoke.yml), smoke run [49638716037](https://github.com/cinderloop/performance-testing-lab/actions/runs/49638716037)

## Context

The plan asks for pull-request CI that stays fast and load-free, and for a manual workflow that attempts a short smoke run if a standard GitHub runner can host the demo. If it can't, the reason is documented and the workflow is kept as an example or dropped.

A shared cloud VM breaks every rule for a measured run (ground rule 8): unknown neighbours, no control of power or CPU speed, a different architecture. So nothing run on GitHub can be a result. The question is only whether the stack and the scripts work.

## Decision

**1. `ci.yml` runs on every push and pull request and never sends load.** It doesn't start the demo. It runs:
- ESLint, Prettier, `tsc` and the k6 unit tests;
- ruff, mypy (strict), pytest, and a check that the committed dashboards match their generator;
- `perflab fetch` (configuration only), the loopback-only port check, and `k6 inspect` on every script, including proof that the guard stops a public `BASE_URL` inside the pinned k6, in a container with no network.

It takes under a minute.

**2. `smoke.yml` runs only when started by hand** (`workflow_dispatch`). On an `ubuntu-24.04` runner it:
- frees disk space (the demo's images are about 11 GB);
- fetches and starts the pinned demo with `perflab up`, the same command as on the laptop;
- runs the reset protocol and reports it, but doesn't stop on a failure, since the health gate's limits were set for the laptop;
- runs `scenarios/smoke.ts` (1 VU, six sessions) with the pinned k6 in a container on the demo's network. The guard allows only the demo's in-network hostname, so the load stays inside the runner;
- uploads the k6 summary, the reset report and, on failure, every container's log.

It doesn't use `perflab run`: the runner records macOS laptop conditions and refuses other platforms. A smoke run on Linux has no manifest and is never a measured run.

## What the first run showed (2026-12-16)

Run [49638716037](https://github.com/cinderloop/performance-testing-lab/actions/runs/49638716037), 7 minutes in all, on a runner with 4 vCPUs and 15 GiB of memory:
- **The demo runs on a standard runner.** All 27 containers became healthy, 54.5 s after the reset recreated them (about 30 s on the laptop).
- **The smoke scenario passed:** 213 of 213 checks, no failed requests, every threshold held.
- **The reset failed one check:** checkout's Go memory metrics hadn't reached Prometheus within the gate's 30 s wait (`go_memory_checkout`: no data). Every other check passed, including no orders, no carts, pristine flags, the load generator off and no idle traffic. A slower machine takes longer to export its first metrics; on the laptop the same gate passes.
- **The workflow hid that failure:** the step piped the reset into `tee` without `pipefail`, so it showed as passed. The step now runs with `shell: bash` (which adds `-o pipefail`). This fix hasn't been run on GitHub yet.

## Consequences

- Pull requests get fast feedback without starting anything.
- Anyone can check, without a Mac, that the pinned demo still starts and the journeys still work, for example before upgrading an image. Nothing it reports is a performance result.
- The health gate's wait is tuned for the laptop. On slower machines its missing-data rule can fail a healthy reset; the smoke workflow reports this rather than hiding it.
