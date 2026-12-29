# 1434. A protected check starts no process but git

Status: accepted. 2026-12-02, the Solution Architect; issue 1377. Extends records 1427 and 1429.

## Decision

Verify fails a protected check whose closure over `tools/` holds a file that starts a process but git. It names the file on record 1429's `closure` line, before any check starts.

A start is `sys.executable`, an import of a module of `STARTS`, a function of `os` that starts a process or sets the environment, and a write to `os.environ` or `os.environb`. Every name of `subprocess` is one too, but its errors, streams and result.

Git alone may run: `subprocess.run` given only a list whose first item is `"git"`, or a name bound once to `shutil.which("git")` where Python reads it, and never named `global` or `nonlocal`. Its only words are those of `GIT_WORDS`, and `env` only beside the found path. `_started` and `_runs_git` in `tools/verify.py` hold the exact form. `tools/check_writes.py` lists verify among the files that may name git.

So `later`, `_listed` and the child that reads the runner leave `tools/check_decisions.py` for `tools/decisions_later.py`, which only the tests import.

Limits:
- It reads syntax in good faith, as record 0215 does. A start by another name, an alias, a computed call or a module not in `STARTS` is review's.
- Git's own arguments and environment are not judged: hooks, aliases, `-c` and `env` are review's.
- It covers imports and starts, not data a check executes; `check_repo` and review hold that.
- As record 1429 says, imports outside `tools/` are not followed here. A protected edit can still move a check to phase 2; the test that names phase 1, `Verify.test_the_checks_that_run_no_role_code_answer_first`, fails when it does.

## Why

Record 1429 holds a protected check's imports to the list. A check could still start a process that runs code a push can change. Record 1427's child did so, from a protected file. An exemption for that child by name was rejected: the rule is per file, so the child moved.

## Boundaries

| Boundary | Check |
|---|---|
| A protected check, or a file of tools/ it imports, that starts a process but git fails verify, naming the file | `tests/test_tools.py::Verify.test_a_protected_check_that_starts_a_process_but_git_fails_verify`, `tools/verify.py`, mutant: "a protected check may start any process" |
| Git runs from a list that starts with "git", or with a name bound once to shutil.which("git") | `tests/test_tools.py::Verify.test_a_protected_check_that_starts_a_process_but_git_fails_verify`, `tools/verify.py`, mutant: "a nested scope's names are its holder's" |
| Every check starts no process but git, whatever the list holds, so no check starts the runner's child | `tests/test_tools.py::Verify.test_every_check_starts_no_process_but_git_whatever_the_list_holds`, `tools/check_decisions.py`, mutant: "check_decisions runs whatever git its PATH names" |
| A copy of the tree clones each file through the runner's ctypes call on macOS, and copies plainly elsewhere or on failure; the walk starts nothing | `tests/test_tools.py::Copies.test_a_file_that_cannot_be_cloned_is_copied_plainly_with_its_mode_and_mtime`, `tools/mutants.py`, mutant: "a clone clonefile refused is taken as made" |
