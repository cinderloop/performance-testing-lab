# 02: Coordinated omission

- Status: **done**: the closed model recorded a fifth of the stall's requests and a seventh of the bad ones
- Pre-registered: 2026-12-02, before any measured run. It uses the `stall` phase of the same runs as [experiment 01](01-open-vs-closed.md).

## 1. Question

When the system stalls completely for 30 s, how much of the stall does each workload model *record*? How wrong are the latency percentiles of a closed model as a result?

## 2. Hypothesis and expected outcome

A closed-model VU that's waiting on a stalled request sends nothing else. The requests it *would* have sent during the stall are never made, so their bad experience is never measured: the load generator coordinates with the system it's measuring (Gil Tene's "coordinated omission"). An open model keeps starting sessions on schedule, so each one that meets the stall is measured.

During the 30 s `docker pause` of product-catalog (240–270 s):

- **H1. Recorded exposure.** The number of requests *started* during the stall is at least **3× higher in the open model**. The closed model's 138 VUs mostly stop at their first catalogue-backed call; the open model starts about 600 new sessions.
- **H2. Percentiles.** Over the stall plus the following 30 s (240–300 s), the open model's combined (success + failure) p99 is **at least 2× the closed model's**. In the closed model, most stalled VUs record one long request each.
- **H3. Whole-run view.** Over the whole run, the closed model's combined p99 is **lower** than the open model's, and its error rate is lower. Someone reading only the closed summary would underestimate what users experienced.
- **H4. No load-generator artefact.** The open model drops **no** sessions (1,000 pre-allocated VUs against a predicted peak of about 140 + 19.8/s × 37 s ≈ 870). So every difference comes from the model, not from k6 running out of VUs (experiment 04).
- **H5. Failure mode.** Catalogue-backed requests started during the stall end as failures (the 10 s k6 timeout, error code 1050, or a 5xx from the frontend's own deadline), not as slow successes. That's why the combined percentile is the honest one here.

Run-level comparison, as in experiment 01: one value per run (requests started during the stall; combined p99 over 240–300 s), 5 runs per model ([ADR 0007](../decisions/0007-statistics-unit.md)).

## 3. Method

As [experiment 01](01-open-vs-closed.md): same runs, same scripts, the `stall` phase (`docker pause product-catalog` at 240 s, `docker unpause` at 270 s). The stall comes before the slowdown, while the shop is healthy.
- **Warm-up:** the stall starts after the 150 s window.
- **Requests are assigned to the stall by start time** (end − duration).
- **Script:** `src/analysis/experiments/e01_open_vs_closed.py`, which computes both experiments.

## 4. Results

The same ten runs as [experiment 01](01-open-vs-closed.md#4-results), the `stall` phase (240–270 s). The stall ran as planned in every run: the pause and unpause were applied 0.03–0.12 s before their planned offsets from t0 (interventions are timed from the container start, which precedes t0). The CPU-limit problem in experiment 01 started at 570 s, so it doesn't affect anything here.

Numbers: [`data/01-open-vs-closed.json`](data/01-open-vs-closed.json) (both experiments). Script: `src/analysis/experiments/e01_open_vs_closed.py`. The chart is [experiment 01's](img/01-open-vs-closed.png): the red band is the stall.

| Measure | Open | Closed | CI of difference | p |
|---|---|---|---|---|
| Requests started during the stall | 4,152 | 774 | +3,352 to +3,404 | 0.008 |
| Peak active VUs during the stall | 680 | 138 | +539 to +545 | 0.008 |
| Combined p99, requests started 240–300 s | 10,001 ms | 10,001 ms | +0.01 to +0.33 | 0.19 |
| Whole-run combined p99 (150–750 s) | 1,318 ms | 102 ms | +1,027 to +1,403 | 0.008 |
| Whole-run error rate | 1.89% | 0.26% | +1.1 to +2.2 pts | 0.008 |
| Dropped sessions | 0 | 0 | | |
| *Exploratory:* failed or ≥ 1 s, started 240–300 s | 3,707 | 530 | +2,278 to +4,016 | 0.008 |
| *Exploratory:* combined p90, started 240–300 s | 1,445 ms | 15 ms | +1,187 to +1,671 | 0.008 |

How the requests started during the stall ended (sum of 5 runs per model):

| Outcome | Open | Closed |
|---|---|---|
| Success under 1 s | 13,194 (64%) | 1,810 (47%) |
| Success taking 1 s or more | 44 (0.2%) | 224 (5.8%) |
| Failure: k6's 10 s timeout (status 0, error 1050) | 4,532 (22%) | 1,411 (36%) |
| Failure: HTTP 500 from the frontend (error 1500) | 2,991 (14%) | 423 (11%) |

- **Open model:** the failures were the catalogue calls (`api_products_list`, `api_product`) and the calls that depend on the catalogue (`api_recommendations`, then `api_cart_get` and `api_checkout`). The successes during the stall were the calls that don't touch it, at their normal speed: success p95 2.8–3.1 ms.
- **Closed model:** success p95 *within the stall* was 5.6–9.2 s. Those are VUs that waited through the pause and got their answer when product-catalog came back.

## 5. Analysis

**H1 confirmed: the open model recorded 5.4× as many requests during the stall (predicted at least 3×).**
- The closed model's 138 VUs each got stuck on their first catalogue-backed call and sent nothing else until it ended.- The open model kept starting sessions, about 590 in 30 s, and each one ran into the stall.

**H2 not confirmed, because the measure hit a ceiling.**
- In both models more than 1% of the requests started in 240–300 s hit k6's 10 s timeout, so both p99s are the timeout itself: 10,001 ms against 10,001 ms.
- The pre-registered statistic can't tell the models apart once both have at least 1% timeouts. I didn't foresee that.
- The exploratory measures show the gap H2 was after:
  - **p90:** 1,445 ms against 15 ms.
  - **Requests that failed or took over a second:** 7× as many in the open model.

  They weren't registered, so they're shown as exploratory, not as a confirmation.

**H3 confirmed.** Over the whole run, the closed model's combined p99 is 13× lower (102 ms against 1,318 ms), and its error rate 7× lower. Up to 570 s, which leaves out the period when the CPU limit was stuck on, the gap is even wider: 113 ms against 4,009 ms.

**H4 confirmed.** No session was dropped. Active VUs peaked at 676–685, below the 1,000 pre-allocated and below the predicted ≈ 870, since sessions that hit failures end sooner than ones that wait. So the differences come from the model, not from k6 running out of VUs.

**H5 mostly confirmed.**
- In the open model, 99% of the requests that met the stall and didn't succeed quickly ended as failures, not slow successes: 7,523 failures against 44 slow successes.
- In the closed model, 11% of them were slow successes: VUs that waited for the unpause within the timeout.
- Either way, a success-only percentile ignores most of the stall. That's why the combined percentile, or the error rate, is the honest one here.

**Coordinated omission, in numbers.** For the same 30 s outage:
- the closed model recorded 530 bad requests and the open model 3,707;
- the closed model's whole-run p99 stayed around 100 ms.

The closed test didn't measure better. It measured less, because its virtual users waited politely instead of arriving as real users do. Tools that "correct" for this (HdrHistogram's expected-interval correction, for instance) fill in the missing samples after the fact. An open model avoids the omission between sessions, because new sessions start on schedule whatever happens to earlier ones. It doesn't remove it inside a session, where each request still waits for the one before, and it relies on the load generator delivering its arrivals on time, which experiments 04 and 06 show isn't guaranteed.

## 6. Limitations

- **H2's statistic was saturated** by the 10 s timeout. With a longer timeout, or a shorter stall, the p99s would differ. The registered test couldn't show it.
- **One stall length (30 s) on one service.** A stall shorter than the think time (1–5 s) would hit few closed-model VUs at all, and the omission would be even more complete.
- **The stall comes after warm-up but on a reset system.** astronomy-db restarted in the minute after every stall, more often under the open model (see [experiment 01](01-open-vs-closed.md#5-analysis)). Some of the open model's extra failures after 270 s are that knock-on effect, not the stall itself. The stall-window figures (240–270 s) don't include it.
- **The monitoring may have disturbed the last four runs** (two per model), as [experiment 01](01-open-vs-closed.md#6-limitations) explains.
- **Five runs per model,** so p can't go below 0.008.

## 7. Reproduce it yourself (lab)

The runs are experiment 01's: see [its section 7](01-open-vs-closed.md#7-reproduce-it-yourself-lab). The script computes both experiments. A stall-only version needs just the first two interventions:

```bash
iv="--intervene 240:pause:product-catalog --intervene 270:unpause:product-catalog"
uv run perflab run --require-valid --experiment stall $iv experiments/degrade-open.ts
uv run perflab run --require-valid --experiment stall $iv experiments/degrade-closed.ts
```

**Watch:**
- **"Lab: k6 load test":** "Requests per second" during the stall. The closed run falls almost to zero, while the open run keeps going and overshoots afterwards.
- **"Active VUs":** flat at 138 in the closed run; a spike to about 680 in the open run.
- **"Lab: RED" → error rate:** large in both runs, but over about 5× more requests in the open run.

**Shape to expect:**
- **Closed:** a gap in the request rate and a handful of very slow successes.
- **Open:** thousands of failures, a pile-up of VUs, and a burst when the service comes back.

**Try changing this:**
- Stall for 5 s instead of 30 (`--intervene 240:pause:… --intervene 245:unpause:…`). Expected (untested here): the closed model records almost nothing wrong.
- Raise k6's request timeout from the lab's 10 s to 30 s (`perflab run -e TIMEOUT_MS=30000 …`, [ADR 0008](../decisions/0008-request-timeouts.md)) and look at the 240–300 s combined p99 again. Expected (untested here): H2's measure is no longer saturated.

## 8. Deviations

- **H2's measure was saturated** at the 10 s timeout in both models. It's reported as not confirmed. The p90 and the count of failed-or-slow requests are added as exploratory measures, chosen after seeing the results.
- **Corrections, 2026-12-18** (after an external review of the article that uses these results): "an open model doesn't need correcting, because it never stops sending" overstated it, and is replaced in section 5. No figure or conclusion changed.
- **The CPU limit in experiment 01 wasn't removed at 570 s** (experiment 01, [Deviations](01-open-vs-closed.md#8-deviations)). This affects only the whole-run figures (H3); the figures up to 570 s are given beside them.
