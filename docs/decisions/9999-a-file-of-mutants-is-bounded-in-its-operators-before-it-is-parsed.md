# 9999. A file of mutants is bounded in its operators before it is parsed

Status: accepted. 2026-12-03, the Factory Builder; issue 1522. Extends record 1426, whose bounds it adds to.

## Decision

`data` in `tools/check_decisions.py` counts a file's operators and keywords from its tokens, in `_shallow`, before `ast.parse` sees it. A file with more than `DATA_NESTING`, 5,000, is refused with that reason. A bracket and a comma are not counted, and the count stops at the first token past the bound.

Limits:
- The bound assumes the main thread's stack. A thread's smaller stack crashes on a chain of about 2,400 `lambda`.
- Other checks that parse every Python file, such as `tools/check_repo.py`, are not bounded here.

## Why

On Python 3.9.6, `ast.parse` has no bound on depth and crashes the process, well inside the 1 MB bound on bytes. A chain of about 40,000 `lambda a=` crashes it, or 262,000 `+`, so the check died with no verdict. The largest file holds about 600 operators and keywords. A bound on `+` alone was rejected, since a chain of `lambda` or unary `-` crashes it too.

## Boundaries

| Boundary | Check |
|---|---|
| A file past the bound is refused before it is parsed, and one at the bound is read | `tests/test_tools.py::Decisions.test_a_file_too_deep_for_ast_parse_is_refused_before_it_is_parsed`, `tools/check_decisions.py`, mutant: "a file of mutants is parsed however deep" |
| A keyword counts toward the bound, and a bracket or a comma does not | `tests/test_tools.py::Decisions.test_a_file_too_deep_for_ast_parse_is_refused_before_it_is_parsed`, `tools/check_decisions.py`, mutant: "a keyword is not counted toward the bound on depth" |
