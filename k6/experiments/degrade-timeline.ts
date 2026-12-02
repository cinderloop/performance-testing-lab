/**
 * EXPERIMENTS 01 and 02: the shared timeline. The same phases run under an open and a closed
 * model; the runner applies the interventions (`perflab run --intervene`, ADR 0012) at these
 * offsets from k6's start, and the analysis reads the phases from scenario-plan.json.
 */

import type { Phase } from "../lib/phases.ts";
import { LOAD_PER_MIN } from "../scenarios/levels.ts";

/** Concurrency at L measured in experiment 04 (λ × W = 19.77/s × 7.0 s). */
export const CLOSED_VUS = 138;

/**
 * The stall (experiment 02) comes first, while the shop is healthy: in calibration, a CPU limit at
 * the slowdown level pushed astronomy-db past its memory limit into a restart loop that outlasted
 * the limit itself.
 */
export const DEGRADE_PHASES: readonly Phase[] = [
  { name: "steady", durationS: 240, targetPerMin: LOAD_PER_MIN },
  { name: "stall", durationS: 30, targetPerMin: LOAD_PER_MIN },
  { name: "recovery_1", durationS: 120, targetPerMin: LOAD_PER_MIN },
  { name: "slowdown", durationS: 180, targetPerMin: LOAD_PER_MIN },
  { name: "recovery_2", durationS: 180, targetPerMin: LOAD_PER_MIN },
];
