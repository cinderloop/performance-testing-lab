# 10: Observer effect

- Status: **done** (2026-12-15)
- Pre-registered: 2026-12-15, before any of the runs below.

## 1. Question

How much does tracing slow the shop down, and how much CPU does it cost? Is that big enough to change what a load test concludes?

## 2. Hypothesis and expected outcome

**Configurations:**
- **On:** the load baseline (`scenarios/load.ts`), every request traced, as in every run so far.
- **Reduced:** the same with `-e TRACE_SAMPLE_RATIO=0`. k6 marks every request "not sampled", and the services follow that. `flagd` and `currency` trace anyway, so about 23% of the usual spans remain ([ADR 0011 amendment](../decisions/0011-observability.md#amendment-2026-12-15-k6-can-turn-tracing-down)). That's as far as the demo allows without changing it.

At load L the shop produces about 4,500 spans a second. Spans are exported in batches, off the request path, so the cost should show up as CPU rather than latency.

**Primary statistic:** per run, the success p95 of the `api` endpoint group after the 150 s warm-up, as in [experiment 07](07-run-to-run-variance.md). **Secondary:** the `api` median and the `page` p95. **CPU:** each container's mean cores from 150 s to the end of the run (720 s), from Prometheus.

- **H1. Latency barely moves.** With tracing reduced, the mean `api` p95 is lower by **less than 5%** of the tracing-on mean. Whether the permutation test detects it is reported, not predicted. Experiment 07 detected 7.7%, barely.
- **H2. The shop uses less CPU.** The application containers together (every demo service except `otel-collector`, `jaeger`, `prometheus`, `grafana` and `opensearch`; k6 excluded) use **5–20% less CPU**, with permutation p ≤ 0.05.
- **H3. The pipeline saves the most, proportionally.** `otel-collector` plus `jaeger` use **at least 40% less CPU** (p ≤ 0.05). They still handle metrics and logs.
- **H4. The frontend saves the most in absolute terms.** It produces a third of all spans. Among the services, `frontend` has the largest drop in cores.
- **H5. RED loses its eyes.** Span-metric request rates for `frontend-proxy` fall by **at least 95%**, so the dashboards' span-based RED panels go almost blank.

Each prediction is tested on all ten runs together.

## 3. Method

- **Scenario:** `scenarios/load.ts` (2-minute ramp to L, 10 minutes steady), unchanged.
- **Runs:** 10, alternating on, reduced, on, reduced…, each after the reset protocol, with `--require-valid` and `--experiment observer-effect`. Reduced adds `-e TRACE_SAMPLE_RATIO=0`.
- **Statistics:** `compare()` in `src/analysis/inference.py` on one value per run ([ADR 0007](../decisions/0007-statistics-unit.md)): mean difference, a bootstrap interval over runs, an exact permutation test.
- **Not measured:** tracing's cost under heavy load, or at ratios between 0 and 1.
- **Script:** `src/analysis/experiments/e10_observer_effect.py`.

## 4. Results

Ten valid runs, interleaved, each after the reset protocol, on 2026-12-14 from 22:09 to 00:25 UTC. No request failed in any of them, and no container restarted.
- **On:** [`449f`](../../results/20261214T220920Z-load-449f/), [`abe4`](../../results/20261214T223632Z-load-abe4/), [`6b98`](../../results/20261214T230345Z-load-6b98/), [`793f`](../../results/20261214T233055Z-load-793f/), [`5c06`](../../results/20261214T235806Z-load-5c06/).
- **Reduced:** [`bdf6`](../../results/20261214T222257Z-load-bdf6/), [`2bb2`](../../results/20261214T225010Z-load-2bb2/), [`924b`](../../results/20261214T231720Z-load-924b/), [`c2a0`](../../results/20261214T234432Z-load-c2a0/), [`578b`](../../results/20261215T001144Z-load-578b/).

Numbers: [`data/10-observer-effect.json`](data/10-observer-effect.json). Script: `src/analysis/experiments/e10_observer_effect.py`. The first 150 s of each run are excluded. CPU is each container's mean from 150 s to 720 s, from 30 s rates sampled every 10 s.

The collector received **4,539 spans a second** with tracing on and **1,055** with it reduced: 23%, as the smoke check predicted.

![API success p95 of each run in run order, and the seven containers whose CPU fell most](img/10-observer-effect.png)

**API success p95 (primary statistic), in ms:**

| Pair | On | Reduced | Change |
|---|---|---|---|
| 1 | 7.26 | 6.46 | −11.0% |
| 2 | 7.31 | 6.47 | −11.5% |
| 3 | 7.33 | 6.52 | −11.0% |
| 4 | 7.39 | 6.47 | −12.5% |
| 5 | 7.30 | 6.46 | −11.5% |
| **Mean** | **7.32** | **6.48** | **−11.5%** |

| Hypothesis | Predicted | Measured | Verdict |
|---|---|---|---|
| H1: `api` p95 change | lower by < 5% | −11.5% (95% CI −12.1% to −10.9%), p = 0.008 | **not confirmed** (larger) |
| H2: application containers' CPU | 5–20% lower, p ≤ 0.05 | 1.37 → 1.22 cores, −11.0% (CI −11.4% to −10.5%), p = 0.008 | confirmed |
| H3: `otel-collector` + `jaeger` CPU | ≥ 40% lower, p ≤ 0.05 | 0.148 → 0.070 cores, −52.9% (CI −53.9% to −51.9%), p = 0.008 | confirmed |
| H4: largest drop in cores | `frontend` | `recommendation` (−0.060); `frontend` second (−0.029) | **not confirmed** |
| H5: `frontend-proxy` span-metric rate | ≥ 95% lower | 632 → 0.03 calls/s, −99.99% (4 reduced runs, see Deviations) | confirmed |

With five runs against five, p = 0.008 is the smallest the exact permutation test can give: every reduced run was below every on run. Mann–Whitney agrees (p = 0.008). The CV of the on runs' p95 was 0.7%, against 4.2% in experiment 07.

**Secondary statistics** (no hypothesis on their size, not corrected for testing several):

| Measure | On | Reduced | Change | Permutation p |
|---|---|---|---|---|
| `api` success median | 1.51 ms | 1.39 ms | −7.6% | 0.008 |
| `page` success p95 | 2.73 ms | 3.04 ms | +11.2% | 0.17 |

**CPU by container** (the seven largest drops; all others changed by less than 0.002 cores):

| Container | On (cores) | Reduced (cores) | Change | Permutation p |
|---|---|---|---|---|
| `recommendation` | 0.167 | 0.107 | −0.060 (−36%) | 0.008 |
| `otel-collector` | 0.122 | 0.064 | −0.058 (−47%) | 0.008 |
| `frontend` | 0.383 | 0.354 | −0.029 (−8%) | 0.008 |
| `jaeger` | 0.026 | 0.006 | −0.021 (−78%) | 0.008 |
| `frontend-proxy` | 0.081 | 0.061 | −0.020 (−25%) | 0.008 |
| `product-catalog` | 0.245 | 0.226 | −0.020 (−8%) | 0.008 |
| `opensearch` | 0.105 | 0.087 | −0.018 (−17%) | 0.30 |

Every container together: 1.63 → 1.39 cores (−15%). That is about **0.07 cores per 1,000 spans a second**, across the services, the collector and Jaeger.

## 5. Analysis

**H1 was wrong: tracing sits on the request path.** I predicted that exporting spans in batches would keep tracing's cost off the latency. It didn't. With 77% of spans gone, the `api` p95 fell by 11.5% and its median by 7.6%. Every API endpoint got faster at the median, by 4% (`checkout`) to 9% (`products_list`, `currency`), and so did flag lookups (8%). A broad cost on every request fits spans being created, filled in and handed over in the request's own thread, before any batch is sent. This is an exploratory reading; the experiment doesn't separate creating spans from exporting them.

**The tail moved most where tracing cost most CPU.** Exploratory, per endpoint:
- `api_recommendations` p95 fell from 19.3 to 8.2 ms (−57%). `recommendation` is the service whose CPU fell most (−36%).
- Every other API endpoint's p95 fell by 6–15%.
- `recommendation` is the demo's Python service. One untested explanation: Python's interpreter lock makes the span exporter's background thread compete with request handling.

**H4 was wrong for the same reason.** I expected the frontend to save most because it produces the most spans. In absolute terms it was second (−0.029 cores, 8% of its CPU). `recommendation` saved twice as much, from fewer spans. The cost of a span depends on the language and SDK, not only on how many there are.

**H2 and H3 held,** with very narrow intervals:
- The services together used 11% less CPU. The pipeline (collector and Jaeger) used 53% less; it still carries metrics and logs, so it can't fall to zero.
- `opensearch`, which stores logs, also used 17% less, but its CPU varies too much between runs to be sure (p = 0.30).
- `astronomy-db` (Postgres, not instrumented) used 7.5% less (p = 0.008). Nothing in this experiment explains why.

**H5 held, which is the other side of the trade.** With tracing reduced, the span-based RED panels for `frontend-proxy` showed 0.03 calls a second instead of 632. Only `flagd` and `currency` kept full span metrics. In a real system, turning tracing down to save CPU also takes away the per-service request rates and latencies that span metrics provide.

**Page p95 went the other way, and isn't explained.** On the reduced runs it was either about 3.35 ms (runs 2, 4, 8) or about 2.55 ms (runs 6, 10). All on runs sat near 2.73 ms. Experiment 07 saw two similar levels (about 2.7 and 3.5 ms) in both of its configurations, so this looks like the page endpoints' own two states rather than an effect of tracing. With p = 0.17 it isn't a detection either way.

**What it means for a load test.**
- At load L, full tracing made this shop's API p95 about 13% slower than with tracing reduced (7.32 against 6.48 ms) and cost about a quarter of a core.
- That is larger than the smallest change experiment 07 could detect (7.5% at n = 5). A run with tracing on and a run with tracing off aren't comparable, and a change of sampling ratio between two test runs would look like a performance change.
- Every number from earlier experiments was measured with tracing on. They stay comparable with each other, but not with an untraced production system.
- The lab keeps tracing on by default: the evidence it gives is worth this cost here. Compare configurations only at the same sampling ratio.

## 6. Limitations

- **"Reduced" isn't "off".** `flagd` and `currency` trace every call whatever the parent says, so 23% of spans remain. The full cost of tracing is somewhat larger than measured.
- **The switch is the sampling flag, not the SDK.** With tracing reduced, every service still runs its OpenTelemetry SDK, creates non-recording spans and propagates context. The cost of having the SDK at all isn't measured.
- **One load level.** At L the VM is far from busy (about 1.6 of 16 cores). Near saturation, a quarter of a core could matter more.
- **One sampling ratio**, all or almost nothing. Whether the cost scales linearly with the ratio isn't measured.
- **One batch on one evening, one laptop.** The batch was unusually quiet (CV 0.7%), which made a small effect easy to see.
- Five runs per group: the percentile bootstrap tends to give intervals that are too narrow, and p = 0.008 is the floor of the permutation test.
- Per-endpoint figures, the Python explanation and the page p95 levels are exploratory.

## 7. Reproduce it yourself (lab)

Time: about 13½ minutes per run, so about 2¼ hours for ten.

```bash
make up
for i in 1 2 3 4 5; do
  uv run perflab run --require-valid --experiment observer-effect scenarios/load.ts
  uv run perflab run --require-valid --experiment observer-effect \
    -e TRACE_SAMPLE_RATIO=0 scenarios/load.ts
done
uv run python -m analysis.experiments.e10_observer_effect   # edit ON and REDUCED to your run ids
```

`--require-valid` needs a clean git tree, so commit nothing half-finished while it runs.

**Watch:**
- **"Lab: RED per service":** the span-based panels go almost blank in reduced runs, except `flagd` and `currency`.
- **"Lab: USE per container":** CPU of `recommendation`, `otel-collector` and `jaeger`.
- **Jaeger:** reduced runs still show traces, but only `flagd` and `currency` spans.

**Shape to expect:**
- Every reduced run's API p95 below every on run's, by roughly a tenth.
- The pipeline's CPU about halved; the services' about a tenth lower.

**Try changing this:**
- **Intermediate ratios:** `-e TRACE_SAMPLE_RATIO=0.1` keeps one trace in ten. Does the cost fall in proportion?
- **A heavier load:** repeat at the stress scenario's middle steps, where CPU is scarcer.

## 8. Deviations

- **Span metrics missing from run 8 (`c2a0`).** From about 250 s into the run until after it ended, Prometheus holds no span metrics, and two of the collector's three span-counter series stop. CPU and the collector's own span count are complete. The collector logged no errors exporting metrics until 23:56 UTC, just before the run ended; from then on Prometheus answered some of its metric exports with HTTP 500. The cause isn't known. H5 is therefore tested on the four other reduced runs, not all five as planned. The run's latency and CPU are unaffected and are kept.
- **The span-metric frontend panels were already blank with tracing on** in four of the five on runs (`frontend` and `quote` at 0 calls a second), as first seen in Phase 3. H5 uses `frontend-proxy`, which wasn't affected.
- **CPU is a mean of 30 s rates**, not one rate over the window as the method implied. The collector's counters changed series partway through some runs, and a single long rate double-counted them. For container CPU the two agree to within 0.01 cores.
