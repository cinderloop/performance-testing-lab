# ADR 0012: Experiment configurations as compose overlays, mid-run changes as recorded interventions

- Status: **Accepted** (2026-12-02, Phase 4)

## Context

Phase 4 experiments change the system on purpose:
- experiment 07 runs a whole configuration with product-catalog limited to a fraction of a core;
- experiments 01 and 02 slow it down and pause it *during* a run;
- experiment 06 limits k6's own CPU.

Done by hand (a `docker update` in another terminal, an edited compose file), these changes would be invisible in the run's manifest. Results would depend on steps nobody can see, and a forgotten limit would leak into the next run.

## Decision

1. **Whole-run configurations are compose overlay files** in `demo/experiments/`. `perflab run --overlay demo/experiments/<name>.yaml` adds the file after the lab overrides for that run only:
   - The reset protocol recreates the app tier with it.
   - The manifest's resolved config and `resource_limits` show its effect, and `overlays` lists each file with its SHA-256.
   - The next run without `--overlay` resets back to the plain lab configuration, because the reset recreates every app-tier container.
2. **Mid-run changes are interventions:** `perflab run --intervene SECONDS:ACTION:SERVICE[:VALUE]`. The runner applies them at that offset from k6's container start. The actions are:
   - `cpus` (`docker update --cpus VALUE`; 0 removes the limit, sent as Docker's full CPU count, see below);
   - `pause` and `unpause`.

   Each is recorded in `manifest.json` → `interventions`, with its planned offset, the actual time (epoch and seconds since k6's t0), the command, and whether it succeeded. "Succeeded" means `docker inspect` shows the change in effect afterwards (`in_effect`: the container's `NanoCpus`, or whether it's paused), not only that the command exited 0. A failed intervention makes the run invalid.
3. **k6's own CPU** can be limited with `--k6-cpus N` (`docker run --cpus`), recorded in the manifest. That's for experiment 06 only.
4. Any run with an overlay, intervention or k6 limit is an **experiment run**, never a baseline. Its `--experiment` name says which.

## Consequences

- Every change to the system is in the manifest. Re-running an experiment is one command, and the next reset undoes it.
- Interventions are timed from k6's container start, not its t0. They differ by the setup time (milliseconds), which the manifest records, so analysis aligns them exactly.
- `docker update --cpus` changes the CPU quota (CFS) of a running container. Throttling then shows in the `docker_stats` throttling metrics enabled in Phase 3.

## Amendment (2026-12-03): `--cpus 0` doesn't remove a limit

The experiment 01/02 runs found that `docker update --cpus 0` exits 0 and leaves the limit in place: Docker 29.8.2 reads 0 as "no value given". The runner recorded those interventions as successful, so in those runs product-catalog stayed at 0.24 cores until the next reset ([experiment 01, Deviations](../experiments/01-open-vs-closed.md#8-deviations)).

Since then:
- a value of 0 is sent as `--cpus <Docker's CPU count>` (16 in this lab's VM), which is no limit in effect;
- every intervention, and the clean-up at the end of a run, is checked with `docker inspect`. A change that isn't in effect fails, and makes the run invalid.

## Amendment (2026-12-15): feature flags as interventions

Fault injection (experiment 11) needs a fault to start at a known moment mid-run. A fourth action does that: `--intervene 360:flag:paymentFailure:25%` sets the demo's feature flag to that variant 360 s after k6 starts.
- **How:** the runner rewrites the flag's `defaultVariant` in the pinned upstream flag file (`demo/.upstream/src/flagd/demo.flagd.json`). flagd watches that file; in tests it served the new variant within 0.8 s. The flag-UI's own form isn't used, so nothing depends on its HTTP API.
- **"In effect"** means flagd itself resolves the flag to the new variant, read through the shop's `/flagservice` route, as k6 and the services see it. The runner polls for up to 10 s and records the variant it saw and how long it took. Not in effect after 10 s fails the intervention, which makes the run invalid.
- **Clean-up:** a flag still not `off` when k6 ends is set back to `off`, checked the same way. The next reset also restores the whole file from the upstream git checkout and checks every flag is on its pinned default.
- **Not covered:** when each service notices the change. Services learn of it through flagd's event stream or their own polling (product-catalog checks its lock-contention flag every 10 s), so the fault starts a little after the flag does. Analysis times detection from the flag change.
