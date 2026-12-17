# 08: SLO-based thresholds

- Status: **done**: example SLOs fail a run, limits near this laptop's baseline warn
- Not pre-registered: it sets limits rather than testing a hypothesis, and needed no new runs. The limits were proposed from the data below and agreed on 2026-12-11.

## 1. Question

What should make a test run fail? And what can a single run tell you, given how much identical runs differ?

## 2. Approach

Two levels ([ADR 0013](../decisions/0013-slo-thresholds.md)):
- **Fail:** example SLOs, chosen from what shoppers would accept, without looking at the measured latency.
- **Warn:** about 25% above the baseline mean, so it means "slower than usual on this laptop".

## 3. Method

- **Baseline:** 11 valid runs at normal load with the plain lab configuration: one load run from Phase 2, the five warm-up runs (experiment 05) and the five A runs (experiment 07). The first 150 s of each are excluded.
- **Check:** the limits are applied to every other valid run in the repo of the smoke, load, stress, spike, soak, degrade (01/02) and k6-saturation (06) scenarios, after the same exclusion.
- **Script:** `src/analysis/experiments/e08_thresholds.py`. Numbers: [`data/08-slo-thresholds.json`](data/08-slo-thresholds.json).

## 4. Results

**Success p95 across the 11 baseline runs, and the limits:**

| What | Mean | Worst run | CV | Warn above | Fail above | Fail limit ÷ mean |
|---|---|---|---|---|---|---|
| Pages | 3.13 ms | 3.60 ms | 13.0% | 3.9 ms | 300 ms | 96× |
| API calls | 7.40 ms | 8.03 ms | 3.6% | 9.3 ms | 200 ms | 27× |
| Feature flags | 0.68 ms | 0.73 ms | 3.2% | 0.9 ms | 100 ms | 147× |
| Checkout | 13.85 ms | 14.59 ms | 3.2% | 17.4 ms | 1000 ms | 72× |

No baseline run had a failed request, and none reaches a warning limit.

**What the limits say about the other runs:**

| Runs | Verdict |
|---|---|
| Both smoke runs, the soak | pass, no warnings |
| Experiment 07's five slowed-down (B) runs | pass, **no warnings** |
| Both stress and both spike runs | fail: errors (and page or API latency in the stress runs) |
| Experiments 01/02, all ten runs | fail: errors |
| Experiment 06, k6 starved (3) | fail: errors, API and flag latency |
| Experiment 06, control (3) | two pass; one fails on errors (0.103%), during its ramp to the breakpoint |

The stress, spike, 01/02 and 06 scenarios don't set these limits in k6. This only shows what they would have said.

## 5. Analysis

**The error limit does most of the work.** Every run that fails at all fails on errors. In these runs the error limit was broken while successful-request latency stayed within its SLOs, so the latency SLOs alone would have passed most of them. That shows which limit is more sensitive at these settings, not which degraded first: latency did rise in the overloaded runs.

**0.1% instead of 1% matters.** The five closed-model runs of experiment 01 had 0.2–0.3% errors. The old 1% limit would have passed all of them, in spite of a 30-second outage in each.

**A latency SLO says little when the system is far from it.** The API limit is 27 times the usual p95, so the shop could get many times slower and still pass. That's correct behaviour: users wouldn't notice. It's also why the warning level exists.

**Neither level catches a small change.** Experiment 07's 7.7% slowdown passes silently in all five runs. That's a deliberate trade: limits tight enough to catch it would also raise false alarms. Small changes need an interleaved comparison of several runs.

## 6. Limitations

- The SLOs are examples. A real team would get them from users and the business.
- The warning limits come from 11 runs over two weeks on one laptop, and they were chosen knowing that those runs wouldn't trigger them. The real false-alarm rate is unknown.
- k6 applies its limits to the whole run, including the warm-up. This page excludes the first 150 s, so a run close to a limit could get a different verdict.

## 7. Reproduce it yourself (lab)

Time: under a minute, with no load.

```bash
uv run python -m analysis.experiments.e08_thresholds
```

To set warning limits for **your** machine:
1. Run `uv run perflab run --require-valid scenarios/load.ts` at least five times, about 13½ minutes each.
2. Put those run ids in `BASELINE` in the script and run it.
3. Copy the `mean_plus_25pct_ms` values into `WARN_P95_MS` in `src/analysis/criteria.py`, and update the table in `docs/thresholds.md` (a test checks that they match).

**Try changing this:** lower the API warning limit to 7.6 ms and see which runs it flags: how many slowed-down runs, and how many ordinary ones?

## 8. Deviations

None in the method.

- **Corrections, 2026-12-18** (after an external review of the article that uses these results): "an overload shows up as failures before it shows up as slowness" read a threshold result as an order of events; it now says which limit was more sensitive. No figure changed.
