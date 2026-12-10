# 07: Run-to-run variance

- Status: **pre-registered**
- Pre-registered: 2026-12-02, before any measured run of either configuration. One unmeasured calibration run chose configuration B's CPU level; its data isn't used here.

## 1. Question

How much do identical load-test runs on this laptop differ? Given that, what's the smallest real change a 5-against-5 comparison can detect? Does a real, modest change (configuration B) get detected?

## 2. Hypothesis and expected outcome

Each run is one sample ([ADR 0007](../decisions/0007-statistics-unit.md)). The variation between runs comes from the laptop and the stack (scheduling, GC timing, background activity), not from the number of requests. So it doesn't shrink with longer runs the way per-request noise would.

**Configurations:**
- **A** is the load baseline (`scenarios/load.ts`).
- **B** is the same with product-catalog limited to **0.28** cores (`demo/experiments/catalog-cpu-mild.yaml`, [ADR 0012](../decisions/0012-overlays-and-interventions.md)). The calibration run showed that level adding a modest, real slowdown to catalogue-backed calls (unmeasured run, not committed). At normal load product-catalog uses about 0.18 cores. At 0.28 it was CFS-throttled in 10–13% of periods, and compared with the run's 0.6-core step the `api` group's success p95 rose about 22% (7.2 → 8.8 ms) and p99 about 96% (28 → 55 ms), with no errors. One calibration run is noisy, so the size of B's effect is itself uncertain; that's part of what this experiment measures.

**Primary statistic:** per run, the success p95 of the `api` endpoint group, after the 150 s warm-up. Secondary statistics: overall success median and p95, and per-endpoint p95 for the catalogue-backed endpoints.

- **H1. Variance.** Across the 5 A runs, the CV of the primary statistic is **2–6%**. That's consistent with the warm-up runs' steady p95 of 6.84–7.09 ms (CV about 1.4% for the overall p95) and with experiment 03's per-endpoint CVs of 3–4% for API endpoints. Page-document p95 varies more (CV ≥ 8%).
- **H2. Minimum detectable difference.** With n = 5 per configuration, 5% two-sided and 80% power, the MDD for the primary statistic is **4–11%** of A's mean (1.77 × SD, normal approximation, `minimum_detectable_difference`).
- **H3. Detection.** B's primary statistic is higher than A's, by **10–30%**. The 95% bootstrap interval of B − A excludes 0, and the exact permutation test gives **p ≤ 0.05**. If the groups separate completely, p = 2/252 ≈ 0.008, the smallest possible.
- **H4. Pooling gives a false sense of precision.** If the requests were treated as independent (a naive bootstrap over requests pooled across runs), the 95% interval for A's p95 is **at least 3× narrower** than the run-level interval. This is why ADR 0007 forbids it.

## 3. Method

- **Scenario:** `scenarios/load.ts` (2 min ramp to L, 10 min steady), unchanged.
- **Runs:** 10, interleaved A B A B A B A B A B, each after the reset protocol, with `--require-valid` and `--experiment run-to-run-variance`. B adds `--overlay demo/experiments/catalog-cpu-mild.yaml`.
- **Warm-up excluded:** the first 150 s (experiment 05); `report.json` computes `by_group` after it.
- **Statistics:** `compare()` in `src/analysis/inference.py`:
  - mean difference;
  - a percentile bootstrap over runs with 10,000 resamples;
  - an exact permutation test over all 252 relabellings;
  - exact Mann–Whitney U.

  Also the MDD from A's SD and, for H4, a naive request-level bootstrap.
- **Script:** `src/analysis/experiments/e07_variance.py`.

## 4. Results

*Pending.*

## 5. Analysis

*Pending.*

## 6. Limitations

*Pending.*

## 7. Reproduce it yourself (lab)

*Pending.*

## 8. Deviations

- **The first B run was discarded and repeated** (`20261210T122544Z-load-5405`). The runner crashed after the load finished, while writing `manifest.json`: it couldn't record an overlay given as a relative path. Without a manifest the run isn't evidence. It was discarded for that reason alone, before any A/B comparison was computed, although its overall steady p95 (7.2 ms) had been seen in the log. The remaining runs continue the A B order with the fixed runner; the fix only changes how the overlay's path is recorded.
