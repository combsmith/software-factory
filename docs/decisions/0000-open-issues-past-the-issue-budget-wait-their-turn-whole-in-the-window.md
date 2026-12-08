# 0000. Open issues past the issue budget wait their turn, whole in the window

Status: accepted. 2026-12-08, the Solution Architect; issue 1739. Narrows decision 0230 where the budget leaves an open issue unread, and extends 0235.

## Decision

| What | Decided |
|---|---|
| One budget | Every issue's writes read, open, left or gone, spends the one budget of `max_issue_requests` that issue 997 gave the issues that left. Facts and writes each start no read past their own `max_issue_requests`. |
| Order | Those that left go first, in 997's order. Then the open issues owed, then those waiting, oldest stamp first, then the rest in the listing's order. |
| Waiting | An open issue not begun is carried in `reconciled.waiting_issues`, stamped once with the record before's `now`. It waits until its read begins or it is no longer served. Unlisted, it keeps waiting. |
| Whole | Reconciliation is short only while a stamp, of an issue waiting or read now, is older than `since`. Inside the window each read covers the whole window, as an owed pull request's does. |
| Never silent | The record names each issue waiting. One begun and read short is short at once (0230). One not begun that left, or that was owed, stays owed (997). |

`controller/__main__.py`'s `writes_seen` holds the order and the stamp; `controller/reconcile.py` the carry and the age.

Limits: with about 1,000 open issues and few passes, a round can take more than 30 hours; reconciliation is then short until it catches up. So too when the issues that left fill the budget. An issue the record before did not serve is stamped with its `now` all the same. An alert seen on an issue lapses while it waits.

## Why

Unbounded, the open issues' writes reads let anyone who opens many issues spend the Controller's rate limit on every pass. Short on every pass would stop more than the alert: `reconcile` judges no hand approval from a short read (0241). A third budget was rejected, as 20 passes an hour would pass the App's 5,000 requests. So were reading only the issues whose facts were read, which joins two reads 0230 keeps apart, and repo-wide reads, which need a new port read and a trial.

## Boundaries

| Boundary | Check |
|---|---|
| The budget stops open reads after those that left, and the next pass reads those waiting first, oldest first | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "the open issues' writes reads are not bounded" |
| A stamp exactly at `since` is whole; one second older is short | `tests/test_reconcile.py::test_the_open_issues_waiting_are_carried_with_their_stamps_whatever_the_window`, `controller/reconcile.py`, mutant: "an issue waiting from the window's start is short" |
| An issue read once its stamp is older than `since` leaves reconciliation short | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "an issue read past its wait's window is whole" |
| An issue waiting keeps its first stamp | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "an issue waiting is stamped anew each pass" |
| An open issue owed is read before those waiting, and past the budget stays owed | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "an owed open issue not begun waits" |
| An issue waiting that leaves is read as left and waits no more | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "an issue waiting that leaves keeps waiting" |
| An issue waiting is carried with its stamp whatever the window, and `pass/1` refuses one with no stamp | `tests/test_reconcile.py::test_the_open_issues_waiting_are_carried_with_their_stamps_whatever_the_window`, `examples/invalid/pass.an-issue-waiting-without-its-stamp.json`, `controller/reconcile.py`, mutant: "the issues waiting are not carried" |
