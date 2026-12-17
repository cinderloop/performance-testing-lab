# ADR 0011: Observability: k6 metrics in Prometheus, a trace ID per request, dashboards as code

- Status: **Accepted** (2026-12-02, Phase 3)

## Context

Phase 3 makes a k6 run and what the system did during it visible in one place, and makes it possible to go from a slow or failed request, or from a time window, to the traces behind it. Constraints: everything local and free, analysis numbers still come from k6's raw per-request output ([ADR 0006](0006-analysis-in-python.md)), and nothing added may change the measurement.

## Decisions

### 1. k6 pushes its metrics to the demo's Prometheus over OTLP

`perflab run` adds `--out opentelemetry` and points it at Prometheus's OTLP receiver (`prometheus:9090/api/v1/otlp/v1/metrics`) inside the demo network, every 10 s, with the prefix `k6_` and the run's tags (`run_id`, `scenario`, `journey`, `step`, `endpoint_group`, `name`). The demo's Prometheus already accepts OTLP from the collector, so nothing new runs, and nothing is published outside Docker.

- Rejected: the Prometheus remote-write output. It needs remote-write enabled on Prometheus, which upstream doesn't do, while OTLP is already on.
- k6's OTLP histograms use fixed buckets (0, 5, 10, 25 … 10,000 ms), so dashboard percentiles are approximate. Every panel's description says so, and every number in a report comes from the raw data.

### 2. Each request carries its own trace ID, from a small helper of our own

`k6/lib/tracing.ts` builds a W3C `traceparent` (`00-<trace id>-<span id>-01`) from `crypto.getRandomValues`, and `k6/lib/http.ts` sends it on every request and puts the trace ID in the sample's metadata, so it lands in `k6-raw.json.gz` beside the request's timing.

- Rejected: k6's `http-instrumentation-tempo` jslib. It would be a remote import to pin or vendor for about 20 lines of code, and the helper is unit-tested like the rest of `k6/lib`.
- Every demo SDK already samples 100% (parent-based always-on), so the header adds no server work, only a chosen trace ID.
- k6 creates no span of its own, so every trace lacks a root span and Jaeger marks it "Incomplete". Envoy's server span is the first one.

### 3. Trace IDs for failed and slow requests are kept; traces are saved after the run

`traces.csv.gz` (in `finalize`) lists every failed request and every success at or above its endpoint's p99, with its trace ID. That's a small fraction of `samples.csv.gz`; adding a trace-ID column there would roughly double its size.

After the run, `perflab run` looks those IDs up in Jaeger, newest first, and saves what's still there to `traces/<trace id>.json.gz` (up to 25 per reason, 400 lookups at most), with `traces/index.json` recording every lookup, including the evicted ones.

**Limit, accepted:** Jaeger keeps 25,000 traces in memory, which under load is the last 1 to 2 minutes. On the spike verification run all 3,677 failures were evicted before the lookups. Considered and rejected:
- polling Jaeger for error traces during the run, which adds observer load inside the measured Docker VM;
- enlarging Jaeger's buffer, which changes the demo's memory use and makes Phase 2 baselines less comparable.

So for an event in the middle of a run, correlation is done live, while the run is going, through the dashboards' Jaeger links. The trace IDs in `traces.csv.gz` stay valid search keys for as long as Jaeger holds them.

### 4. Dashboards are generated from code

`src/perflab/dashboards.py` writes four dashboards to `demo/grafana/dashboards/`, provisioned read-only into a "Lab" folder:
- the load test;
- RED per service, from span metrics;
- USE per container, k6's included;
- a combined "load vs system" overview.

CI fails if the committed JSON differs from what the code generates. Every panel states its data source and interval. Rates use a fixed 30 s window: Grafana's `$__rate_interval` is four times the datasource's declared scrape interval, which upstream sets to 60 s. That gave a 4-minute window, which smeared the 1-minute spike over 4 minutes. The runner posts each scenario phase as a Grafana region annotation tagged with the run ID.

### 5. Profiling is opt-in and never part of a measured run

Upstream's eBPF profiler (OTel collector 0.159.0) and the Firepit UI work in Docker Desktop's arm64 VM. `perflab profiling up` starts them, pinned by digest, with no published port; `perflab profiling down` removes them.

The profiler runs privileged with the host PID namespace and costs about 0.02 cores and 223 MiB at idle. While it's up, the runner flags runs invalid, because the containers aren't in the lab configuration.

## Consequences

- A run can be watched live, and afterwards inspected by run ID, with its phases marked on every dashboard.
- Correlation from a request to its trace works for short runs and the last minutes of long ones; mid-run events must be looked at live.
- Two upstream settings were changed for this phase: Grafana's memory limit and `GOMEMLIMIT` (see [environment](../environment.md#resource-limits)), and two `docker_stats` metrics enabled (restarts, CPU throttling). Neither is in the request path under test.

## Amendment, 2026-12-11: Prometheus gets 512 MB

Upstream's 200M wasn't enough for a long batch. In [experiment 07](../experiments/07-run-to-run-variance.md#5-analysis), Prometheus reached the limit after two hours of runs, and its CPU use rose to 0.6–0.9 cores through the last two runs while the shop got slower, consistent with heavy garbage collection (not measured directly). The reset protocol doesn't restart Prometheus, so its memory carries over from run to run.

The lab now gives it **512M**. Prometheus sets its own `GOMEMLIMIT` to 90% of that.

- Rejected: restarting Prometheus in the reset protocol. It would replay its write-ahead log just before every run, and a 200M limit could still fill up during a soak.
- **Comparability:** runs up to and including experiment 07 used 200M. Under that limit Prometheus normally used under 0.03 cores, so undisturbed runs should compare directly with later ones. The disturbed ones are listed in experiments 01 and 07.
- **Checked in [experiment 06](../experiments/06-load-generator-saturation.md#8-deviations):** Prometheus stayed at about 0.007 cores through six runs, with a heap that ended above the old limit.

## Amendment, 2026-12-15: k6 can turn tracing down

`TRACE_SAMPLE_RATIO` (0–1, default 1) sets the share of requests whose `traceparent` says "sampled". The decision comes from the trace ID, like OpenTelemetry's ratio sampler, and is recorded in the manifest with the rest of the script's environment. It exists for [experiment 10](../experiments/10-observer-effect.md).

- **Why in k6:** the services sample parent-based, so they follow the header. No compose overlay is needed, and the shop runs unchanged.
- **Not quite off:** `flagd` and `currency` record spans even under an unsampled parent. At ratio 0 about 23% of the usual spans remain, almost all from `flagd` (load-test span metrics, 2026-12-10).
- **Lost at ratio 0:** span metrics for k6's traffic, so the RED panels built on them, and saved traces of slow and failed requests.
