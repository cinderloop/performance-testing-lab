# Notes: 20261129T001012Z-stress-c600

**Valid by the run conditions, but its recovery result is a load-generator artifact. Not the stress baseline:** the stress run that follows the DNS fix replaces it (see `docs/scenarios.md`).

## What happened

| Phase (sessions/min) | Error rate | Notes |
|---|---|---|
| baseline, 1186 | 0.00% | success p95 7.4 ms |
| 0.75 × B, 2225 | 0.00% | |
| 1.0 × B, 2966 | 1.25% | 500s from the catalogue: `astronomy-db` OOM kills, as in the breakpoint run |
| 1.25 × B, 3708 | 18.31% | catalogue 500s; Postgres container restarting repeatedly |
| 1.5 × B, 4449 | 80.34% | **frontend-proxy (Envoy) killed at its 90 MiB limit at 1046 s**; 1525 sessions dropped |
| drop + recovery, 1186 | 100% until 1180 s, then 0% | see below |

`astronomy-db` restarted 36 times. frontend-proxy restarted once: its log shows `Killed`, then a fresh Envoy listening at 00:28:46.557 (1046 s), within milliseconds.

## The artifact

After the restart, k6 sent **every** request to Envoy's old address. All 113,608 "connection refused" errors (k6 code 1212) went to `172.21.0.28:8080`, and Envoy had come back on `172.21.0.2`. k6 caches DNS for 5 minutes by default, and the errors stopped at 00:31:09, when its cached entries ran out.

So the 100% error windows from 1040 s to 1180 s, and the computed "**recovered in 50 s**" after the load drop at 1140 s, measure **k6's DNS cache**, not the system. Envoy was serving again at 1046 s.

Fixed in `k6/lib/options.ts` (`dns.ttl` 1 s; ADR 0001 amendment). No other run is affected, because no other run had a target container restart.

## Still usable as evidence

Everything before 1046 s is unaffected, and it shows the order of failures: the catalogue database's memory limit at about 1.0 × B, then Envoy's memory limit at 1.5 × B. Envoy's 90 MiB limit is upstream's and is kept (the same reasoning as the database's, in the breakpoint run's notes).

## Also seen

Two stress attempts before this one sent no load:
1. The Mac idle-slept during the reset, despite `caffeinate -d -i`. The runner now holds `-s` as well, and counts power-log events from the reset's start.
2. A reset failed its health gate because checkout's first Go memory export hadn't reached Prometheus yet. The gate now waits up to 30 s for a first export.
