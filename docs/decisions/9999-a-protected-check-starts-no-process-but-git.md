# 9999. A protected check starts no process but git

Status: accepted. 2026-12-02, the Solution Architect; issue 1377. Extends records 1427 and 1429.

## Decision

Verify fails a protected check whose closure over `tools/` holds a file that starts a process but git. It names the file on record 1429's `closure` line, before any check starts.

A start is `sys.executable`, an import of `multiprocessing`, `runpy`, `concurrent.futures` or `pty`, and the functions of `os` that start a process. Every name of `subprocess` is one too, called or not, but its errors and streams.

Git alone may run: `subprocess.run` given first a list whose first item is `"git"`, or a name bound once, in its function or the file, to `shutil.which("git")`. It may not pass `executable`, `shell` or `**`. `_started` and `_runs_git` in `tools/verify.py` hold the exact form.

So `later`, `_listed` and the child that reads the runner's list leave `tools/check_decisions.py` for `tools/decisions_later.py`, which only the tests import.

Limits:
- It reads syntax in good faith, as record 0215 does. A start by another name, an alias or a computed call is for review.
- Git's own arguments are not judged: hooks, aliases and `-c` are review's.
- It covers imports and starts, not data a check executes; `check_repo` and review hold that.

## Why

Record 1429 holds a protected check's imports to the list. A check could still start a process that runs code a push can change. Record 1427's child did so, from a protected file. An exemption for that child by name was rejected: the rule is per file, so the child moved.

## Boundaries

| Boundary | Check |
|---|---|
| A protected check, or a file of tools/ it imports, that starts a process but git fails verify, naming the file | `tests/test_tools.py::Verify.test_a_protected_check_that_starts_a_process_but_git_fails_verify`, `tools/verify.py`, mutant: "a protected check may start any process" |
| Git runs from a list that starts with "git", or with a name bound once to shutil.which("git") | `tests/test_tools.py::Verify.test_a_protected_check_that_starts_a_process_but_git_fails_verify`, `tools/verify.py`, mutant: "a name bound twice runs git" |
| The child that reads the runner's list is started from the tests alone | `tests/test_tools.py::Decisions.test_run_judges_the_mutants_of_data_and_later_the_rest`, `tools/decisions_later.py`, mutant: "later judges no row" |
