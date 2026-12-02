/**
 * EXPERIMENTS 01/02, OPEN MODEL: sessions arrive at LOAD_PER_MIN regardless of response times.
 * See degrade-timeline.ts for the phases and docs/experiments/01-open-vs-closed.md.
 */

import { labOptions } from "../lib/options.ts";
import { plan, stages } from "../lib/phases.ts";
import { config, handleSummaryWithPlan, runSession, setupClock } from "../scenarios/common.ts";
import { LOAD_PER_MIN } from "../scenarios/levels.ts";
import { DEGRADE_PHASES } from "./degrade-timeline.ts";

const PLAN = plan("degrade-open", "ramping-arrival-rate", LOAD_PER_MIN, DEGRADE_PHASES);

export const options = labOptions(config, {
  scenarios: {
    open: {
      executor: "ramping-arrival-rate",
      startRate: LOAD_PER_MIN,
      timeUnit: "1m",
      stages: stages(PLAN),
      // Pre-allocate enough for a 30 s stall at full arrival rate (19.8/s × (30 + 7) s ≈ 730),
      // so drops mean "the pool is full", not "k6 was creating VUs" (experiment 04).
      preAllocatedVUs: 1000,
      maxVUs: 1000,
      gracefulStop: "30s",
    },
  },
});

export const setup = setupClock;
export default function (): void {
  runSession();
}
export const handleSummary = handleSummaryWithPlan(PLAN);
