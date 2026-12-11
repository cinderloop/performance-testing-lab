# 09: Bottleneck hunt

- Status: **done**
- Pre-registered: 2026-12-11, before any of the runs below. The Phase 2 stress run ([`555a`](../../results/20261129T010819Z-stress-555a/notes.md)) is the source of the predictions. It predates the dashboards.
- Report: [baseline bottleneck](../reports/baseline-bottleneck.md)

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

| Run | Database limit | Errors at 1.0 × B | Errors at 1.25 × B | Errors at 1.5 × B | Database restarts | First container to restart or reach 95% memory |
|---|---|---:|---:|---:|---:|---|
| [`dead`](../../results/20261211T164829Z-stress-dead/) | 80 MiB | 0.70% | 22.8% | 64.5% | 35 | `astronomy-db`, at 570 s |
| [`01c1`](../../results/20261211T174318Z-stress-01c1/) | 80 MiB | 0.04% | 41.3% | 60.1% | 38 | `astronomy-db`, at 770 s |
| [`3296`](../../results/20261211T171553Z-stress-3296/) | 256 MiB | 0 | 0.29% | 31.5% | 0 | `product-catalog`, at 810 s |
| [`f4b4`](../../results/20261211T181046Z-stress-f4b4/) | 256 MiB | 0 | 1.45% | 36.9% | 0 | `product-catalog`, at 770 s |

![Failed requests, database restarts, discarded database connections and product-catalog CPU, for all four runs](img/09-bottleneck-hunt.png)

**Predictions: five of seven held.**

| | Result | Evidence |
|---|---|---|
| H1 database first | **confirmed** | By restarting, in both runs. The next container reached 95% memory 290 s and 40 s later |
| H2 RED points at the catalogue | **confirmed** | 100% of failed requests in both, against 62% of ordinary traffic |
| H3 connection count doubles | **not confirmed** | 6 connections just before the first restart, the same as the baseline mean |
| H4 not CPU | **confirmed** | The VM peaked at 30% and 41% before the first restart |
| H5 traces agree | **confirmed, but a weak test** (see section 6) | The deepest error span was in `product-catalog` in 5 of 5 traces: "connection refused" and "the database system is starting up" |
| H6 first limit gone | **confirmed** | No database restarts and no errors at 1.0 × B |
| H7 next limit is close behind | **not confirmed** | 1.25 × B had under 1% errors in one run, and `product-catalog` came first in both |

## 5. Analysis

**The database's memory limit is the first bottleneck.** It was the only thing changed, and changing it took restarts from 35 and 38 to none. At 256 MiB the database used about 99 MiB at 1.0 × B, more than the original limit allows. Postgres is also set to 128 MB of shared buffers (checked in the last run), in a container that upstream limits to 80 MiB.

**The memory graph doesn't show it.** Before its first restart, the database's memory readings peaked at 81% and 69% of the limit. The kills come from bursts shorter than the 10 s sample. Restarts and error messages gave it away. Errors also started before the first restart: at 510 s and 660 s the logs say "the database system is in recovery mode", which is Postgres recovering in place after losing a process.

**H3 looked at the wrong number.** The idea was that more load keeps more connections open. Instead, connections are constantly opened and thrown away (exploratory):

| Load | Connections discarded per second (mean, all four runs) |
|---|---:|
| L | 61 |
| 0.75 × B | 134 |
| 1.0 × B | 225 |
| 1.25 × B, 256 MiB runs only | 449 |

`product-catalog` sets no pool limits, so Go's defaults apply: no maximum, and only two idle connections kept. Each new connection starts a Postgres process. A count taken every 10 s sees about six and misses all of this.

**Raising the limit exposes the next problem.** At 1.25 × B successful requests' p95 was 1.1 s and 3.0 s, against 18 ms at 1.0 × B. In those runs (exploratory):
- `product-catalog` used about 5 cores, nearly 90% of it kernel time, up from 0.9.
- Postgres refused connections: "too many clients already". Its maximum is 100.

Discarding connections probably drives both, but that's **not tested**. `product-catalog` was also near its own memory limit, which could cost CPU too.

**An error message misleads.** When a product lookup fails for any reason, `product-catalog` reports "Product Not Found". During a database outage, traces therefore blame missing products.

## 6. Limitations

- **Two runs per configuration.** The large effects repeat. The exact error rates don't: 22.8% and 41.3% for the same setup.
- **H5 could hardly fail.** The lookup asked Jaeger only for traces with an error in `product-catalog`, so it would have missed failures elsewhere. All five traces also come from the same second of one run.
- **H2 is generous.** Catalogue endpoints are 62% of traffic anyway.
- **The OOM kills are partly inferred.** The kernel log had already rotated. It still showed Postgres being killed in `01c1` and Envoy in `f4b4`, both during 1.5 × B, but not the earlier kills.
- **k6 and the monitoring share the VM**, so its CPU figure includes them.
- **p95 covers successful requests only**, so it isn't comparable between a run that fails and one that doesn't.

## 7. Reproduce it yourself (lab)

Time: about 27 minutes per run, so under two hours for four.

```bash
make up
for i in 1 2; do
  uv run perflab run --require-valid --experiment bottleneck-hunt scenarios/stress.ts
  uv run perflab run --require-valid --experiment bottleneck-hunt \
    --overlay demo/experiments/db-memory-256m.yaml scenarios/stress.ts
done
uv run python -m analysis.experiments.e09_bottleneck   # edit BASELINE and RAISED to your run ids
```

H5 reads the saved traces in [`data/09-evidence/`](data/09-evidence/), not your runs.

**Watch:**
- **"Lab: USE":** "Container restarts" for `astronomy-db`, from about 9 minutes in.
- **Prometheus:** `sum(rate(db_sql_connection_closed_max_idle_total[1m]))`.

**Shape to expect:**
- **Baseline:** a few 500s around 1.0 × B, then dozens of database restarts.
- **256 MiB:** no restarts. Requests slow to seconds at 1.25 × B, and many fail at 1.5 × B.

**Try changing this:** raise `product-catalog`'s memory limit as well as the database's. If it still uses several cores at 1.25 × B, its memory isn't the cause.

## 8. Deviations

- **Traces:** one of the six lookups fetched healthy traces (420 s) and five fetched errors. Only two found any, both in the first baseline run.
- **Added after seeing the results, labelled exploratory:** discarded connections, `product-catalog`'s CPU, and the database's refusals.
- **Evidence from the last run only:** the Postgres settings and refusal log were read after `f4b4`, before its containers were reset.
