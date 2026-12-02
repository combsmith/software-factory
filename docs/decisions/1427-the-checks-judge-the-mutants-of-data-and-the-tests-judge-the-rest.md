# 1427. The checks judge the mutants of data, and the tests judge the rest

Status: accepted. 2026-12-02, the Solution Architect and the Factory Builder; issue 1388. Extends records 1394 and 1426.

## Decision

`check_decisions.run` judges a row's mutant only where a file of data holds it, read as record 1426 says. It starts no child, so the check runs no Role code and stays in phase 1.

The rest are the Kernel's mutants in `tools/mutants.py` and those of the files on `NOT_DATA`. `check_decisions.later` judges them against the list that record 1394's child reads. A test calls it in the tests step, which is phase 2. It judges every row that names such a mutant, so it needs no base. `make checks` no longer judges those rows; `make tests` and CI do. That set shrinks to nothing as the files become data and the Kernel's mutants leave `tools/mutants.py`.

`run`, `later` and `_named_mutant` in `tools/check_decisions.py` hold the exact form.

Limits:
- On the desk, a row that names a Kernel mutant, or one of a file on `NOT_DATA`, is caught only by `make tests`. So is a row whose mutant of data was renamed away.
- The test that calls `later` is in `tests/`, which a push can change; review stands against its removal. Once Role code runs, it can forge the tests' answer, as record 1402 says.

## Why

Pull request 1407 puts `check_decisions` in phase 1, since its whole import closure is protected. Its child imported `tools/mutants.py`, so pushable code ran in phase 1, unseen by the closure. A separate phase 2 check was rejected: pull request 1429 fails any protected check whose closure leaves the list, and every check is protected.

## Boundaries

| Boundary | Check |
|---|---|
| `run` judges the mutants of data and starts no child; `later` judges the rest, without a base, and says nothing `run` says | `tests/test_tools.py::Decisions.test_run_judges_the_mutants_of_data_and_later_the_rest`, `tools/check_decisions.py`, mutant: "run reads the runner's list" |
| Each mutant a row on main names that no file of data holds, and each one a file of data declares, is one the runner holds | `tests/test_tools.py::Decisions.test_each_row_on_main_names_a_mutant_the_runner_holds`, `tools/mutants.py`, mutant: "a row's Kernel mutant may be gone from main" |
