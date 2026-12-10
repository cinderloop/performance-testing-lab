# 06: Load generator saturation

- Status: **pre-registered**
- Pre-registered: 2026-12-11, before any run of `k6/experiments/k6-saturation.ts`.

## 1. Question

At what point does k6 itself stop being a trustworthy instrument? What does a saturated load generator look like in its own output, compared with what the server measured?

## 2. Hypothesis and expected outcome

On this laptop k6 has never been short of CPU: it uses about 0.15 cores at normal load (L = 0.4 × B), so roughly 0.4 at B, out of 16. To find its limit inside the range the shop can handle, k6's container gets **0.25 cores** and the load ramps from 0.25 × B to 1.0 × B (742 to 2,966 sessions/min). The control is the same ramp with k6 unlimited.

A k6 short of CPU makes requests and responses wait inside k6. Its timings then include its own queue, and it reports a slow server that isn't slow.

- **H1. k6 reaches its limit at 0.4–0.7 × B.** That's the planned rate at the first of three consecutive 10 s windows in which k6's container averages at least 95% of its limit (0.2375 cores).
- **H2. k6's latency and the server's part ways.**
  - In limited runs, the ratio of k6's mean success duration to Envoy's mean server-span duration, per 10 s window, rises above **1.5×** its starting value and stays there for three consecutive windows. The starting value is the mean over 150–240 s.
  - Envoy's own mean, at that point, is within 50% of the control's at the same planned rate. So it's k6 that changed, not the shop.
- **H3. The load falls short.** In limited runs sessions are dropped, and fewer sessions complete than in the control by the end of the ramp, by **at least 5%**. The shop's 5xx error rate stays below 1% up to the divergence point.
- **H4. The control shows none of it.** Unlimited k6 never diverges (by H2's definition) and drops no sessions. Errors are allowed here: near B the database's memory limit starts to bite (0.4% at 1.0 × B in the stress baseline).

Each hypothesis is confirmed only if it holds in **all three** runs of the configuration it names.

**What should come out of it:** a rule for spotting a starved load generator from `k6-resources.csv` and k6's own output.

## 3. Method

- **Scenario:** `k6/experiments/k6-saturation.ts`, an open model: 2 min ramp from 0 to 0.25 × B, then 10 min linear ramp to 1.0 × B. VUs are pre-allocated (989), with up to twice that allowed.
- **Runs:** 6, alternating limited (`--k6-cpus 0.25`, [ADR 0012](../decisions/0012-overlays-and-interventions.md)) and control, three of each, each after the reset protocol with `--require-valid`. This looks for a threshold rather than comparing means at one load, so it uses 3 + 3 instead of [ADR 0007](../decisions/0007-statistics-unit.md)'s 5 + 5. No p-values: with 3 against 3, the smallest possible is 0.1.
- **Warm-up excluded:** the first 150 s.
- **Per 10 s window:**
  - k6: success mean and p95, error rate, sessions started and dropped;
  - k6's container CPU (`k6-resources.csv`, 1 s samples), and its share of throttled CFS periods;
  - Envoy: mean and approximate (bucketed) p95 of its server spans, from the span metrics in Prometheus.
- **Why means for H2:** Envoy's p95 is only known to within a histogram bucket (2, 4, 6, 8, 10, 50 ms …). Its mean is exact. p95s are reported too.
- **Monitoring check:** Prometheus's CPU during each run, after what happened in [experiment 07](07-run-to-run-variance.md#5-analysis).
- **Script:** `src/analysis/experiments/e06_k6_saturation.py`.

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
