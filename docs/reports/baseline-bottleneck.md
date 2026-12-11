# Performance report: the shop's first bottleneck

- Date: 2026-12-12
- Evidence: [experiment 09](../experiments/09-bottleneck-hunt.md), four stress runs
- Load: B is 2966 sessions per minute, the lab's breakpoint

## Summary

**The shop breaks first because its database runs out of memory.** Raising `astronomy-db`'s limit from 80 to 256 MiB stopped the restarts and removed all errors at B. It doesn't make the shop safe above B: at 1.25 × B it becomes very slow.

## Symptom

As load passes about B, catalogue requests (products, recommendations, cart, checkout) start returning 500s. At 1.25 × B, 23–41% of all requests fail.

## Evidence

| | 80 MiB (two runs) | 256 MiB (two runs) |
|---|---|---|
| Database restarts | 35, 38 | 0, 0 |
| Errors at 1.0 × B | 0.70%, 0.04% | 0, 0 |
| Errors at 1.25 × B | 22.8%, 41.3% | 0.29%, 1.45% |
| Errors at 1.5 × B | 64.5%, 60.1% | 31.5%, 36.9% |

- **RED:** every failed request in the first sustained errors was on an endpoint that reads the catalogue.
- **USE:** the database was the first container to restart. CPU wasn't short: the VM was at 41% or less.
- **Traces:** `product-catalog` couldn't reach the database ("connection refused", "the database system is starting up").

## Cause

Postgres needs about 99 MiB at B and is limited to 80. The load keeps it under pressure: `product-catalog` discards and reopens about 225 database connections a second at B, and each one starts a new Postgres process.

## Confidence

| Claim | Confidence | Why |
|---|---|---|
| The memory limit is the first bottleneck | **high** | The only thing changed, and it repeated |
| Reopening connections adds to the pressure | **medium** | Measured directly, but not changed to see what happens |
| It also causes the slowness at 1.25 × B | **low** | Fits the evidence; `product-catalog`'s own memory limit could too |

## Recommendation

1. **Raise `astronomy-db` to 256 MiB.** Tested.
2. **Limit the connection pool in `product-catalog`**, and keep more idle connections open. Not tested.
3. **Stop reporting every database error as "Product Not Found".** It hides outages.

The lab keeps the 80 MiB limit as its baseline, so results stay comparable.
