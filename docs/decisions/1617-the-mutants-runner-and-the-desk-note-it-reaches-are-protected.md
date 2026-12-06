# 1617. The mutants runner and the desk note it reaches are protected

Status: accepted. 2026-12-05, the Solution Architect, by the ruling of 2026-12-03; issue 1388. Extends records 1407 and 1608.

## Decision

`tools/mutants.py` and `tools/desk.py` are protected paths of `config/hooks.json`, at any suffix and as a package at their names, as record 1407 holds each check. So is `tools/reached.py`, which the runner imports. `tools/verify.py` imports `tools/desk.py` late, so it is in the runner's closure; `unclosed` would fail verify at once without either. The files of `tools/mutants_of/` stay reported.

Limits:
- A file of `tools/mutants_of/` is still pushed by a Role. The runner reads it as data and never runs it, but a mutant's replacement text runs in the tests it names, as a pushed test can.
- `tools/desk.py` imports `adapters/` and `harness/`, which stay pushable, as `unclosed` follows only `tools/`. The runner never calls that code today.
- The tests the runner runs, and the Kernel they load, are still a Role's code; a model Lens reviews them.
- A Role's push to the runner is now refused, so a change to it is a hand change.

## Why

Record 1608 made every file of mutants data, which left the runner as the one file a push could change that decides what the merge group's mutant leg runs. Record 1608's closure check waited on this.

## Boundaries

| Boundary | Check |
|---|---|
| A push to the runner, its selection, the desk note, or a package at any of their names, is refused | `tests/test_apply.py::Push.test_the_checks_that_hold_a_trust_boundary_are_on_the_repos_own_list`, `config/hooks.json`, mutant: "the runner of the mutants is pushed by a Role at another suffix" |
