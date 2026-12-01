# Observability

How to watch a run, see what the system did, and get from a slow or failed request to its trace. Decisions and trade-offs are in [ADR 0011](decisions/0011-observability.md); metric intervals are in [environment](environment.md#metric-resolution).

**Analysis numbers always come from k6's raw per-request data** (`perflab report`). The dashboards are for seeing what happened and where to look, not for the figures in a report.

## Where things are

| What | Where |
|---|---|
| Lab dashboards | Grafana → Dashboards → **Lab**, http://localhost:8080/grafana/dashboards/f/lab/ |
| Traces | Jaeger, http://localhost:8080/jaeger/ui/ |
| A run's failed and slowest requests, with trace IDs | `results/<run>/traces.csv.gz` |
| Traces saved after the run | `results/<run>/traces/<trace id>.json.gz`, with `traces/index.json` listing every lookup |
| Phase markers | region annotations on every lab dashboard (toggle "k6 run phases") |

Each dashboard has a **k6 run** picker (the run ID, from k6's metrics) and links to the other lab dashboards and to Jaeger for the current time range.

## Data sources and intervals

| Source | Interval | Notes |
|---|---|---|
| k6 (`k6_*`) | 10 s | Pushed over OTLP by the k6 container. Percentiles are interpolated in coarse buckets (0, 5, 10, 25 … 10,000 ms), so they're approximate |
| Span metrics (`traces_span_metrics_*`) | 10 s | RED per service, from traces. Server and consumer spans only |
| `docker_stats` (`container_*`) | 10 s | USE per container, including k6's own container |

Every rate uses a **30 s window** (three samples). Don't read anything finer than 10 s from these panels.

## The dashboards

All screenshots are of the spike verification run `20261201T211942Z-spike-117c`. The dashed orange lines are the scenario's phase boundaries: ramp-up, baseline, surge, the 1-minute spike to 3708 sessions/min, drop, and recovery.

### Lab: load vs system

![Overview dashboard](img/dashboard-overview.png)

1. Phase annotations, posted by the runner from `scenario-plan.json`.
2. k6's request rate: about 300 req/s at baseline, about 990 req/s in the spike minute.
3. k6's error rate peaks at about 20% in one 30 s window around the end of the spike, then returns to 0. The report's recovery figure is 10 s.
4. `astronomy-db` restarts during the spike: Postgres at its 80 MiB limit, the Phase 2 failure mode.
5. Server p95 by service. The `frontend` line is incomplete because of the span-metrics gap described under [Known limits](#known-limits).

### Lab: k6 load test

![k6 dashboard](img/dashboard-k6.png)

1. Active VUs rise from about 140 to 514 in the spike: the open model adds concurrency as responses slow ([ADR 0010](decisions/0010-open-and-closed-models.md)).
2. Error rate, failed / all requests.
3. Failures by HTTP status and k6 error code: here all are `500 / 1500`.
4. The 500 ms line is the p95 threshold ([thresholds](thresholds.md)).
5. k6's own container, the load-generator health check. It peaks at about 0.5 cores here (1.1 cores in `k6-resources.csv`, which samples every second), far from the 16 available.

### Lab: RED per service

![RED dashboard](img/dashboard-red.png)

1. Spans per second per service. `flagd` has the most: sessions and several services evaluate feature flags.
2. Error rate, error spans / all spans: `checkout` and `product-catalog` during the spike. Only services with at least 1 span/s are shown, so a single error span doesn't read as 100%.
3. p95 duration per service from span-metric histograms (approximate).

### Lab: USE per container

![USE dashboard](img/dashboard-use.png)

1. `astronomy-db`'s memory drops to 0 and restarts, at its 80 MiB limit.
2. Restarts per minute: `astronomy-db` only.
3. CPU in cores. `product-catalog` spikes to about 4 cores while its database is failing.
4. CPU throttling is 0 everywhere, because no service has a CPU limit ([environment](environment.md#resource-limits)).

## From a slow or failed request to its trace

Every k6 request sends its own `traceparent`, and its trace ID is stored with the request in the raw output.

1. **Find the request.** After a run, `traces.csv.gz` lists every failed request and every success at or above its endpoint's p99, newest first in `traces/index.json`, with time, duration, endpoint, status and trace ID. For example, from a smoke run:

   ```
   time                          value      name          status  reason  trace_id
   2026-12-01T21:50:15.181648Z   29.117875  api_checkout  200     slow    e1afae21da44110c58b216791628aaf3
   ```

2. **Open it.** `traces/index.json` has a Jaeger URL for each lookup (`http://localhost:8080/jaeger/ui/trace/<trace id>`). If Jaeger no longer holds it, the saved copy (Jaeger's API format) is `traces/<trace id>.json.gz`, if it was saved before eviction.

3. **Read it.** That 29 ms checkout:

   ![A slow checkout trace in Jaeger](img/trace-slow-checkout.png)

   1. "Incomplete": k6 doesn't export a span, so there's no root span. Envoy's server span is the top.
   2. Envoy took 28.5 ms against k6's 29.1 ms, so almost all the time was spent inside the shop.
   3. Most of it is in `checkout`'s `prepareOrderItemsAndShippingQuoteFromCart` (9.1 ms) and its calls to cart, product-catalog, currency and shipping.
   4. `quote`'s spans are drawn at 0 µs, before their parent. That's clock offset in that container, not timing; take durations from these spans, not positions.

**From a time window instead:** select the window on any lab dashboard and use **Traces in this time range (Jaeger)**, or the **error traces** link on the error-rate panels. This only works while Jaeger still holds that window: see below.

## Known limits

- **Jaeger keeps the last 25,000 traces, about 1 to 2 minutes under load.** On the spike run, all 3,677 failures had been evicted by the time the run ended, and 2 slow traces were saved. Short runs and the end of long runs are saved; for an event in the middle of a run, look while the run is going. Decision and rejected alternatives: [ADR 0011](decisions/0011-observability.md).
- **frontend span metrics stall under load.** During the spike run, `traces_span_metrics_calls_total{service_name="frontend"}` stayed flat except in the spike minute, when about 15,000 spans arrived, all with error status. The collector took in a steady ~4,500 spans/s, other services' span metrics were normal, and Jaeger had frontend spans. The cause isn't established. For frontend RED, use k6's numbers (they measure the frontend through Envoy) or `frontend-proxy`'s.
- **Phase annotations live in Grafana's database**, which is lost when the Grafana container is recreated (`make down`, a changed compose setting). `uv run perflab annotate results/<run>` posts them again.
- **Grafana needs more than upstream's 175M** to render these dashboards: it restarted 7 times in 15 minutes. The lab gives it 512M and `GOMEMLIMIT=448MiB` ([environment](environment.md#resource-limits)). Measured runs never open a dashboard.
- **"Top 5" panels pick the top 5 at each moment,** so their legends can list more than 5 series over a range.
- k6's percentiles in Prometheus are bucket-interpolated; use `perflab report` for numbers.

## Profiling (opt-in)

Continuous profiling works in this setup, but is kept out of measured runs.

```bash
uv run perflab profiling up     # OTel eBPF profiler 0.159.0 + Firepit UI at http://localhost:8080/profiles/
uv run perflab profiling down
```

![Firepit flame graph](img/profiling-firepit.png)

- The profiler runs **privileged with the host PID namespace** inside Docker Desktop's VM and profiles every process there. Both images are pinned by digest, and neither publishes a port.
- Cost at idle: about 0.02 cores and 223 MiB. While it runs, `perflab run` marks runs invalid, because its containers aren't part of the lab configuration.
- Firepit keeps profiles for 5 minutes. Some native frames stay unsymbolised.
- It's for finding where CPU goes in a container under steady load, as in Phase 5's tuning. Never use it alongside a baseline.
