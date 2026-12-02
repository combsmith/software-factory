# 9999. A pass that succeeded and lists no record makes the records unread

Status: accepted. 2026-12-02, the Solution Architect; issue 1368. Extends record 0060, whose pass that uploaded none is now one that did not succeed.

## Decision

A pass uploads its record before it writes anything. So when a pass that succeeded lists no `pass` artifact within its retention, the records before this pass are unread (None), never fewer. The entry already turns unread records into a full read gap and an hour of advisory doubt.

So is one that names no conclusion, and one whose attempt is not its first, or cannot be read, whatever its conclusion: its first attempt may have recorded and written, and a re-run can be cancelled.

A first attempt that says it did not succeed and lists none is passed over, as before. It was cancelled while it waited, or failed before its upload, so it wrote nothing.

`records` in `adapters/passes.py` holds the exact form.

Limits:
- A re-run keeps its run id, so attempt 2 reads the passes before it, never attempt 1's record. What attempt 1 carried is lost: the yeses it told, the doubts it held and its read gap. Issue 1445 asks a platform trial whether GitHub lists that record during attempt 2.
- A pass that failed after its upload, whose record GitHub does not list yet, is passed over.

## Why

The port passed over every pass that listed no record. A record that failed to upload, or that GitHub had not listed yet, was skipped silently: an older record took its place, and what the pass carried was lost. Unreading every pass that lists none was rejected: 45 of the last 100 completed passes were cancelled while they waited, and each lists none.

## Boundaries

| Boundary | Check |
|---|---|
| A pass that succeeded and lists no record within its retention makes the records unread | `tests/test_adapters.py::PassRecords.test_a_pass_that_succeeded_and_lists_no_record_is_unread`, `adapters/passes.py`, mutant: "a pass that succeeded and lists no record is passed over" |
| A first attempt that did not succeed and lists none is passed over; a later attempt that lists none is unread | `tests/test_adapters.py::PassRecords.test_a_pass_that_succeeded_and_lists_no_record_is_unread`, `adapters/passes.py`, mutant: "a pass that did not succeed and lists no record is unread" |
