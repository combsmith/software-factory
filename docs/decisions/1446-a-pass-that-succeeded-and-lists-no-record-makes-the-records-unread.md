# 1446. A pass that succeeded and lists no record makes the records unread

Status: accepted. 2026-12-02, the Solution Architect; issue 1368. Extends record 0060, whose pass that uploaded none is now one that said it did not succeed.

## Decision

A pass uploads its record before it writes anything. So when a pass lists no `pass` artifact within its retention, the records before this pass are unread (None), never fewer. The entry already turns unread records into a full read gap and an hour of advisory doubt.

One pass that lists none is passed over, as before: a first attempt whose conclusion says it did not succeed. It was cancelled while it waited, or failed before its upload, so it wrote nothing. `DID_NOT_SUCCEED` in `adapters/passes.py` names those conclusions. Any other, "neutral", an empty one, one GitHub adds later or none at all, does not say so, and is unread.

A re-run's attempt, or one whose attempt cannot be read, is unread whatever its conclusion: its first attempt may have recorded and written.

`records` in `adapters/passes.py` holds the exact form.

Limits:
- A re-run keeps its run id, so attempt 2 reads the passes before it, never attempt 1's record. What attempt 1 carried is lost: the yeses it told, the doubts it held and its read gap. Platform trial P-83 (issue 1445) asks whether GitHub lists that record during attempt 2.
- A pass that failed after its upload, whose record GitHub does not list yet, is passed over.

## Why

The port passed over every pass that listed no record. A record that failed to upload, or that GitHub had not listed yet, was skipped silently: an older record took its place. Unreading every pass that lists none was rejected: of the last 200 completed passes, 112 were cancelled while they waited and list none, and the other 88 succeeded. So only the known conclusions that did not succeed are passed over; unreading the rest costs no measured pass.

## Boundaries

| Boundary | Check |
|---|---|
| A pass that succeeded and lists no record within its retention makes the records unread | `tests/test_adapters.py::PassRecords.test_a_pass_that_succeeded_and_lists_no_record_is_unread`, `adapters/passes.py`, mutant: "a pass that succeeded and lists no record is passed over" |
| A first attempt that said it did not succeed and lists none is passed over | `tests/test_adapters.py::PassRecords.test_a_pass_that_succeeded_and_lists_no_record_is_unread`, `adapters/passes.py`, mutant: "a pass that did not succeed and lists no record is unread" |
| A pass naming a neutral, empty or unknown conclusion, or none, that lists none is unread | `tests/test_adapters.py::PassRecords.test_a_pass_that_succeeded_and_lists_no_record_is_unread`, `adapters/passes.py`, mutant: "a neutral or unknown conclusion that lists no record is passed over" |
| A re-run's attempt, or one whose attempt cannot be read, that lists none is unread | `tests/test_adapters.py::PassRecords.test_a_pass_that_succeeded_and_lists_no_record_is_unread`, `adapters/passes.py`, mutant: "a re-run's attempt that lists no record is passed over" |
| A re-run's attempt 2 reads the passes before it, never attempt 1's record, which P-83 found GitHub does not list before attempt 2 uploads | `tests/test_adapters.py::PassRecords.test_the_last_two_pass_records_are_read`, `tests/test_adapters.py::PassRecords.test_a_reruns_attempt_reads_the_passes_before_it_never_its_first_attempts_record`, `adapters/passes.py`, mutant: "this pass's own run is read as one before it" |
