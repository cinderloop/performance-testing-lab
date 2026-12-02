# 02: Coordinated omission

- Status: **pre-registered**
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

*Pending.*

## 5. Analysis

*Pending.*

## 6. Limitations

*Pending.*

## 7. Reproduce it yourself (lab)

*Pending.*

## 8. Deviations

None yet.
