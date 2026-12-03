# 0000. A check bounds a Python file before ast.parse reads it

Status: accepted. 2026-12-03, the Factory Builder; issue 1537. Extends record 1534, whose second limit it lifts.

## Decision

`parse` in `tools/walk.py` is how `tools/check_repo.py`, `tools/check_purity.py`, `tools/untested.py` and `tools/verify.py` read a Python file through ast. A refusal is a `SyntaxError`, so each check reports the file as one it cannot read.

| Refused | When |
|---|---|
| A deep line | More than `DEEPEST`, 10,000, operators and keywords in one logical line, counted from its tokens before `ast.parse`. An opening bracket counts; a closing one and a comma do not. |
| Many `elif` | More than `DEEPEST` in one file, since each nests an `if` in the one before. |
| Python 3.12's refusal | `ast.parse` raises `RecursionError` or `MemoryError`. |
| A deep tree | More than `DEPTH`, 500, levels, so no check's own walk meets Python's bound of 1,000 frames. |
| Text that is no Python | At its first bad token, or where `tokenize` cannot finish. |

Limits:
- Other readers still call `ast.parse` directly, such as `tools/check_writes.py`, `tools/check_trials.py` and `tools/check_authority.py`.
- On Python 3.9 an f-string is one token, so its inner text is counted by its characters. That errs toward refusing.

## Why

On Python 3.9.6, `ast.parse` crashes the process on a chain of about 116,000 `**` or 150,000 `elif`, so the checks died with no verdict. On 3.12 it raises errors the checks did not catch. A tree of about 950 levels also broke the checks' own recursive walks. A bound over the whole file, as record 1534 sets, was rejected: real files hold far more operators than one line does. The longest line here counts about 2,000, the deepest tree about 100.

## Boundaries

| Boundary | Check |
|---|---|
| A line past the bound is refused before it is parsed, and one at the bound is read | `tests/test_tools.py::Verify.test_a_text_too_deep_for_ast_parse_is_refused_before_it_is_parsed`, `tools/walk.py`, mutant: "a text is parsed however deep its lines" |
| A file holding more `elif` than the bound is refused before it is parsed | `tests/test_tools.py::Verify.test_a_text_too_deep_for_ast_parse_is_refused_before_it_is_parsed`, `tools/walk.py`, mutant: "a text's elif are not counted" |
| A tree deeper than the bound is refused after it is parsed | `tests/test_tools.py::Verify.test_a_text_too_deep_for_ast_parse_is_refused_before_it_is_parsed`, `tools/walk.py`, mutant: "a tree is given however deep" |
| The check of the repo refuses a file too deep for `ast.parse` | `tests/test_tools.py::Repo.test_a_file_too_deep_for_ast_parse_is_refused_before_it_is_parsed`, `tools/check_repo.py`, mutant: "a file is handed to ast.parse unbounded" |
| The check of purity refuses a file of the Kernel or the guards too deep for `ast.parse` | `tests/test_tools.py::Purity.test_the_guards_are_the_package_python_imports_and_read_nothing_off_a_value`, `tools/check_purity.py`, mutant: "a file of the Kernel is handed to ast.parse unbounded" |
| Verify reads a protected file too deep for `ast.parse` as one it cannot read | `tests/test_tools.py::Verify.test_a_protected_file_too_deep_for_ast_parse_cannot_be_read`, `tools/verify.py`, mutant: "a file of a closure is handed to ast.parse unbounded" |
| The mutant tool reads no edit too deep for `ast.parse` | `tests/test_untested.py::Reverts.test_an_edit_too_deep_for_ast_parse_is_never_parsed`, `tools/untested.py`, mutant: "an edit is parsed unbounded" |
| The mutant tool leaves a file of the tree too deep for `ast.parse` unread | `tests/test_untested.py::FirstTests.test_a_file_too_deep_for_ast_parse_is_left_unread`, `tools/untested.py`, mutant: "an importer is read unbounded" |
