# Article evidence

Which experiment backs each article topic: the headline result, the chart and the runs. Every experiment page links each run's directory, which holds its `manifest.json`. Numbers are relative to [this laptop](environment.md).

## Part 2: Measuring (Phase 4)

| Topic | Experiment | Headline | Chart |
|---|---|---|---|
| Open vs closed workload models | [01](experiments/01-open-vs-closed.md) | Same 30 s outage, same load: the closed model reported 0.26% errors, the open model 1.89% | [chart](experiments/img/01-open-vs-closed.png) |
| Coordinated omission | [02](experiments/02-coordinated-omission.md) | During the stall the closed model sent 5.4× fewer requests, so it never measured most of the waiting | [chart](experiments/img/01-open-vs-closed.png) (same runs) |
| Percentile pitfalls | [03](experiments/03-percentile-pitfalls.md) | Averaging each endpoint's p95 understates the real p95 by 28%. Averaging identical runs is harmless | [chart](experiments/img/03-percentile-pitfalls.png) |
| Little's Law | [04](experiments/04-littles-law.md) | Holds to within 0.02% at steady load. "138 users" means about one request in flight | [chart](experiments/img/04-littles-law.png) |
| Warm-up | [05](experiments/05-warm-up.md) | The median starts 14–20% high and settles within about two minutes; the p95 shows no warm-up | [chart](experiments/img/05-warm-up.png) |
| Load generator saturation | [06](experiments/06-load-generator-saturation.md) | A k6 short of CPU reported a p95 of about 90 ms for a 7 ms shop, then made the shop fail | [chart](experiments/img/06-load-generator-saturation.png) |
| Run-to-run variance | [07](experiments/07-run-to-run-variance.md) | A real 7.7% slowdown was detected, barely (p = 0.048). Counting requests instead of runs looks 9× more precise than it is | [chart](experiments/img/07-run-to-run-variance.png) |
| SLO-based thresholds | [08](experiments/08-slo-thresholds.md) | The error limit caught every bad run; latency limits alone would have passed most | table only |

**Predictions that failed** are often the better story:
- **01:** the slowdown meant to collapse the shop didn't.
- **05:** warm-up hit the median rather than the p95.
- **06:** k6 was wrong from the start, not from a limit onwards.
- **07:** most of the noise came from the lab's own monitoring.

## Part 3: Diagnosing (Phase 5)

Complete (2026-12-16). Reports follow [the report template](reports/TEMPLATE.md).

| Topic | Experiment | Headline | Chart |
|---|---|---|---|
| Finding a bottleneck | [09](experiments/09-bottleneck-hunt.md), [report](reports/baseline-bottleneck.md) | Raising one memory limit took database restarts from 35 and 38 to none, and exposed the next bottleneck | [chart](experiments/img/09-bottleneck-hunt.png) |
| The observer effect | [10](experiments/10-observer-effect.md) | Turning tracing down cut the API p95 by 11.5% in all five pairs and saved a quarter of a core; the Python service, not the busiest one, paid most | [chart](experiments/img/10-observer-effect.png) |
| Fault injection | [11](experiments/11-fault-injection.md) | The lab saw all five faults within about 20 s, but the SLO gate passed three of them (one with 25% of checkouts failing), and blame went to a caller or a bystander in two | [chart](experiments/img/11-fault-injection.png) |
| Soak test and a leak | [12](experiments/12-leak-soak.md) | A short test and a soak saw the same 1.4 MiB/min leak; only the soak showed it hitting the limit, spilling into swap instead of restarting, and slowing checkout by 36% while every verdict passed | [chart](experiments/img/12-leak-soak.png) |
