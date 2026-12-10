# 09: Bottleneck hunt

- Status: **pre-registered**
- Pre-registered: 2026-12-11, before any of the runs below. The Phase 2 stress run ([`555a`](../../results/20261129T010819Z-stress-555a/notes.md)) is the source of the predictions. It predates the dashboards.

## 1. Question

Which resource breaks the shop first as load rises? Can RED (rate, errors, duration per service), then USE (utilisation, saturation, errors per resource), then traces lead there without knowing the answer? And does removing that limit move the breaking point?

## 2. Hypothesis and expected outcome

The suspect is **`astronomy-db`'s 80 MiB memory limit**. Every Postgres connection is a separate process with its own memory, so more load means more connections and more memory.

In the **baseline** runs:
- **H1. The database is first.** Of the containers that serve requests (`frontend-proxy`, `frontend`, `product-catalog`, `checkout`, `cart`, `astronomy-db`), `astronomy-db` is the first to restart or reach 95% of its memory limit, after the 150 s warm-up.
- **H2. RED points there.** In the first three consecutive 10 s windows with at least 1% errors, at least 90% of the failed requests are on endpoints that read the catalogue (product, product list, recommendations, cart, checkout).
- **H3. Connections drive it.** Postgres's connection count in the last sample before its first restart is at least twice its mean in the `baseline` phase.
- **H4. It isn't CPU.** Up to the first database restart, the Docker VM uses less than 70% of its 16 CPUs.
- **H5. Traces agree.** In failed requests' traces captured during the 1.0 × B phase, the deepest error span is in `product-catalog` or its database call.

In the **raised-limit** runs (`astronomy-db` at 256 MiB, nothing else changed):
- **H6. The first limit is gone.** No database restarts up to the end of the 1.0 × B phase, and under 0.1% errors in that phase.
- **H7. The next limit is close behind.** The 1.25 × B phase still has at least 1% errors, and the first container to restart or reach 95% of its memory limit is `frontend` or `frontend-proxy`.

Each hypothesis is confirmed only if it holds in both runs of its configuration (H5: in the run whose traces are captured).

## 3. Method

- **Scenario:** `scenarios/stress.ts`, unchanged: L, then 0.75, 1.0, 1.25 and 1.5 × B for 3 minutes each, then a 6-minute recovery at L.
- **Runs:** 4, alternating baseline and raised limit (`--overlay demo/experiments/db-memory-256m.yaml`), each after the reset protocol with `--require-valid`. Two of each show whether the order of failures repeats. They don't support intervals or p-values.
- **Traces:** Jaeger only keeps 1–2 minutes under load, so a few error traces are fetched **during** the first run of each configuration, at fixed times (six lookups of five traces). That's a small extra load on the monitoring, not on the shop.
- **No profiling:** it would make the runs invalid ([ADR 0011](../decisions/0011-observability.md)), and it shows where CPU goes, which isn't the suspect.
- **Sources:** k6's raw data for errors and latency; Prometheus (10 s samples) for memory, restarts, CPU and database connections.
- **Outputs:** this page, and a performance report in `docs/reports/baseline-bottleneck.md`.
- **Script:** `src/analysis/experiments/e09_bottleneck.py`.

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
