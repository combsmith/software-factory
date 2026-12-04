# 1534. A file of mutants is bounded in its operators before it is parsed

Status: accepted. 2026-12-03, the Factory Builder; issue 1522. Extends record 1426, whose bounds it adds to.

## Decision

`data` in `tools/check_decisions.py` reads a file's tokens, in `_shallow`, before `ast.parse` sees it.

| Refused | When |
|---|---|
| Too many operators | More than `DATA_OPERATORS`, 10,000, operators and keywords. An opening bracket counts; a closing one and a comma do not. |
| A coding | Any but UTF-8, its first two lines read with each `\r` as a line's end and without. |
| An f-string | Any, since `ast.parse` parses its inner text as code. |
| Text that is no Python | At its first bad token. |

Limits:
- The bound assumes the main thread's stack. A thread's smaller stack crashes on a chain of about 2,400 `lambda`.
- Other checks that parse every Python file, such as `tools/check_repo.py`, are not bounded here.

## Why

On Python 3.9.6, `ast.parse` has no bound on depth and crashes the process well inside the 1 MB bound on bytes. A chain of about 116,000 `**`, 262,000 `+` or 262,000 calls crashes it, so the check died with no verdict. The largest file holds about 2,300 counted tokens. A bound on `+` alone was rejected: chains of calls, `lambda` or unary `-` crash it too.

## Boundaries

| Boundary | Check |
|---|---|
| A file past the bound is refused before it is parsed, and one at the bound is read | `tests/test_tools.py::Decisions.test_a_file_too_deep_for_ast_parse_is_refused_before_it_is_parsed`, `tools/check_decisions.py`, mutant: "a file of mutants is parsed however deep" |
| An opening bracket counts toward the bound, so a chain of calls is refused | `tests/test_tools.py::Decisions.test_a_file_too_deep_for_ast_parse_is_refused_before_it_is_parsed`, `tools/check_decisions.py`, mutant: "an opening bracket is not counted toward the bound on operators" |
| A coding other than UTF-8 is refused before it is read | `tests/test_tools.py::Decisions.test_a_file_too_deep_for_ast_parse_is_refused_before_it_is_parsed`, `tools/check_decisions.py`, mutant: "a coding other than UTF-8 is counted as it is read" |
| An f-string is refused before it is parsed | `tests/test_tools.py::Decisions.test_a_file_too_deep_for_ast_parse_is_refused_before_it_is_parsed`, `tools/check_decisions.py`, mutant: "an f-string is read as one token" |
