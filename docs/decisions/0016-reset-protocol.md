# ADR 0016: A reset before every measured run

- Status: **Accepted** (2026-11-20, Phase 0; implemented in Phase 1; recorded as an ADR on 2026-12-16)
- Evidence: [spike-findings.md §8](../spike-findings.md#8-stateful-parts-and-reset-procedure), [reset protocol](../reset-protocol.md)

## Context

Runs must start from the same state (ground rule 7). The demo keeps state in several places: carts in Valkey, orders in Postgres, order events in Kafka, feature flags in a file that the flag UI rewrites, and in-process state such as caches, Go heaps and the email leak. Earlier runs, experiments and faults leave all of it behind.

## Decision

`perflab run` resets the shop before every run; `make reset` runs the same protocol alone. Details: [reset-protocol.md](../reset-protocol.md).
1. **Restore the pinned feature-flag file** from the upstream git checkout.
2. **Recreate the 21 app-tier services with fresh anonymous volumes**, which empties carts, orders and the Kafka topic and clears in-process state.
3. **Wait for health, then settle for 30 s**, measuring CPU and idle traffic.
4. **Verify the start state:** no orders, no carts, an empty order queue, every flag on its pinned default, the load generator off, no idle traffic.
5. **Health gate:** product-catalog and checkout idle CPU at most 0.05 cores each, and their Go heaps under their limits ([ADR 0003](0003-go-memory-limits.md)).

The result is written to the run's `reset.json` and its pass/fail to the manifest. A failed reset makes the run invalid; with `--require-valid`, no load is sent.

**The observability stack is kept** (Prometheus, Jaeger, OpenSearch, Grafana, the collector), so history spans runs; runs are separated by time and `run_id`.

## Considered

- **`docker compose down -v` before every run:** also wipes metric and trace history, and takes longer.
- **Flushing each store in place** (`FLUSHALL`, `TRUNCATE`, deleting the topic): misses in-process state, and each store needs its own commands.

## Consequences

- About a minute per run.
- Kept observability can drift between runs: Prometheus's memory grew over hours of runs until it slowed the shop ([experiment 07](../experiments/07-run-to-run-variance.md#5-analysis)); its limit was raised. A long batch should watch the monitoring too.
- Faults injected mid-run (ADR 0012) are always undone by the next reset.
