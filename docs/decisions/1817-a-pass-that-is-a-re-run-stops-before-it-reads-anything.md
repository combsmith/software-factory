# 1817. A pass that is a re-run stops before it reads anything

Status: accepted. 2026-12-09, the Solution Architect's ruling on issue 1773. Extends records 1783 and 1446, and narrows 1783's Limit; at the entry an unread attempt no longer reads as a dispatch (0043).

## Decision

The pass job's entry, `one_pass` in `controller/__main__.py`, reads its own run first.

| What | Decided |
|---|---|
| A re-run | An attempt other than 1 stops with `pass_rerun`, before the poller's list or any other read. |
| Unread | An attempt that cannot be read, or is not a whole number, stops with `run_unreadable`; record 0043 read it as a dispatch. |
| What it leaves | No pass record: the upload step is skipped and the effects step never runs. The token is revoked. |
| Every event | No exception: a person who wants a pass dispatches a new one. The frozen shim is untouched. |

Limits: a re-run hides its first attempt's record (trial P-83). A later pass that sees the re-run's row reads the records as unread, as 1783 builds it. If the list drops that row in the minute after it completes, the first attempt's yeses are missed. Trial P-95 sizes that window.

## Why

A re-run's records before it were already unread, but it still acted on a whole read gap, told yeses and uploaded a record. Off the poller's page no later pass reads that record. A re-run that reads, tells and writes nothing leaves no record a later pass can miss. Refusing the record alone was rejected: the acts would still go out.

## Boundaries

| Boundary | Check |
|---|---|
| A re-run stops, writes nothing and asks nothing more; its first attempt passes | `tests/test_controller.py::Entry.test_a_pass_that_is_a_rerun_stops_at_once_and_writes_nothing`, `controller/__main__.py`; mutant: "a re-run pass goes on" |
| An attempt that cannot be read stops unread | `tests/test_controller.py::Entry.test_a_pass_whose_attempt_cannot_be_read_stops_unread`, `controller/__main__.py`; mutant: "a pass whose attempt cannot be read goes on" |
| The records are asked only after the pass's own attempt | `tests/test_controller.py::Entry.test_the_records_before_are_read_only_after_the_passs_own_attempt`, `controller/__main__.py`; mutant: "the records are read before the attempt" |
| An attempt below 1 is a re-run, and stops with no records asked and no wait | `tests/test_controller.py::Chain.test_a_pass_reads_no_sooner_than_three_minutes_after_the_last_pass_began_to_read`, `controller/__main__.py`; mutant: "an attempt below 1 goes on" |
| An attempt not a whole number is unread, and stops so too | `tests/test_controller.py::Chain.test_a_pass_reads_no_sooner_than_three_minutes_after_the_last_pass_began_to_read`, `controller/__main__.py`; mutant: "an attempt not a whole number reads as a re-run" |
