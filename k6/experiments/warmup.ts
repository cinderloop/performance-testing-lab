/**
 * EXPERIMENT 05, WARM-UP: how long does latency take to settle after the reset protocol?
 *
 * Load: open model at LOAD_PER_MIN from the first second (no ramp, so a ramp's low early load
 * can't be mistaken for warm-up), held for 10 min. The warm-up window is then found in the raw
 * data (docs/experiments/05-warm-up.md); there are no thresholds, as failing early is a result.
 */

import { labOptions } from "../lib/options.ts";
import { plan, stages, vusFor, peakPerMin } from "../lib/phases.ts";
import {
  config,
  handleSummaryWithPlan,
  runSession,
  SESSION_S_ESTIMATE,
  setupClock,
} from "../scenarios/common.ts";
import { LOAD_PER_MIN } from "../scenarios/levels.ts";

export const STEADY_S = 600;

const PLAN = plan("warmup", "ramping-arrival-rate", LOAD_PER_MIN, [
  { name: "steady", durationS: STEADY_S, targetPerMin: LOAD_PER_MIN },
]);

export const options = labOptions(config, {
  scenarios: {
    warmup: {
      executor: "ramping-arrival-rate",
      startRate: LOAD_PER_MIN,
      timeUnit: "1m",
      stages: stages(PLAN),
      // Pre-allocate the full pool: creating VUs mid-run drops sessions (experiment 04), which
      // would look like a warm-up effect.
      preAllocatedVUs: vusFor(peakPerMin(PLAN), SESSION_S_ESTIMATE, 1),
      maxVUs: vusFor(peakPerMin(PLAN), SESSION_S_ESTIMATE, 3),
      gracefulStop: "30s",
    },
  },
});

export const setup = setupClock;
export default function (): void {
  runSession();
}
export const handleSummary = handleSummaryWithPlan(PLAN);
