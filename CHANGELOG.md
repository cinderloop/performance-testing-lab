# Changelog

All notable changes to this lab are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Changes to pinned images or the demo version invalidate comparisons with earlier runs, so they are always listed, with the reason.

## [Unreleased]

### Changed

- Wording corrections after an external review of the Part 2 article (2026-12-18). No data, figure or conclusion changed; each experiment page records its correction under Deviations.
  - Percentiles: combining parts needs raw data or merged histograms; a weighted average of percentiles doesn't give the combined one (03).
  - Coordinated omission: an open model avoids it between sessions, not within them, and only if the generator delivers its arrivals on time (02).
  - Statistics: "no clear difference" rather than "no different" (01); a paired cross-check (p = 0.0625) and softer claims about interleaving and the choice of statistic (07).
  - Evidence: unmeasured claims removed or hedged, such as "every session on schedule" (06) and continuous garbage collection in Prometheus (07, ADR 0011).
  - Thresholds: error limits are the more sensitive signal at these settings, not proof that failures came before slowdowns (08, scenarios); the breakpoint figures now compare like with like.
  - Notation: experiment 04 now separates Little's L from the normal load level.
  - What to expect: the "should hold on any machine" table now separates each principle from what depends on the environment.

## [1.0.0] - 2026-12-18

The first complete version of the lab, built in seven phases from 2026-11-19 to 2026-12-18.

### Added

- **Phase 0, spike** (2026-11-19): the demo runs natively on arm64; findings on pinning, idle resources, the load generator, traffic, state, observability, flags, ports and laptop conditions ([spike findings](docs/spike-findings.md)). ADRs 0001–0003.
- **Phase 1, tooling** (2026-11-20): the k6 library (local-target guard, tagged HTTP client with timeouts, checks, options, summary), the `perflab` CLI (fetch, up, down, reset, ports, run, inspect, report), the reset protocol and health gate, laptop-condition capture, run validity rules, manifests, the Python analysis package, CI. ADRs 0004–0010.
- **Phase 2, scenarios** (2026-12-01): smoke, load, stress, spike, soak and breakpoint scenarios with their baseline runs; the breakpoint B = 2966 sessions a minute and normal load L = 0.4 × B ([scenarios](docs/scenarios.md)). Raw k6 output in the [`phase-2-baselines`](https://github.com/cinderloop/performance-testing-lab/releases/tag/phase-2-baselines) release.
- **Phase 3, observability** (2026-12-02): k6 metrics into Prometheus over OTLP, a trace ID per request, saved traces of failed and slowest requests, four generated Grafana dashboards, run phases as annotations ([observability](docs/observability.md)). ADR 0011.
- **Phase 4, measurement experiments** (2026-12-02 to 2026-12-11): 01 open vs closed, 02 coordinated omission, 03 percentile pitfalls, 04 Little's Law, 05 warm-up (150 s excluded from then on), 06 load generator saturation, 07 run-to-run variance, 08 SLO thresholds. Experiment configurations as compose overlays and mid-run interventions. ADRs 0012 and 0013.
- **Phase 5, diagnosis experiments** (2026-12-11 to 2026-12-16): 09 bottleneck hunt and its [report](docs/reports/baseline-bottleneck.md), 10 observer effect (`TRACE_SAMPLE_RATIO`), 11 fault injection (feature flags as interventions), 12 soak test and a leak; a [report template](docs/reports/TEMPLATE.md).
- **Phase 6, release** (2026-12-16 to 2026-12-18): one chart style for every experiment chart, redrawn for phone width and saved as PNG and SVG with the source runs in the caption; a manual smoke workflow; [what to expect](docs/what-to-expect.md), [adapting to your system](docs/adapting-to-your-system.md), [out of scope](docs/out-of-scope.md); the README as a guided tour; ADRs 0014–0017; every lab rerun from a reset state, one run per configuration ([lab verification](docs/lab-verification.md)).

### Changed (from the upstream demo's defaults)

- Every image pinned by digest, and the demo version fixed at 3.1.0 instead of `latest` (spike §1).
- Every published port bound to `127.0.0.1`; the built-in load generator never started (ADRs 0009, 0015).
- Memory limits raised where upstream's failed: product-catalog and checkout at idle (ADR 0003), OpenSearch and Kafka near their limits at idle, Grafana when rendering dashboards, Prometheus after hours of runs ([environment](docs/environment.md#resource-limits)).
- k6 re-resolves DNS every second instead of every 5 minutes (ADR 0001 amendment, after a corrupted stress run).
- A CPU-limit intervention of 0 is sent as the full CPU count, and every intervention is verified with `docker inspect` (ADR 0012 amendment, after experiment 01).

[Unreleased]: https://github.com/cinderloop/performance-testing-lab/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/cinderloop/performance-testing-lab/releases/tag/v1.0.0
