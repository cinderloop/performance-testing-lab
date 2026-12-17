# 01: Open vs closed workload models

- Status: **done**: the closed model under-reports the stall's damage, but the 0.24-core slowdown didn't produce the predicted collapse
- Pre-registered: 2026-12-02, before any measured run of `k6/experiments/degrade-open.ts` or `degrade-closed.ts`. Two unmeasured calibration runs (open model) chose the CPU level; their data isn't used as results here.

## 1. Question

When a service slows down, does the load test see it? Same shop, same normal load, same slowdown: what does a **closed** model report, compared with an **open** model?
- **Closed:** a fixed number of VUs, each waiting for its response before doing anything else.
- **Open:** sessions arrive at a fixed rate, as independent shoppers do.

## 2. Hypothesis and expected outcome

**Calibration** (two unmeasured open-model runs at L, product-catalog's CPU limit stepped down every 2 minutes):
- product-catalog uses about 0.18 cores at L.
- At **0.28** cores nothing broke (API p95 +22%).
- At **0.24** cores the shop fell off a cliff:
  1. Throttled queries held their Postgres connections longer.
  2. `astronomy-db` went past its 80 MiB limit and restarted up to 9 times a minute (the Phase 2 failure mode).
  3. 47% of requests failed, catalogue 500s.

  The restart loop outlasted the CPU limit.

There's no "slower but healthy" range in between. Experiment 04 also showed that a VU spends 99% of its time in think time at L, so a closed model's load barely changes until latency approaches seconds. The slowdown is therefore set **at the cliff, 0.24 cores**, where the two models should differ most.

In a closed model, a slower system receives less traffic: each VU waits, so the load generator backs off exactly when it should keep pressing. An open model keeps arriving at the same rate ([ADR 0010](../decisions/0010-open-and-closed-models.md)).

During the `slowdown` phase (390–570 s), compared with each model's own `steady` phase (after the 150 s warm-up):

- **H1. Offered load.**
  - **Closed:** the session start rate falls by **at least 10%**, and the request rate with it.
  - **Open:** the session start rate stays within **±2%** of L (1186/min). Drops are possible only if the 1,000-VU pool fills.
- **H2. The open model goes over the cliff, the closed model doesn't.**
  - **Open:** the error rate in `slowdown` is **above 10%**, with `astronomy-db` restarting.
  - **Closed:** the error rate stays **below 2%**, and it reports a slowdown (catalogue API success p95 several times its steady value) but no collapse.
- **H3. Concurrency.**
  - **Open:** active VUs rise well above the steady ~140, by Little's Law.
  - **Closed:** VUs stay at 138 by construction.
- **H4. What the summary says.** On each run's whole-run figures (`report.json` → `overall`, after warm-up), the closed model's error rate is **lower** and its p95 **closer to steady** than the open model's. A closed-model test would pass a system that fails real users.

The run-level comparison uses one value per run per measure (the slowdown/steady ratio of session start rate; the error rate in `slowdown`), 5 runs per model, with the methods of [ADR 0007](../decisions/0007-statistics-unit.md).

## 3. Method

- **Scripts:**
  - `k6/experiments/degrade-open.ts`: ramping-arrival-rate at L from t = 0, with 1,000 VUs pre-allocated, so any drop means a full pool and not VU creation (experiment 04).
  - `degrade-closed.ts`: constant-vus, **138 VUs**, the concurrency experiment 04 measured at L.
- **Timeline** (`degrade-timeline.ts`). The runner applies interventions with `--intervene` ([ADR 0012](../decisions/0012-overlays-and-interventions.md)) at these offsets from k6's start:

  | Phase | Seconds | Intervention |
  |---|---|---|
  | steady | 0–240 | none (the first 150 s are warm-up) |
  | stall | 240–270 | `docker pause product-catalog` at 240 s, `unpause` at 270 s ([experiment 02](02-coordinated-omission.md)) |
  | recovery_1 | 270–390 | none |
  | slowdown | 390–570 | `docker update --cpus 0.24 product-catalog` at 390 s |
  | recovery_2 | 570–750 | CPU limit removed at 570 s (it wasn't: see [Deviations](#8-deviations)) |

  The stall comes first because the slowdown's database restart loop can outlast it.
- **Repeats:** 5 runs per model, interleaved (open, closed, open, …), each after the reset protocol, with `--require-valid`.
- **Per run, per phase:**
  - the session start rate (iteration end − duration) and request rate;
  - success p95 per endpoint and overall, and the error rate;
  - active VUs and dropped sessions;
  - `astronomy-db` restarts.
- **Script:** `src/analysis/experiments/e01_open_vs_closed.py` (both experiments).

## 4. Results

Ten valid runs, interleaved, each after the reset protocol:
- **Open:** [`3c6d`](../../results/20261202T211546Z-degrade-open-3c6d/), [`e51e`](../../results/20261202T214409Z-degrade-open-e51e/), [`0130`](../../results/20261202T221233Z-degrade-open-0130/), [`e19a`](../../results/20261202T224052Z-degrade-open-e19a/), [`1642`](../../results/20261202T230914Z-degrade-open-1642/).
- **Closed:** [`0456`](../../results/20261202T212957Z-degrade-closed-0456/), [`e3d1`](../../results/20261202T215821Z-degrade-closed-e3d1/), [`f3f4`](../../results/20261202T222643Z-degrade-closed-f3f4/), [`2404`](../../results/20261202T225507Z-degrade-closed-2404/), [`b47d`](../../results/20261202T232324Z-degrade-closed-b47d/).

Numbers: [`data/01-open-vs-closed.json`](data/01-open-vs-closed.json). Script: `src/analysis/experiments/e01_open_vs_closed.py`. Requests and sessions are assigned to a phase by start time. `steady` is 150–240 s.

**The 0.24-core limit was still on after 570 s** in every run, because `docker update --cpus 0` didn't remove it ([Deviations](#8-deviations)). The `slowdown` phase (390–570 s), which all four hypotheses use, ran as planned. 570–750 s is reported as "limit still on", not as recovery. Whole-run figures are also given up to 570 s, where every run has the planned steady, stall and slowdown.

![Requests started, error rate, success p95 and active VUs per 10 s, mean of 5 runs per model](img/01-open-vs-closed.png)

Mean of 5 runs per model. CI: 95% bootstrap interval of the open − closed difference. p: exact permutation test (with 5 runs against 5, the smallest possible p is 0.008).

| Measure | Open | Closed | CI of difference | p |
|---|---|---|---|---|
| Session start rate, slowdown / steady | 1.000 | 0.987 | −0.000 to +0.026 | 0.13 |
| Request rate, slowdown / steady | 1.003 | 0.989 | +0.005 to +0.026 | 0.04 |
| Error rate in slowdown | 0.08% | 0.00% | 0 to 0.17 pts | 0.44 |
| Catalogue API success p95, slowdown / steady | 11.0× | 16.2× | −11.6 to +1.3 | 0.23 |
| Mean active VUs in slowdown | 138.0 | 138.0 | −1.4 to +1.4 | 1.00 |
| Error rate in `recovery_1` (270–390 s) | 4.46% | 0.25% | +2.0 to +6.4 pts | 0.008 |
| astronomy-db restarts per run | 6.2 (4–11) | 1.4 (1–2) | +2.8 to +7.2 | 0.008 |
| **Whole run (150–750 s)** error rate | 1.89% | 0.26% | +1.1 to +2.2 pts | 0.008 |
| Whole run success p95 | 21.5 ms | 18.6 ms | −8.0 to +16.2 | 0.77 |
| Whole run combined p99 | 1,318 ms | 102 ms | +1,027 to +1,403 | 0.008 |
| **To 570 s (150–570 s)** error rate | 2.61% | 0.38% | +1.5 to +2.9 pts | 0.008 |
| To 570 s success p95 | 14.4 ms | 13.1 ms | −2.3 to +4.6 | 0.52 |
| To 570 s combined p99 | 4,009 ms | 113 ms | +3,650 to +4,120 | 0.008 |

- **Steady phase:** session start rate 1,186/min in every open run, 1,172–1,211/min in the closed runs; catalogue API success p95 2.8–4.5 ms.
- **Slowdown:** catalogue API success p95 rose to 6–78 ms (2–22× steady), with **no failures in either model** apart from 0.2% in two open runs.
- **astronomy-db** restarted in every run, always in the minute after the stall began (first seen at the 300 s scrape). Three open runs had later ones too: `3c6d` and `e51e` one each (first seen at the 420 s scrape), and `0130` five at 660–780 s, while the limit was still on (1.3% errors there).
- **No sessions dropped** in any run.

## 5. Analysis

**The slowdown didn't do what calibration said it would, so H1–H3 weren't tested as intended.**
- At 0.24 cores product-catalog got 2–22× slower, but nothing failed and nobody waited long. Its p95 went from about 3 ms to tens of milliseconds.
- A VU spends 1–5 s in think time between requests (experiment 04: 99% of its time at L), so tens of milliseconds more per request barely changes how often a closed-model VU sends one.
- **H1 not confirmed:** the closed model's session start rate fell 1.3% (predicted at least 10%). The open model held at 1.000 as predicted. The request-rate gap (1.1 points) is statistically clear, and in the predicted direction, but small.
- **H2 not confirmed:** the open model's error rate in the slowdown was 0.08%, not above 10%. The closed model's was 0%, and its catalogue p95 rose 16×, which matches the "reports a slowdown but no collapse" half of H2.
- **H3 not confirmed:** active VUs stayed at about 138 in the open model as well. Little's Law says they rise only when the time per session rises. A session lasts about 7 s (138 VUs ÷ 19.8 sessions/s), nearly all of it think time, and the slower requests didn't lengthen it measurably.
- **Why there was no collapse is unexplained.** Calibration run 2 went from no limit straight to 0.24 cores at 150 s and failed 43% of requests within 30–60 s. Here the same limit, applied at 390 s, didn't.

  The one systematic difference is that these runs had the stall first, and astronomy-db had already restarted 1–6 times by 390 s. A freshly restarted database may have had more memory headroom, but that's a guess, not tested here. Either way, calibration from a single run wasn't enough to place the "cliff".

**The comparison the experiment exists for still came out clearly, from the stall rather than the slowdown.**
- During and after the 30 s stall, the open model kept sending users into the broken shop. Its error rate in the two minutes after the stall was 4.5%, against 0.25% for the closed model.
- The open model's load also restarted the database 6 times per run on average, against 1.4 times in the closed model, and the difference is in every pair of runs.
- **H4 confirmed** on both the whole run and the planned window to 570 s:
  - The closed model's error rate is 7× lower (0.26% against 1.89%).
  - Its combined p99 is about 13× lower (102 ms against 1,318 ms).
  - Its success p95 shows no clear difference (p = 0.77), because successes alone hide the stall in both models.

  A pass/fail threshold on the closed model's summary, such as "errors below 1%", would pass a shop that failed 1.9% of what the open model's users tried.

**What to take from it:**
- A closed model protects the system it measures: when the system stalls, the load stalls too. Experiment 02 quantifies this for the stall itself.
- Under a *mild* slowdown, the two models agree. The difference shows when the system stops responding, which is the case a load test most needs to see.
- Use an open model when the question is "what will users experience?" ([ADR 0010](../decisions/0010-open-and-closed-models.md)).

## 6. Limitations

- The slowdown didn't reach the predicted regime, so H1–H3 are "not confirmed", not "refuted": they remain untested for a slowdown severe enough to push latency to seconds.
- The CPU limit stayed on from 570 s to the end of each run ([Deviations](#8-deviations)). Whole-run figures include 6 minutes under the limit instead of 3; the 150–570 s figures, which don't, lead to the same conclusions.
- astronomy-db restarts are counted from Prometheus, read at one-minute steps, so "first seen at 300 s" means "between 240 and 300 s".
- One shop, one load level, one kind of slowdown (CPU on one service). The closed model used 138 VUs, the concurrency measured at L, so both models started from the same load.
- **The monitoring may have disturbed the last runs** (found 2026-12-10, while analysing [experiment 07](07-run-to-run-variance.md)). In the last four runs (`e19a`, `2404`, `1642`, `b47d`: two per model) the conditions snapshots show the Docker VM using 1.5–2.7 cores, before and after the load, against 0.4–0.8 in the earlier ones; `f3f4`, the run before them, shows it only at the end. Experiment 07 traced the same pattern to Prometheus reaching its memory limit. Prometheus no longer holds this batch's data, so here that's likely but not confirmed. Both models were affected about equally.
- Five runs per model; the permutation test can't go below p = 0.008.

## 7. Reproduce it yourself (lab)

Time: about 14 minutes per run (reset plus 12½ minutes of load), so about 2⅓ hours for ten.

```bash
make up
iv="--intervene 240:pause:product-catalog --intervene 270:unpause:product-catalog --intervene 390:cpus:product-catalog:0.24 --intervene 570:cpus:product-catalog:0"
for i in 1 2 3 4 5; do
  uv run perflab run --require-valid --experiment open-vs-closed $iv experiments/degrade-open.ts
  uv run perflab run --require-valid --experiment open-vs-closed $iv experiments/degrade-closed.ts
done
uv run python -m analysis.experiments.e01_open_vs_closed   # edit OPEN and CLOSED to your run ids
```

With the fixed runner (ADR 0012 amendment) the limit is really removed at 570 s, so your `recovery_2` is a recovery. Expect the last three minutes to differ from the chart above.

**Watch:**
- **"Lab: k6 load test":** the request rate stays flat in the open model and dips during the stall in the closed one. Active VUs jump to about 680 in the open model only.
- **"Lab: RED":** catalogue error rate during the stall.
- **"Lab: USE":** "Container restarts": astronomy-db in the minute after the stall.

**Shape to expect:**
- **Stall:** the open model's request rate drops to a third or half of normal and then overshoots as the backlog clears. The closed model's drops almost to zero.
- **Slowdown:** latency rises in both, the rates hardly move, and nothing fails.

**Try changing this:**
- Lower the slowdown to 0.20 or 0.18 cores. Expected (untested here): the collapse from calibration, and the gap H1–H3 predicted.
- Remove the stall (`--intervene` lines 1–2) and keep the slowdown, to test whether the earlier database restarts are what protected the slowdown phase.

## 8. Deviations

- **The CPU limit wasn't removed at 570 s.** `docker update --cpus 0` exits 0 and changes nothing on Docker 29.8.2: it reads 0 as "no value given".
  - The runner recorded the intervention as successful, so every run is marked valid, but product-catalog stayed at 0.24 cores until the next reset.
  - Found after the batch, from `docker inspect` (`NanoCpus=240000000`).
  - **Decision** (with the user, before writing these results): keep the runs. `slowdown` and everything before it ran as planned. 570–750 s is reported as "limit still on", and whole-run figures are also given to 570 s.
  - The runner is fixed: 0 is sent as Docker's CPU count, and every intervention is checked with `docker inspect` ([ADR 0012 amendment](../decisions/0012-overlays-and-interventions.md#amendment-2026-12-03---cpus-0-doesnt-remove-a-limit)).
- **The same bug affected the two calibration runs.** Their final `cpus 0` clean-up didn't remove the limit either. That's why "the restart loop outlasted the CPU limit" in section 2 is wrong: the limit never ended. The calibration's 0.24-core figures themselves are unaffected.
- **Corrections, 2026-12-10:** section 5 gave a session length of 50 s (it's about 7 s) and 1–11 database restarts by 390 s (it was 1–6), and section 4 missed two later restarts. No measured figure or conclusion changed.
- **Corrections, 2026-12-18** (after an external review of the article that uses these results): "no different (p = 0.77)" became "no clear difference": a non-significant test doesn't show the two are equal. No figure or conclusion changed.
- **Measures added after seeing the results, labelled exploratory:** astronomy-db restarts per run, and the error rate in `recovery_1`. Both are in the method's per-phase list, but no hypothesis was registered on them.
