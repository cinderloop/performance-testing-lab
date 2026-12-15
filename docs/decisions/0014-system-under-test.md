# ADR 0014: The OpenTelemetry Demo as the system under test

- Status: **Accepted** (2026-11-20, Phase 0; recorded as an ADR on 2026-12-16)
- Evidence: [spike-findings.md §1–3, §17](../spike-findings.md)

## Context

The lab needs a system to load-test on one laptop that:
- behaves like a real distributed application: several services in different languages, a database, a cache, a queue;
- has observability built in, so RED, USE and traces are available without instrumenting anything;
- can be made to fail on purpose, to test diagnosis;
- is free, open source, and runs locally.

## Decision

Use the **OpenTelemetry Demo 3.1.0** (the "Astronomy Shop"), through its published images and configuration overrides:
- About 20 services in Go, Java, .NET, C++, Python, Ruby, Node.js, Rust, PHP, Kotlin and Elixir, with Postgres, Valkey and Kafka, behind an Envoy proxy.
- OpenTelemetry tracing, metrics and logs in every service, with a collector, Prometheus, Jaeger, Grafana and OpenSearch.
- A feature-flag service (flagd) with built-in faults, used for fault injection ([experiment 11](../experiments/11-fault-injection.md)) and the leak soak ([experiment 12](../experiments/12-leak-soak.md)).
- Pinned by release (3.1.0, commit `dedc0178`) and by image digest ([environment](../environment.md)). Its source isn't copied into this repo; `make fetch` clones the tag into `demo/.upstream/` (git-ignored).

The spike confirmed it runs natively on arm64 (all 27 images), starts in about half a minute once pulled, and needs a Docker VM of at least 12 GB.

## Considered

- **Grafana's QuickPizza** (microservices mode with its local Grafana stack): the plan's fallback if the demo couldn't run reliably here. Smaller and made for k6, but fewer languages and no built-in database, queue or fault flags. Not needed: the demo ran.
- **A purpose-built toy service:** full control, but nothing that behaves like a real system, and every finding would be about the toy.
- **A public or hosted demo:** ruled out by ground rule 3 (local targets only).

## Consequences

- Upstream's resource limits are part of the system. Several failed at idle or under load and were changed, each recorded ([ADR 0003](0003-go-memory-limits.md), [environment](../environment.md#resource-limits)).
- The demo is built to demonstrate observability, not performance. Its limits and code paths (for example product-catalog's unlimited connection pool, [experiment 09](../experiments/09-bottleneck-hunt.md)) are findings about this demo, not about the languages or tools it uses.
- Upgrading the demo version invalidates comparisons with earlier runs: new baselines are needed.
