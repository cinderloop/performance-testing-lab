/**
 * EXPERIMENT 06, LOAD GENERATOR SATURATION: a slow ramp from 0.25 × B to 1.0 × B. Run with and
 * without `perflab run --k6-cpus 0.25` (ADR 0012); see docs/experiments/06-load-generator-saturation.md.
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
import { BREAKPOINT_PER_MIN } from "../scenarios/levels.ts";

const QUARTER_B = Math.round(0.25 * BREAKPOINT_PER_MIN);

const PLAN = plan("k6-saturation", "ramping-arrival-rate", 0, [
  { name: "ramp_up", durationS: 120, targetPerMin: QUARTER_B },
  { name: "ramp", durationS: 600, targetPerMin: BREAKPOINT_PER_MIN },
]);

export const options = labOptions(config, {
  scenarios: {
    saturation: {
      executor: "ramping-arrival-rate",
      startRate: 0,
      timeUnit: "1m",
      stages: stages(PLAN),
      // Whole pool up front: VU creation mid-run drops sessions (experiment 04).
      preAllocatedVUs: vusFor(peakPerMin(PLAN), SESSION_S_ESTIMATE, 1),
      maxVUs: vusFor(peakPerMin(PLAN), SESSION_S_ESTIMATE, 2),
      gracefulStop: "30s",
    },
  },
});

export const setup = setupClock;
export default function (): void {
  runSession();
}
export const handleSummary = handleSummaryWithPlan(PLAN);
