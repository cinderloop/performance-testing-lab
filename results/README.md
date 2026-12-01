# Results

One directory per run, written by `perflab run` ([ADR 0005](../docs/decisions/0005-results-format.md)). Check `manifest.json` → `valid` before using a run: invalid runs are kept for honesty but never used for comparison.

Committed per run: `manifest.json`, `samples.csv.gz` (every request, from k6's raw output), `traces.csv.gz` and `traces/` (failed and slowest requests with trace IDs, and the traces Jaeger still held; from Phase 3), `report.json`, `reset.json`, `scenario-plan.json`, `k6-summary.json`, `k6-resources.csv`, `k6-stdout.log`, `raw_archive.json`. The full `k6-raw.json.gz` is too big for git; it's attached to the phase's GitHub Release, and `raw_archive.json` has its SHA-256 ([ADR 0005](../docs/decisions/0005-results-format.md)).

## Phase 2 baselines

| Scenario | Run | Note |
|---|---|---|
| smoke | `20261119T202009Z-smoke-8de5` | |
| breakpoint | `20261128T224313Z-breakpoint-9e49` | sets `B` |
| load | `20261128T230521Z-load-82b7` | |
| stress | `20261129T010819Z-stress-555a` | `…stress-c600` is valid but has a k6 DNS-cache artifact; not a baseline |
| spike | `20261201T153458Z-spike-4907` | |
| soak | `20261201T154911Z-soak-7fc7` | |

Details in [docs/scenarios.md](../docs/scenarios.md). The invalid `…breakpoint-4235` (the Mac slept) and the Phase 1 foundation check aren't baselines.

## Phase 3 verification runs

Not baselines: they check that the Phase 3 observability works end to end and leaves the results unchanged ([docs/observability.md](../docs/observability.md)).

| Scenario | Run | Note |
|---|---|---|
| smoke | `20261201T211718Z-smoke-0b61` | 12 slow-request traces saved |
| spike | `20261201T211942Z-spike-117c` | same recovery (10 s) as the baseline; dashboard screenshots |
