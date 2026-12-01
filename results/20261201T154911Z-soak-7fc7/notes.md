# Notes: 20261201T154911Z-soak-7fc7

**Valid. This is the soak baseline.**

- 60 min at `L` (1186 sessions/min) after a 2 min ramp: 1,153,806 requests, **0 failures**, 2,135,507/2,135,507 checks, success p95 7.0 ms. No sessions dropped, and no container restarted.
- **Soak trend: stable.** Success p95 was 7.10 ms over the first 10 minutes of the steady phase and 6.99 ms over the last 10 (ratio 0.98; degraded means above 1.2). The worst 10 s window had a p95 of 13.5 ms.
- k6 peaked at 0.36 cores and 628 MB.

## Memory over the hour

5-minute averages of `container_memory_usage_total_bytes` (docker_stats), every 5 min from 15:57 to 16:52 UTC, in MiB:

| Container | Series | Limit |
|---|---|---|
| cart | 54 54 54 54 55 55 57 63 63 64 64 64 | 160 MiB |
| checkout | 21 21 22 22 22 22 23 24 25 26 25 25 | 64 MiB |
| product-catalog | 41 42 41 41 42 42 47 49 49 49 49 49 | 64 MiB |
| kafka | 577 592 596 603 609 616 622 627 629 630 630 631 | 800 MiB |
| opensearch | 1194 1201 1191 1218 1292 1375 1391 1389 1379 1233 1241 1283 | 1536 MiB |
| prometheus | 162 174 172 177 184 178 167 187 191 182 172 180 | |

None of these shows a steady leak. cart, checkout and product-catalog stepped up once, around 30–35 minutes in, then stayed flat. Kafka grew steadily at first, then levelled off, consistent with its log segments filling up and then being reused. opensearch (log storage) goes up and down with indexing and merges. Every other container changed by under 10% (frontend +6%, frontend-proxy +3%, astronomy-db −2%).

An hour at 40% of the breakpoint doesn't come close to any memory limit. The leak fault (`emailMemoryLeak`) is Phase 5.4.
