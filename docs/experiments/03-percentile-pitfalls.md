# 03: Percentile pitfalls

- Status: **done**
- Pre-registered: 2026-12-02 (commit `c0176f3`), before computing any of the comparisons below. The runs exist already: the five warm-up runs (experiment 05) are five identical 10-minute runs at L, and the spike baseline is from Phase 2. Experiment 05 looked only at their whole-run 10 s-window p95 and median series. Request counts per endpoint were checked to choose the hypotheses' groups. No per-endpoint percentile was compared across runs.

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

Numbers: [`data/03-percentile-pitfalls.json`](data/03-percentile-pitfalls.json). Script: `src/analysis/experiments/e03_percentiles.py`. Successful requests only, with the first 150 s excluded.

![Gap between averaged and pooled percentiles by endpoint volume; the spike run's pooled p95 vs the mean of window p95s](img/03-percentile-pitfalls.png)

**Across runs:** for each endpoint, the mean of the five per-run percentiles against the percentile of all five runs pooled.

| Endpoint | requests/run | pooled p95 (ms) | mean-of-runs gap | CV of per-run p95 | pooled p99 (ms) | mean-of-runs gap | CV of per-run p99 |
|---|---|---|---|---|---|---|---|
| `api_recommendations` | 28,617 | 18.97 | +0.23% | 7.1% | 77.74 | -0.04% | 1.8% |
| `api_ads` | 23,409 | 2.31 | -0.12% | 3.8% | 3.75 | +0.49% | 4.9% |
| `api_cart_get` | 22,154 | 2.63 | -0.17% | 3.1% | 4.33 | +0.38% | 4.2% |
| `api_product` | 21,716 | 2.92 | +0.10% | 3.0% | 4.50 | -0.01% | 3.7% |
| `api_products_list` | 12,448 | 2.19 | -0.15% | 3.9% | 4.11 | +0.09% | 1.4% |
| `api_currency` | 8,895 | 1.75 | -0.33% | 4.0% | 3.11 | -0.29% | 3.7% |
| `flags_resolve_all` | 8,895 | 0.67 | -0.04% | 0.6% | 0.96 | -0.40% | 4.2% |
| `page_home` | 6,224 | 3.38 | -2.44% | 11.5% | 4.08 | -1.26% | 5.5% |
| `api_cart_add` | 3,450 | 3.89 | -0.03% | 3.1% | 5.48 | +0.04% | 5.4% |
| `api_shipping` | 3,450 | 4.67 | +0.30% | 4.1% | 6.41 | -1.44% | 5.0% |
| `page_product` | 2,671 | 3.62 | -2.44% | 12.4% | 4.32 | -3.49% | 10.4% |
| `api_checkout` | 913 | 13.63 | +0.19% | 2.1% | 17.17 | -2.04% | 6.2% |

**Across endpoints:**
- The overall success p95 (all five runs pooled) is **6.98 ms**.
- The unweighted mean of the 12 endpoint p95s is **5.05 ms**, which is **−27.7%** below it.

**Across time windows:**
- **Stationary runs:** the mean of 10 s-window p95s against each run's pooled p95 differs by -0.19%, +0.06%, -0.26%, -0.09%, -0.22%.
- **The spike baseline,** whole timeline (74 windows):
  - The pooled success p95 is **18.1 ms**.
  - The mean of the window p95s is **26.5 ms**, which is 1.46× the pooled value.
  - The median window's p95 is 7.1 ms. Two windows are above 100 ms (980 and about 340 ms).

## 5. Analysis

**H1 confirmed: with large, similar runs, averaging per-run percentiles introduced little error.**
- For every endpoint with more than 10,000 requests per run, the mean of per-run p95s is within 0.33% of the pooled p95, and p99 within 0.5%.
- Five identical runs at steady load are close enough to one distribution that the shortcut works. It's still the wrong method ([ADR 0007](../decisions/0007-statistics-unit.md)), but here it isn't the one that hurts.

**H2 not confirmed: the run-to-run noise is in the page documents, not in the low-volume endpoint.**
- `api_checkout`'s p99 gap is −2.0% (predicted > 5%). Its per-run p99 CV, 6.2%, is about twice a high-volume endpoint's p95 CV, not three times.
- The large ones are `page_home` and `page_product`: per-run p95 varies by **11–12%** between identical runs, and their averaged percentiles are off by 2.4–3.5%.
- Server-side rendering in Node.js varies more from run to run than the Go and C# APIs do. Sample size matters less than I assumed at a few thousand requests per run.
- That's the useful lesson for experiment 07: **comparisons of page latency need more runs** than comparisons of API latency.

**H3 just short (−27.7% against a predicted 30%), but the mechanism is the one predicted, and instructive.**
- The overall p95 isn't "typical" of any endpoint. It's pulled up by `api_recommendations`, which is both the busiest endpoint (23% of requests) and one of the slowest (p95 19 ms, p99 78 ms).
- Averaging endpoint p95s gives the 1 ms flag call the same weight as recommendations, and lands 28% lower.
- Neither number answers "how slow is the shop?". Report percentiles per endpoint, or the overall from pooled data, and say which.

**H4: stationary runs as predicted, the non-stationary run the other way round, so either direction is possible.**
- With stationary load, the mean of 10 s-window p95s is within 0.3% of the pooled p95.
- In the spike run I predicted the pooled p95 would be more than 2× the mean of the window p95s. Instead, the mean of the windows is **1.46× higher**.
- The spike's very slow requests are under 5% of the whole run's successes, so the pooled p95 barely reaches them: 18 ms.
- The mean of window p95s gives each 10 s window equal weight, so two windows at 980 and 340 ms add about 18 ms to it.
- Neither number describes the run. The median window is at 7 ms, and the worst minute was at hundreds of milliseconds.
- **A single percentile over a non-stationary run describes no regime that happened.** Report per phase (as `report.json` → `by_phase` does), and never average window percentiles from a dashboard into a "run p95".

**Summary of what to do:**
- Pool raw data for distributions.
- Report per endpoint and per phase.
- If you need an overall percentile, pool the raw data or merge compatible histograms. Percentiles of parts can't generally be combined into it, not even with a weighted average.
- Never average percentiles of parts that differ: endpoints, phases, or windows under changing load.

## 6. Limitations

- Five runs of one configuration at one load level. Runs that differ more (other days, other load) make the across-runs gap larger.
- Successes only; failures were essentially absent in these runs.
- Two pre-registered thresholds (H2's 5% and 3×, H3's 30%) were missed, and they're reported as missed. H3's mechanism held, short of the guessed threshold. H2's didn't: the noise came from the kind of endpoint, not from its sample size.

## 7. Reproduce it yourself (lab)

Time: none beyond experiment 05's runs; the script takes about a minute.

```bash
uv run python -m analysis.experiments.e03_percentiles
```

To use your own runs, edit `RUNS` and `SPIKE` at the top of the script. Any five runs of the same scenario work, plus one run with a spike or step in load.

**Watch:**
- On "Lab: k6 load test" during a spike run, compare "Success latency p50 / p95 / p99" over the whole range with the same panel zoomed to the spike minute.
- A "Mean" legend calculation on a p95 series (Grafana offers it; the lab dashboards show Max and Last) is exactly the wrong average this experiment measures.

**Shape to expect:**
- At steady load, every way of averaging agrees within a percent or so.
- As soon as the parts differ (endpoints with different speeds, a run with a spike), the averages part ways, in either direction.

**Try changing this:**
- Compute the mean of window p95s with **1 s** windows instead of 10 s on the spike run. It changes again, because the number depends on an arbitrary choice: that's the sign it isn't a property of the system.
- Pool two runs at *different* load levels and compare with each run's own p95. The pooled value describes neither.

## 8. Deviations

None in the method.

- **Corrections, 2026-12-18** (after an external review of the article that uses these results): the summary advised weighting percentiles by request count when combining them, which still doesn't give the combined percentile; it now says to pool raw data or merge histograms. H1's heading said "harmless" and now says "introduced little error". No figure changed.
