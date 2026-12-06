# 1663. The mutants of a Harness module that runs a Role's code are protected

Status: accepted. 2026-12-06, the Solution Architect; issue 1657. Narrows record 1655's limit.

## Decision

Record 1655's rule now reads "a target a Role may not push" where it read "a protected target". So a model Lens's input counts as well as a protected path. Twenty-five files of mutants of `harness/` join the protected list, one row each, at any suffix. `tests/test_apply.py` derives the set from the push list, so a Harness module that gains a pushable import fails the test until listed. Three of them now write in the values they read from `tools/mutants_of/common.py`, so a protected file still imports nothing.

They are protected, not Lens inputs. A pull request that changes only these files is still approved by the Factory after `pr-review`.

Limits:
- The mutants of `harness/passes.py`, `harness/shared.py` and `harness/task.py` stay reported: their imports reach no pushable code.
- The mutants of a target that is not Python stay reported, as the review Role's prompt and settings do.
- A change to the twenty-five alone is the Factory's to approve, not a person's.
- The test modules that kill them stay pushable.
- Revisit when the authoring Role pushes.

## Why

`tools/reached.py` runs these mutants on a change to pushable code they reach, such as `adapters/rules.py` or `kernel/derive.py`. So a push could weaken that code and its test, and re-word the mutant that would then live. One glob for every Harness file was rejected: it breaks the test's row-for-row equality and holds three files for no reason. Making them Lens inputs was rejected too: two recent pull requests would have needed a person, where protection costs one protected edit.

## Boundaries

| Boundary | Check |
|---|---|
| A push to the mutants of a Harness module that reaches pushable code is refused; the three closed files' are pushed | `tests/test_apply.py::Push.test_the_checks_that_hold_a_trust_boundary_are_on_the_repos_own_list`, `config/hooks.json`, mutant: "the push loop: its mutants are pushed by a Role at another suffix" |
