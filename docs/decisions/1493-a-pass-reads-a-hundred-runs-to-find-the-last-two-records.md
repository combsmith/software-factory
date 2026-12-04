# 1493. A pass reads a hundred runs to find the last two records

Status: accepted. 2026-12-03, the Solution Architect and the Factory Builder; issue 1491. Extends record 0060.

## Decision

A pass lists the newest hundred completed runs of the poller, not record 0060's twenty, to find the last two pass records. It is still one request. `PAGE` in `adapters/passes.py` holds the number. A Run still reads twenty runs to find the pass that dispatched it (`FOUND_PAGE`).

The rest is unchanged. A page read through with fewer than two records while GitHub counts more leaves the records unread. So does a pass that failed and lists no record (record 1453), wherever it stands.

Limits:
- This fixes cancelled passes crowding the page alone. A timed-out pass in front of the records still leaves them unread, and part 2 of issue 1491 keeps that from costing the carry.
- A page of a hundred runs with fewer than two records still leaves them unread.
- Each run listed with no record costs one read of its artifacts, so a full page costs about a hundred.

## Why

On 2026-12-03 the newest twenty completed runs held no record: 17 cancelled passes and 3 timed-out ones. Each pass then waited the whole read gap, 180 s, and read about 1,232 Runs afresh, in 323 s against 28 s. So it timed out and recorded nothing. Concurrency cancels about one pass a minute while a slow pass runs, so twenty fill quickly. Listing only passes that succeeded was rejected: it would skip a failed pass that record 1453 holds unread.

## Boundaries

| Boundary | Check |
|---|---|
| The last two records are found behind cancelled passes, to the hundredth run, and a page without two is unread | `tests/test_adapters.py::PassRecords.test_the_last_two_records_are_found_behind_twenty_cancelled_passes`, `adapters/passes.py`, mutant: "a pass reads twenty runs to find the last two records" |
| A Run still reads twenty runs to find its pass | `tests/test_steps.py::PassFound.test_a_runs_record_is_found`, `adapters/passes.py`, mutant: "a Run reads a hundred runs to find its pass" |
