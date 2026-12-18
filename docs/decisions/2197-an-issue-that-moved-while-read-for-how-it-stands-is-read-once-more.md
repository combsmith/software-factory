# 2197. An issue that moved while read for how it stands is read once more

Status: accepted. The Solution Architect's ruling of 2026-12-18 on issue 999, "queue: an issue that changes during a read dequeues its pull request". It restates two clauses of decision 0232.

## Decision

| What | Decided | Because |
|---|---|---|
| The second read | `adapters/issues.py`'s `stood` reads an issue once more, whole, when its first read moved: its time, its state or its labels. One that moved again gives null, and the pull request defers as before | Anyone can comment on an issue, so a busy issue could keep its pull request out of the queue pass after pass |
| Only a move | An issue GitHub did not answer for is not read again | A second read is cheap only where the first was whole but stale |
| Where | In the port, so the pass's join and the act's read again (`harness/reread.py`) read alike | A retry in the Controller alone would let the pass admit what the act then refuses |
| The bound | Two reads of an issue for each open pull request the Factory opened, the second only after a move. Each reads its timeline to its own `timeline.BOUND` pages; neither is counted by decision 0234 | This restates 0232's row "The bound". The reads still grow with the Factory's own open work |
| Not across passes | No pass carries how an issue stood into the next | State is derived from facts and run records at every call, never stored. Decision 0229's grace is about the alert, and this read raises none |

## Why

Decision 0232 gave null to an issue that moved while it was read, so its pull request deferred, and a queued one was dequeued. That fails safe, but costs a place in the queue for a comment. This record restates 0232's Decision row "The bound" and, in its fourth Boundary row, the clause "one that moved while read gives null", which now holds of one that moved twice. Nothing else of 0232 changes.

## Boundaries

| Boundary | Check |
|---|---|
| An issue that moved once while read for how it stands is read once more, whole, and fills the fact, at the pass and at the act | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `tests/test_controller.py::test_each_pull_request_opened_for_an_issue_is_told_how_its_issue_stands`, `tests/test_steps.py::test_a_factory_pull_request_is_told_how_its_issue_stands_at_the_act`, `adapters/issues.py`, mutant: "an issue that moved once while read for how it stands is not read again" |
| An issue that moved twice in a row while read for how it stands is refused, and never read a third time | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "an issue that moved twice while read for how it stands is read a third time" |
| An issue GitHub did not answer for, while read for how it stands, is not read again | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "an issue not answered for how it stands is read again" |
