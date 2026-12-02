# 1454. A deferral on facts read short calls a person once it lasts

Status: accepted. 2026-12-02, the Solution Architect (ruling 4b), the bounds by the Factory Builder; issue 1313.

## Decision

A deferral on facts read short, `facts_incomplete`, calls no one. Once it has lasted past its bound, it defers as `facts_incomplete_lasting`, in `NEEDS_YOU_REASONS`.

It has lasted when both hold:
- at least `deferred_after_passes` passes in a row deferred it, by the fact `deferred_passes`;
- more than `deferred_after_minutes` have passed since it began, by the fact `deferred_since`.

Both bounds are keys of `lifecycle/pull_request.json`, 30 minutes and 3 passes, for the Builder to tune.

State is never stored, so each pass writes both facts into its record. It carries them on, one pass more, while the last pass deferred so at the same head, `read_head`, and no push came after it. Otherwise they start at this pass's time and one. The wait counts from `deferred_since`, and no earlier than `last_push_at` or `passes_since`. Where the record before could not be read, `deferred_since` is null.

`lasting` in `kernel/derive.py`, `_decide` in `kernel/decide.py` and `deferral` in `controller/pass_.py` hold the exact form.

Limits:
- A new push restarts the count, even one after the last pass that returns to the same head. A branch pushed more often than the bound never calls.
- A count that cannot be read calls no one, as at `apply`, whose facts carry none.
- The simulator writes neither fact, so no simulated run calls on this reason (issue 1457).
- An issue's deferral is not bounded yet; `lifecycle/issue.json` holds its bounds.
- A Release cut before this one refuses the new records, so a rollback reads no record before, as with records 0223 and 0241.

## Why

A read that stays short, such as a list GitHub keeps cutting, left the item waiting in silence. The only bound on a lasting wait, `stale_after_minutes`, covers attention in review or ready, never a deferral. The passes are counted as well as the time, so one pass after a gap cannot call alone.

## Boundaries

| Boundary | Check |
|---|---|
| Past the bound, over its passes, the deferral calls a person | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/decide.py`, mutant: "a lasting deferral on facts read short calls no one" |
| At the bound it does not | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/derive.py`, mutant: "a deferral at its bound lasts" |
| Fewer passes than the bound call no one, however long | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/derive.py`, mutant: "a deferral lasts by its time alone" |
| A start the records cannot give counts from the last push, and a newer push restarts the wait | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/derive.py`, mutant: "the last push is not read" |
| It counts only while passes ran | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/derive.py`, mutant: "a deferral lasts through an outage" |
| A count that cannot be read calls no one | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/derive.py`, mutant: "a count of passes that cannot be read calls a person" |
| Only a deferral on facts read short | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/decide.py`, mutant: "any deferral with no State lasts" |
| A pass carries the start and count while the last pass deferred so at the same head | `tests/test_controller.py::Record.test_the_records_carry_how_long_a_deferral_on_facts_read_short_has_lasted`, `controller/pass_.py`, mutant: "a new head carries the deferral" |
| Records that cannot be read give a null start and a count of one | `tests/test_controller.py::Record.test_the_records_carry_how_long_a_deferral_on_facts_read_short_has_lasted`, `controller/pass_.py`, mutant: "records unread give a start" |
