# ADR 0013: SLO thresholds fail a run, baseline limits only warn

- Status: **Accepted** (2026-12-11, Phase 4; limits reviewed by the owner)

## Context

Phase 2's thresholds were provisional round numbers. They need replacing with limits that follow from a stated goal and from what experiment 07 showed about noise.

Two questions pull in different directions:
- **Is it fast enough for users?** That has nothing to do with this laptop. At normal load the shop is 27–147 times faster than the limits chosen here, so such a limit misses almost every regression.
- **Did it get slower?** That needs limits close to the usual result, which only mean something on this laptop.

## Decision

1. **Two levels.** Example SLOs **fail** the run, as k6 thresholds. Limits about 25% above this laptop's baseline mean **warn**, in `perflab report`. The values are in [thresholds.md](../thresholds.md).
2. **Warnings never fail a run.** k6 can't warn without failing, so they live in the Python report.
3. **The margin is 25%.** Run-to-run CVs of the API p95 were 1–4% ([experiment 07](../experiments/07-run-to-run-variance.md)), but a single run can drift further: the worst baseline run, disturbed by the lab's own monitoring, was 8% above the mean for API calls. At 25%, none of the 11 baseline runs warns.
4. **The breakpoint keeps its own limits** (1% errors; 1000, 500 and 500 ms), separate from the SLOs. Every load level is a fraction of the breakpoint, so tightening its limits could redefine every scenario and make earlier runs incomparable.

## Considered and rejected

- **One set of limits.** Near the baseline, it would fail on another machine for no reason. Near the SLOs, it would miss regressions.
- **A tighter warning, such as 10%.** The page p95's CV alone is 13%, so it would cry wolf.
- **Limits from 2 × SD of the baseline.** It looks rigorous, but an SD from 11 runs is itself imprecise, and one disturbed run inflates it.

## Consequences

- A change below about 25% passes a single run silently. Detecting it takes an interleaved comparison.
- The warn limits expire: a new laptop, demo version or Docker configuration needs new ones, from fresh baseline runs (`src/analysis/experiments/e08_thresholds.py`).
- The SLOs are examples. Nobody has asked real shoppers.
