# Notes: 20261201T211942Z-spike-117c

**Valid. A Phase 3 verification run, not a baseline.** It checks that the observability added in Phase 3 works end to end and doesn't change the result: every request carries a W3C `traceparent`, k6 pushes its metrics to Prometheus over OTLP every 10 s, phase annotations are posted to Grafana, and traces are saved after the run ([ADR 0011](../../docs/decisions/0011-observability.md)). The baseline stays `20261201T153458Z-spike-4907`.

## Compared with the Phase 2 baseline

One run each, so only large differences would mean anything.

| | spike-4907 (Phase 2) | spike-117c (Phase 3) |
|---|---|---|
| baseline phase, success p95 | 7.07 ms | 7.14 ms |
| spike phase (3708/min), error rate | 2.51% | 2.59% |
| spike phase, success p95 | 88 ms | 101 ms |
| drop phase (10 s), error rate | 13.96% | 30.43% |
| recovery phase, success p95 | 7.10 ms | 7.14 ms |
| time to recover | 10 s | 10 s |
| k6 container, peak CPU / memory | 0.97 cores / 1.09 GB | 1.12 cores / 1.19 GB |

The drop phase is 10 s long and holds about 7,000 requests, mostly the tail of the spike's queue, so its error rate swings between runs. Recovery, the measure that matters, is the same. k6 used about 0.15 cores and 0.1 GB more, which is the cost of the OTLP output and trace IDs; it stays far from the 16 cores.

Every failure was again an HTTP 500 (3,677, k6 error code 1500), and `astronomy-db` restarted during the spike, as in Phase 2.

## What the Phase 3 checks found

- **Phase annotations:** 6 posted (ramp_up … recovery).
- **Traces saved: 2 of 400 lookups.** The failures happened about 6 minutes before the end of the run, and Jaeger keeps only about the last 1 to 2 minutes under this load, so 398 lookups came back empty and none of the 3,677 failures were saved. The trace IDs are all in `traces.csv.gz`. Saving after the run is kept, and the limit is documented ([docs/observability.md](../../docs/observability.md)); correlation for a mid-run event is done live, while the run is going.
- **Dashboards:** this run found two dashboard bugs, both fixed before the screenshots: a 4-minute rate window that smeared the 1-minute spike, and Grafana restarting under its 175M limit when a dashboard was opened. The screenshots in `docs/img/dashboard-*.png` are of this run.
- **frontend span metrics** stayed flat for the whole run except during the spike minute (21:26:29–21:27:29), when about 15,000 spans arrived, all with error status. Other services' span metrics were normal, and Jaeger had frontend spans. The cause isn't established; see [docs/observability.md](../../docs/observability.md).
