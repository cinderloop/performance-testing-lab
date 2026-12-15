# 11: Fault injection

- Status: **pre-registered**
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

*Pending.*

## 5. Analysis

*Pending.*

## 6. Limitations

*Pending.*

## 7. Reproduce it yourself (lab)

*Pending.*

## 8. Deviations

None yet.
