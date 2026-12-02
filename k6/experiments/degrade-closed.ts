/**
 * EXPERIMENTS 01/02, CLOSED MODEL: a fixed CLOSED_VUS loop sessions back to back, each starting
 * its next session only when the last one ends. Same timeline and same load in steady state
 * as degrade-open.ts. See docs/experiments/01-open-vs-closed.md.
 */

import { labOptions } from "../lib/options.ts";
import { plan } from "../lib/phases.ts";
import { config, handleSummaryWithPlan, runSession, setupClock } from "../scenarios/common.ts";
import { LOAD_PER_MIN } from "../scenarios/levels.ts";
import { CLOSED_VUS, DEGRADE_PHASES } from "./degrade-timeline.ts";

// The plan records the phases (and the rate the closed model is sized for); the executor holds
// VUs, not a rate.
const PLAN = plan("degrade-closed", "constant-vus", LOAD_PER_MIN, DEGRADE_PHASES);

export const options = labOptions(config, {
  scenarios: {
    closed: {
      executor: "constant-vus",
      vus: CLOSED_VUS,
      duration: `${PLAN.totalS}s`,
      gracefulStop: "30s",
    },
  },
});

export const setup = setupClock;
export default function (): void {
  runSession();
}
export const handleSummary = handleSummaryWithPlan(PLAN);
