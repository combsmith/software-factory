# 1789. Open issues past the budget wait their turn, stamped from the last read

Status: accepted. Replaces `docs/decisions/1788-open-issues-past-the-issue-budget-wait-their-turn-whole-in-the-window.md`. 2026-12-08, the Solution Architect, the short read's wait and the stamp included, keyed by the security read; issue 1739. Narrows decision 0230 where the budget leaves an open issue unread, and extends 0235.

## Decision

| What | Decided |
|---|---|
| One budget | Every issue's writes read, open, left or gone, spends issue 997's one budget of `max_issue_requests`. |
| Order | Those that left first, in 997's order; then the open issues owed; then those waiting, oldest stamp first; then the rest as listed. |
| Waiting | An open issue not begun, or read short, is carried in `reconciled.waiting_issues` with a stamp set once. It waits until read whole or no longer served. Unlisted, it keeps waiting. |
| Stamp | The record two back's `now` where the last pass read an issue's writes; else a second before `since`, short. |
| Whole | Reconciliation is short only while a stamp, waiting or read now, is older than `since`. Inside, each read covers the whole window. |
| Never silent | The record names each issue waiting. A short read is short at once (0230). One not begun or read short that left or was owed stays owed (997). |

`controller/__main__.py`'s `writes_seen` holds the order and the stamp; `controller/reconcile.py` the carry and the age.

Limits: with 1,000 open issues, or those that left filling the budget, a round can pass 30 hours, short until caught up; issues opened and closed without end keep it short. An alert seen on an issue lapses while it waits, until issue 1752 keeps it. After a pass that read no issue's writes, a first wait is short. After the upgrade, one pass can stamp as read an issue old passes read short, and alerted on.

## Why

Unbounded, these reads let anyone opening many issues spend the Controller's rate limit. Short every pass would stop hand approvals, which `reconcile` judges from no short read (0241). Rejected: a third budget, over the App's hourly 5,000 requests; reading only issues whose facts were read, joining reads 0230 keeps apart; repo-wide reads, needing a new port read and a trial.

## Boundaries

| Boundary | Check |
|---|---|
| A first wait is stamped with the record two back's `now`, so a write after the last pass's read is short once `since` passes it | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "a wait is stamped with the last record's time" |
| After a pass that read no issue's writes, unlisted, refused, none decided, or left out only unanswered, or with one record, a first wait is a second before `since` | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "a wait the records cannot place is stamped with since" |
| After a pass that read an issue's writes, an issue it left out is stamped two back, as one it decided (security) | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "a pass that decided issues read none's writes" |
| After a blind last pass a first wait is short, however recent the record before it (Carbon) | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "every pass read an issue's writes" |
| Whether a pass read an issue's writes is told by the last record, not the oldest | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "the oldest record says whether the last pass read an issue's writes" |
| Of three records, a first wait is stamped with the one two back, not the oldest (security) | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "a wait is stamped with the oldest record's time" |
| A pass that decided none and left out only issues unanswered read none's writes (Astra) | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "an issue left out unasked is one whose writes were read" |
| A pull request that moved is no issue read | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "a pull request that moved is an issue whose writes were read" |
| A pass that decided no issue, but left one out as moved, read its writes: two back, so an outsider editing their issues cannot keep passes short (security) | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "a pass whose issues moved read none's writes" |
| So did one that left an issue out on the budget | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "a pass that left issues out on the budget read none's writes" |
| An issue waiting, read short, keeps its first stamp, which only keeps a short pass short (Solution Architect, 2026-12-08) | `tests/test_controller.py::test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window`, `controller/__main__.py`, mutant: "an open issue read short waits no more" |
| A record that stamps a waiting issue after its own `now`, or on no real date, is unreadable, so never counts that issue whole (issue 1802) | `tests/test_controller.py::test_a_record_that_stamps_a_waiting_issue_after_its_own_time_is_unreadable`, `controller/reads.py`, mutant: "a pass record that stamps a waiting issue late is read" |
