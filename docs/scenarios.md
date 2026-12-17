# Scenarios and baseline results

The six k6 scenarios in [`k6/scenarios/`](../k6/scenarios/): what each one asks, its load shape, how it passes, and what the **baseline** (the demo as configured in [environment.md](environment.md)) did. Every number on this page comes from a run directory in [`results/`](../results/), linked from the table it appears in.

> **Results are relative.** One laptop runs the app, its observability stack and k6. These numbers describe this lab, not the OpenTelemetry Demo's capacity. Each baseline is a **single run** so far; run-to-run variance is measured in Phase 4.7, and until then differences of a few percent mean nothing.

All scenarios except smoke use the **open model** (`ramping-arrival-rate`, in sessions per minute), sized from one measured number, the breakpoint `B` ([workload-model.md](workload-model.md#load-levels)). Pass/fail limits are in [thresholds.md](thresholds.md).

| Scenario | Question | Shape | Pass |
|---|---|---|---|
| [smoke](../k6/scenarios/smoke.ts) | does every journey work end to end? | closed: 1 VU, each journey twice in a fixed order | zero failed requests, every check, latency thresholds |
| [breakpoint](../k6/scenarios/breakpoint.ts) | at what arrival rate does the baseline stop keeping up? | linear ramp 0 → 6000/min over 30 min, abort on failure | n/a: it **measures** `B` |
| [load](../k6/scenarios/load.ts) | does it meet the thresholds at normal load? | 2 min ramp to `L` = 0.4 × B, 10 min steady | the SLO thresholds |
| [stress](../k6/scenarios/stress.ts) | how does it fail beyond `B`, and does it recover? | 4 min at `L`, 3 min each at 0.75 / 1.0 / 1.25 / 1.5 × B, drop to `L`, 6 min recovery | **recovery** criterion |
| [spike](../k6/scenarios/spike.ts) | what does a sudden surge do, and does it recover? | 4 min at `L`, 10 s surge to 1.25 × B, 1 min held, drop to `L`, 6 min recovery | **recovery** criterion |
| [soak](../k6/scenarios/soak.ts) | does anything degrade over an hour? | 2 min ramp, 60 min at `L` | thresholds plus **soak trend** |

## Measured levels

| Level | Sessions/min | Source |
|---|---|---|
| Breakpoint `B` | **2966** | [`20261128T224313Z-breakpoint-9e49`](../results/20261128T224313Z-breakpoint-9e49/) |
| Normal load `L` = 0.4 × B | 1186 | derived |
| Stress steps 0.75 / 1.0 / 1.25 / 1.5 × B | 2225 / 2966 / 3708 / 4449 | derived |
| Spike 1.25 × B | 3708 | derived |

At `B` the lab served about **800 requests/s**: 7968 requests in the last good window (890 s), or 16.2 requests per session as measured (546,489 requests in 33,745 sessions).

## Baseline results

| Scenario | Run | Valid | Outcome |
|---|---|---|---|
| smoke | [`20261119T202009Z-smoke-8de5`](../results/20261119T202009Z-smoke-8de5/) | yes | **pass**: 112 requests, 0 failures, 206/206 checks |
| breakpoint | [`20261128T224313Z-breakpoint-9e49`](../results/20261128T224313Z-breakpoint-9e49/) | yes | **B = 2966 sessions/min**; aborted at 1122 s (3740/min) |
| load | [`20261128T230521Z-load-82b7`](../results/20261128T230521Z-load-82b7/) | yes | **pass**: 208,141 requests, 0 failures, success p95 7.4 ms |
| stress | [`20261129T010819Z-stress-555a`](../results/20261129T010819Z-stress-555a/) | yes | **recovered in 50 s**; 45.7% errors at 1.25 × B, 61.8% at 1.5 × B |
| spike | [`20261201T153458Z-spike-4907`](../results/20261201T153458Z-spike-4907/) | yes | **recovered in 10 s**; 2.5% errors during the 1 min surge |
| soak | [`20261201T154911Z-soak-7fc7`](../results/20261201T154911Z-soak-7fc7/) | yes | **pass, stable**: 1,153,806 requests, 0 failures, p95 last/first 10 min = 0.98 |

Each run directory has a `notes.md` with the details summarised below.

### Smoke

All three journeys work end to end, twice each: no failed requests, every check passes. It's run before any heavier scenario after a change.

### Breakpoint: errors, not latency

As the baseline approaches its limit, it **starts failing** long before its latency limits are reached. Over the whole run, the API group's success p95 was 24.3 ms (all successes: 20.3 ms), well under its 200 ms limit, while 2.4% of requests failed, and over 40% in the worst 10 s windows. Latency did rise: the p95 of all successes reached 164 ms in its worst 10 s window, and the API group's 242 ms in one window, against about 7 ms at normal load. *(Corrected 2026-12-18: this said the baseline "doesn't slow down", which the window figures don't support.)*

One request in this run, of 546,489, has a negative duration (−0.6 ms, `api_ads`), a k6 timing quirk. It doesn't affect any figure above.

The cause is one container: **`astronomy-db`** (Postgres), with upstream's **80 MiB memory limit**. Each connection product-catalog opens is a Postgres backend process with its own memory. As the arrival rate climbs, the kernel's cgroup OOM killer kills a backend (first at about 2180/min, recovered in milliseconds), then from about 3000/min the container restarts repeatedly. While it's restarting, its name isn't in Docker's DNS, product-catalog fails with `no such host`, and the frontend returns 500 on every endpoint that reads the catalogue (product, product list, recommendations, cart, checkout). Endpoints that don't touch the database (pages, flags, ads, currency, shipping) had zero errors.

The first, invalid breakpoint run ([`…4235`](../results/20261119T202214Z-breakpoint-4235/), the Mac slept mid-run) showed catalogue 500s at the same rate, about 3000/min.

### Load

At `L` (1186/min, 40% of B) the baseline meets every threshold with a wide margin: zero errors, success p95 7.4 ms overall and 14 ms for checkout (limit 1000 ms). The database wasn't restarted once.

### Stress: three memory limits, in order

| Phase (sessions/min) | Error rate | What failed |
|---|---|---|
| baseline, 1186 | 0.00% | |
| 0.75 × B, 2225 | 0.00% | |
| 1.0 × B, 2966 | 0.40% | `astronomy-db` backends OOM-killed → **500** |
| 1.25 × B, 3708 | 45.71% | frontend (250 MiB) and frontend-proxy (Envoy, 90 MiB) reach 100% of their limits and restart → **503** and refused connections |
| 1.5 × B, 4449 | 61.76% | all three, plus 10 s timeouts |
| recovery, 1186 | 0% from 50 s after the drop | |

Recovery took **50 s** from the load drop to the first of three good windows. Every container came back by itself; nothing needed a manual restart.

**An earlier stress run is kept but isn't the baseline.** In [`…stress-c600`](../results/20261129T001012Z-stress-c600/), Envoy restarted on a new IP and k6, which caches DNS for 5 minutes by default, kept dialling the old address: 113,608 "connection refused" errors over 143 s that measured the load generator, not the system. All scripts now re-resolve every second ([ADR 0001 amendment](decisions/0001-where-k6-runs.md#amendment-2026-11-29-phase-2-dns-caching)), and the stress run was repeated.

### Spike

A 10 s surge to 1.25 × B held for one minute produced **2.5% errors**, all catalogue 500s (the database restarted 6 times), and the system was back within baseline **10 s** after the load dropped. One minute wasn't enough to exhaust the frontend's or Envoy's memory, which three minutes at the same rate did in the stress run. So **how long** an overload lasts matters as much as how high it goes.

### Soak

An hour at `L`: zero failures, every check passed, and success p95 was 7.10 ms in the first 10 minutes of the steady phase against 6.99 ms in the last 10 (**ratio 0.98**, degraded would be above 1.2). No container restarted.

Container memory showed **no steady growth**. cart, checkout and product-catalog stepped up once, about 30 minutes in, and then stayed flat; Kafka grew and then levelled off; everything else moved by under 10%. The run's notes have the series. This is the reference the memory-leak fault (Phase 5.4) gets compared against.

## What these baselines mean

- **The first bottleneck is a configuration limit, not CPU.** Every failure traced back to an upstream memory limit: the database at 80 MiB, Envoy at 90 MiB, the frontend at 250 MiB. No container was CPU-limited, and k6 never used more than 1.8 of 16 cores. On this laptop, the demo runs out of memory headroom long before compute.
- **Errors are the clearer failure signal.** In the breakpoint run, whole-run success latency stayed well inside its limits (API p95 24.3 ms against 200 ms) while 2.4% of requests failed overall and over 40% in the worst 10 s windows. Latency rose far above its usual level, but a latency-only threshold would have passed the run. That is why every latency threshold counts successes only, and the error rate is judged separately ([thresholds.md](thresholds.md)).
- **These limits are kept** for the baseline. It's the demo as configured, and ADR 0003 only changed limits that failed at **idle**. Raising them and finding the next bottleneck is Phase 5.
- **One run each.** Run-to-run variance is unknown until Phase 4.7. Until then, a difference between two runs isn't evidence of anything.

## Runs that sent no load

`perflab run --require-valid` stopped four attempts before any load was sent: Transmission running; `contactsd` at 52% CPU; the Mac idle-sleeping during a reset, with an uncommitted draft in the repo (fixed: `caffeinate -s`, and power-log checks from the reset onwards); and a reset health gate querying Prometheus before checkout's first export (fixed: the gate waits up to 30 s). Aborted attempts write no run directory.

## Raw data

Committed per run: `samples.csv.gz` (compact, one row per request) and everything else in ADR 0005. The full `k6-raw.json.gz` files are attached to the GitHub Release [`phase-2-baselines`](https://github.com/cinderloop/performance-testing-lab/releases/tag/phase-2-baselines) and verified by the SHA-256 in each run's `raw_archive.json`.

