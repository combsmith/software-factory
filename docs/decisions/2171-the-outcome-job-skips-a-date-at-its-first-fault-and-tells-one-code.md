# 2171. The outcome job skips a date at its first fault and tells one code

Status: accepted. 2026-12-17, the Solution Architect; issue 2004. Extends decisions 1994 and 2033, which stand as they are.

## Decision

| What | Decided |
|---|---|
| The reader | `read` of `controller/outcome_reads.py` reads each due `close` date, oldest first, and gives `publish` `{date: (lines, whole)}` and the codes apart. |
| A skipped date | A date stops at its first `Unanswered` and is `([], False)`: no partial lines. An item whose Runs `found` cannot use skips it too. |
| The codes | 401 or 403 is `token_refused`; 429 or 5xx is `github_unavailable`; another status `answered`; none `unanswered`. Also `past_bound`, `past_retention`. Never a fault's text. |
| The stop | After `token_refused` or `github_unavailable` the later dates are `held_back`, unread. Dates read before still publish. |
| The walk | A walk that raises gives every due date its code; a date it leaves out is `unanswered`. |
| The Lenses | `closed.item` and `at_close` are given the same Lenses. |

Limits: `Answered` keeps no headers, so a rate-limited 403 prints `token_refused`; both stop. A date the walk leaves out prints `unanswered` whatever status lay behind it, and stops nothing, so one more request may follow a refused token. A fault that lasts on one item skips its date until `past_retention`. The `close` stage alone is read. No caller runs this yet: the job's entry, its workflow and `past_bound_expiring` wait on issue 1686, so until then no code is printed.

## Why

A line is written once, so a date read short must be skipped, never written in part (decision 1687). One unreadable item costs its date a day, which is cheaper than an `unreadable` that stands for good. A set of codes would mean reading past a fault. After a refused token no later read can fare better (decision 1138), and a date not tried is held back, as `publish` holds back a path.

## Boundaries

| Boundary | Check |
|---|---|
| A date skipped leaves the next written | `tests/test_outcome_reads.py::OutcomeReads.test_a_date_skipped_leaves_the_next_written`, `controller/outcome_reads.py`; mutant: "a date with an item unread is read as whole" |
| A fault is told by its status alone | `tests/test_outcome_reads.py::OutcomeReads.test_a_fault_is_told_by_its_status_alone`, `controller/outcome_reads.py`; mutant: "a 403 is no refused token" |
| After a refused token the later dates are held back | `tests/test_outcome_reads.py::OutcomeReads.test_after_a_refused_token_or_no_answer_the_later_dates_are_held_back`, `controller/outcome_reads.py`; mutant: "a refused token reads on" |
| A date past the bound is skipped | `tests/test_outcome_reads.py::OutcomeReads.test_a_date_past_the_bound_or_left_out_by_the_walk_is_skipped`, `controller/outcome_reads.py`; mutant: "a date past the bound is read as an empty whole day" |
| A walk that raises tells each due date | `tests/test_outcome_reads.py::OutcomeReads.test_a_walk_that_raises_gives_each_due_date_its_code`, `controller/outcome_reads.py`; mutant: "a walk that raises tells no code" |
| A date past the horizon is never walked | `tests/test_outcome_reads.py::OutcomeReads.test_a_date_past_the_horizon_is_told_and_never_walked`, `controller/outcome_reads.py`; mutant: "the outcome job walks a date past the horizon" |
| The same Lenses are read and kept | `tests/test_outcome_reads.py::OutcomeReads.test_each_item_is_read_with_the_lenses_its_line_keeps`, `controller/outcome_reads.py`; mutant: "an item's line keeps Lenses other than those read" |
