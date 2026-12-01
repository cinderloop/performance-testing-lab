# Results

One directory per run, written by `perflab run` ([ADR 0005](../docs/decisions/0005-results-format.md)). Check `manifest.json` → `valid` before using a run: invalid runs are kept for honesty but never used for comparison.

Committed per run: `manifest.json`, `samples.csv.gz` (every request, from k6's raw output), `report.json`, `reset.json`, `scenario-plan.json`, `k6-summary.json`, `k6-resources.csv`, `k6-stdout.log`, `raw_archive.json`. The full `k6-raw.json.gz` is too big for git; it's attached to the phase's GitHub Release, and `raw_archive.json` has its SHA-256 ([ADR 0005](../docs/decisions/0005-results-format.md)).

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
