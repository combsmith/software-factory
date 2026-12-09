# 1826. Issues past the budget wait in a queue, and owed ones keep their stamp

Status: accepted. Replaces `docs/decisions/1814-open-issues-past-the-budget-wait-in-a-queue-those-read-short-last.md`. 2026-12-09, the Solution Architect, issue 1780. Narrows decision 0230 where the budget leaves an open issue unread, and extends 0235.

## Decision

| What | Decided |
|---|---|
| One budget | Every issue's writes read, open, left or gone, spends issue 997's one budget of `max_issue_requests`. |
| Order | Those that left, in 997's order; then the open issues owed; then those waiting, as the last record holds them; then the rest as listed. |
| Waiting | `reconciled.waiting_issues` holds each open issue not begun, then each read short, until read whole or no longer served, unlisted ones too; then each issue owed (997), open or not, until read whole or no longer owed, taking no turn. |
| Stamp | Each keeps its first stamp: two back's `now` where the last pass read an issue's writes, else a second before `since`, as is an owed issue the last record holds unstamped. |
| Whole | Reconciliation is short while any stamp, held or read now, is older than `since`, as an owed issue's last whole read may be. |
| Never silent | The record names each issue waiting or owed, with its stamp. A short read is short at once (0230). One not begun or read short that left or was owed stays owed (997). |

Limits: with 1,000 open issues, or those that left filling the budget, a round can pass 30 hours, short until caught up; issues opened and closed without end keep it short. An alert on a waiting issue lapses until issue 1752. After a pass blind to issues' writes, a first wait is short. A pre-1814 record is read once, those read short first; one pass may stamp one as read, alerted on. An issue short every pass, or owed, never read whole, keeps passes short past its stamp's window; the alert names it (1811). Writes between an owed issue's last whole read and `since` are never read; a person is told. `issue_waiting_long` names owed issues too, some closed. A first-owed stamp may predate the last whole read: only needlessly short. A record from before this owes issues unstamped: each is short once, when read whole, unnamed if that is the first pass after. A rollback past this drops owed entries, reopening the gap, until the next cut.

## Why

Unbounded, anyone opening many issues could spend the Controller's rate limit; short every pass would stop hand approvals (0241). Read oldest stamp first, one issue always short starved the rest; a queue, as 0235 keeps those that left, gives each its turn. An owed issue held no time, so its whole read from `since` hid a gap 0241 could judge from. Rejected, beside 1814's: a second list or a time per owed number, a new shape for the same rule; reading from the stamp, needing a start per issue and Effects the window dropped; the gap named in Limits alone, a whole pass that missed a write.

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
| At a budget of one issue, an issue that reads short on every pass does not stop another waiting issue being read whole | `tests/test_controller.py::test_an_issue_read_short_on_every_pass_does_not_stop_the_other_waiting_issues_being_read`, `controller/__main__.py`, mutant: "the waiting are read oldest stamp first" |
| An issue read short is carried behind those not begun | `tests/test_controller.py::test_an_issue_read_short_is_carried_behind_those_not_begun`, `controller/__main__.py`, mutant: "an issue read short keeps its place" |
| An issue read short, then not begun, stays ahead of one that waits later | `tests/test_controller.py::test_an_issue_read_short_then_not_begun_stays_ahead_of_one_that_waits_later`, `controller/__main__.py`, mutant: "the waiting are carried by number" |
| An issue owed, open or not, is held waiting with a stamp, and is named | `tests/test_controller.py::test_an_owed_issue_keeps_its_stamp_until_it_is_read_whole`, `tests/test_controller.py::test_a_short_pass_names_each_waiting_issue_stamped_before_the_window`, `controller/__main__.py`, mutant: "an issue owed keeps no stamp" |
| An owed issue keeps the stamp it had, waiting or owed, across passes, unlisted ones too | `tests/test_controller.py::test_an_owed_issue_keeps_its_stamp_until_it_is_read_whole`, `controller/__main__.py`, mutant: "an issue owed is stamped anew each pass" |
| An issue first owed takes the first-wait stamp | `tests/test_controller.py::test_an_owed_issue_keeps_its_stamp_until_it_is_read_whole`, `controller/__main__.py`, mutant: "an issue first owed takes no stamp" |
| An issue owed for a read begun short is held too, not only one not begun | `tests/test_controller.py::test_an_owed_issue_keeps_its_stamp_until_it_is_read_whole`, `controller/__main__.py`, mutant: "an issue owed for a short read keeps no stamp" |
| An owed issue read whole leaves the list, and its pass is short only if its stamp is past the window | `tests/test_controller.py::test_an_owed_issue_keeps_its_stamp_until_it_is_read_whole`, `controller/__main__.py`, mutant: "an owed issue read whole keeps its stamp" |
| An owed issue read whole inside its stamp's window leaves the pass whole | `tests/test_controller.py::test_an_owed_issue_keeps_its_stamp_until_it_is_read_whole`, `controller/__main__.py`, mutant: "an owed issue read whole is short whatever its stamp" |
| An issue the last record owes with no stamp is short on the pass that reads it whole | `tests/test_controller.py::test_an_owed_issue_keeps_its_stamp_until_it_is_read_whole`, `controller/__main__.py`, mutant: "an owed issue with no stamp is read whole" |
