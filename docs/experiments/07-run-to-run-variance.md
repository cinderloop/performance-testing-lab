# 07: Run-to-run variance

- Status: **done**: a 7.7% slowdown was detected, barely; the lab's own monitoring caused most of the variance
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

Ten valid runs, interleaved, each after the reset protocol. No request failed and no session was dropped in any of them.
- **A (baseline):** [`5611`](../../results/20261210T121209Z-load-5611/), [`c698`](../../results/20261210T125335Z-load-c698/), [`b272`](../../results/20261210T132049Z-load-b272/), [`21b6`](../../results/20261210T134801Z-load-21b6/), [`db19`](../../results/20261210T141522Z-load-db19/).
- **B (catalogue at 0.28 cores):** [`f758`](../../results/20261210T123956Z-load-f758/), [`45f2`](../../results/20261210T130713Z-load-45f2/), [`b0eb`](../../results/20261210T133424Z-load-b0eb/), [`f1a3`](../../results/20261210T140143Z-load-f1a3/), [`70f4`](../../results/20261210T142900Z-load-70f4/).

Numbers: [`data/07-run-to-run-variance.json`](data/07-run-to-run-variance.json). Script: `src/analysis/experiments/e07_variance.py`. The first 150 s of each run are excluded.

![API success p95 of each run in run order, and the 95% interval for A's p95 with runs or requests as the unit](img/07-run-to-run-variance.png)

**API success p95 (primary statistic), in ms:**

| Pair | A | B | B − A |
|---|---|---|---|
| 1 | 7.23 | 7.75 | +7.1% |
| 2 | 7.34 | 7.94 | +8.3% |
| 3 | 7.35 | 7.86 | +6.9% |
| 4 | 7.44 | 7.70 | +3.6% |
| 5 | 8.03 | 9.02 | +12.4% |
| **Mean** | **7.48** | **8.05** | **+7.7%** |

| Hypothesis | Predicted | Measured | Verdict |
|---|---|---|---|
| H1: CV of A's API p95 | 2–6% | 4.2% | confirmed, but see section 5 |
| H1: CV of A's page p95 | ≥ 8% | 11.7% | confirmed |
| H2: MDD, n = 5 | 4–11% | 7.5% (0.56 ms) | confirmed |
| H3: size of B's slowdown | 10–30% | 7.7% | **not confirmed** (smaller) |
| H3: bootstrap CI excludes 0 | yes | +0.13 to +1.14 ms | confirmed |
| H3: permutation p | ≤ 0.05 | 0.048 | confirmed, barely |
| H4: naive interval narrower | ≥ 3× | 9.3× | confirmed |

The method also asks for Mann–Whitney: p = 0.095, which on its own wouldn't count as a detection.

**Secondary statistics** (no hypothesis on them, and not corrected for testing several):

| Measure | A | B | Change | Permutation p |
|---|---|---|---|---|
| Overall success median | 1.51 ms | 1.52 ms | +0.7% | 0.67 |
| Overall success p95 | 7.17 ms | 7.56 ms | +5.4% | 0.17 |
| `api_product` p95 | 3.07 ms | 3.71 ms | +20.8% | 0.016 |
| `api_products_list` p95 | 2.31 ms | 3.01 ms | +29.9% | 0.024 |
| `api_recommendations` p95 | 20.5 ms | 33.8 ms | +64.5% | 0.008 |
| `api_checkout` p95 | 13.9 ms | 15.9 ms | +13.7% | 0.008 |
| `api` group p99 (exploratory) | 27.7 ms | 43.8 ms | +58.4% | 0.008 |

In B, product-catalog was throttled in 10–11% of CFS periods in every run, as in calibration.

## 5. Analysis

**The largest source of variation was the lab's own monitoring.** This is a post-hoc finding; the pre-registered results above keep all ten runs.
- About 6 minutes into run 9, A's p95 rose from about 7.6 to 8.2 ms and stayed up. Run 10, a B run, was slow from its start. Even feature-flag calls, which have nothing to do with the catalogue, had medians 3–4% higher than in runs 1–8.
- Prometheus's CPU use rose at the same time: under 0.03 cores on average in runs 1–8, then 0.61 in run 9 and 0.89 in run 10.
- Straight after the batch, with no load running, it was still using about one core. It had reached its 200 MiB container memory limit. Its Go heap was about 171 MB against a 189 MB `GOMEMLIMIT`, which covers all of Go's runtime memory, not only the heap. The CPU use is consistent with heavy garbage collection under memory pressure; GC activity wasn't measured directly.
- The reset protocol doesn't restart Prometheus, so its memory use builds up from run to run.
- The timing is strong evidence, not proof: nobody has repeated the runs with the limit raised. From 2026-12-11 the lab gives Prometheus 512 MB ([ADR 0011 amendment](../decisions/0011-observability.md#amendment-2026-12-11-prometheus-gets-512-mb)).

Without the last pair (exploratory, 4 runs against 4):

| | All 10 runs | Runs 1–8 |
|---|---|---|
| CV of A's API p95 | 4.2% | 1.1% |
| MDD, n = 5 | 7.5% | 2.0% |
| B − A | +7.7% | +6.4% |
| 95% bootstrap CI of B − A | +1.8% to +15.2% | +4.9% to +8.0% |
| Permutation p | 0.048 | 0.029 (the smallest possible with 4 against 4) |

- **H1 and H2 landed in their predicted ranges for the wrong reason.** I expected ordinary scheduling and GC noise of 2–6%. The ordinary noise was about 1%, and one fault supplied the rest.
- **The estimate of B's effect barely moved** (7.7% against 6.4%), because interleaving put one disturbed run in each configuration. If the same fault had struck at the same point in a design that ran all five A runs first, both disturbed runs would have been B's, and the fault would have counted as part of B's slowdown.
- **Every validity check passed.** Power, thermal state, sleep, heavy apps and the reset were all fine. The checks watch the laptop, not the monitoring stack.

**H3: the slowdown is real but smaller than one calibration run suggested** (7.7% against 22%). B was slower in all five pairs, but the pre-registered test ignores pairing, and the slow ninth run (an A) lies above four of the five B runs. With an MDD of 7.5%, this was a 7.7% effect measured by a test that finds 7.5% effects about 80% of the time.

*Exploratory cross-check, added 2026-12-18:* the pre-registered test treats the ten runs as exchangeable, which pairing and the monitoring drift make questionable. An exact paired sign-flip permutation test (five pairs, B slower in all five) gives p = 2/32 = 0.0625, the smallest it can give with five pairs, so it can't confirm the result at 5% either.

**The choice of statistic changed how clearly the slowdown showed.** The same change was +7.7% on the group's p95 (p = 0.048), +64.5% on the p95 of recommendations (p = 0.008), and invisible in the overall median (+0.7%, p = 0.67). The group's p95 blends endpoints with very different speeds (A's p95 runs from 1.8 ms for currency to 20.5 ms for recommendations), which hides most of the effect on any one of them.

**H4: pooling requests gives false precision.** Treating 790,826 requests as independent puts A's p95 between 7.46 and 7.51 ms. It's 9.3 times narrower than the run-level interval because it ignores the variation that requests from one run share. Requests in one run share that run's conditions, so more of them don't average those conditions away.

**Page p95 varies for another reason, not explained here.** Runs 1–8 sit either near 2.7 ms or near 3.5 ms, with nothing between, in both configurations.

**What to take from it:**
- Measure your own run-to-run noise before comparing anything. Here, a change smaller than about 7% on this statistic could easily be missed.
- Interleave the configurations, and plot the results in run order. A table of means would have hidden the fault.
- Monitor the monitoring. It shares the machine with what you're measuring.

## 6. Limitations

- **One batch, one afternoon.** Variation between days, or after a Docker restart, isn't measured and is probably larger.
- **Two of the ten runs were disturbed** by the monitoring. The 8-run figures are exploratory: those runs were dropped after seeing the data.
- A CV from five runs is imprecise, and the MDD inherits that. It also uses the normal approximation, which is about 20% optimistic at n = 5.
- The percentile bootstrap with five runs per group tends to be too narrow.
- Server-side figures (10 s samples) come from the same Prometheus that was misbehaving.
- One load level, one kind of change, one laptop.

## 7. Reproduce it yourself (lab)

Time: about 13½ minutes per run, so about 2¼ hours for ten.

```bash
make up
for i in 1 2 3 4 5; do
  uv run perflab run --require-valid --experiment run-to-run-variance scenarios/load.ts
  uv run perflab run --require-valid --experiment run-to-run-variance \
    --overlay demo/experiments/catalog-cpu-mild.yaml scenarios/load.ts
done
uv run python -m analysis.experiments.e07_variance   # edit A, B and DISTURBED to your run ids
```

`--require-valid` needs a clean git tree, so commit nothing half-finished while it runs.

**Watch:**
- **"Lab: USE":** product-catalog's CPU throttling in the B runs, and **Prometheus's own CPU**. If it climbs towards a full core, it has hit its memory limit.
- **"Lab: k6 load test":** success p95. You shouldn't be able to tell A from B by eye.

**Shape to expect:**
- Undisturbed runs of the same configuration agree within a few percent, B a little above A.
- The request-level interval is many times narrower than the spread of the runs.

**Try changing this:**
- **Compare A with A:** split five more baseline runs into two groups. Any "difference" you find is your noise floor.
- Run all five A runs first, then all five B runs. Anything that drifts over time now looks like an effect of B.

## 8. Deviations

- **Corrections, 2026-12-18** (after an external review of the article that uses these results): the Prometheus garbage-collection wording, the interleaving counterfactual and "the choice of statistic mattered more than the number of runs" are softened to what the evidence shows; the argument that no A run falls inside the request-level interval is replaced; a paired cross-check is added, labelled exploratory. No figure changed.
- **The first B run was discarded and repeated** (`20261210T122544Z-load-5405`). The runner crashed after the load finished, while writing `manifest.json`: it couldn't record an overlay given as a relative path. Without a manifest the run isn't evidence. It was discarded for that reason alone, before any A/B comparison was computed, although its overall steady p95 (7.2 ms) had been seen in the log. The remaining runs continue the A B order with the fixed runner; the fix only changes how the overlay's path is recorded.
- **The run 9 and 10 disturbance was found after seeing the results.** It isn't grounds for discarding valid runs, so the pre-registered analysis keeps all ten. Everything that leaves them out is labelled exploratory.
- **Added after seeing the results, also exploratory:** the per-pair differences, the `api` group's p99, and Prometheus's CPU use.
