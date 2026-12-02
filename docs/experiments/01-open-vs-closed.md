# 01: Open vs closed workload models

- Status: **pre-registered**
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
  | recovery_2 | 570–750 | CPU limit removed at 570 s |

  The stall comes first because the slowdown's database restart loop can outlast it.
- **Repeats:** 5 runs per model, interleaved (open, closed, open, …), each after the reset protocol, with `--require-valid`.
- **Per run, per phase:**
  - the session start rate (iteration end − duration) and request rate;
  - success p95 per endpoint and overall, and the error rate;
  - active VUs and dropped sessions;
  - `astronomy-db` restarts.
- **Script:** `src/analysis/experiments/e01_open_vs_closed.py` (both experiments).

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
