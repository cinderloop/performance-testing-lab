# Performance report: <one line naming the finding, not the activity>

<!--
How to use this template
- Copy it to docs/reports/<short-name>.md and replace every <placeholder>. Delete these comments.
- Write for someone who has to act on it: put the answer first and the evidence after.
- Every number links to the run(s) it came from (results/<run-id>/), or to an experiment that does.
- Say how sure you are about each claim, and what you didn't check. A blind spot you name is
  worth more than one a reader discovers.
- Example: baseline-bottleneck.md. Section names follow it: symptom, evidence, cause,
  confidence, recommendation.
-->

- Date: <YYYY-MM-DD>
- Evidence: <experiment(s) or run ids, and how many runs>
- System: <version or commit of the system under test; what was changed from its baseline>
- Load: <scenario, model (open/closed), level, duration>
- Window: <what was excluded, e.g. "first 150 s excluded as warm-up">

## Summary

<!-- Two or three sentences: what happens, why, and what to do. Bold the one sentence a busy
reader should take away. Include the main limit of the conclusion. -->

**<The finding in one sentence.>** <What fixes or explains it, and how far that has been
tested.> <The most important thing it doesn't show.>

## Symptom

<!-- What a user or a test sees, without explanation yet: which requests, how many fail or how
slow they get, at what load, from when. Successes and failures are reported separately. -->

<Description.>

## Evidence

<!-- The measurements that support the cause, with the baseline next to each. Use the run as the
unit when comparing configurations: one value per run, with the spread, not pooled requests. -->

| | <baseline> (<n> runs) | <changed> (<n> runs) |
|---|---|---|
| <primary measure, e.g. API success p95> | <values> | <values> |
| <error rate> | <values> | <values> |
| <server-side measure> | <values> | <values> |

- **RED** (rate, errors, duration per service): <which service or endpoint showed it first>.
- **USE** (utilisation, saturation, errors per resource): <which container or resource>.
- **Traces:** <what the slow or failed requests' traces show, with a link to a saved trace>.
- **Other:** <logs, database views, profiles: whatever settled the question>.

<!-- If a comparison was made, give the difference, its 95% interval and the test (ADR 0007),
and the smallest difference these runs could have detected. -->

## Cause

<!-- The mechanism, step by step: what runs out or waits, why, and how that produces the
symptom. Separate what was measured from what is inferred. -->

<Explanation.>

## Confidence

<!-- One row per claim. high: changed and repeated. medium: measured but not changed.
low: fits the evidence but untested, or another explanation fits too. -->

| Claim | Confidence | Why |
|---|---|---|
| <claim> | **<high/medium/low>** | <the evidence, or what's missing> |

## Not checked

<!-- What could change the conclusion and wasn't looked at: other loads, longer runs, other
services, signals the lab doesn't collect (e.g. swap, queue lag, database locks). -->

- <item>

## Recommendation

<!-- Numbered, most important first. Say for each whether it was tested. Include changes to the
tests or the monitoring when the problem was hard to see. -->

1. **<Action.>** <Tested / not tested, and the expected effect.>

## Conditions

<!-- Enough for someone to judge or repeat the measurement. -->

- Runs: <links to results/<run-id>/, valid per manifest.json; list invalid attempts and why>
- Machine: <host, Docker VM, anything unusual during the runs>
- Reproduce: `<command(s)>`
