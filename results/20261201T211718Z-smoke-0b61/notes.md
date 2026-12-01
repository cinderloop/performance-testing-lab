# Notes: 20261201T211718Z-smoke-0b61

**Valid. A Phase 3 verification run, not a baseline** (the smoke baseline stays `20261119T202009Z-smoke-8de5`).

- 118 requests, 0 failures, 218 of 218 checks passed.
- `traces.csv.gz` lists the 12 requests at or above their endpoint's p99 (none failed). All 12 traces were still in Jaeger when the run ended and are saved in `traces/`. Each has no root span, because k6's own span isn't exported ([ADR 0011](../../docs/decisions/0011-observability.md)).
- No phase annotations: smoke runs a closed model with no phase plan ([ADR 0010](../../docs/decisions/0010-open-and-closed-models.md)).

The first attempt aborted before sending any load: the macOS certificate daemon `trustd` was using 94% CPU. It settled on its own after about 10 minutes, and this run started after it was idle.
