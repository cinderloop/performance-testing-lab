# Notes: 20261129T010819Z-stress-555a

**Valid. This is the stress baseline.** It replaces `20261129T001012Z-stress-c600`, whose recovery figure was a k6 DNS-cache artifact. This run had `dns.ttl` set to 1 s.

## Outcome

- **Recovered in 50 s** after the load drop at 1140 s. The first of three good windows starts at 1190 s, and the run stayed recovered for the rest of the recovery phase (success p95 about 7.5 ms, 0% errors).
- The first 40 s after the drop still had 53–67% errors. Envoy, the frontend and the catalogue database were all working through queued and failing work.

| Phase (sessions/min) | Error rate | Success p95 (whole phase) |
|---|---|---|
| baseline, 1186 | 0.00% | 7.4 ms |
| 0.75 × B, 2225 | 0.00% | 10.4 ms |
| 1.0 × B, 2966 | 0.40% | 18.7 ms |
| 1.25 × B, 3708 | 45.71% | 1442 ms |
| 1.5 × B, 4449 | 61.76% | 4103 ms |
| recovery, 1186 | 7.82% (the first 50 s) | 35 ms |

## Failure mode: three memory limits, in order

All three limits are upstream's and are kept (see the breakpoint run's notes).

1. **astronomy-db (Postgres, 80 MiB)**: backends OOM-killed from about 1.0 × B, then repeated container restarts (28 by the end). Product-catalog-backed endpoints return **500**.
2. **frontend-proxy (Envoy, 90 MiB)**: at 100% of its limit from about 01:23:00. Its log shows `Killed`, and a new Envoy was listening at 01:24:02 (about 875 s, in the 1.25 × B phase). It kept the **same IP** this time, and with the 1 s DNS TTL only 7142 requests, over about 1 s, saw "connection refused".
3. **frontend (Next.js, 250 MiB)**: at 99–100% of its limit from about 01:23:00, then restarted at 01:24:08. While it was down, Envoy answered **503** (78,325 in the run, the largest failure class). Its own log had rotated by the time it was read, so the kill reason isn't recorded; the memory series (`container_memory_percent_ratio`, docker_stats, 10 s) shows it pinned at its limit just before.

Container memory as % of limit, 10 s samples (Prometheus):

| | 01:22:00 | 01:22:40 | 01:23:00 | 01:23:30 | 01:24:00 | 01:24:20 |
|---|---|---|---|---|---|---|
| frontend | 63 | 73 | 99 | 100 | 99 | 66 (restarted) |
| frontend-proxy | 80 | 88 | 100 | 100 | 97 | 100 |

## Not the load generator

k6 peaked at 1.79 cores (of 16) and 2.3 GB (`k6-resources.csv`), and dropped sessions (968) only appear in the 1.25 × B and 1.5 × B phases, after the server-side failures began.

## Before this run

There were two attempts that sent no load: the Mac idle-slept during the reset, and a reset health gate queried Prometheus before checkout's first export. Both are fixed; see the c600 run's notes.
