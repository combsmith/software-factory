# 2197. An issue that moved while read for how it stands is read once more

Status: accepted. The Solution Architect's ruling of 2026-12-18 on issue 999, "queue: an issue that changes during a read dequeues its pull request". It restates two clauses of decision 0232.

## Decision

| What | Decided | Because |
|---|---|---|
| The second read | `adapters/issues.py`'s `stood` reads an issue once more, whole, when its time, state or labels moved while read. One that moved again, or reads older than the newer read, or unlike it in its second, gives null | Anyone can comment, so a busy issue could keep its pull request out of the queue pass after pass |
| Only a move | An issue GitHub did not answer for, at either of its reads, is not read again | A second read is cheap only where the first was answered but stale |
| Where | In the port, so the pass's join and the act's read again (`harness/reread.py`) read alike | A retry in the Controller alone would let the pass admit what the act then refuses |
| The bound | Two reads of an issue per open Factory pull request, the second only after a move: at most 24 issue and timeline requests, account reads aside, each to its own `timeline.BOUND` pages, uncounted by decision 0234 | This restates 0232's row "The bound". The reads still grow with the Factory's own open work |
| Not across passes | No pass carries how an issue stood into the next | State is derived at every call, never stored. Decision 0229's grace is about the alert, and this read raises none |

## Why

Under decision 0232 a comment during the read dequeued the pull request: safe, but costly. This record restates 0232's Decision row "The bound"; its fourth Boundary row's "reads issue N once", now once for each issue, not once in all; and the clauses "moved while read" of its fourth and fifth Boundary rows, which now hold of an issue that moved twice. Nothing else of 0232 changes.

## Boundaries

| Boundary | Check |
|---|---|
| An issue that moved once while read for how it stands is read once more, whole, and fills the fact, at the pass and at the act | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `tests/test_controller.py::test_each_pull_request_opened_for_an_issue_is_told_how_its_issue_stands`, `tests/test_steps.py::test_a_factory_pull_request_is_told_how_its_issue_stands_at_the_act`, `adapters/issues.py`, mutant: "an issue that moved once while read for how it stands is not read again" |
| An issue that moved twice in a row while read for how it stands is refused, and never read a third time | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "an issue that moved twice while read for how it stands is read a third time" |
| An issue GitHub did not answer for, while read for how it stands, is not read again | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "an issue not answered for how it stands is read again" |
| An issue read again older than it was seen, by its time, is refused, never told as it stood before | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "an issue read again older than it was seen is told" |
| An issue read again in the second it was seen, but not as it was seen, is refused: a close or a Hold seen is never lost | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "an issue read again in the second it was seen is told however it reads" |
| Of an issue's two reads, the newer is the one seen, however GitHub ordered them | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "an issue that moved backwards while read is held to its older read" |
| An issue that read two ways in one second is read again only in a later second | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "an issue that read two ways in one second is told as its later read" |
| An issue read past a first closed state whose time is not in GitHub's form, at either read, is refused, never read again | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "a time GitHub does not give is read for how an issue stands" |
| An open issue whose labels GitHub does not give as names, at either read, is refused, never read again | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "labels GitHub does not give are read for how an issue stands" |
| A closed issue's first read is closed from its state alone, needing no time and no labels | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "a closed issue is refused for a time or labels it need not give" |
| An issue read again whose timeline does not begin with the label events its first read told, in order, is refused | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "an issue read again whose timeline lost a label event is told" |
