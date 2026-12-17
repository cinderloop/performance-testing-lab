# 04: Little's Law

- Status: **done**
- Pre-registered: 2026-12-02 (commit `c1b653f`), before any analysis of the runs below. They were recorded in Phase 2 for other purposes, and their concurrency hadn't been looked at.

## 1. Question

Does the concurrency measured in this lab match Little's Law, L = λ × W? Where it doesn't, why not? And what does the law say about sizing the k6 VU pool?

## 2. Hypothesis and expected outcome

On this page L is Little's L, the mean number in the system, not the lab's normal load level (called L elsewhere in the lab).

L = λ × W holds for any stable system, whatever the arrival pattern or service-time distribution, as long as the counting is consistent. A gap between the measured L and λ × W therefore says something about the *measurement* (sampling, window edges, what counts as "in the system"), not about the system.

At the **session level**:
- L is the mean number of active VUs, from k6's `vus` gauge, sampled every second.
- λ is sessions completed per second.
- W is the mean `iteration_duration`.

**H1. Steady load holds to within 5%.** Over the steady phase of the load baseline at normal load (1186 sessions/min), measured L / (λ × W) is within **0.95–1.05**. I expect a small *positive* bias: measured above predicted, because the gauge counts a VU as active while k6 is handing it its next iteration. The same holds in each 60 s window of the soak baseline's steady hour.

**H2. Think time dominates.** At the request level, L_http = request rate × mean request duration. That's the mean number of requests actually in flight. I expect L_http to be **under 5% of the session-level L**: almost all of a VU's time is spent in think time (1–3 s between pages), not waiting for the shop. This is why the VU count is a poor proxy for load on the server.

**H3. The law survives overload, but only with the completed rate.** In the stress baseline's plateaus (1.0, 1.25 and 1.5 × B, first 30 s of each excluded):
- With λ = completed sessions/s, the ratio stays within **0.90–1.10**. That's wider than H1 because failures shorten some sessions and phases are shorter.
- With λ = the *offered* (planned) rate, the prediction overshoots, because at 1.25 and 1.5 × B k6 drops sessions (968 dropped in that run). Offered minus completed should match dropped plus in-flight change within a few percent.

**H4. VU pool sizing is generous at normal load.** The scenarios size `maxVUs` with Little's Law and a 20 s session estimate × headroom (`k6/lib/phases.ts`). I expect the measured W at load to be well under 20 s (about 5–10 s), so measured peak VUs are a small fraction of `maxVUs`.

## 3. Method

- **Runs** (all valid Phase 2 baselines; no new runs):
  - load [`20261128T230521Z-load-82b7`](../../results/20261128T230521Z-load-82b7/): steady 120–720 s;
  - soak [`20261201T154911Z-soak-7fc7`](../../results/20261201T154911Z-soak-7fc7/): steady 120–3720 s, in 60 s windows;
  - stress [`20261129T010819Z-stress-555a`](../../results/20261129T010819Z-stress-555a/): plateaus `at_1.0B`, `at_1.25B`, `at_1.5B`, and `baseline`.
- **Data:** `k6-raw.json.gz` of each run. Uses the `vus` points, the `iteration_duration` points (time = session end; start = end − duration), `http_req_duration`, `dropped_iterations` and the plan's t0.
- **Calculation per window [a, b):**
  - λ = sessions ending in the window / (b − a);
  - W = mean duration of those sessions;
  - measured L = mean of `vus` samples in the window;
  - cross-check: L from session intervals, the time-averaged overlap (`mean_concurrency` in `src/analysis/inference.py`).
  - Same for requests.
- **Warm-up excluded:** none beyond the windows above. Experiment 05 hasn't defined one yet; the steady phases start after a 2-minute ramp.
- **Script:** `src/analysis/experiments/e04_littles_law.py`, writing `docs/experiments/data/04-littles-law.json` and the chart.

## 4. Results

Numbers: [`data/04-littles-law.json`](data/04-littles-law.json). Script: `src/analysis/experiments/e04_littles_law.py`.

![Little's Law: soak ratio per minute, stress VUs against the prediction](img/04-littles-law.png)

**Steady load** (sessions):

| Run, window | λ completed | W (mean session) | λ × W | measured L (VU gauge) | ratio | peak VUs |
|---|---|---|---|---|---|---|
| [load-82b7](../../results/20261128T230521Z-load-82b7/), 120–720 s | 19.77 /s | 7.00 s | 138.4 | 138.4 | **0.9998** | 158 |
| [soak-7fc7](../../results/20261201T154911Z-soak-7fc7/), 120–3720 s | 19.77 /s | 6.97 s | 137.8 | 137.8 | **1.0001** | 160 |
| soak-7fc7, each of the 60 minutes | | | | | **0.982 – 1.016** | |

The time-averaged overlap of session intervals agrees with the gauge to within 0.1 VU in both runs.

**Requests at steady load:** 315.7 req/s × 3.03 ms mean = **0.96 requests in flight** on average, which is **0.69%** of the 138 active VUs (soak: 0.67%).

**Stress plateaus** ([stress-555a](../../results/20261129T010819Z-stress-555a/); first 30 s of each excluded):

| Plateau | λ offered | λ completed | W | measured L | ratio (completed) | ratio (offered) | dropped | in-flight change | VU time waiting on HTTP |
|---|---|---|---|---|---|---|---|---|---|
| baseline (1186/min) | 19.77 /s | 19.71 /s | 6.98 s | 138 | 1.001 | 0.998 | 0 | +14 | 0.7% |
| 1.0 × B | 49.43 /s | 49.31 /s | 7.02 s | 347 | 1.003 | 1.000 | 0 | +18 | 1.5% |
| 1.25 × B | 61.80 /s | 52.87 /s | 25.27 s | 1375 | 1.029 | 0.880 | 949 | +387 | 74% |
| 1.5 × B | 74.15 /s | 67.43 /s | 28.77 s | 2154 | **1.110** | 1.010 | 19 | +988 | 80% |

In every plateau, offered − completed = dropped + change in sessions in progress, to within rounding (for example 1,340 ≈ 949 + 387 at 1.25 × B).

**Where the drops happened:**
- All 949 drops at 1.25 × B fell between 815 s and 875 s. They began as active VUs crossed **1,483**, the scenario's `preAllocatedVUs`, and continued while k6 added VUs at about 15–20 per second, up to 2,410.
- The `maxVUs` cap of 4,449 was never reached.

## 5. Analysis

**H1 confirmed, without the predicted bias.**
- At steady load, measured concurrency equals λ × W to within 0.02% over 10 minutes and 0.01% over an hour.
- Each 60 s window is within ±2%. That spread comes from window edges: a session lasts about 7 s, so sessions straddling a minute boundary shift either side by a few percent.
- I predicted the VU gauge would read slightly *high*, because it counts a VU while k6 hands it an iteration. It doesn't, at least not at a level these measurements can see.

**H2 confirmed, and it flips under overload.**
- At normal load a VU spends **0.7%** of its time waiting on the shop and 99.3% in think time and k6 overhead. So "138 VUs" means about one request in flight.
- At 1.25 × B and above, a VU spends **74–80%** of its time waiting on HTTP, because responses take 1.3–1.8 s instead of 3 ms.
- The VU count is therefore a different quantity depending on the load. It's a poor stand-in for "load on the server", and never a capacity figure on its own.

**H3 partly confirmed.**
- With the *completed* rate, the law holds at 1.0 × B (1.003) and 1.25 × B (1.029). At 1.5 × B it misses the pre-registered band, at **1.110**.
- The reason is that the window isn't stationary. During that 150 s, sessions in progress grew by 988, about half the mean concurrency. Little's Law over a finite window holds when the system is in the same state at both ends. Here W comes only from sessions that *finished* inside the window, so it leaves out the long ones still queued at the end and underestimates the true time in system.
- So this isn't a failure of the law. It's an example of how measurements taken during an overload transient mislead. The 1.25 × B window passes only because Envoy and the frontend restarted mid-window (875 s), which emptied the backlog: the VU curve swings between about 900 and 2,400.
- The *offered* rate overshoots at 1.25 × B (0.880), as predicted, because 949 sessions were never started. At 1.5 × B, the offered rate lands at 1.010 by coincidence: the growing backlog happens to offset the gap between offered and completed. The bookkeeping (offered − completed = dropped + backlog growth) balances exactly in every plateau. That's the check worth keeping.

**H4 confirmed, with one surprise.**
- At load, W is 7.0 s, inside the predicted 5–10 s and well under the 20 s sizing estimate. Peak VUs (158) are **13%** of `maxVUs` (1,186) and well under the pre-allocated 396.
- The surprise is in the stress run. **Sessions were dropped long before the VU cap.** All of them were dropped while k6 was creating VUs beyond its pre-allocated pool.
- So `dropped_iterations` doesn't only mean "maxVUs is too low". It can also mean "k6 couldn't create VUs fast enough", which is a load-generator limit, not a property of the system. This feeds experiments 02 and 06: pre-allocate up to the expected peak concurrency whenever drops would be misread.

**Using it:** the VU pool must cover λ × W at the *worst* response time you intend to measure, not the normal one. At load, W = 7 s needs about 140 VUs. At 1.5 × B, W = 29 s would need about 2,150 VUs at the completed rate.

## 6. Limitations

- One run of each scenario. The steady-state result is a near-identity, so that's enough for H1 and H2. The stress numbers describe one overload transient, not a distribution.
- The VU gauge is sampled every second and averaged. Sub-second dynamics aren't visible, which doesn't matter for window averages of 60 s or more.
- Sessions that failed part-way count as completed sessions with a shorter W. This matters only in the overload plateaus.
- The request-level "in flight" figure is from request intervals, which is close to an identity with λ × W for requests. It's used here to compare with VUs, not to test the law.
- No warm-up was excluded beyond the 2-minute ramp; experiment 05 defines one.

## 7. Reproduce it yourself (lab)

Time: about 15 minutes for one load run, plus 1–2 minutes of analysis.

```bash
make up
make run SCENARIO=scenarios/load.ts              # reset + 12 min load run
uv run python -m analysis.experiments.e04_littles_law --load <your load run id>
```

The other two defaults (soak, stress) need those runs' `k6-raw.json.gz`. Get them from the `phase-2-baselines` GitHub release, or pass your own run IDs.

**Watch** (Grafana → Lab: k6 load test):
- "Virtual users" (active): it should settle at about **140**.
- "Sessions completed" should hold at about **1,186 per minute**, which is λ ≈ 19.8 /s.
- Multiply λ by a mean session of about 7 s and you get the VU line.
- On "Lab: load vs system", the shop is serving about 300 req/s at 3 ms, so about **one request in flight** while 140 VUs are "active".

**Shape to expect:**
- The ratio sits within a few percent of 1.0 in every minute of a steady run.
- Under overload, the VU line climbs well above λ × W at the offered rate before k6 starts dropping sessions.
- Offered − completed always equals dropped plus backlog growth.

**Why:** Little's Law is a conservation law. Anything that arrives and isn't dropped is either finished or still inside.

**Try changing this:**
- Raise the think time in `k6/journeys/journeys.ts` (`THINK_MIN_S`/`THINK_MAX_S`). W and the VU count rise in proportion, while the shop's request rate and in-flight requests stay the same. That shows VUs aren't load.
- In `k6/scenarios/stress.ts`, set `preAllocatedVUs` to the expected peak (about 2,500). Expected (untested here): the drops at 1.25 × B mostly disappear, because they came from VU creation, not from the cap.

## 8. Deviations

- **Corrections, 2026-12-18** (after an external review of the article that uses these results): the normal load level was written "L" in H1, the same letter as Little's L; it's now written out, and a note above says which L this page means.
- 2026-12-02: H2's reasoning gives think time as "1–3 s between pages"; the journeys use **1–5 s** (`THINK_MIN_S`, `THINK_MAX_S`). The prediction (under 5%) and the method are unchanged.
- 2026-12-02: the script takes run IDs as arguments (`--load`, `--soak`, `--stress`) so the lab section can use your own runs. The defaults are the runs above.
