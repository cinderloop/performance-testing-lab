# 12: A soak test catching a leak

- Status: **done** (2026-12-15)
- Pre-registered: 2026-12-15, before any of the runs below. Predictions come from reading the flag's code in the pinned demo (3.1.0), the baseline soak ([`7fc7`](../../results/20261201T154911Z-soak-7fc7/notes.md)) and the load runs of [experiment 10](10-observer-effect.md). The leak's rate wasn't measured beforehand.

## 1. Question

A memory leak grows slowly. What does an hour-long soak test show about it that a 12-minute load test doesn't, and how do memory and latency look on the USE dashboard while it grows?

## 2. Hypothesis and expected outcome

**The leak.** With `emailMemoryLeak` on, the email service (Ruby) stops clearing its test mailer, so it keeps every confirmation email it has sent. The variant multiplies each email's size with padding. **`1x` adds no padding**: the service simply keeps every real email, the plainest kind of leak.
- At load L there are about 2 checkouts, so 2 emails, a second.
- `email` has a 100 MiB memory limit and uses about 52 MiB at L without the leak. In the baseline soak, its memory changed by under 10% over the hour.
- Checkout calls the email service and **ignores its errors**: a failed email is logged, and the order still succeeds. So shoppers shouldn't notice the leak until `email` is so slow that checkout waits for it.

Each email held in memory is the rendered confirmation (the template alone is 1.9 KB) plus Ruby's mail objects and headers. **My estimate is 5–25 KB an email, so 0.6–3 MiB a minute.**

**Runs**, both with the flag at `1x` from the moment k6 starts:
- **Short:** `scenarios/load.ts`, 2-minute ramp, 10 minutes at L.
- **Soak:** `scenarios/soak.ts`, 2-minute ramp, 60 minutes at L.

**Predictions:**
- **H1. The leak is visible in both, as a straight line.** `email` memory rises roughly linearly from the start of load, at **0.6–3 MiB a minute**, with similar slopes in both runs (within a factor of 1.5).
- **H2. The short test misses it.** In the load run, `email` stays below 90% of its limit and doesn't restart. The run passes its SLO thresholds, and none of the "slower than usual" warnings in `perflab report` fire. On the USE dashboard, the leak is a rising line that is easy to read as warm-up.
- **H3. The soak test hits the limit.** In the soak run, `email` reaches its memory limit and restarts at least once, the first time **20–60 minutes** after load starts. After each restart its memory starts again from about 50 MiB: a sawtooth.
- **H4. The soak's own verdict still passes.** Errors stay under the 0.1% SLO, because checkout doesn't fail when email does. The soak trend (success p95 of all requests over the last 10 minutes against the first 10) stays under the 1.2 that counts as degraded, because only about 1 request in 160 is a checkout.
- **H5. Checkout gets slower.** As `email`'s heap grows, Ruby's garbage collector has more to do and each email call takes longer. The `api_checkout` success p95 over the last 10 minutes of the soak's steady phase is **at least 20% higher** than over the first 10. Restarts may break this up: the p95 resets with the memory.

## 3. Method

- **Runs:** one of each, after the reset protocol, with `--require-valid`, `--experiment leak-soak` and `--intervene 0:flag:emailMemoryLeak:1x` ([ADR 0012 amendment](../decisions/0012-overlays-and-interventions.md#amendment-2026-12-15-feature-flags-as-interventions)). The runner turns the flag off when k6 ends; the next reset restores all flags.
- **References:** the baseline soak [`7fc7`](../../results/20261201T154911Z-soak-7fc7/notes.md) (its memory series are in its notes; Prometheus no longer holds them) and the five tracing-on load runs of experiment 10.
- **Memory:** `email`'s `container_memory_usage_total_bytes` and `container_memory_percent_ratio` (the "Lab: USE per container" panels) at 10 s; the slope is a least-squares line over the steady phase, or up to the first restart.
- **Latency:** per-endpoint success p95 from k6's raw data, in 10 s buckets and over the first and last 10 minutes of the steady phase; the soak trend as `perflab report` computes it.
- **One run each.** The question is what each kind of test shows, not how large the effect is.
- **Not measured:** other variants (`10x` and up fill the 100 MiB much faster), other loads, or a leak in a service on the request path.
- **Script:** `src/analysis/experiments/e12_leak_soak.py`.

## 4. Results

Two valid runs on 2026-12-15, each after the reset protocol, the flag at `1x` from k6's start (flagd served it within 0.4 s) until k6 ended:
- **Short:** [`09db`](../../results/20261215T164547Z-load-09db/), `scenarios/load.ts`.
- **Soak:** [`9e80`](../../results/20261215T165923Z-soak-9e80/), `scenarios/soak.ts`.

Numbers: [`data/12-leak-soak.json`](data/12-leak-soak.json). Script: `src/analysis/experiments/e12_leak_soak.py`. Latency excludes the first 150 s. Memory is `container_memory_usage_total_bytes` at 10 s, what the "Lab: USE per container" dashboard shows. **It doesn't include swap** (see Analysis). After the soak, `email`'s memory and swap were read from its cgroup: [`12-evidence/email-cgroup-after-soak.txt`](data/12-evidence/email-cgroup-after-soak.txt).

![email's memory and checkout's per-minute p95 in both runs: memory climbs at the same rate in both, then levels off below the limit after 30 minutes of the soak, when checkout's latency starts to spike](img/12-leak-soak.png)

| | Short (12 min) | Soak (62 min) |
|---|---|---|
| `email` memory at start → end (max) | 42 → 64 MiB (65 MiB) | 43 → 87 MiB (98 MiB) |
| Slope over the steady phase (pre-registered) | **1.31 MiB/min** | **0.53 MiB/min** |
| Slope until memory first reached 90 MiB (exploratory) | — (never reached) | 1.45 MiB/min, reached at 30.3 min |
| `email` restarts | 0 | **0** |
| `email` swap after the run | not read | **64 MiB** (limit 100 MiB); 4,740 times at its memory limit, 0 OOM kills |
| k6 errors | 0 | 0 |
| SLO thresholds | pass | pass |
| "Slower than usual" warnings | none | none |
| Soak trend (all requests, p95 last/first 10 min) | not applicable | 7.09 → 7.01 ms, **0.99** |
| `api_checkout` p95, first → last 10 min of the steady phase | — | **14.3 → 19.5 ms (+36%)** |

For comparison, the baseline soak without the leak ([`7fc7`](../../results/20261201T154911Z-soak-7fc7/notes.md)): `email` memory changed by under 10% over the hour, and `api_checkout` p95 went from 13.9 to 13.2 ms (−5%).

| Hypothesis | Predicted | Measured | Verdict |
|---|---|---|---|
| H1: linear growth, 0.6–3 MiB/min, similar in both (within 1.5×) | | 1.31 and 1.45 MiB/min until the limit; 0.53 over the soak's whole steady phase | **partly confirmed**: in range and linear until the limit, but not over the window as pre-registered |
| H2: the short test misses it | below 90%, no restart, passes, no warnings | 65% max, no restart, passed, no warnings | confirmed |
| H3: the soak hits the limit and restarts, first at 20–60 min | | within 10% of the limit from about 30 min; **never restarted** | **not confirmed** |
| H4: the soak's own verdict passes | | 0 errors, trend 0.99 | confirmed |
| H5: checkout p95 at least 20% higher in the last 10 min | | +36% | confirmed, but not for the predicted reason |

## 5. Analysis

**Both tests saw the same leak; only the soak saw what it does.** For the first 12 minutes the two runs are indistinguishable: `email`'s memory climbed by about 1.3–1.5 MiB a minute, roughly the 2 emails a second it keeps, at 11–12 KB each. The short run ended at 65% of the limit, passed every check, and raised no warning (H2). A rising line that has 35 points of headroom left looks like warm-up or a cache filling. Nothing in the short test would make anyone look twice.

**The limit wasn't a limit: memory went to swap.** I predicted that `email` would be killed at its 100 MiB limit and restart (H3). It never was.
- Docker gives every container with a memory limit the same again in swap, unless the compose file says otherwise. All 27 limited containers in this lab have it ([environment](../environment.md#resource-limits)).
- From about 30 minutes, at the limit (the cgroup's own count of memory includes some file cache), the kernel moved `email`'s oldest memory to swap instead of killing it: it hit the limit 4,740 times and was killed 0 times. Just after the soak, 64 MiB of its memory was in swap.
- The dashboard's memory metric doesn't include swap. So the USE panel showed memory **level off at 80–98%**, apparently stable, while the leak went on: memory plus swap after the run was about 150–160 MiB, against 52 MiB at the start of load.
- Extrapolating the 1.45 MiB a minute (exploratory): the 100 MiB of swap would run out about 100 minutes after load starts, and only then would `email` be killed. A one-hour soak at this load doesn't get there.

**What the soak did catch was latency, after the limit.** Checkout's p95 stayed at about 14 ms for the first 30 minutes, while memory grew by 40 MiB. Then, from the minute memory first reached the limit, it began to spike every few minutes, to 20–27 ms. Between spikes it rose too, to 17–20 ms by the end: +36% over the last 10 minutes (H5).
- H5 came true, but its reasoning didn't. I predicted that a bigger heap would slow Ruby's garbage collector gradually. Latency didn't move while the heap grew. It moved once the heap began to be swapped. A plausible reading, not tested here: each full garbage collection walks every object, including the old emails now in swap, and waits for them to be read back.
- The baseline soak's checkout p95 fell 5% over its hour, so a 36% rise isn't ordinary drift.

**The soak's own verdict passed anyway** (H4). The soak trend compares all requests' p95, and checkout is about 1 request in 160: its rise was lost in the rest (ratio 0.99). No request failed, because checkout doesn't wait for a failed email, and no email failed, because `email` never stopped.

**What a soak test needs to catch a leak:**
- **Look at slopes, not limits.** The leak was visible in both runs as a steady 1.3–1.5 MiB a minute, at 65% of the limit. Projecting that slope to the limit says "about 40 minutes", without waiting for it.
- **Trend per endpoint, not overall.** The overall p95 was flat; checkout's rose 36%.
- **Watch swap, or turn it off.** With swap, a memory limit doesn't stop a leak; it slows the service down. Setting `memswap_limit` equal to `mem_limit` makes the limit real, and makes the leak end in a restart that every detector sees.
- **Run long enough to reach the consequence.** The first symptom shoppers could feel appeared at 30 minutes, after the whole of the short test.

## 6. Limitations

- **One run each, one variant (`1x`), one load.** A faster leak (`10x` and up) would reach the limit inside a short test.
- **Swap was read once, just after the soak**, from the cgroup. The lab's metrics don't collect swap, so how fast it filled during the run isn't measured.
- **The swap explanation of the latency** is the most plausible one, not a tested one. Profiling the Ruby process, or a soak with swap turned off, would test it.
- **The leaking service is off the request path.** A leak in a service that every request calls would show up sooner and more widely.
- **The baseline soak is 14 days older** and ran with an older Prometheus limit; its memory series are only in its notes.

## 7. Reproduce it yourself (lab)

Time: about 14 minutes for the short run and 65 minutes for the soak.

```bash
make up
uv run perflab run --require-valid --experiment leak-soak \
  --intervene 0:flag:emailMemoryLeak:1x scenarios/load.ts
uv run perflab run --require-valid --experiment leak-soak \
  --intervene 0:flag:emailMemoryLeak:1x scenarios/soak.ts
uv run python -m analysis.experiments.e12_leak_soak   # edit SHORT and SOAK to your run ids
docker exec email cat /sys/fs/cgroup/memory.swap.current   # straight after the soak
```

**Watch:**
- **"Lab: USE per container",** memory % of limit, `email`: a straight climb, then a flat, noisy band just under 100%.
- **"Lab: k6 load test":** p95 by endpoint; checkout starts to spike once `email` levels off.

**Shape to expect:** the two runs overlap for 12 minutes. Only the soak shows the levelling off and the checkout spikes.

**Try changing this:**
- Add `memswap_limit: 100M` for `email` in `demo/compose.lab.yaml` and repeat the soak: the leak should end in restarts.
- Use `10x`: the short test catches it too.

## 8. Deviations

- **H1's slope window.** The pre-registered slope runs over the whole steady phase, or up to the first restart. There was no restart, and the memory metric levelled off at the limit, so that slope (0.53 MiB a minute) averages the leak with the plateau. The slope until memory first reached 90 MiB (1.45 MiB a minute) is added as an exploratory measure, chosen after seeing the data.
- **Swap was read by hand** after the soak (cgroup files), because the lab doesn't collect it. It wasn't planned.
