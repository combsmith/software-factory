# 9999. The runner reads every file of mutants as data and imports none

Status: accepted. 2026-12-05, the Solution Architect, by the ruling of 2026-12-03; issue 1388. Extends records 1426 and 1427, and ends the list of files not yet data that both name.

## Decision

Every file of `tools/mutants_of/` is data, so `NOT_DATA` is gone. `tools/mutants_of/__init__.py` holds its docstring alone. `area_named`, `misfiled` and `RESERVED` moved to `tools/mutants.py`.

`tools/mutants.py` reads each file through `check_decisions.data`, with what `tools/mutants_of/common.py` binds, and imports none. A file that is not data is left out and named, and `main` runs no mutant while any is. Raising instead would make every test module that imports the runner unimportable. `areas` and `_read` hold the exact form.

`unclosed` in `tools/verify.py` asks that the runner's import closure over `tools/` be protected, once `tools/mutants.py` itself is. The runner loads tests by name and starts processes, so the checks' other rules are not asked of it.

Limits:
- The runner is reported, not protected, until a later hand change protects it. Until then the closure asks nothing. Today `tools/desk.py`, which verify imports late, is in the closure and off the list.
- With `checked` False, every file in the runner's closure is spared the dynamic-import, text-run and process rules, since `tools/verify.py` itself breaks them. Changing a held file is a protected edit. An import outside `tools/` is not asked.
- The runner's own lists stay, empty. A row that names a mutant only they hold is still judged by `later`.
- Reading every file costs about a third of a second each time the runner is imported.

## Why

A file of mutants that runs code at import can blind the merge group's mutant leg, as record 1426 says. With the Kernel's mutants moved and every file data, that import was the last code a push could change that ran to make the list. Keeping the package's own file as code was rejected: Python runs it before any file of the package.

## Boundaries

| Boundary | Check |
|---|---|
| Every file is data, and the package's own file holds its docstring alone | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data_or_waits_on_the_list`, `tools/check_decisions.py`, mutant: "__init__.py of the mutants may hold code" |
| The runner reads each file as data, imports none, and stops on one that is not data | `tests/test_tools.py::Mutants.test_each_file_of_mutants_is_loaded_and_holds_its_targets_alone`, `tools/mutants.py`, mutant: "a file of mutants that is not data is passed over" |
| Once protected, the runner's closure over `tools/` is held, and only that is asked of it | `tests/test_tools.py::Verify.test_the_runners_closure_over_tools_is_held_once_the_runner_is_protected`, `tools/verify.py`, mutant: "the runner's closure is never asked" |
