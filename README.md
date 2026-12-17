# Performance testing lab

A local, reproducible lab for learning performance testing properly: load-testing the [OpenTelemetry Demo](https://github.com/open-telemetry/opentelemetry-demo) (3.1.0, a microservice shop) with [k6](https://k6.io) (2.3.0) on one laptop, measuring it honestly, and diagnosing what breaks.

> **Results from this lab are relative, not absolute.** The app, its observability stack and k6 share one machine. Use the numbers to compare runs and diagnose problems, never as capacity claims ([environment](docs/environment.md)).

Load is only ever sent to the local demo. A guard in every k6 script refuses any other host, and every tool is bound to `127.0.0.1` ([ADR 0009](docs/decisions/0009-local-only-guard-and-ports.md)).

## What it shows, and who it's for

For engineers who run load tests and want to trust the numbers, or who want to see what goes wrong when you don't. Twelve experiments, each with its hypothesis committed before any run, show:
- **how to measure:** open vs closed workload models, coordinated omission, percentile pitfalls, Little's Law, warm-up, a saturated load generator, run-to-run noise and thresholds that mean something ([Part 2](docs/article-evidence.md#part-2-measuring-phase-4));
- **how to diagnose:** finding a bottleneck with RED, USE and traces, what tracing itself costs, whether injected faults get noticed and blamed correctly, and what a soak test catches that a short test doesn't ([Part 3](docs/article-evidence.md#part-3-diagnosing-phase-5)).

Every number links to the run it came from. Wrong predictions are reported as wrong.

## What to expect

- **Hardware:** built and run on an M4 Max MacBook (16 cores, 64 GB). You need macOS on Apple Silicon for measured runs, and Docker Desktop with **at least 12 GB** of memory.
- **Disk:** about 11 GB of images, pulled on the first start.
- **Time:** half a minute to start, a minute to reset, 15 minutes for a typical lab run; about 16 hours for every lab.
- **Results:** your numbers will differ; the shape of each result should not.

Details, per-lab times and which conclusions should hold anywhere: [docs/what-to-expect.md](docs/what-to-expect.md).

## Quick start

Needs: macOS on Apple Silicon, Docker Desktop (≥ 12 GB), Node 25.6.1 and uv.

```bash
make setup      # pinned tooling, and clone the pinned demo into demo/.upstream
make up         # start the demo (about 30 s once the images are pulled)
make reset      # reset protocol: fresh app state, verified, plus a health gate (about 1 min)
make run        # reset, then the smoke scenario in a k6 container (about 3 min)
```

Then open Grafana at http://localhost:8080/grafana/ and the **Lab** dashboards: the k6 run, RED per service, USE per container, and load against the system ([observability](docs/observability.md)). The shop is at http://localhost:8080, Jaeger at http://localhost:8080/jaeger/ui/.

Each run writes `results/<run-id>/`: a manifest (what ran, on what, under which conditions), raw per-request k6 data, the k6 summary, k6's own CPU and memory, and the reset report ([ADR 0005](docs/decisions/0005-results-format.md)). A run made under conditions that break the rules (battery power, a busy app, a failed reset, uncommitted code) is still written, but marked `"valid": false` with the reasons. Add `--require-valid` to refuse to send load instead.

```bash
make run SCENARIO=scenarios/load.ts                  # any scenario: smoke, load, stress, spike, soak, breakpoint
uv run perflab run --require-valid scenarios/load.ts # the form every measured run used
make rerun RUN=20261215T165923Z-soak-9e80             # reproduce any run from its manifest
make down                                            # stop the demo and delete its volumes
```

`make check` runs everything CI runs: lint, type checks, `k6 inspect` on every script, the guard inside k6, the unit tests, the port policy and the dashboards.

## The labs, in a suggested order

Each lab is a page with the question, the prediction, the runs, what happened, and a "Reproduce it yourself" section with the exact commands. Every lab's commands were rerun from a reset state before release, one run per configuration: [docs/lab-verification.md](docs/lab-verification.md).

| # | Lab | What you'll see |
|---|---|---|
| 0 | [Scenarios](docs/scenarios.md) and [observability](docs/observability.md) | the six load shapes, their baselines, and the dashboards |
| 1 | [05 Warm-up](docs/experiments/05-warm-up.md) | the median settles in two minutes; the p95 barely warms up |
| 2 | [07 Run-to-run variance](docs/experiments/07-run-to-run-variance.md) | how small a change you can detect, and why runs, not requests, are the unit |
| 3 | [03 Percentile pitfalls](docs/experiments/03-percentile-pitfalls.md) | when averaging percentiles is wrong, and when it does little harm |
| 4 | [04 Little's Law](docs/experiments/04-littles-law.md) | concurrency, throughput and latency tied together |
| 5 | [01 Open vs closed](docs/experiments/01-open-vs-closed.md) and [02 Coordinated omission](docs/experiments/02-coordinated-omission.md) | the same outage, reported very differently by two workload models |
| 6 | [06 Load generator saturation](docs/experiments/06-load-generator-saturation.md) | a starved k6 reporting a slow shop that wasn't |
| 7 | [08 SLO thresholds](docs/experiments/08-slo-thresholds.md) | limits that fail a run, and limits that only warn |
| 8 | [09 Bottleneck hunt](docs/experiments/09-bottleneck-hunt.md) | RED, then USE, then traces, to the first thing that breaks; written up as a [report](docs/reports/baseline-bottleneck.md) |
| 9 | [10 Observer effect](docs/experiments/10-observer-effect.md) | what tracing costs |
| 10 | [11 Fault injection](docs/experiments/11-fault-injection.md) | five injected faults: what noticed, how fast, and who got blamed |
| 11 | [12 Soak test and a leak](docs/experiments/12-leak-soak.md) | what an hour shows that 12 minutes doesn't |

## Article topics → where to look

| Topic | Labs | Main files |
|---|---|---|
| Realistic traffic and workload models | 01, 02, [scenarios](docs/scenarios.md) | `k6/journeys/`, `k6/scenarios/`, [ADR 0002](docs/decisions/0002-realistic-traffic.md), [ADR 0010](docs/decisions/0010-open-and-closed-models.md) |
| Statistics that hold up | 03, 04, 05, 07 | `src/analysis/inference.py`, `stats.py`, `warmup.py`, [ADR 0007](docs/decisions/0007-statistics-unit.md) |
| Trusting the load generator | 06 | `src/perflab/runner.py` (k6's own CPU in every manifest), [ADR 0001](docs/decisions/0001-where-k6-runs.md) |
| Thresholds and pass/fail | 08, 11 | `k6/lib/thresholds.ts`, `src/analysis/criteria.py`, [ADR 0013](docs/decisions/0013-slo-thresholds.md) |
| Observability and diagnosis | 09, 10, 11 | `src/perflab/dashboards.py`, `src/perflab/traces.py`, [ADR 0011](docs/decisions/0011-observability.md), [reports](docs/reports/README.md) |
| Long tests and leaks | 12 | `k6/scenarios/soak.ts`, `src/perflab/interventions.py` |
| Controlling the environment | all | `src/perflab/reset.py`, `conditions.py`, `validity.py`, [ADR 0016](docs/decisions/0016-reset-protocol.md) |

Headlines, charts and every run's manifest: [docs/article-evidence.md](docs/article-evidence.md). Using the lab on another system: [docs/adapting-to-your-system.md](docs/adapting-to-your-system.md). What's deliberately left out: [docs/out-of-scope.md](docs/out-of-scope.md).

## Findings

All from valid runs on this laptop; the numbers are relative, the patterns are the point.

- **A closed workload model hides an outage.** In the same 30 s stall at the same load, the closed model reported 0.26% errors and the open model 1.89%: the closed model's users waited instead of arriving ([01](docs/experiments/01-open-vs-closed.md), runs e.g. [`3c6d`](results/20261202T211546Z-degrade-open-3c6d/manifest.json) and [`0456`](results/20261202T212957Z-degrade-closed-0456/manifest.json)).
- **A load generator short of CPU lies before it fails.** k6 limited to a quarter of a core reported a p95 of about 90 ms for a shop answering in 7 ms, then pushed the shop into failure ([06](docs/experiments/06-load-generator-saturation.md), e.g. [`91a3`](results/20261210T185904Z-k6-saturation-91a3/manifest.json)).
- **Counting requests instead of runs overstates precision about 9×.** A real 7.7% slowdown was only just detectable with five runs each (p = 0.048), and the biggest source of noise was the lab's own monitoring ([07](docs/experiments/07-run-to-run-variance.md), e.g. [`5611`](results/20261210T121209Z-load-5611/manifest.json)).
- **The shop's first bottleneck is a configured memory limit, not CPU.** The database's 80 MiB limit restarted it 35 and 38 times under stress; at 256 MiB, none ([09](docs/experiments/09-bottleneck-hunt.md), e.g. [`dead`](results/20261211T164829Z-stress-dead/manifest.json) and [`3296`](results/20261211T171553Z-stress-3296/manifest.json)).
- **Tracing costs latency, not just CPU.** With most tracing turned off, the API p95 was 11.5% lower in all five pairs ([10](docs/experiments/10-observer-effect.md), e.g. [`449f`](results/20261214T220920Z-load-449f/manifest.json) and [`bdf6`](results/20261214T222257Z-load-bdf6/manifest.json)).
- **A pass/fail gate passed a run where a quarter of checkouts failed.** The dashboards saw all five injected faults within about 20 s, but the SLO gate passed three, and blame went to the wrong service in two ([11](docs/experiments/11-fault-injection.md), e.g. [`d653`](results/20261215T141504Z-load-d653/manifest.json)).
- **A memory limit with swap behind it doesn't stop a leak.** The leaking service never restarted; it spilled into swap and slowed checkout by 36%, while every verdict passed ([12](docs/experiments/12-leak-soak.md), [`9e80`](results/20261215T165923Z-soak-9e80/manifest.json)).

## Layout

| Path | Contents |
|---|---|
| `k6/lib/` | generic: config, local-target guard, HTTP client with tags, timeouts and trace IDs, checks, options, thresholds, summary |
| `k6/journeys/` | demo-specific: the shop's pages request for request, the three journeys and their mix |
| `k6/scenarios/` | smoke, load, stress, spike, soak, breakpoint |
| `src/analysis/` | generic: raw-data loader, percentiles, windows, run-level statistics, criteria, reports, chart style; `experiments/` has one script per experiment |
| `src/perflab/` | lab tooling: reset protocol, laptop conditions, runner, manifest, validity rules, interventions, dashboards, trace saving |
| `demo/` | demo-specific: pinned version, compose overrides, collector and SDK config, generated dashboards ([demo/README.md](demo/README.md)) |
| `results/` | one directory per run |
| `docs/` | [environment](docs/environment.md), [reset protocol](docs/reset-protocol.md), [workload model](docs/workload-model.md), [thresholds](docs/thresholds.md), [scenarios](docs/scenarios.md), [observability](docs/observability.md), [experiments](docs/experiments/README.md), [reports](docs/reports/README.md), [decisions](docs/decisions/), [spike findings](docs/spike-findings.md) |
| `tests/` | unit tests: `tests/k6` and `tests/python` |

## Decisions

| ADR | Decision |
|---|---|
| [0001](docs/decisions/0001-where-k6-runs.md) | k6 runs in a container on the demo network, pinned by digest |
| [0002](docs/decisions/0002-realistic-traffic.md) | which browser traffic the tests reproduce (no static assets; images opt-in) |
| [0003](docs/decisions/0003-go-memory-limits.md) | raised Go memory limits for product-catalog and checkout, plus a health gate |
| [0004](docs/decisions/0004-k6-language.md) | k6 scripts in TypeScript |
| [0005](docs/decisions/0005-results-format.md) | results layout and formats |
| [0006](docs/decisions/0006-analysis-in-python.md) | lab tooling and analysis in Python |
| [0007](docs/decisions/0007-statistics-unit.md) | the run is the unit for comparing configurations |
| [0008](docs/decisions/0008-request-timeouts.md) | explicit 10 s request timeout; timeouts are failures |
| [0009](docs/decisions/0009-local-only-guard-and-ports.md) | local-target guard and loopback-only ports |
| [0010](docs/decisions/0010-open-and-closed-models.md) | open workload model for load scenarios, closed only for smoke |
| [0011](docs/decisions/0011-observability.md) | k6 metrics over OTLP into Prometheus, a trace ID per request, saved traces, dashboards as code |
| [0012](docs/decisions/0012-overlays-and-interventions.md) | experiment configurations as compose overlays; mid-run changes, including feature flags, as recorded interventions |
| [0013](docs/decisions/0013-slo-thresholds.md) | example SLOs fail a run; limits near this laptop's baseline only warn |
| [0014](docs/decisions/0014-system-under-test.md) | the OpenTelemetry Demo as the system under test |
| [0015](docs/decisions/0015-load-generator-disabled.md) | the demo's built-in load generator is never started |
| [0016](docs/decisions/0016-reset-protocol.md) | a verified reset before every measured run |
| [0017](docs/decisions/0017-load-free-ci-and-smoke.md) | CI never sends load; a manual smoke workflow on a GitHub runner |

Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Credit

The system under test is the [OpenTelemetry Demo](https://github.com/open-telemetry/opentelemetry-demo), © The OpenTelemetry Authors, Apache License 2.0. It's used through its published images and configuration overrides; see [demo/README.md](demo/README.md).

## Licence

[MIT](LICENSE) © 2026 Ashen J. This covers this repository's own code and docs; the OpenTelemetry Demo stays under its own Apache 2.0 licence.
