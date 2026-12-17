# 06: Load generator saturation

- Status: **done**: a CPU-starved k6 reported wrong latencies long before its CPU looked full, and made the shop itself fail
- Pre-registered: 2026-12-11, before any run of `k6/experiments/k6-saturation.ts`.

## 1. Question

At what point does k6 itself stop being a trustworthy instrument? What does a saturated load generator look like in its own output, compared with what the server measured?

## 2. Hypothesis and expected outcome

On this laptop k6 has never been short of CPU: it uses about 0.15 cores at normal load (L = 0.4 × B), so roughly 0.4 at B, out of 16. To find its limit inside the range the shop can handle, k6's container gets **0.25 cores** and the load ramps from 0.25 × B to 1.0 × B (742 to 2,966 sessions/min). The control is the same ramp with k6 unlimited.

A k6 short of CPU makes requests and responses wait inside k6. Its timings then include its own queue, and it reports a slow server that isn't slow.

- **H1. k6 reaches its limit at 0.4–0.7 × B.** That's the planned rate at the first of three consecutive 10 s windows in which k6's container averages at least 95% of its limit (0.2375 cores).
- **H2. k6's latency and the server's part ways.**
  - In limited runs, the ratio of k6's mean success duration to Envoy's mean server-span duration, per 10 s window, rises above **1.5×** its starting value and stays there for three consecutive windows. The starting value is the mean over 150–240 s.
  - Envoy's own mean, at that point, is within 50% of the control's at the same planned rate. So it's k6 that changed, not the shop.
- **H3. The load falls short.** In limited runs sessions are dropped, and fewer sessions complete than in the control by the end of the ramp, by **at least 5%**. The shop's 5xx error rate stays below 1% up to the divergence point.
- **H4. The control shows none of it.** Unlimited k6 never diverges (by H2's definition) and drops no sessions. Errors are allowed here: near B the database's memory limit starts to bite (0.4% at 1.0 × B in the stress baseline).

Each hypothesis is confirmed only if it holds in **all three** runs of the configuration it names.

**What should come out of it:** a rule for spotting a starved load generator from `k6-resources.csv` and k6's own output.

## 3. Method

- **Scenario:** `k6/experiments/k6-saturation.ts`, an open model: 2 min ramp from 0 to 0.25 × B, then 10 min linear ramp to 1.0 × B. VUs are pre-allocated (989), with up to twice that allowed.
- **Runs:** 6, alternating limited (`--k6-cpus 0.25`, [ADR 0012](../decisions/0012-overlays-and-interventions.md)) and control, three of each, each after the reset protocol with `--require-valid`. This looks for a threshold rather than comparing means at one load, so it uses 3 + 3 instead of [ADR 0007](../decisions/0007-statistics-unit.md)'s 5 + 5. No p-values: with 3 against 3, the smallest possible is 0.1.
- **Warm-up excluded:** the first 150 s.
- **Per 10 s window:**
  - k6: success mean and p95, error rate, sessions started and dropped;
  - k6's container CPU (`k6-resources.csv`, 1 s samples), and its share of throttled CFS periods;
  - Envoy: mean and approximate (bucketed) p95 of its server spans, from the span metrics in Prometheus.
- **Why means for H2:** Envoy's p95 is only known to within a histogram bucket (2, 4, 6, 8, 10, 50 ms …). Its mean is exact. p95s are reported too.
- **Monitoring check:** Prometheus's CPU during each run, after what happened in [experiment 07](07-run-to-run-variance.md#5-analysis).
- **Script:** `src/analysis/experiments/e06_k6_saturation.py`.

## 4. Results

Six valid runs, alternating, each after the reset protocol:
- **Limited (k6 at 0.25 cores):** [`91a3`](../../results/20261210T185904Z-k6-saturation-91a3/), [`267b`](../../results/20261210T192649Z-k6-saturation-267b/), [`c3cf`](../../results/20261210T195421Z-k6-saturation-c3cf/).
- **Control (k6 unlimited):** [`9926`](../../results/20261210T191305Z-k6-saturation-9926/), [`f404`](../../results/20261210T194037Z-k6-saturation-f404/), [`c2de`](../../results/20261210T200807Z-k6-saturation-c2de/).

Numbers: [`data/06-load-generator-saturation.json`](data/06-load-generator-saturation.json). Script: `src/analysis/experiments/e06_k6_saturation.py`. The first 150 s are excluded (shaded in the chart).

![k6's CPU use, mean response time measured by k6 and by Envoy, database restarts and 5xx errors, for three limited and three control runs](img/06-load-generator-saturation.png)

Each cell is the range over three runs.

| Time (load) | Measure | k6 limited | k6 unlimited |
|---|---|---|---|
| **150–240 s** (0.34 × B) | k6's CPU | 0.12 cores | 0.13 cores |
| | CFS periods throttled | 16–18% | none |
| | Mean, timed by k6 | 12.9–13.7 ms | 2.8–2.9 ms |
| | Mean, timed by Envoy | 4.3–4.4 ms | 2.7 ms |
| | p95, timed by k6 | **88–96 ms** | **7.0 ms** |
| **360–450 s** (0.61 × B) | CFS periods throttled | 37–39% | none |
| | Mean, timed by k6 | 30–32 ms | 3.5–3.7 ms |
| | Mean, timed by Envoy | 9.6 ms | 3.4–3.6 ms |
| **630–720 s** (0.94 × B) | Mean, timed by k6 | 94–168 ms | 5.5–5.9 ms |
| | 5xx errors | **14–24%** | **0–0.35%** |
| Whole ramp | astronomy-db restarts (by 720 s) | 19–24 | 0–1 |
| Whole run | Sessions completed, of 19,281 | 18,806 / 19,277 / 19,281 | 19,281 in each |
| Whole run | Sessions dropped | 150 / 0 / 0 | 0 |

| Hypothesis | Predicted | Measured | Verdict |
|---|---|---|---|
| H1: k6 reaches its limit | 0.4–0.7 × B | 0.81–0.85 × B | **not confirmed** (later) |
| H2: k6 and Envoy diverge mid-ramp | ratio rises above 1.5× its start | it starts at 2.9–3.1 and never does | **not confirmed** |
| H3: drops, and ≥ 5% fewer sessions | all three runs | drops in one run; 2.5%, 0.02% and 0% fewer | **not confirmed** |
| H4: control shows none of it | ratio steady, no drops | ratio 1.05–1.07 at the start, at most 1.16; no drops | confirmed |

H3's condition on 5xx errors "up to the divergence point" can't be assessed, because there was no such point.

## 5. Analysis

**The damage started long before k6 "ran out" of CPU.** I expected trustworthy results up to a limit, then a break. There was no break, because the results were already wrong in the first window measured. At 150–240 s k6 averaged 0.12 of its 0.25 cores, under half. It was throttled in only 16–18% of periods. Yet it reported a p95 of about 90 ms for a shop whose real p95 was about 7 ms.

Average CPU hides this. Docker enforces the limit in 100 ms slices. k6 runs on many threads, so a burst of work can spend the whole slice's 25 ms of CPU in a few milliseconds. It's then frozen until the next slice, with responses waiting unread. Any request in flight at that moment gets up to about 90 ms added.

**A starved load generator damaged the system it was testing.** This wasn't predicted. The same arrival plan that the shop handled with 0–1 database restarts caused 19–24, and up to a quarter of requests failed. Those were real failures:
- The catalogue's own timings, which k6 can't influence directly, were 30% higher than in the control at 150–240 s (1.2 against 0.9 ms) and double at 360–450 s.
- The errors are 500s from the shop, and the database restarts are counted by Docker.

**The likely mechanism is bursts** (exploratory). A frozen k6 releases everything that piled up at once. At 360–450 s, limited runs started up to 63–72 requests in a single 10 ms, against 17–18 in the control, at the same average rate. Bursts need more database connections at once, and `astronomy-db`'s 80 MiB limit is the shop's weakest point ([breakpoint](../scenarios.md#breakpoint-errors-not-latency)). The connection count wasn't measured, so this isn't proven.

It fits Envoy's timing too, which was 1.6× the control's from the start. Envoy's figure also includes time spent sending the response to a slow reader, so it isn't a clean measure of the shop.

**k6's own output gave no warning.** For the first 5 minutes, limited runs had no errors and no dropped sessions. Those counts can't show whether each session started on time, and the request bursts above show the traffic came out unevenly. A tester would have reported "the shop's p95 is 90 ms and it falls over at 0.9 × B". Both statements are wrong, and the tool caused both.

**Rules for a trustworthy load generator:**
1. **Don't put a CPU limit on it.** If you must (a Kubernetes pod, a shared CI runner), check throttling, not average CPU. Here 16% of periods throttled was already enough to ruin the results; what level is safe wasn't tested.
2. **Compare the client's timing with the server's.** On this setup a healthy k6 is within 7% of Envoy's mean. At 3× apart, believe neither until you know why.
3. **Don't rely on dropped sessions.** They appeared in one run of three, near the very end.

The lab's other runs give k6 no limit, so none of this applies to them.

## 6. Limitations

- **One kind of starvation:** a hard CFS limit. A machine that's simply busy would delay k6 differently, probably without such regular freezes.
- **The limit was 0.25 cores and the trouble began below the lightest load measured,** so the experiment doesn't locate a safe throttling level.
- Three runs per configuration: enough to see that the pattern repeats, not to put intervals on it.
- k6 dates each request from its end time and duration, both recorded by the starved process, so the burst sizes are approximate.
- Envoy's and the catalogue's means use 30 s rates from 10 s samples, and Envoy's include failed requests while k6's count successes only. Late in the ramp, when many requests fail, the two aren't comparable.
- The frontend's own span metrics were missing for most of every run (a known gap), so the slowdown isn't traced through it.

## 7. Reproduce it yourself (lab)

Time: about 14 minutes per run, so about 1½ hours for six.

```bash
make up
for i in 1 2 3; do
  uv run perflab run --require-valid --experiment load-generator-saturation \
    --k6-cpus 0.25 experiments/k6-saturation.ts
  uv run perflab run --require-valid --experiment load-generator-saturation \
    experiments/k6-saturation.ts
done
uv run python -m analysis.experiments.e06_k6_saturation   # edit LIMITED and CONTROL to your run ids
```

**Watch:**
- **"Lab: k6 load test":** success p95 at tens of milliseconds from the start of a limited run, while the request rate looks perfectly normal.
- **"Lab: USE":** "CPU throttled time" for the `k6-…` container, and later "Container restarts" for astronomy-db.

**Shape to expect:**
- **Limited:** k6's latency several times the control's throughout; database restarts and 500s in the second half.
- **Control:** latency rises gently, and few or no errors.

**Try changing this:**
- Set `--k6-cpus 1`, to look for a limit that does no harm.
- Run `scenarios/load.ts` with `--k6-cpus 0.25`. Expected (untested here): a p95 many times the baseline's 7 ms, with no errors.

## 8. Deviations

- **Corrections, 2026-12-18** (after an external review of the article that uses these results): "every session on schedule" wasn't measured (sessions per window weren't compared with the plan) and is removed. No figure or conclusion changed.
- **Added after seeing the results, labelled exploratory:** the burst sizes, and the catalogue's own timings.
- **H2's starting value turned out to be unusable.** It assumed k6 would be healthy at 150–240 s, and it wasn't. H2 is reported as not confirmed rather than redefined.
- **Monitoring check:** Prometheus stayed at about 0.007 cores in all six runs. Afterwards its heap was 236 MB, above the old limit, at under 1% CPU. So the 512 MB limit ([ADR 0011 amendment](../decisions/0011-observability.md#amendment-2026-12-11-prometheus-gets-512-mb)) did its job for this batch.
