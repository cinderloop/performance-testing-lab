# Experiments

Each experiment answers one measurement question with runs from this lab. **The hypothesis is committed before any run or analysis**, in its own commit, so the git history shows what was expected before the data existed. Anything changed after that goes under *Deviations*, dated.

| # | Experiment | Phase | Status |
|---|---|---|---|
| 01 | [Open vs closed workload models](01-open-vs-closed.md) | 4.1 | done: stall under-reported by the closed model; slowdown didn't collapse |
| 02 | [Coordinated omission](02-coordinated-omission.md) | 4.2 | done: closed model recorded 1/5 of the stall's requests |
| 03 | [Percentile pitfalls](03-percentile-pitfalls.md) | 4.3 | done |
| 04 | [Little's Law](04-littles-law.md) | 4.4 | done |
| 05 | [Warm-up](05-warm-up.md) | 4.5 | done: **150 s** excluded |
| 06 | [Load generator saturation](06-load-generator-saturation.md) | 4.6 | done: a CPU-starved k6 gave wrong latencies and broke the shop |
| 07 | [Run-to-run variance](07-run-to-run-variance.md) | 4.7 | done: 7.7% slowdown detected, barely; monitoring caused most of the noise |
| 08 | [SLO-based thresholds](08-slo-thresholds.md) | 4.8 | done: SLOs fail a run, baseline limits warn |
| 09 | [Bottleneck hunt](09-bottleneck-hunt.md) | 5.1 | done: the database's memory limit breaks first |
| 10 | [Observer effect](10-observer-effect.md) | 5.2 | done: full tracing made the API p95 13% slower |
| 11 | [Fault injection](11-fault-injection.md) | 5.3 | done: all 5 faults seen; the SLO gate passed 3, blame wrong in 2 |
| 12 | [A soak test catching a leak](12-leak-soak.md) | 5.4 | done: the leak went to swap; checkout 36% slower after 30 min |

## Rules every experiment follows

- **Numbers come from k6's raw per-request data**, never from dashboards. Each number links to the run whose `manifest.json` it came from.
- **Successes and failures are reported separately**, with the error rate next to every latency.
- **The run is the unit** when comparing configurations ([ADR 0007](../decisions/0007-statistics-unit.md)). Distributions use pooled raw data, never averaged per-run percentiles.
- **Warm-up: the first 150 s** after k6 starts are excluded from steady-state statistics ([experiment 05](05-warm-up.md)). Every result states the window it excluded, including "none" for results computed before 05.
- **Only valid runs** (`manifest.json` → `valid: true`) count. Invalid attempts are listed, not used.
- **Charts share one style** (`src/analysis/charts.py`): readable at phone width, saved as PNG and SVG, with the runs they came from in the caption. Each experiment's script redraws its chart from the committed runs and data files.
- **Results are relative to this laptop** ([environment](../environment.md)): the shape of a result should hold elsewhere, the numbers won't.
- Statistics live in `src/analysis/inference.py`, tested against hand-computed values. Each experiment's analysis script is `src/analysis/experiments/eNN_*.py`, and it writes the numbers and charts the doc uses to `docs/experiments/data/` and `docs/experiments/img/`.

## Template

```markdown
# NN: Title

- Status: pre-registered | running | done
- Pre-registered: <date> (commit <sha>, before any run)

## 1. Question
## 2. Hypothesis and expected outcome
## 3. Method
Scenario, settings, repeats, what's controlled, warm-up excluded, the analysis script.
## 4. Results
Charts and numbers, each linked to its run.
## 5. Analysis
What the results mean, including surprises.
## 6. Limitations
## 7. Reproduce it yourself (lab)
Exact commands, roughly how long, which dashboard panels to watch and when, what the result
should look like in shape (not exact numbers), why it happens, and one or two "try changing this"
variations.
## 8. Deviations
Dated, only if the method changed after pre-registration.
```
