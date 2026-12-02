# 05: Warm-up

- Status: **pre-registered**
- Pre-registered: 2026-12-02, before any run of `k6/experiments/warmup.ts`.

## 1. Question

After the reset protocol, how long does the shop take to reach steady-state latency at normal load? Which window should every later result exclude?

## 2. Hypothesis and expected outcome

The reset recreates every app-tier container. They start cold:
- **JIT-compiled runtimes:** the ad service (Java), fraud-detection (Kotlin), cart (.NET), the frontend (Node.js);
- **empty connection pools and caches:** Postgres, Valkey, gRPC channels.

The reset's 30 s settle and its health gate send a few requests, so some of this is warm before k6 starts, but not at load.

- **H1.** Success p95 is highest in the first 10 s windows and settles within **30–90 s**. The MSER truncation point of the 10 s-window p95 series is **at most 90 s** in each run.
- **H2.** The first 10 s window's success p95 is **1.5–4×** the steady median of window p95s. The median is affected much less, because warm-up shows in the tail first.
- **H3.** Page documents (server-side rendering in Node.js) take longest to settle; flag evaluations (flagd, Go) settle fastest.
- **H4.** No failures attributable to warm-up: the error rate in the first minute is 0%, as in the steady state.

**The warm-up window** is the largest MSER truncation point across the runs, rounded up to the next 30 s. If H1 holds, that's 30, 60 or 90 s.

## 3. Method

- **Scenario:** `k6/experiments/warmup.ts`, an open model at L = 1186 sessions/min **from the first second** (no ramp) for 600 s. The VU pool is fully pre-allocated, because creating VUs mid-run drops sessions (experiment 04), which would mimic a warm-up effect.
- **Repeats:** 5 runs, each after the reset protocol, with `--require-valid`. The laptop conditions are as for baselines.
- **Statistic per run:**
  - the success-only p95 in each 10 s window, by request start time from t0 (60 windows);
  - the same for the median, and per endpoint group (page, api, flags).
- **Warm-up per run:** `mser()` from `src/analysis/inference.py` on the 60-window p95 series, with truncation capped at half the run (300 s).
  - Cross-check: the first window from which a rolling 3-window (30 s) p95 stays within ±25% of the steady median for the rest of the run.
  - MSER is the decision rule; the cross-check is reported beside it.
- **Steady median:** the median of window p95s over 300–600 s.
- **Warm-up excluded:** none. This experiment defines it.
- **Script:** `src/analysis/experiments/e05_warm_up.py`, writing `docs/experiments/data/05-warm-up.json` and the chart.
- **Afterwards:** the chosen window becomes `WARMUP_S` in the analysis. `report.json` and `manifest.json` record it, excluding it from steady-state statistics in every later result.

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
