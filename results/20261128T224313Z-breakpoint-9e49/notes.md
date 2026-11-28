# Notes: 20261128T224313Z-breakpoint-9e49

**Valid.** It sets `BREAKPOINT_PER_MIN` (`k6/scenarios/levels.ts`).

## Outcome

- **Breakpoint: 2966 sessions/min.** That's the planned rate at the last good 10 s window (890 s). From 900 s (3000/min), three consecutive windows had an error rate of 1% or more.
- k6 aborted at 1122 s (about 3740/min) on its `dropped_iterations` stop condition, after 110 sessions couldn't start.
- The error rate was 2.36% over the whole run, with 546,489 requests. Failures were 12,148 HTTP 500s, 767 k6 timeouts (10 s, status 0) and one 503.
- The pre-run checks aborted two earlier attempts **before any load was sent**: Transmission was running, then `contactsd` was at 52% CPU. Those attempts wrote no run directory.

## Failure mode: the catalogue database is OOM-killed

Latency stayed low even past the breakpoint. Success p95 stayed under 170 ms in every 10 s window. The failure is **errors**, and they all trace back to one container:

1. `astronomy-db` (Postgres 18.4) has upstream's **80 MiB memory limit**. As the arrival rate grows, product-catalog holds more concurrent connections. Each connection is a Postgres backend process with its own memory.
2. At 653 s (about 2180/min) the kernel's cgroup OOM killer sent signal 9 to one backend. Postgres terminated all other backends and ran crash recovery, which took milliseconds. The result was a single window at 0.84% errors, which is below the 1% failure line.
3. From 920 s (about 3070/min) the kills repeated and the **container itself restarted**: 19 restarts by the end of the run. `docker inspect` reports `OOMKilled=false` because PID 1 wasn't the process killed.
4. While the container restarts, its name drops out of Docker's DNS. product-catalog then fails with `dial tcp: lookup astronomy-db on 127.0.0.11:53: no such host`, and the frontend returns 500 on everything that reads the catalogue: product, product list, recommendations, cart (it resolves the items) and checkout.
5. Flags, page documents, ads, currency and shipping had **zero** errors. They don't touch the catalogue database.

| Endpoint | Error rate |
|---|---|
| `api_products_list` | 6.23% |
| `api_product` | 5.53% |
| `api_recommendations` | 4.35% (plus nearly all the timeouts) |
| `api_checkout` | 3.54% |
| `api_cart_get` | 0.55% |
| everything else | ≈ 0% |

This is consistent with the invalid first run (`20261119T202214Z-breakpoint-4235`), where 500s on catalogue-backed endpoints appeared near 3000/min.

## Not the load generator

k6 peaked at 0.81 cores (of 16) and 962 MB (`k6-resources.csv`). Dropped sessions only appeared in the last two windows (1110 s and 1120 s), after the database was already failing.

## Not changed

The 80 MiB limit is upstream's, and it's kept: the baseline is the demo as configured (ADR 0003 changed limits only for an **idle** failure). A hard memory limit on a database that kills connections under load is exactly what a breakpoint test is meant to find. Raising it, and finding the next bottleneck, belongs in Phase 5.

## Upstream noise

`astronomy-db` logs `FATAL: role "root" does not exist` every 5 s, from a client connecting without a user. It doesn't affect the run. Recorded for Phase 3.

## Raw data

`k6-raw.json.gz` is 78.5 MB, git-ignored, and its SHA-256 is in `raw_archive.json`. It will be published as a Release asset (ADR 0005 amendment).
