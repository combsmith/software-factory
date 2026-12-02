# 9999. A deferral on facts read short calls a person once it lasts

Status: accepted. 2026-12-02, the Solution Architect (ruling 4b), the bounds by the Factory Builder; issue 1313.

## Decision

A pull request whose facts read short defers as `facts_incomplete` and calls no one. Once that deferral has lasted past its bound, it defers as `facts_incomplete_lasting` instead, which is in `NEEDS_YOU_REASONS`.

It has lasted when both hold:
- at least `deferred_after_passes` passes in a row deferred it, by the fact `deferred_passes`;
- more than `deferred_after_minutes` have passed since it began, by the fact `deferred_since`.

Both bounds are keys of `lifecycle/pull_request.json`, 30 minutes and 3 passes, and the Builder's to tune. `lifecycle/issue.json` holds them too, for a later part.

The pass records carry both facts, since State is never stored. `deferred_since` is null where the record before could not be read; the deferral then counts from `last_push_at`, which is older, so it calls sooner. The wait counts no earlier than `passes_since`, as a stale wait does. The Kernel reads no clock.

`lasting` in `kernel/derive.py` and `_decide` in `kernel/decide.py` hold the exact form.

Limits:
- A new push restarts the count: a branch pushed more often than the bound never calls.
- No pass writes the two facts yet, so none calls until the pass writer's part merges. A count that cannot be read calls no one.
- An issue's deferral is not bounded yet.

## Why

A read that stays short, such as a list GitHub keeps cutting or a count that never matches, left the item waiting in silence for good. The only bound on a lasting wait, `stale_after_minutes`, covers attention in review or ready, never a deferral. A clock read was rejected: the Kernel is pure. The passes are counted as well as the time, so one pass after a gap cannot call alone.

## Boundaries

| Boundary | Check |
|---|---|
| Past the bound, over its passes, the deferral calls a person | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/decide.py`, mutant: "a lasting deferral on facts read short calls no one" |
| At the bound it does not | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/derive.py`, mutant: "a deferral at its bound lasts" |
| Fewer passes than the bound call no one, however long | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/derive.py`, mutant: "a deferral lasts by its time alone" |
| A start the records cannot give counts from the last push | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/derive.py`, mutant: "a deferral the records cannot date never lasts" |
| It counts only while passes ran | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/derive.py`, mutant: "a deferral lasts through an outage" |
| A count that cannot be read calls no one | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/derive.py`, mutant: "a count of passes that cannot be read calls a person" |
| Only a deferral on facts read short | `tests/test_decide.py::Readability.test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts`, `kernel/decide.py`, mutant: "any deferral with no State lasts" |
