# Reports

A report turns experiments into a decision: what is wrong, how sure we are, and what to do. Experiments ([docs/experiments](../experiments/README.md)) answer one measurement question each; a report can draw on several.

| Report | Date | Summary |
|---|---|---|
| [The shop's first bottleneck](baseline-bottleneck.md) | 2026-12-12 | The database's 80 MiB memory limit breaks the shop first; 256 MiB removes the errors at the breakpoint |

**Writing one:** copy [TEMPLATE.md](TEMPLATE.md). It asks for the finding first, then symptom, evidence, cause, confidence per claim, what wasn't checked, recommendations and the conditions of the runs. It assumes nothing about this lab beyond runs that have ids and manifests, so it works for another system too.
