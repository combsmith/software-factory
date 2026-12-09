# 1774. An issue the read budget skips keeps its deferral count

Status: accepted. The Solution Architect's ruling of 2026-12-08 (option A); issue 1459. Extends decision 1461, ending its budget limit.

## Decision

| What | Decided |
|---|---|
| The skip | A pass that leaves an issue out as `issue_budget` copies its `deferred_since` and `deferred_passes`, unchanged, onto that `left_out` entry. |
| What it copies | The last record's values: from the issue's one entry, if it deferred on facts read short, or its one carrying `issue_budget` entry. Else the entry has neither. |
| The read | With no entry for the issue in the last record, the pass reads its one carrying `issue_budget` entry: the start is kept, the count rises by one. Anything else starts now, at one. |
| The count and the clock | The count rises only on a pass that read the issue. The 30-minute clock runs through the skips. |
| The schema | `pass/1`'s `left_out` items take both properties, optional. `left_entry` in `controller/pass_.py`, the one writer, holds where they appear. |
| A rollback | A Release cut before this one refuses a pass record that holds either property on a `left_out` entry as no `pass/1`, until the last two records hold none, as 0241 accepted. |

`last_deferral` and `left_entry` in `controller/pass_.py` hold the exact form. The Kernel is unchanged.

Limits:
- A pass that leaves the issue out for any other reason starts its count again.
- The issue simulator writes neither fact (issue 1457).

## Why

The budget reads issues in turn. A skipped issue had no entry in the next record, so its count restarted, and an issue read short across two or more passes of the budget never called a person. Walking back records was rejected: `adapters/passes.py` reads two records, so it would fix only a list the budget covers in two passes.

## Boundaries

| Boundary | Check |
|---|---|
| An issue read short on every pass that reads it, with two skips in a row between, lasts past both bounds, and not short of either | `tests/test_controller.py::Record.test_an_issue_the_budget_skips_keeps_its_deferral_and_reaches_its_bound`, `controller/pass_.py`, mutant: "a budget's left-out entry is not read" |
| A skip carries the count unchanged | `tests/test_controller.py::Record.test_an_issue_the_budget_skips_keeps_its_deferral_and_reaches_its_bound`, `controller/pass_.py`, mutant: "a budget skip counts as a pass" |
| Only `issue_budget` carries; any other code, or a pass whose list was unread, starts again | `tests/test_controller.py::Record.test_an_issue_the_budget_skips_keeps_its_deferral_and_reaches_its_bound`, `controller/pass_.py`, mutant: "any left-out entry carries a deferral" |
| A skipped issue not deferring, and a pull request left out, carry neither property | `tests/test_controller.py::Record.test_an_issue_the_budget_skips_keeps_its_deferral_and_reaches_its_bound`, `controller/pass_.py`, mutant: "a budget skip of an issue not deferring carries a count" |
| Two carrying entries for one issue start again | `tests/test_controller.py::Record.test_an_issue_the_budget_skips_keeps_its_deferral_and_reaches_its_bound`, `controller/pass_.py`, mutant: "a budget entry listed twice is carried" |
