# 1911. The poller keeps six ticks an hour after its trial

Status: accepted. 2026-12-13, the Solution Architect, on the trial's figures; issue 1584. Extends `docs/decisions/1587-the-poller-wakes-six-times-an-hour-for-a-one-week-trial.md`: its trial ends and its six ticks stay.

## Decision

The poller's shim keeps its six schedule lines an hour, at minutes 3, 13, 23, 33, 43 and 53. `.github/workflows/poller.yml` and each copy that holds it stand unchanged.

| Measure, from the GitHub API | Week before, from 2026-11-28 | Trial week, from 2026-12-05 |
|---|---|---|
| Wait from a Maintainer review or a label to the next poller run, median and 95th percentile | 2.2 and 18.8 minutes, 301 events | 1.6 and 10.6 minutes, 298 events |
| Scheduled ticks that arrived a day | 6.3 | 12.7 |
| Wait from the same events to the next scheduled tick, median and 95th percentile | 132 and 628 minutes | 107 and 366 minutes |
| Median gap between ticks | 156 minutes | 64 minutes |
| Minutes of scheduled runs a day | 18 | 29 |

Limits: one week each side, and the wait counts any poller run, not the pass that read the change. So it is not W-2 of record 0011, which runs to a Decision. A run of `factory` or `ci` that ends, or a dispatch, wakes most passes, so the schedule moves the median little. Issue 1584 closes with this record, which ends the trial.

## Why

The wait, measured to the next poller run, favours six ticks; the minutes rose but cost nothing on a public repo. About one cron line in eleven arrived in either week. As record 0043 found, more lines are the same scheduler more times, so doubling the lines doubled the ticks. The 2.5-hour wait that started the trial was the wait to a scheduled tick, about 2.2 hours that week. Putting back three was rejected: it saves little, and the wait to a tick would lengthen again.

## Boundaries

| Boundary | Check |
|---|---|
| The shim holds six ticks, the one at minute 3 among them | `tests/test_tools.py::test_the_pollers_shim_stands_as_its_template_and_its_hash`, `tools/check_workflows.py`; mutant: "the poller's template drops the tick at minute 3" |
