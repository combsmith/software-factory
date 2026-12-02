# 1453. A pass that failed and lists no record makes the records unread

Status: accepted. 2026-12-02, the Solution Architect; issue 1368. Narrows record 1446: failure and timed_out leave its passed-over conclusions, and its limit on a pass that failed after its upload ends.

## Decision

A pass that lists no record within its retention is passed over only when its conclusion says it ran no step or was cancelled: cancelled, startup_failure, skipped, stale or action_required. `PASSED_OVER` in `adapters/passes.py` names them.

A pass that failed or timed out ran steps, and may have told a yes before it stopped. One that lists no record now makes the records unread (None), as one that succeeded does.

It holds them unread only until two later passes record. The read stops at the second record found, and a pass whose records are unread still runs and records. Behind those two, the failed pass is no longer read.

`records` in `adapters/passes.py` holds the exact form.

Limits:
- A pass cancelled mid-run may have told a yes and lists no record. It is passed over, and its carry is lost.
- After a stretch of failed passes, the first two good passes read the records unread, so neither raises the not-run alert. Six hours hold eighteen scheduled runs, so the twenty runs read seldom reached a good pass before either.

## Why

Record 1446 passed over every first attempt that said it did not succeed. Of the last 200 completed passes, 112 were cancelled and 88 succeeded; none failed. A pass that fails after telling a yes but before its upload loses that yes silently: an older record takes its place. Unreading every failure costs two passes' read gap once, and only when a pass fails.

## Boundaries

| Boundary | Check |
|---|---|
| A failed pass that lists no record makes the records unread | `tests/test_adapters.py::PassRecords.test_a_pass_that_failed_or_timed_out_and_lists_no_record_is_unread`, `adapters/passes.py`, mutant: "a failed pass that lists no record is passed over" |
| A pass that timed out and lists no record makes the records unread | `tests/test_adapters.py::PassRecords.test_a_pass_that_failed_or_timed_out_and_lists_no_record_is_unread`, `adapters/passes.py`, mutant: "a pass that timed out and lists no record is passed over" |
| A pass that did not start and lists no record is passed over | `tests/test_adapters.py::PassRecords.test_a_pass_that_succeeded_and_lists_no_record_is_unread`, `adapters/passes.py`, mutant: "a pass that did not start is not passed over" |
