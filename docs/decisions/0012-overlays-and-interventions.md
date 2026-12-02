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
   - `cpus` (`docker update --cpus VALUE`; 0 removes the limit);
   - `pause` and `unpause`.

   Each is recorded in `manifest.json` → `interventions`, with its planned offset, the actual time (epoch and seconds since k6's t0), the command, and whether it succeeded. A failed intervention makes the run invalid.
3. **k6's own CPU** can be limited with `--k6-cpus N` (`docker run --cpus`), recorded in the manifest. That's for experiment 06 only.
4. Any run with an overlay, intervention or k6 limit is an **experiment run**, never a baseline. Its `--experiment` name says which.

## Consequences

- Every change to the system is in the manifest. Re-running an experiment is one command, and the next reset undoes it.
- Interventions are timed from k6's container start, not its t0. They differ by the setup time (milliseconds), which the manifest records, so analysis aligns them exactly.
- `docker update --cpus` changes the CPU quota (CFS) of a running container. Throttling then shows in the `docker_stats` throttling metrics enabled in Phase 3.
