# 04: Little's Law

- Status: **pre-registered**
- Pre-registered: 2026-12-02, before any analysis of the runs below. They were recorded in Phase 2 for other purposes, and their concurrency hasn't been looked at.

## 1. Question

Does the concurrency measured in this lab match Little's Law, L = λ × W? Where it doesn't, why not? And what does the law say about sizing the k6 VU pool?

## 2. Hypothesis and expected outcome

L = λ × W holds for any stable system, whatever the arrival pattern or service-time distribution, as long as the counting is consistent. A gap between the measured L and λ × W therefore says something about the *measurement* (sampling, window edges, what counts as "in the system"), not about the system.

At the **session level**:
- L is the mean number of active VUs, from k6's `vus` gauge, sampled every second.
- λ is sessions completed per second.
- W is the mean `iteration_duration`.

**H1. Steady load holds to within 5%.** Over the steady phase of the load baseline at L = 1186 sessions/min, measured L / (λ × W) is within **0.95–1.05**. I expect a small *positive* bias: measured above predicted, because the gauge counts a VU as active while k6 is handing it its next iteration. The same holds in each 60 s window of the soak baseline's steady hour.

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

*Pending.*

## 5. Analysis

*Pending.*

## 6. Limitations

*Pending.*

## 7. Reproduce it yourself (lab)

*Pending.*

## 8. Deviations

None yet.
