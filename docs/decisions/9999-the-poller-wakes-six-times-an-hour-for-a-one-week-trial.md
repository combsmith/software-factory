# 9999. The poller wakes six times an hour for a one-week trial

Status: accepted. 2026-12-05, the Maintainer, ruled by the Factory Builder; issue 1584. Extends record 0159: six schedule lines in place of its three.

## Decision

The poller's shim has six schedule lines an hour, at minutes 3, 13, 23, 33, 43 and 53, none at minute 0. Everything else in the shim stands as record 0159 gives it. `POLLER_SHIM` in `tools/check_workflows.py`, its hash in `SHIMS`, and `SHIM` in `guards/workflows.py` hold the text.

The trial runs seven days from its merge, to 2026-12-12 if it merges on 2026-12-05. It is judged by the median wait from a review or a label to the pass that reads it, and by Actions minutes a day, each before and during the trial. A pull request of its own then keeps the six lines or puts back the three; until it merges, the six stand.

Limits:
- Record 0043 found ticks lost and late, so the schedule stays a backstop; more lines may shorten the wait less than the spacing suggests.
- No check holds the trial's end; the issue does.
- A served repo's poller must carry the same text, since the guard holds it word for word.

## Why

A review or a label ends no run of `factory` or `ci`, so the pass that reads it waits for a tick. The Solution Architect's data note of 2026-11-28 put that wait at about 2.5 hours median. Scheduled runs cost nothing on this public repo. Dropping `workflow_run` was rejected on 2026-11-28; a denser schedule is the change the Maintainer chose to try.

## Boundaries

| Boundary | Check |
|---|---|
| The shim holds six ticks, the new one at minute 3 among them | `tests/test_tools.py::test_the_pollers_shim_stands_as_its_template_and_its_hash`, `tools/check_workflows.py`, mutant: "the poller's template drops the tick at minute 3" |
