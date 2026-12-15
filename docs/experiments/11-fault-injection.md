# 11: Fault injection

- Status: **done** (2026-12-15)
- Pre-registered: 2026-12-15, before any of the runs below. Predictions come from reading each flag's code in the pinned demo (3.1.0) and from earlier runs, not from trying the faults.

## 1. Question

When something breaks inside the shop during a load test, does the lab notice? For five of the demo's fault flags: which of the lab's signals reveal the fault, how quickly, and do they point at the right service? Faults nothing reveals are blind spots, and are reported as such.

## 2. Hypothesis and expected outcome

**The faults** (what the code does, at this lab's load L):

| Flag | Variant | What it does | Faulty service |
|---|---|---|---|
| `paymentFailure` | `25%` | The payment service throws on 25% of charges, so those checkouts fail. Checkout is about 2 requests a second, 0.6% of all requests. | `payment` |
| `productCatalogLockContention` | `on` | Every 10 s, product-catalog checks the flag. When it's on, it holds an exclusive lock on the products table for 30 s, then takes it again within 10 s. Every catalogue query waits behind it. | `product-catalog` (the lock), seen in `astronomy-db` |
| `adHighCpu` | `on` | The ad service (Java) starts 4 threads that compute in a loop. `ad` has no CPU limit, and the VM has 16 CPUs. | `ad` |
| `recommendationCacheFailure` | `on` | On half of the requests, recommendation (Python) appends the product list to a cache, then appends another quarter of the cache, so it grows by 25% each time: a memory leak that grows exponentially. `recommendation` has a 500 MiB limit. | `recommendation` |
| `kafkaQueueProblems` | `on` | Every checkout also sends 100 extra Kafka messages, and fraud-detection sleeps 1 s per message. About 200 messages arrive a second and 1 is consumed, so the queue grows without limit. Nothing a shopper waits for reads that queue. | `kafka` → `fraud-detection` |

**The signals** ("detectors"), each with a fixed rule. "Before" means 150–360 s of the same run, after the warm-up and before the fault.
- **D1, k6's verdict:** the run's SLO thresholds ([ADR 0013](../decisions/0013-slo-thresholds.md)) fail. This is all a pipeline gate would see.
- **D2, k6 over time:** in 10 s buckets of k6's raw data, any endpoint's error rate is above 1%, or its success p95 is more than twice its "before" value, for 3 buckets in a row.
- **D3, RED per service** (span metrics, the "Lab: RED per service" dashboard): a service's error-span rate is above 1% of its calls, or its span p95 more than doubles, for 30 s.
- **D4, USE per container** (the "Lab: USE per container" dashboard): a container's CPU more than doubles and rises by at least 0.1 cores, or its memory rises by 20 points of its limit, or it restarts.
- **D5, saved traces:** the traces the runner keeps of failed and slowest requests show an error or a span over 1 s.

**Time to detect** is from the flag being in effect to the start of the first bucket that meets the rule. **Blame** is the service that a detector's own evidence points to first: the service whose RED or USE signal fires, or the deepest span with the error or the delay. It is right if it names the faulty service in the table above.

**Predictions:**

| Flag | D1 SLO verdict | D2 k6 over time | D3 RED | D4 USE | D5 traces | Blame |
|---|---|---|---|---|---|---|
| `paymentFailure` | **passes** (about 0.09% errors, under the 0.1% limit) | `api_checkout` errors, < 30 s | `payment` errors, < 30 s | nothing | error in `payment` | right |
| `productCatalogLockContention` | fails | catalogue endpoints, < 40 s | `product-catalog` slow or failing, < 40 s | `astronomy-db` memory | slow database calls from `product-catalog` | right service, but no signal shows the lock itself |
| `adHighCpu` | passes | nothing | nothing | `ad` CPU (to about 4 cores), < 30 s | nothing | right (USE only) |
| `recommendationCacheFailure` | fails | `api_recommendations`, < 60 s | `recommendation` slow, < 60 s | `recommendation` memory and restarts, < 120 s | slow or failing `recommendation` spans | right |
| `kafkaQueueProblems` | passes | nothing | nothing | nothing | nothing | **blind spot** |

Summed up:
- **H1.** Four of the five faults are detected by at least one detector, `kafkaQueueProblems` by none. The Kafka consumer lag is in Prometheus (`kafka_consumer_group_lag*`), but on no lab dashboard and in no k6 result.
- **H2.** **The SLO gate passes for three of the five**, including 25% of checkouts failing.
- **H3.** For every detected fault, the first detector to fire blames the right service.
- **H4.** Only USE sees `adHighCpu`: a service can burn four cores without a user noticing at this load.

## 3. Method

- **Scenario:** `scenarios/load.ts` (2-minute ramp to L, 10 minutes steady), unchanged.
- **Runs:** one per flag, five in total, each after the reset protocol, with `--require-valid` and `--experiment fault-injection`. The fault starts at 360 s with `--intervene 360:flag:<flag>:<variant>` ([ADR 0012 amendment](../decisions/0012-overlays-and-interventions.md#amendment-2026-12-15-feature-flags-as-interventions)) and stays on until k6 ends; the runner then turns it off.
- **Reference:** the five tracing-on runs of [experiment 10](10-observer-effect.md), the same scenario with no fault, say what each detector does without a fault (false alarms).
- **One run each** is enough for "detected or not": the faults are meant to be large. Times to detect come from one run and are reported as such.
- **Not measured:** faults at other loads or variants, or faults that start before the warm-up ends.
- **Script:** `src/analysis/experiments/e11_fault_injection.py`.

## 4. Results

Five valid runs on 2026-12-15, one per fault, each after the reset protocol. In every run flagd served the new variant 1.1–2.4 s after 360 s (times are measured from then), and the flag was turned off again after k6 ended.
- [`d653`](../../results/20261215T141504Z-load-d653/) `paymentFailure` 25%, [`9587`](../../results/20261215T142840Z-load-9587/) `productCatalogLockContention`, [`5fe2`](../../results/20261215T144233Z-load-5fe2/) `adHighCpu`, [`4ed0`](../../results/20261215T145611Z-load-4ed0/) `recommendationCacheFailure`, [`74cd`](../../results/20261215T152353Z-load-74cd/) `kafkaQueueProblems`.
- One invalid attempt, not used: [`d907`](../../results/20261215T151000Z-load-d907/) (see Deviations).

Numbers: [`data/11-fault-injection.json`](data/11-fault-injection.json). Script: `src/analysis/experiments/e11_fault_injection.py`. Server-side signals are 10 s samples, so times to detect are good to about 10 s, not better.

![For each fault, when each detector first fired and what it pointed at](img/11-fault-injection.png)

**What each fault did** (means from 30 s after the fault to the end of the run, against 150–360 s):

| Fault | k6 errors after warm-up | Main effect |
|---|---|---|
| `paymentFailure` 25% | 183 (0.10%), all HTTP 422 from checkout | `payment` and `checkout` error spans 0% → 27% |
| `productCatalogLockContention` | 1,396 (0.77%): 1,320 HTTP 500, 76 timeouts | `astronomy-db` restarted 8 times, every 40 s; errors came in one 10 s burst per restart |
| `adHighCpu` | 0 | `ad` CPU 0.03 → 4.02 cores; `ad` span p95 unchanged (1.90 ms) |
| `recommendationCacheFailure` | 18,925 (10.6%): HTTP 500 and timeouts | `recommendation` memory 14% → 100% of its limit, about 25 restarts; its span rate 64/s → 0.2/s; `frontend` memory 57% → 92%; `astronomy-db` restarted 4 times |
| `kafkaQueueProblems` | 1 (a single 503) | fraud-detection's consumer lag 0 → 69,488 messages; its span p95 91 ms → 1,380 ms, its rate 4/s → 1/s; `accounting` CPU 0.005 → 0.17 cores |

**Detectors against predictions:**

| Fault | D1 SLO gate | D2 k6 over time | D3 RED | D4 USE | D5 traces |
|---|---|---|---|---|---|
| `paymentFailure` | passes ✓ | `api_checkout` errors, ≤ 10 s ✓ | `checkout` errors at ~20 s, `payment` at ~50 s ✓ | nothing ✓ | 24 of 49 traces: error in `payment` ✓ |
| `productCatalogLockContention` | fails ✓ | **missed** ✗ | **missed** ✗ | `astronomy-db` restart, ~20 s (predicted memory) | 25 of 50; deepest error mostly in `frontend` ✗ |
| `adHighCpu` | passes ✓ | nothing ✓ | nothing ✓ | `ad` CPU, ≤ 10 s ✓ | nothing ✓ |
| `recommendationCacheFailure` | fails ✓ | `api_cart_get` p95, `api_recommendations` errors, `api_ads` p95, ≤ 10 s ✓ | `frontend-proxy` errors and `product-catalog` p95, ~20 s; never `recommendation` ✗ | `recommendation` memory ~20 s, restarts from ~30 s ✓ | 33 of 50: failed call from `frontend` to the recommendation service ✓ |
| `kafkaQueueProblems` | passes ✓ | nothing ✓ | **`fraud-detection` p95, ≤ 10 s** ✗ | **`accounting` CPU, ~20 s** ✗ | nothing ✓ |

✓ = as predicted, ✗ = not as predicted.

| Hypothesis | Predicted | Measured | Verdict |
|---|---|---|---|
| H1 | 4 of 5 detected; `kafkaQueueProblems` by none | **5 of 5** detected; Kafka by RED within 10 s | **not confirmed** |
| H2 | SLO gate passes for 3 of 5, including 25% failed checkouts | passes for `paymentFailure`, `adHighCpu`, `kafkaQueueProblems` | confirmed |
| H3 | the first detector to fire blames the right service, for every fault | right for 3 (lock contention, ad, Kafka); wrong for `paymentFailure`; split for `recommendationCacheFailure` | **not confirmed** |
| H4 | only USE sees `adHighCpu` | only D4 fired | confirmed |

For H3, "first detector" means the first of D3 and D4, the detectors that name a service. D2 names an endpoint, and D1 and D5 come at the end of the run.

**False alarms.** The same rules on the five fault-free runs of experiment 10, with a pretend fault at 360 s:
- D1, D2 and D5 never fired.
- D3 and D4 each fired once, both in the same run ([`5c06`](../../results/20261214T235806Z-load-5c06/)): `checkout` span p95 120 s after the pretend fault, and `opensearch` CPU at 150 s.
- In one more run ([`793f`](../../results/20261214T233055Z-load-793f/)), `otel-collector` memory already met D4's rule before 360 s, so it doesn't count.

## 5. Analysis

**The lab saw every fault, and mostly within 20 s.** That includes the Kafka fault I predicted would be a blind spot (H1). Fraud-detection's consumer spans appear to include the 1 s sleep per message: the RED dashboard showed its p95 jump from 91 ms to 1.4 s at once. The prediction assumed nothing on the dashboards covered Kafka. The consumer lag itself, 69,000 messages and growing, still isn't on any lab dashboard. What reveals the fault is a side effect of how fraud-detection was written.

**The SLO gate is the weakest detector.** It passed three runs with a real fault in them (H2):
- **`paymentFailure`:** 183 shoppers in six minutes couldn't pay, yet the run passed. Checkout is 0.6% of requests, so a quarter of them failing is 0.09% of all requests, under the 0.1% limit. Per-endpoint error limits on the journeys that matter (checkout, add to cart) would have caught it.
- **`adHighCpu`:** passing is fair: no shopper was affected at this load. The service quietly took 4 cores, a quarter of the VM, and the ad p95 didn't move. Only USE saw it (H4). At a higher load, or with a CPU limit on `ad`, the same fault would turn into latency.
- **`kafkaQueueProblems`:** the shop worked, and the backlog grew by about 200 messages a second. A gate on user-facing results can't see work that is queued for later.

**Blame went wrong in two characteristic ways** (H3):
- **The caller lights up first.** With `paymentFailure`, `checkout` crossed the 1% error rule about 30 s before `payment` did, although both had 27% error spans. Why `payment`'s series took longer to stay above the line for 30 s isn't traced here. A RED panel sorted by error rate shows both, and the traces (D5) named `payment` in all 24 traces with an error. Errors propagate up the call chain, so the deepest erroring service, not the first on a list, is the suspect.
- **A dead service is silent.** With `recommendationCacheFailure`, `recommendation` was being killed every 10–20 s and barely produced spans: 0.2 a second instead of 64. Span-based RED can only flag services that report spans, so it flagged `frontend-proxy` and `product-catalog`, where the side effects showed. USE named `recommendation` at the same time, by its memory, then by its restarts. RED and USE disagreed, and the one that measures the container won.

**The lock was invisible; its consequence looked like a known problem.** `productCatalogLockContention` never showed up as slowness:
- Blocked queries held their connections, and product-catalog, which has no pool limit, opened more. Postgres reached its 80 MiB memory limit and restarted, at each 30 s lock plus 10 s re-check: 8 restarts, 40 s apart.
- The errors came in single 10 s bursts with clean buckets between them. D2 and D3 needed three bad buckets in a row and missed them. The pre-registered rules were written for steady faults, not periodic ones.
- What USE showed was database restarts, exactly the symptom of [experiment 09](09-bottleneck-hunt.md)'s memory limit. Someone reading the dashboards would raise the memory limit, which would hide the lock, not fix it. Only Postgres (`pg_locks`, `pg_stat_activity`) or product-catalog's logs ("holding ACCESS EXCLUSIVE lock") would show the cause. Neither is on the dashboards.
- The saved traces pointed mostly at `frontend` (22 of 25), because during a restart product-catalog fails fast and the deepest span marked as an error is the frontend's.

**Faults spread.** The recommendation leak also restarted `astronomy-db` 4 times, for a reason not traced here, and raised `frontend` memory to 92%. The Kafka fault raised `accounting`'s CPU (another consumer of the same topic) from 0.005 to 0.17 cores. Detectors fire on symptoms wherever they land, and the first to fire isn't always where the fault is.

**The detectors are cheap to fool, both ways.** In five fault-free runs, D3 and D4 each raised one false alarm, both in the same run. With rules this simple, a dashboard alarm needs a second look before anyone acts on it.

**What to take from it:**
- Don't rely on a run's pass/fail alone. Add per-journey error limits for the journeys that make money.
- Use RED and USE together. RED can't flag a silent service, and USE can't see errors.
- Read traces from the deepest error, not the first service on a list.
- Put queue lag and database locks on a dashboard. Here they would have shown two of the five causes directly.

## 6. Limitations

- **One run per fault.** "Detected or not" is clear for faults this large; times to detect are single values with 10 s resolution.
- **One load level and one variant per flag.** A 10% payment failure rate or a lower load would be harder to see.
- **The faults start after the warm-up and stay on.** Faults that come and go, or start under a cold system, aren't tested.
- **Simple, fixed rules.** Real alerting would use different thresholds and windows. The point here is what the lab's signals can show, not a tuned alert set.
- **Blame for D5** uses the deepest error or slow span in each saved trace. It can name the caller of a crashed service, as it did for recommendation, and is read with the operation's name.
- **Saved traces are a sample:** 25 failed and 25 slowest requests per run, from the end of the run.

## 7. Reproduce it yourself (lab)

Time: about 13½ minutes per run, so about 70 minutes for five.

```bash
make up
for f in paymentFailure:25% productCatalogLockContention:on adHighCpu:on \
         recommendationCacheFailure:on kafkaQueueProblems:on; do
  uv run perflab run --require-valid --experiment fault-injection \
    --intervene "360:flag:$f" scenarios/load.ts
done
uv run python -m analysis.experiments.e11_fault_injection   # edit FAULTS to your run ids
```

**Watch,** from 6 minutes in:
- **"Lab: RED per service":** `checkout` and `payment` errors; `fraud-detection` duration; `recommendation` going quiet.
- **"Lab: USE per container":** `ad` CPU; `recommendation` memory and restarts; `astronomy-db` restarts.
- **Jaeger:** failed checkouts end in `payment`'s `charge` span.

**Shape to expect:** every fault visible somewhere within about 20 s. The run fails only for the lock contention and the cache leak.

**Try changing this:**
- `paymentFailure` at `10%`: does anything still fire?
- Add a per-endpoint error threshold for `api_checkout` to `k6/lib/thresholds.ts`, and rerun `paymentFailure`.
- Query `max by (group) (kafka_consumer_group_lag_sum_ratio)` in Prometheus during the Kafka fault.

## 8. Deviations

- **The fifth run was repeated.** The first attempt ([`d907`](../../results/20261215T151000Z-load-d907/)) was invalid: after the run, a macOS process (`PerfPowerService`) was using 42% CPU. Its flag change had worked. It was repeated once conditions settled ([`74cd`](../../results/20261215T152353Z-load-74cd/)); only the valid run is used.
- **Standing alarms don't count as detections.** The rules didn't say what happens if a signal already meets its rule before the fault. The analysis reports those as standing alarms rather than detections. This affected no fault run, only one reference run (`otel-collector` memory in `793f`).
- **D3 ignores services with under 1 span a second,** as the RED dashboard does, so that a lone error doesn't read as 100%.
- **H3 is judged on D3 and D4,** the detectors that name a service (see Results). The pre-registration said "the first detector to fire" without saying that D2 names endpoints.
- **Kafka lag was queried** for the blind-spot check, though it isn't one of the five detectors. It is reported as context, not as a detection.
