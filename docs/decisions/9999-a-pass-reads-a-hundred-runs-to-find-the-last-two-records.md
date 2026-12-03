# 9999. A pass reads a hundred runs to find the last two records

Status: accepted. 2026-12-03, the Solution Architect and the Factory Builder; issue 1491. Extends record 0060.

## Decision

A pass lists the newest hundred completed runs of the poller, not twenty, to find the last two pass records. It is still one request. `PAGE` in `adapters/passes.py` holds the number.

The rest is unchanged. A page read through with fewer than two records while GitHub counts more leaves the records unread, and so does a pass that failed and lists no record (record 1453).

Limits:
- A hundred cancelled passes in a row still leave the records unread.
- Each run listed with no record costs one read of its artifacts, so a full page costs a hundred.

## Why

On 2026-12-03 the newest twenty completed runs were 17 cancelled passes and 3 timed-out ones, and none listed a record. Each pass then waited the whole read gap, 180 s, and read about 1,232 Runs afresh, which took 323 s against 28 s. So it timed out and recorded nothing, and the next pass met the same page. Concurrency cancels about one pass a minute while a pass runs, so twenty fill within one slow pass. Listing only passes that succeeded was rejected: it would skip a failed pass that record 1453 holds unread.

## Boundaries

| Boundary | Check |
|---|---|
| The last two records are found behind twenty cancelled passes, within one page of a hundred | `tests/test_adapters.py::PassRecords.test_the_last_two_records_are_found_behind_twenty_cancelled_passes`, `adapters/passes.py`, mutant: "a pass reads twenty runs to find the last two records" |
