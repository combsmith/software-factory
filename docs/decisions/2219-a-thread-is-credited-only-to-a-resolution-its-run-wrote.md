# 2219. A thread is credited only to a resolution its Run wrote

Status: accepted. 2026-12-18, the Solution Architect ruled; issue 1981. Extends decision 1966's row "A resolution" and its limits; refines 0061's row "What it is matched to". Decision 0130's row "What is done already" stands: only the credit changes.

## Decision

| What | Decided |
|---|---|
| A resolution found done | A `resolve_thread` Effect recorded `already_applied` credits no thread. Its key names the thread, and the queue step records it whoever resolved the thread, so it names no write of the queue App's. Only one recorded `applied` credits its thread. |
| A write found done | Any other keyed Effect recorded `already_applied` credits its key: a review, comment, check run or approval is found by its identity's login, its key the write's own id (0054). So do the passes' `status_on_item` and `tracking_issue`. |
| Many threads | A Run that resolves several threads credits each; there is no cap of one a Run, since one act may resolve every thread its Decision names. |

Limits: a queue Run that resolved a thread, lost its record, and whose retry found it resolved, now alarms `write_unmatched`, as 1966 accepts for an item. Keys carried in `reconciled` before this change still credit until they leave its window. Nothing changes until `accounts.queue` is named.

## Why

A record that says an act was found done can stand behind a write only if its key names that write, read back as that identity's (0061: a write is never presumed matched). A thread's id names the target, not the resolution: GitHub names no App as a thread's resolver. A false alarm after a lost record is cheaper than a write no one recorded passing unseen.

## Boundaries

| Boundary | Check |
|---|---|
| A resolution found done credits no thread; each one written is credited, with no cap | `tests/test_reconcile.py::Matching.test_a_resolution_found_done_credits_no_thread_and_another_write_found_done_its_key`, `controller/reconcile.py`; mutant: "a resolution found done credits its thread" |
| A write found done by its own id credits its key: an approval, review, check run or status; a comment; the tracking issue | `tests/test_reconcile.py::Matching.test_a_resolution_found_done_credits_no_thread_and_another_write_found_done_its_key`, `tests/test_reconcile.py::Matching.test_each_write_is_matched_to_the_effect_that_recorded_it`, `tests/test_reconcile.py::Tracking.test_the_tracking_issues_number_is_what_the_passes_recorded_and_none_while_their_records_are_not_whole`, `controller/reconcile.py`; mutant: "a write found done by its own id credits nothing" |
