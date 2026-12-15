# ADR 0015: The demo's built-in load generator is never started

- Status: **Accepted** (2026-11-20, Phase 0; recorded as an ADR on 2026-12-16)
- Evidence: [spike-findings.md §4](../spike-findings.md#4-disabling-the-built-in-load-generator)

## Context

Upstream starts a Locust load generator (5 users, plus a Playwright browser user) with the demo. Its traffic would mix with k6's in every measurement, and it can be started from its own UI at any time. Ground rule 7 requires it off for every measured run, and verified off.

## Decision

**Don't create the container.** `demo/compose.lab.yaml` puts `load-generator` behind a compose profile (`loadgen`) that the lab never activates, and removes `frontend-proxy`'s dependency on it (without that, compose refuses the configuration).

Verified at three levels:
1. **Configuration:** `make ports` (and CI) fails if `load-generator` is ever part of the default configuration.
2. **Every reset** ([reset protocol](../reset-protocol.md)): no `load-generator` container exists; the `/loadgen/` route returns 503; and Envoy's request counter for the frontend rises by at most 2 over the 30 s settle window (the collector's health check).
3. **Every run's manifest** records `loadgen_confirmed_off`.

## Considered

- **`LOCUST_AUTOSTART=false`:** weaker. The process still runs and can be started from its UI.
- **Stopping the container after start:** a later `docker compose up` would start it again.

## Consequences

- All traffic in a run comes from k6, and the manifest proves it.
- The demo's `loadGeneratorFloodHomepage` flag has nothing to act on, so it isn't used.
