# 05: Warm-up

- Status: **done**: the warm-up window is **150 s**
- Pre-registered: 2026-12-02 (commit `801a8a1`), before any run of `k6/experiments/warmup.ts`.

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

Five valid runs, each after the reset protocol. Numbers: [`data/05-warm-up.json`](data/05-warm-up.json). Script: `src/analysis/experiments/e05_warm_up.py`.

![Success p95 and median per 10 s window, relative to each run's steady value](img/05-warm-up.png)

| Run | MSER on p95 (decision rule) | MSER on median | first window p95 / steady | first window median / steady | steady p95 | errors, first minute |
|---|---|---|---|---|---|---|
| [613a](../../results/20261202T153214Z-warmup-613a/) | 140 s | 130 s | 1.00 | 1.20 | 6.84 ms | 0% |
| [d594](../../results/20261202T154355Z-warmup-d594/) | 40 s | 70 s | 0.96 | 1.14 | 6.96 ms | 0% |
| [cb0f](../../results/20261202T155533Z-warmup-cb0f/) | 0 s | 160 s | 0.98 | 1.18 | 7.01 ms | 0% |
| [bf1f](../../results/20261202T160708Z-warmup-bf1f/) | 120 s | 120 s | 0.99 | 1.20 | 7.05 ms | 0% |
| [4023](../../results/20261202T161843Z-warmup-4023/) | 30 s | 190 s | 0.98 | 1.15 | 7.09 ms | 0% |

- **Decision rule:** the largest MSER point on p95 is 140 s, which rounds up to a **150 s** warm-up window.
- **Rolling check:** the rolling 30 s p95 cross-check is inside ±25% of steady from the first window in all five runs.
- **Median across runs:** averaged over the five runs, the normalised median is 1.17, 1.21, 1.11, 1.09 and 1.06 in the first five windows. It stays within 3% of steady from **110 s**.
- **By endpoint group,** the first-window p95 ratio to steady is:
  - page documents 1.06–1.40;
  - flags 1.00–1.11;
  - API 0.95–0.99.

  Per-group MSER points scatter from 0 to 290 s, because per-group windows hold few requests.
- **Errors:** none, in any window of any run.

## 5. Analysis

**There is a warm-up, but it's in the median, not the tail, and it's small.**
- In every run the success median starts **14–20% above** steady and decays smoothly over about two minutes. The curves overlap closely, so the effect is reproducible, not noise.
- p95 shows no such transient. Its first window is at the steady value (0.96–1.00), and its run-to-run noise (±5%) is larger than any warm-up signal.

**H2 was wrong in both direction and size.**
- I predicted a 1.5–4× p95 spike with the median "affected much less". The opposite happened.
- A plausible reading: warm-up makes *every* request slightly slower, through JIT tiers not yet optimised and connection pools still growing. That moves the bulk of the distribution, the median.
- The tail at about 7 ms is set by causes that are present from the first second: catalogue database queries, GC pauses, scheduling on a shared laptop.
- The reset protocol also does part of the warming. Its 30 s settle and health gate have already exercised every service before k6 starts, so the big cold-start effects (class loading, first connections) are over.

**H1 partly held.**
- Latency was settled within 90 s in the median sense in only some runs. The decision rule's MSER points (0–140 s) exceed 90 s in two of five.
- That's because MSER on a series with almost no transient partly fits noise, which is a known weakness of truncation rules when there's little bias to remove.
- The median-based figures (70–190 s per run, 110 s averaged) agree with a window of about 2 to 2½ minutes, so 150 s is consistent with the effect that is actually there.

**H3:** page documents (Next.js server rendering) showed the largest first-window rise (up to 1.4×), as predicted. API calls, not flag evaluations, were the least affected.

**H4 held:** no failures during warm-up.

**What 150 s changes in practice:**
- Excluding the window barely moves p95 at normal load. It removes a bias of up to 20% in early medians.
- It matters most for short runs and for comparisons of medians.
- The soak criterion's first 10-minute window now starts at 150 s instead of 120 s. Recomputed for the Phase 2 soak baseline, the ratio is 0.984 against 0.985, so it's still stable.

**Applied from now on:**
- `analysis.warmup.WARMUP_S = 150`. Every new `report.json` computes its steady-state statistics (`overall`, `by_group`, `by_endpoint`, `by_journey`) from requests sent at 150 s or later.
- It records the exclusion in `warmup_excluded`, and keeps `overall_including_warmup` alongside.
- `manifest.json` states the window.
- Per-phase figures and the recovery and breakpoint criteria keep every request: they define their own time ranges, and the recovery baseline (second half of `baseline`) already starts after 150 s.

## 6. Limitations

- One load level (L). At higher load the warm-up may be longer or larger; scenarios that ramp past L reach it after 150 s anyway.
- The window is relative to k6's start *after this reset protocol*. A colder start (fresh `make up`, images just pulled) would take longer and isn't covered.
- MSER was applied to 10 s windows directly rather than batch means of 5 (MSER-5). With 60 windows per run, batching would leave 12 points, too few to place a cut finer than 50 s.
- Five runs; the decision rule takes the maximum, so a sixth run could only raise the window.

## 7. Reproduce it yourself (lab)

Time: about 12 minutes per run (reset plus 10 minutes), so about an hour for five.

```bash
make up
for i in 1 2 3 4 5; do uv run perflab run --require-valid experiments/warmup.ts; done
uv run python -m analysis.experiments.e05_warm_up <run id> <run id> ...
```

**Watch:** this is one effect the dashboards **can't** show. A 20% shift in a 3 ms median sits inside one bucket of k6's OTLP histogram (0–5 ms), so the "Success latency p50" panel stays flat. The script's chart is the place to look.

**Shape to expect:**
- The median per 10 s window starts 10–25% high and decays over about 2 minutes, the same in every run.
- p95 stays within its noise from the start.

**Why:** warm-up touches every request a little (JIT, pools, caches), so it moves the middle of the distribution. The tail at this load is made of other things.

**Try changing this:**
- Skip the reset's warming: `perflab run --skip-reset` right after `make down && make up`. Expected (untested here): a much larger, longer transient, visible in p95 too. Such runs are marked invalid, which is fine for this comparison.
- Run at 2 × L (edit `warmup.ts`). Expect the same shape, possibly a longer settle.

## 8. Deviations

None. The decision rule was applied as pre-registered; the median-based figures are reported beside it, not used instead.
