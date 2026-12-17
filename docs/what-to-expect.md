# What to expect

What this lab was built and run on, what it needs, how long each lab takes, and which of its results should hold on your machine.

## The machine it was built on

| | |
|---|---|
| Laptop | Apple M4 Max (16 cores), 64 GB RAM, macOS 26.0 |
| Docker | Docker Desktop 4.95.0 (Engine 29.8.2), VM with 16 vCPUs and 12 GB of memory |
| Demo | OpenTelemetry Demo 3.1.0, 27 containers, every image pinned by digest |
| k6 | 2.3.0, in a container on the demo's network ([ADR 0001](decisions/0001-where-k6-runs.md)) |

Every run's `manifest.json` records the exact values ([environment](environment.md)).

## What you need

- **macOS on Apple Silicon** for measured runs. The runner records laptop conditions (power, Low Power Mode, thermal state, sleep) with macOS tools, and refuses to run elsewhere. The demo itself runs on any Docker host; the [smoke workflow](../.github/workflows/smoke.yml) starts it on Linux ([ADR 0017](decisions/0017-load-free-ci-and-smoke.md)).
- **Docker Desktop with at least 12 GB of memory.** Below that, runs are marked invalid: the 27 containers' memory limits add up to 7.8 GB, and k6 and the VM itself need room too. All of the VM's CPUs were available (16 here); fewer weren't tested.
- **Disk:** about 11 GB for the demo's images, plus 50–200 MB per run directory. The committed results use compact files; the full raw k6 output of the Phase 2 baselines is in a [GitHub Release](https://github.com/cinderloop/performance-testing-lab/releases/tag/phase-2-baselines).
- **Node 25.6.1 and uv** for the tooling (`make setup` installs the pinned versions).
- **For measured runs:** the charger plugged in, the lid open, and no heavy apps (browsers, video, sync clients). The runner checks these before and after each run and marks a run invalid if any fails ([environment](environment.md#when-a-run-is-invalid)).

## How long things take

The first `make up` pulls about 11 GB of images (about 6 minutes on a fast connection). After that, starting takes about 30 s, and every run begins with a one-minute reset.

| Lab | Runs | Time |
|---|---|---|
| [Scenarios](scenarios.md) (smoke, load, stress, spike, soak, breakpoint) | 6 | about 2½ hours |
| [01](experiments/01-open-vs-closed.md) open vs closed, with [02](experiments/02-coordinated-omission.md) coordinated omission | 10 | about 2⅓ hours |
| [03](experiments/03-percentile-pitfalls.md) percentile pitfalls | 05's runs | about a minute of analysis |
| [04](experiments/04-littles-law.md) Little's Law | 1 (plus earlier runs) | about 15 minutes |
| [05](experiments/05-warm-up.md) warm-up | 5 | about an hour |
| [06](experiments/06-load-generator-saturation.md) load generator saturation | 6 | about 1½ hours |
| [07](experiments/07-run-to-run-variance.md) run-to-run variance | 10 | about 2¼ hours |
| [08](experiments/08-slo-thresholds.md) SLO thresholds | earlier runs | under a minute |
| [09](experiments/09-bottleneck-hunt.md) bottleneck hunt | 4 | under 2 hours |
| [10](experiments/10-observer-effect.md) observer effect | 10 | about 2¼ hours |
| [11](experiments/11-fault-injection.md) fault injection | 5 | about 70 minutes |
| [12](experiments/12-leak-soak.md) leak soak | 2 | about 80 minutes |

**The full set takes about 16 hours of runs**, best spread over several sessions. Each lab's "Reproduce it yourself" section has the exact commands.

## What should hold on any machine, and what won't

**The numbers won't.** Latencies, request rates, the breakpoint (2966 sessions a minute here), CPU in cores and times to detect all depend on this laptop, this Docker VM and this demo version. Use them to compare runs on one machine, never as capacity claims ([environment](environment.md)).

**The principles behind each result should.** They follow from how the tools, queues and system work, not from this hardware. How strongly each shows up depends on your system:

| General principle | What depends on your environment |
|---|---|
| A closed workload model couples throughput to response time, so it records less of a stall (01, 02) | How far throughput falls, which depends heavily on think time |
| Percentiles of parts can't generally be combined into the overall percentile; pool raw data or merge histograms (03) | How large the error is, and in which direction |
| Little's Law relates consistently measured long-run averages (04) | How closely it fits over a short window, or during a transient |
| Warm-up can affect different parts of the latency distribution differently (05) | Which percentiles move, and for how long |
| A resource-starved load generator can distort its measurements before errors or dropped sessions appear (06) | Which symptoms appear first |
| Requests in one run share its conditions, so they aren't independent samples: compare runs, not requests (07) | How much results vary from run to run |
| Latency alone can hide failed requests; error limits catch what latency limits miss (02, 08) | Whether the failures are fast or slow |
| The first bottleneck is often a configured limit rather than raw CPU (09) | Which limit it is; check yours with RED, then USE |
| Tracing costs latency as well as CPU, because spans are created on the request path (10) | How much, which depends on the language and SDK |
| A single whole-run pass/fail gate can miss faults that RED and USE see (11) | Which faults slip through; rare journeys and off-path work move whole-run averages least |
| A leak shows as a slope long before it shows as a failure (12) | When and how it fails; Docker allows swap equal to the memory limit unless `memswap_limit` is set, which can hide the limit |

*Corrected 2026-12-18 after an external review: the table now separates each general principle from what depends on the environment, and no longer says a starved load generator reports wrong latencies "before anything else".*

**Run-to-run noise is the number to measure first** on a new machine: repeat [experiment 07](experiments/07-run-to-run-variance.md) to learn how small a change you can detect ([adapting to your system](adapting-to-your-system.md)).
