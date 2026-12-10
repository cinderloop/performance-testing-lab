# Thresholds

Two levels, for two different questions ([ADR 0013](decisions/0013-slo-thresholds.md), evidence in [experiment 08](experiments/08-slo-thresholds.md)):
- **Fail:** would shoppers notice? Example SLOs (service level objectives: the performance promised to users). They don't depend on this laptop.
- **Warn:** is it slower than usual **here**? Limits from this laptop's own baseline runs. On another machine, measure your own.

## The limits

Success p95 over the run:

| What | Fail above | Warn above | Why this SLO |
|---|---|---|---|
| Pages | 300 ms | 3.9 ms | server time for the HTML only, a small part of a one-second page load |
| API calls | 200 ms | 9.3 ms | a page makes 3–10 of these, partly in sequence |
| Feature flags | 100 ms | 0.9 ms | every page waits for them before showing features |
| Checkout | 1000 ms | 17.4 ms | does the most work, and people tolerate a slower "place order" |

Also, with no warning level:

| What | Fail unless |
|---|---|
| Failed requests (`http_req_failed`) | under 0.1% |
| Content checks (`checks`) | over 99% pass |

- **Only successful requests count towards latency.** Fast failures would make it look better, and they have their own limit.
- **Fail limits are k6 thresholds** (`k6/lib/thresholds.ts`), over the whole run including the warm-up.
- **Warn limits are checked by `perflab report`** (`src/analysis/criteria.py`) on load and soak runs, after the 150 s warm-up. A warning never fails a run or makes it invalid.
- **A passing run isn't proof that nothing got slower.** A change has to reach roughly 25% to trigger a warning. For anything smaller, compare several runs ([experiment 07](experiments/07-run-to-run-variance.md)).

## Where they apply

| Scenario | Fail limits (k6) | Computed criterion (`perflab report`, from raw data) |
|---|---|---|
| smoke | all of the above, plus **zero** failed requests and **100%** checks | none |
| load | all of the above | **slower than usual** (warning) |
| stress | none: exceeding them is the point | **recovery** |
| spike | none | **recovery** |
| soak | all of the above | **soak trend**, **slower than usual** (warning) |
| breakpoint | abort conditions only (below) | **breakpoint** |

## Computed criteria

All use **10 s windows** by request start time, matching the 10 s server-side metric resolution. Their tolerances are assumptions, not derived from the SLOs.

**Breakpoint** (its own fixed limits, not the SLOs: every load level is a fraction of the breakpoint they measured):
- A window *fails* when its error rate is ≥ 1%, or when a group with at least 20 successes in the window has a success p95 at or above its limit (page 1000 ms, API 500 ms, flags 500 ms).
- The breakpoint is the planned arrival rate at the start of the last good window before the **first 3 consecutive failing windows** (30 s).

**Recovery (stress, spike):**
- The baseline is the second half of the `baseline` phase: success p95 `p95_b` and error rate `e_b`.
- Recovered means 3 consecutive windows with at least 20 successes, success p95 ≤ max(1.5 × `p95_b`, `p95_b` + 25 ms), and error rate ≤ `e_b` + 1 percentage point.
- Time to recover is measured from the start of the load drop to the start of the first of those windows.
- If it doesn't happen within the 6-minute recovery phase, the result is "not recovered", reported as such.

**Soak trend:**
- Compares success p95 over the last 10 minutes of the steady phase with the first 10 minutes.
- **Degraded** if the ratio is above 1.2.

## Breakpoint stop condition (`k6/scenarios/breakpoint.ts`)

k6 aborts the run (`abortOnFail`, evaluation delayed 60 s) when:
- the error rate exceeds 5%, or
- success p95 exceeds 3 s, or
- more than 100 sessions couldn't start (VUs exhausted).

k6 evaluates thresholds over everything since the start, not per window, so the abort comes **after** the real breaking point. That's fine: it only has to end the run cleanly. The breakpoint itself is computed from the windows above. The ramp's end, 6000 sessions/min after 30 min, bounds the run regardless.
