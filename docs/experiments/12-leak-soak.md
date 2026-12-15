# 12: A soak test catching a leak

- Status: **pre-registered**
- Pre-registered: 2026-12-15, before any of the runs below. Predictions come from reading the flag's code in the pinned demo (3.1.0), the baseline soak ([`7fc7`](../../results/20261201T154911Z-soak-7fc7/notes.md)) and the load runs of [experiment 10](10-observer-effect.md). The leak's rate wasn't measured beforehand.

## 1. Question

A memory leak grows slowly. What does an hour-long soak test show about it that a 12-minute load test doesn't, and how do memory and latency look on the USE dashboard while it grows?

## 2. Hypothesis and expected outcome

**The leak.** With `emailMemoryLeak` on, the email service (Ruby) stops clearing its test mailer, so it keeps every confirmation email it has sent. The variant multiplies each email's size with padding. **`1x` adds no padding**: the service simply keeps every real email, the plainest kind of leak.
- At load L there are about 2 checkouts, so 2 emails, a second.
- `email` has a 100 MiB memory limit and uses about 52 MiB at L without the leak. In the baseline soak, its memory changed by under 10% over the hour.
- Checkout calls the email service and **ignores its errors**: a failed email is logged, and the order still succeeds. So shoppers shouldn't notice the leak until `email` is so slow that checkout waits for it.

Each email held in memory is the rendered confirmation (the template alone is 1.9 KB) plus Ruby's mail objects and headers. **My estimate is 5–25 KB an email, so 0.6–3 MiB a minute.**

**Runs**, both with the flag at `1x` from the moment k6 starts:
- **Short:** `scenarios/load.ts`, 2-minute ramp, 10 minutes at L.
- **Soak:** `scenarios/soak.ts`, 2-minute ramp, 60 minutes at L.

**Predictions:**
- **H1. The leak is visible in both, as a straight line.** `email` memory rises roughly linearly from the start of load, at **0.6–3 MiB a minute**, with similar slopes in both runs (within a factor of 1.5).
- **H2. The short test misses it.** In the load run, `email` stays below 90% of its limit and doesn't restart. The run passes its SLO thresholds, and none of the "slower than usual" warnings in `perflab report` fire. On the USE dashboard, the leak is a rising line that is easy to read as warm-up.
- **H3. The soak test hits the limit.** In the soak run, `email` reaches its memory limit and restarts at least once, the first time **20–60 minutes** after load starts. After each restart its memory starts again from about 50 MiB: a sawtooth.
- **H4. The soak's own verdict still passes.** Errors stay under the 0.1% SLO, because checkout doesn't fail when email does. The soak trend (success p95 of all requests over the last 10 minutes against the first 10) stays under the 1.2 that counts as degraded, because only about 1 request in 160 is a checkout.
- **H5. Checkout gets slower.** As `email`'s heap grows, Ruby's garbage collector has more to do and each email call takes longer. The `api_checkout` success p95 over the last 10 minutes of the soak's steady phase is **at least 20% higher** than over the first 10. Restarts may break this up: the p95 resets with the memory.

## 3. Method

- **Runs:** one of each, after the reset protocol, with `--require-valid`, `--experiment leak-soak` and `--intervene 0:flag:emailMemoryLeak:1x` ([ADR 0012 amendment](../decisions/0012-overlays-and-interventions.md#amendment-2026-12-15-feature-flags-as-interventions)). The runner turns the flag off when k6 ends; the next reset restores all flags.
- **References:** the baseline soak [`7fc7`](../../results/20261201T154911Z-soak-7fc7/notes.md) (its memory series are in its notes; Prometheus no longer holds them) and the five tracing-on load runs of experiment 10.
- **Memory:** `email`'s `container_memory_usage_total_bytes` and `container_memory_percent_ratio` (the "Lab: USE per container" panels) at 10 s; the slope is a least-squares line over the steady phase, or up to the first restart.
- **Latency:** per-endpoint success p95 from k6's raw data, in 10 s buckets and over the first and last 10 minutes of the steady phase; the soak trend as `perflab report` computes it.
- **One run each.** The question is what each kind of test shows, not how large the effect is.
- **Not measured:** other variants (`10x` and up fill the 100 MiB much faster), other loads, or a leak in a service on the request path.
- **Script:** `src/analysis/experiments/e12_leak_soak.py`.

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
