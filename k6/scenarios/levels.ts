/**
 * Load levels, in sessions per minute (docs/workload-model.md, "Load levels").
 *
 * BREAKPOINT_PER_MIN is MEASURED by the breakpoint scenario on this machine (see the run it
 * comes from in docs/scenarios.md). Every other level is a stated fraction of it. On another
 * machine, run the breakpoint scenario first and update this one number.
 */

/**
 * Highest arrival rate the baseline sustained: run 20261128T224313Z-breakpoint-9e49 (valid), the
 * planned rate at the last good 10 s window before 3 consecutive failing ones. One run, so its
 * run-to-run variance is unknown until Phase 4.7.
 */
export const BREAKPOINT_PER_MIN = 2966;

/** ASSUMPTION: "normal" load = 40% of the breakpoint, i.e. a system running with 2.5× headroom. */
export const LOAD_PER_MIN = Math.round(BREAKPOINT_PER_MIN * 0.4);
