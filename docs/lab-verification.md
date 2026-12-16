# Lab verification

Each experiment page ends with "Reproduce it yourself (lab)". This page records whether those instructions work when someone follows them from a reset state, as the release requires.

**What was checked, for each lab:** one run of each configuration the lab's commands start (not the five or ten the experiment used), made with the lab's own command and settings after the reset protocol, with `--require-valid`. Then:
1. the run is valid (`manifest.json` → `valid: true`);
2. the lab's change really took effect (overlay, CPU limit, intervention or flag, from the manifest);
3. the lab's analysis script runs on the new run IDs (from a scratch copy with the IDs swapped, so the published data files stay as they are);
4. the result shows the shape the experiment describes. One run can't confirm or overturn a comparison of five, so this is a sanity check, not a replication.

The runs are in `results/` like any other run, with the same `--experiment` names as the labs; they're listed below so they aren't mistaken for the experiments' own runs.

## Session 1 (2026-12-16, 13:09–15:11 UTC)

Nine runs, all valid; the laptop on mains power with no heavy apps running.

| Lab | Run(s) | Change in effect | Analysis script | What it showed |
|---|---|---|---|---|
| [04 Little's Law](experiments/04-littles-law.md) | [`d463`](../results/20261216T130948Z-load-d463/manifest.json) | none (plain load) | ran | measured concurrency ÷ (λ × W) = 0.9997; 0.66% of a VU's time waiting on the shop (published: 0.9998 and 0.69%) |
| [05 Warm-up](experiments/05-warm-up.md) | [`01d2`](../results/20261216T132326Z-warmup-01d2/manifest.json) | none | ran | first-window median 1.15 × steady, p95 0.96 × steady (published: 1.14–1.20 and 0.96–1.00) |
| [06 Load generator saturation](experiments/06-load-generator-saturation.md) | [`4f1a`](../results/20261216T133504Z-k6-saturation-4f1a/manifest.json) limited, [`4628`](../results/20261216T134855Z-k6-saturation-4628/manifest.json) control | k6 at 0.25 cores in `4f1a` only | ran | at 150–240 s, k6's p95 87 ms limited against 6.9 ms unlimited; k6 ÷ Envoy mean 2.8 against 1.06 (published: 88–96 ms against 7.0 ms; 2.9–3.1 against 1.05–1.07) |
| [07 Run-to-run variance](experiments/07-run-to-run-variance.md) | [`6aa0`](../results/20261216T140239Z-load-6aa0/manifest.json) A, [`7fa1`](../results/20261216T141617Z-load-7fa1/manifest.json) B | product-catalog at 0.28 cores in `7fa1` only (overlay recorded) | needs ≥ 2 runs per group: stops with "need at least two values" | API p95 7.46 → 7.64 ms (+2.5%), `api_recommendations` p95 19.1 → 30.3 ms (+58%) (published: +7.7% mean, +3.6% to +12.4% per pair; +64.5%) |
| [08 SLO thresholds](experiments/08-slo-thresholds.md) | (no new run) | | ran | the limits applied to the runs above (the script skips the warm-up scenario): the starved-k6 run fails on errors (3.1%) and on API and flag latency; the payment-fault run passes at 0.092% errors, under the 0.1% limit; everything else passes with no warnings |
| [10 Observer effect](experiments/10-observer-effect.md) | [`6b51`](../results/20261216T142952Z-load-6b51/manifest.json) on, [`0e57`](../results/20261216T144331Z-load-0e57/manifest.json) reduced | `TRACE_SAMPLE_RATIO=0` in `0e57` only | needs ≥ 2 runs per group: stops with "need at least two values" | API p95 7.48 → 6.52 ms (−12.8%), `api_recommendations` p95 19.6 → 8.2 ms (published: −11.5% mean, −11.0% to −12.5% per pair; 19.3 → 8.2 ms) |
| [11 Fault injection](experiments/11-fault-injection.md) | [`23d3`](../results/20261216T145713Z-load-23d3/manifest.json) (`paymentFailure` 25%) | flag on at 362 s, off after k6 ended | ran | SLO gate passes; k6 over time and RED fire within 10 s, RED names `checkout` 20 s before `payment`; 16 saved traces end in `payment`'s `charge` (published: the same pattern) |
| [03 Percentile pitfalls](experiments/03-percentile-pitfalls.md) | (uses 05's runs) | | ran | reproduces the published figures from the committed runs |

**Notes:**
- Labs 07 and 10 compare groups of runs. With one run per group their scripts stop, as they should: the labs say to make five of each. The single pair's numbers were read from the runs' `report.json` instead.
- Lab 07's single pair showed +2.5% on the API p95, below the published per-pair range. One pair can't say whether that's noise; it's the reason the experiment uses five.
- Lab 08's script checks every run in `results/`, so running it now also lists these verification runs. The committed data file is the one from 2026-12-11.

## Session 2

Labs 01, 02, 09 and 12: *pending.*
