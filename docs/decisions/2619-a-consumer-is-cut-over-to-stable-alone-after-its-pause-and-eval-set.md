# 2619. A Consumer is cut over to stable alone, after its pause and eval set

Status: accepted. 2026-12-28, the Solution Architect; issue 2573. Extends decision 0010.

## Decision

| What | Decided |
|---|---|
| The rules | `release/cutover.py`, pure: given the ring file, the step and two facts, it returns the ring file's new `serves`, or one code. It writes nothing. |
| Only `stable` | A Consumer's repo and family is cut over to `stable` alone, and only where the ring file declares it. |
| One line | It is refused while any Channel's row serves that repo and family, whatever the repo's case. |
| The eval set | It is refused until the family's eval set exists. |
| The pause | It is refused until the proof of concept's pause is confirmed. The pause is a fact given; who reads it is not decided here, since nothing here reads the proof of concept. |
| Rollback | It takes out that repo and family's `stable` row alone, and asks neither fact. A family not cut over is refused. |

Limits: nothing writes the ring file yet, nor reads the pause or the eval set; serving a Consumer is issue 2588's. The eval set is one fact for the family, not a judgement of its cases.

## Why

Decision 0010 holds that exactly one line serves each repo and family, and section 9.6 makes cutover pause, then repoint, with rollback the reverse. The Factory's side was held by the ring file's check; the proof of concept's side and the eval gate waited on this planner.

## Boundaries

| Boundary | Check |
|---|---|
| Each rule of a cutover refuses with its own code | `tests/test_release.py::Cutover.test_each_rule_refuses_with_its_own_code`, `release/cutover.py`; mutant: "a pause not confirmed cuts over" |
| A family another line serves is refused, whatever the repo's case | `tests/test_release.py::Cutover.test_each_rule_refuses_with_its_own_code`, `release/cutover.py`; mutant: "a family another line serves is cut over again" |
| A family with no eval set is refused | `tests/test_release.py::Cutover.test_each_rule_refuses_with_its_own_code`, `release/cutover.py`; mutant: "a family with no eval set is cut over" |
| A cutover adds one row on `stable`; a rollback takes it out and leaves `next`'s own | `tests/test_release.py::Cutover.test_a_cutover_adds_one_row_on_stable_and_a_rollback_takes_it_out`, `tests/test_release.py::Cutover.test_each_rule_refuses_with_its_own_code`, `release/cutover.py`; mutant: "a rollback takes out next's own row" |
| What cannot be read is refused | `tests/test_release.py::Cutover.test_a_cutover_that_cannot_be_read_is_refused`, `release/cutover.py`; mutant: "a row with an empty field is read" |
| The cutover's rules import nothing but each other | `tests/test_release.py::Rings.test_the_release_rules_import_nothing_but_each_other`, `tools/check_release.py`; mutant: "the cutover's rules are held to nothing" |
