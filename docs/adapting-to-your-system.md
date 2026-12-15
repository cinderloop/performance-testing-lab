# Adapting the lab to your system

This lab tests the OpenTelemetry Demo, but most of it doesn't care what it tests. This page says which parts you can reuse as they are, which you replace, and in what order to do it.

**Ground rule first:** only ever load a system you run yourself, on your own machine or one you're responsible for. The local-target guard below is there to keep it that way.

## What's generic, and what's specific to the demo

| Part | Generic? | What it does |
|---|---|---|
| `k6/lib/` | **yes** | config from the environment, the local-target guard, an HTTP client with tags, timeouts and a trace ID per request, checks, options, phase plans, the summary writer, SLO thresholds |
| `k6/scenarios/` | mostly | the six load shapes (smoke, load, stress, spike, soak, breakpoint); only `levels.ts` holds this system's load levels |
| `k6/journeys/` | **no** | the shop's pages, request for request, and the mix of journeys |
| `src/analysis/` | **yes** | the raw-data loader, percentiles, windows, warm-up exclusion, run-level statistics ([ADR 0007](decisions/0007-statistics-unit.md)), pass/fail criteria, reports and the chart style |
| `src/analysis/experiments/` | examples | one script per experiment; reuse the patterns, not the run IDs |
| `src/perflab/runner.py`, `validity.py`, `conditions.py` | **yes** | runs k6 in a container, writes the manifest, checks laptop conditions, marks runs invalid |
| `src/perflab/interventions.py` | mostly | CPU limits and pauses work on any container; feature flags are the demo's flagd |
| `src/perflab/reset.py` | **no** (the approach is) | how this system is reset and verified |
| `src/perflab/dashboards.py` | mostly | generates the k6 and USE dashboards; RED relies on the demo's span metrics |
| `demo/` | **no** | the pinned demo, its compose overrides and collector config |
| `docs/reports/TEMPLATE.md` | **yes** | the report structure |
| The guard and port checks | **yes** | load only to allow-listed hosts; tools only on `127.0.0.1` ([ADR 0009](decisions/0009-local-only-guard-and-ports.md)) |

## Step by step

### 1. Run your system locally, pinned

Run it in Docker Compose (or anything with a stable local hostname), with every image pinned by digest and every published port bound to `127.0.0.1`. Replace `demo/pin.json` and the compose overrides with yours; `perflab ports` then checks the port binding.

Turn off anything that sends traffic on its own, such as a built-in load generator, health checkers or cron jobs, and find a way to prove it's off ([ADR 0015](decisions/0015-load-generator-disabled.md)).

### 2. Allow your hostname, and nothing else

Add your system's in-network hostname to `LOCAL_DOCKER_HOSTS` in `k6/lib/guard.ts`, and a test for it in `tests/k6/guard.test.ts`. Don't widen the guard any further: it is in the repo, not in an environment variable, precisely so that a run can't point it elsewhere.

### 3. Replace the journeys

Record what a real client sends: open your app in a browser with the developer tools open (or a headless browser), go through each user journey once, and list every document and API request in order ([ADR 0002](decisions/0002-realistic-traffic.md) explains what to keep and what to leave out).

Then rewrite `k6/journeys/`:
- **`pages.ts`:** one function per page or action, sending the same requests in the same order, each with a stable `name` tag and an `endpoint_group` (`k6/lib/tags.ts`).
- **`journeys.ts`:** the journeys as sequences of pages, with think time.
- **`data.ts`:** test data, such as product IDs, users and payloads.
- Keep tag values few and fixed. A URL with a user ID in it must never become a tag.

Run `make run` (the smoke scenario) until every check passes.

### 4. Adjust the tags, thresholds and dashboards

- Endpoint groups in `k6/lib/tags.ts`; if yours differ from `page`, `api` and `flags`, update the thresholds and dashboards that use them.
- Example SLOs in `k6/lib/thresholds.ts`: write down what "fast enough" and "working" mean for your users, per group and for the journeys that matter most. [Experiment 11](experiments/11-fault-injection.md) showed a whole-run error limit passing 25% of checkouts failing: add per-journey error limits for the important ones.
- Dashboards: `src/perflab/dashboards.py` generates them; the k6 and USE dashboards need only your container names. RED per service needs span metrics, or your own request metrics in their place.

### 5. Write a reset protocol

List every place your system keeps state between runs: databases, caches, queues, files, feature flags, in-process memory. For each, decide how to reset it (recreate the container with a fresh volume is the simplest) and how to **verify** it, then write both into `src/perflab/reset.py` ([ADR 0016](decisions/0016-reset-protocol.md), [reset-protocol.md](reset-protocol.md)). Verification matters more than the reset: a check that fails is how you find the state you forgot.

Add a health gate for anything that misbehaves when idle; this lab found two services thrashing at idle under their default memory limits ([ADR 0003](decisions/0003-go-memory-limits.md)).

### 6. Find your load levels

Run the breakpoint scenario to find where your system stops coping (its error and latency limits are in `src/analysis/criteria.py`). Set the levels in `k6/scenarios/levels.ts` as fractions of it; here, normal load L is 40% of the breakpoint ([workload model](workload-model.md)).

Watch the load generator while you do: k6 short of CPU gives wrong numbers before it gives an error ([experiment 06](experiments/06-load-generator-saturation.md)).

### 7. Measure your noise before comparing anything

Repeat [experiment 07](experiments/07-run-to-run-variance.md) on your machine: ten interleaved runs, five of the baseline and five with a small known change. It tells you how much your results vary from run to run and how small a change you can detect. Here, under good conditions, the answer was about 2%; with the lab's own monitoring misbehaving, 7.5%.

Then measure your warm-up ([experiment 05](experiments/05-warm-up.md)) and set `WARMUP_S` in `src/analysis/warmup.py`, and derive "slower than usual" limits from your baseline runs ([experiment 08](experiments/08-slo-thresholds.md)).

### 8. Then experiment

From here, every experiment follows the same pattern ([docs/experiments](experiments/README.md)): write the hypothesis, method and expected outcome first and commit them on their own; run with `--require-valid`; compare runs, not requests; report what happened, including what you got wrong; and write up anything worth acting on with the [report template](reports/TEMPLATE.md).

## What you'll have to rewrite

The runner records laptop conditions with macOS tools and refuses to run elsewhere. On Linux, rewrite `src/perflab/conditions.py` for your platform (CPU frequency and temperature are easier to read there) and remove the macOS check in `runner.py`. Everything else in the tooling is plain Docker and HTTP.
