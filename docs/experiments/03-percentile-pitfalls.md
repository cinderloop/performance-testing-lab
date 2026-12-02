# 03: Percentile pitfalls

- Status: **pre-registered**
- Pre-registered: 2026-12-02, before computing any of the comparisons below. The runs exist already: the five warm-up runs (experiment 05) are five identical 10-minute runs at L, and the spike baseline is from Phase 2. Experiment 05 looked only at their whole-run 10 s-window p95 and median series. Request counts per endpoint were checked to choose the hypotheses' groups. No per-endpoint percentile was compared across runs.

## 1. Question

Percentiles don't average. How wrong do common shortcuts get on real runs from this lab?
- Averaging per-run p95s instead of computing p95 from all runs' raw data.
- Averaging per-endpoint p95s into one "overall p95".
- Averaging p95 over time windows, which is what a dashboard or a downsampled time series does.

## 2. Hypothesis and expected outcome

A percentile is a property of a whole distribution. Averaging percentiles of parts gives a number that isn't the percentile of anything. How far off it is depends on how different the parts are, and on how many samples each has.

Per run, after the 150 s warm-up, endpoints range from about 1,000 requests (`api_checkout`) to about 30,000 (`api_recommendations`, `api_ads`, `api_cart_get`, `api_product`).

- **H1. Across runs, high volume.** For endpoints with more than 10,000 requests per run, the mean of the five per-run p95s is within **2%** of the pooled p95, and the mean of per-run p99s within **5%** of the pooled p99.
- **H2. Across runs, low volume.** For `api_checkout` (about 1,000 per run), the gap is larger: more than **5%** for p99, and per-run p99 has a coefficient of variation at least **3×** that of a high-volume endpoint's p95.
- **H3. Across endpoints.** The unweighted mean of the per-endpoint success p95s differs from the overall success p95 by **more than 30%**. The overall p95 is dominated by the high-volume endpoints, and a mean of endpoint p95s gives the 1,000-request checkout as much weight as the 30,000-request ads endpoint.
- **H4. Across time windows.** For a stationary run (the warm-up runs after 150 s), the mean of 10 s-window p95s is within **5%** of the run's pooled p95. For a non-stationary run, the spike baseline [`spike-4907`](../../results/20261201T153458Z-spike-4907/) over its whole timeline, they differ by **more than 2×**. A 1-minute event dominates the pooled tail but is diluted among about 75 normal windows in the mean of window p95s.

## 3. Method

- **Runs:**
  - the five warm-up runs [`613a`](../../results/20261202T153214Z-warmup-613a/), [`d594`](../../results/20261202T154355Z-warmup-d594/), [`cb0f`](../../results/20261202T155533Z-warmup-cb0f/), [`bf1f`](../../results/20261202T160708Z-warmup-bf1f/), [`4023`](../../results/20261202T161843Z-warmup-4023/);
  - for H4, also `spike-4907`.
- **Data:** successful requests only, from each run's `samples.csv.gz`.
- **Warm-up excluded:** the first 150 s, except for the spike run in H4, where the whole timeline is the point.
- **Computations:** `pooled_percentile` and `mean_of_percentiles` from `src/analysis/inference.py` (both unit-tested on hand-computed values). Percentile definition: linear interpolation, type 7.
- **Script:** `src/analysis/experiments/e03_percentiles.py`.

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
