# 10: Observer effect

- Status: **pre-registered**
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

*Pending.*

## 5. Analysis

*Pending.*

## 6. Limitations

*Pending.*

## 7. Reproduce it yourself (lab)

*Pending.*

## 8. Deviations

None yet.
