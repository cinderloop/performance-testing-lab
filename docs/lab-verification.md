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

## Session 2 (2026-12-16, 20:47–23:42 UTC)

Seven runs, all valid at the first attempt; the laptop on mains power with no heavy apps running.

| Lab | Run(s) | Change in effect | Analysis script | What it showed |
|---|---|---|---|---|
| [01 Open vs closed](experiments/01-open-vs-closed.md) | [`4b17`](../results/20261216T204704Z-degrade-open-4b17/manifest.json) open, [`0e49`](../results/20261216T210114Z-degrade-closed-0e49/manifest.json) closed | product-catalog paused 240–270 s, 0.24 cores from 390 s, limit removed at 570 s (all verified with `docker inspect`) | ran (with one run per model, the run-level comparison is skipped; the per-run figures print) | **slowdown:** request rate 1.00 and 0.99 × steady, catalogue p95 11.5 and 10.1 × steady, errors 0.3% and 0% (published: 1.00–1.01 and 0.97–1.00; 2.0–21.8 and 12.8–20.3; 0–0.2% and 0%). **Whole run to 570 s:** combined p99 4,067 ms against 85 ms (published: 3,616–4,300 against 91–176). astronomy-db restarts 8 and 2 (published 4–11 and 1–2) |
| [02 Coordinated omission](experiments/02-coordinated-omission.md) | the same pair, and [`eba1`](../results/20261216T211521Z-degrade-open-eba1/manifest.json) (stall only, open) | product-catalog paused 240–270 s | ran (02 is computed by 01's script) | requests started in the stall: 4,054 open against 778 closed (published 4,109–4,183 against 761–788); VUs peak at 680 against 138. Failed or ≥ 1 s, started 240–300 s: 5,812 against 642, above both published ranges (2,293–4,667 and 457–566). Stall-only run (open model only; the lab's closed stall-only run wasn't made): 4,089 requests started in the stall, the request rate at 0.43 × steady, VUs to 676 |
| [09 Bottleneck hunt](experiments/09-bottleneck-hunt.md) | [`99c6`](../results/20261216T212932Z-stress-99c6/manifest.json) baseline, [`5787`](../results/20261216T215653Z-stress-5787/manifest.json) database at 256 MiB | the overlay in `5787` only (astronomy-db limit 268,435,456 bytes in the manifest) | ran | the same verdicts as published: H1, H2, H4, H5, H6 hold, H3 and H7 don't (H5 reads the experiment's saved traces, so it can't differ). **Baseline:** astronomy-db the first container to restart or reach 95% of its memory limit, 39 restarts (published 35 and 38); errors 0.43%, 11.6% and 61.8% at 1.0, 1.25 and 1.5 × B (published 0.04–0.7%, 23–41%, 60–65%). **256 MiB:** no restarts, product-catalog the first to reach 95% of its memory limit; errors 0%, 0.02% and 26.6% (published 0%, 0.3–1.5%, 32–37%) |
| [12 Leak soak](experiments/12-leak-soak.md) | [`c75c`](../results/20261216T222419Z-load-c75c/manifest.json) load, [`b1ae`](../results/20261216T223755Z-soak-b1ae/manifest.json) soak | `emailMemoryLeak` at `1x` from k6's start, resolved within 0.7 s, off after k6 ended | ran | **load:** `email` at 1.27 MiB/min, 68% of its limit at most, no restart, passed, no warnings (published 1.31, 65%). **Soak:** 1.36 MiB/min until 90 MiB, reached at 33 min, 94.5% at most, never restarted, 0 errors, trend 0.98, checkout p95 +39% over the last 10 minutes (published 1.45, about 30 min, 98.3%, no restart, 0 errors, 0.99, +36%). Straight after the soak, 64.1 MiB of `email` was in swap (published 64.3 MiB) |

**Notes:**
- Lab 01's single pair has nothing to compare against within the run, so the script prints each measure per run and skips the permutation tests; the numbers above are those per-run values. Three were just outside the published ranges: the closed run's catalogue p95 in the slowdown (10.1 × steady, against 12.8–20.3), the open run's errors in the slowdown (0.30%, against at most 0.23%), and the closed run's combined p99 to 570 s (85 ms, against 91–176).
- Lab 02: the open run's failed-or-slow count during and after the stall (5,812) was higher than in any published run, and so was the closed run's (642). The ratio between the models was 9.1×, a little above the published 4.3–8.5×: the closed model recorded a ninth of the bad requests here, against a seventh in the experiment. It again recorded about a fifth of the stall's requests (0.19).
- Lab 09's baseline run started failing earlier than either published one (its first errors at 330 s, at 0.75 × B, against 510 s and 660 s), but at 0.04% it stayed under the 0.1% line until 1.0 × B. At 1.25 × B it failed less than either (11.6%, against 23% and 41%). The 256 MiB run also failed less than both published ones, at 1.25 × B (0.02%, against 0.3% and 1.5%) and at 1.5 × B (26.6%, against 32% and 37%). With the database at 256 MiB, success p95 at 1.25 × B was 282 ms (published 1.1 and 3.0 s); it reached seconds on the way to 1.5 × B (1.4 s) and at 1.5 × B (5.1 s). The lab's "requests slow to seconds at 1.25 × B" is a step later in this run.
- Lab 12's soak repeated the published surprise: memory levelled off just under the limit and went to swap instead of the container restarting. Straight after it, the cgroup counted 4,745 times `email` hit its limit and no OOM kills (the experiment's readings are in [`12-evidence/`](experiments/data/12-evidence/email-cgroup-after-soak.txt)).
- One run per configuration again: these confirm the labs work and give results of the published shape, not a replication.

## Summary

Every lab's commands ran from a reset state with one run per configuration, every run was valid, and every change took effect. Every analysis script ran on the new run IDs, except 07's and 10's, which by design stop with one run per group (03 and 08 need no new runs). All twelve labs showed the shape their experiments describe. The differences worth knowing before trying them are in the notes above: lab 07's single pair came out small (+2.5%), lab 02's counts of bad requests were higher than published, a few of lab 01's figures fell just outside the published ranges, and lab 09's runs failed less at 1.25 × B (and the 256 MiB one at 1.5 × B) than the published ones.
