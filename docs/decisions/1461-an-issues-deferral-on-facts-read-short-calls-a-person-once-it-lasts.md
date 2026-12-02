# 1461. An issue's deferral on facts read short calls a person once it lasts

Status: accepted. 2026-12-02, the Factory Builder (ruling B); issue 1313. Extends decision 1454 to issues, ending its issue limit.

## Decision

An issue's deferral on facts read short, `facts_incomplete`, calls a person once it lasts, as a pull request's does by decision 1454. It then defers as `facts_incomplete_lasting`, in the issue's `NEEDS_YOU_REASONS`.

The bounds are `lifecycle/issue.json`'s, 30 minutes and 3 passes. The pass writes `deferred_since` and `deferred_passes` into each issue's facts. It carries them on, one pass more, while the last pass deferred the issue so. With no start, the wait counts from `passes_since`.

`_decide` in `kernel/issue.py`, and `deferral` and `unmoved` in `controller/pass_.py`, hold the exact form.

Limits:
- An issue has no head and no push, so an edit or a reopening does not start the count again.
- A pass that leaves the issue unread, by its budget or otherwise, starts its count again. Where the budget never reaches it three passes in a row, only the budget's alert tells a person (issue 1459).
- The issue simulator writes neither fact (issue 1457).

## Why

A list read short on an issue, such as a linked pull request's list GitHub keeps answering short, left the issue waiting in silence. Decision 1454 bounded a pull request's wait, and ruling B gave issues the same bounds and reason in a later part. An edit to the issue does not mend a short read, so nothing but the passes restarts the count.

## Boundaries

| Boundary | Check |
|---|---|
| Past the bound, over its passes, an issue's deferral calls a person | `tests/test_issue.py::Unreadable.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/issue.py`, mutant: "an issue's lasting deferral calls no one" |
| Only a deferral on facts read short | `tests/test_issue.py::Unreadable.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/issue.py`, mutant: "any deferral of an issue with no State lasts" |
| The bounds are the issue's own Lifecycle's | `tests/test_issue.py::Unreadable.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/issue.py`, mutant: "an issue's deferral is bounded by a pull request's Lifecycle" |
| It counts only while passes ran | `tests/test_issue.py::Unreadable.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/issue.py`, mutant: "an issue's deferral lasts through an outage" |
| A pass carries an issue's start and count while the last pass deferred it so | `tests/test_controller.py::Record.test_the_records_carry_how_long_an_issues_deferral_on_facts_read_short_has_lasted`, `controller/pass_.py`, mutant: "an issue's last entry is not read" |
| No head or push is asked of an issue | `tests/test_controller.py::Record.test_the_records_carry_how_long_an_issues_deferral_on_facts_read_short_has_lasted`, `controller/pass_.py`, mutant: "an issue moves as a pull request does" |
