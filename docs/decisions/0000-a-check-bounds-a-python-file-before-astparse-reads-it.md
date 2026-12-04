# 0000. A check bounds a Python file before ast.parse reads it

Status: accepted. 2026-12-03, the Factory Builder; issue 1537. Extends record 1534, whose second limit it lifts.

## Decision

`parse` in `tools/walk.py` is how `tools/check_repo.py`, `tools/check_purity.py`, `tools/untested.py` and `tools/verify.py` read a Python file through ast. A refusal is a `SyntaxError`, so each check reports the file as one it cannot read.

| Refused | When |
|---|---|
| A deep line | More than `DEEPEST`, 10,000, operators and keywords in one logical line, counted from its tokens before `ast.parse`. An opening bracket counts; a closing one and a comma do not. |
| Many `elif` | More than `DEEPEST` in one file, since each nests an `if` in the one before. |
| Python 3.12's refusal | `ast.parse` raises `RecursionError` or `MemoryError`. |
| A deep tree | More than `DEPTH`, 250, levels, a list of nodes counted as one. `ast.dump` and `ast.unparse` spend a frame or two on each. |
| Text that is no Python | At its first bad token, or where `tokenize` cannot finish. Python 3.9's error token for a part of a name is read. |

A check that dumps or writes a tree also catches `RecursionError`: a deep head is refused, a deep value is told.

Limits:
- Other readers still call `ast.parse` directly: `tools/check_writes.py`, `tools/check_trials.py`, `tools/check_authority.py`, `tools/check_release.py` and `tools/context_eval.py` (issue 1544).
- On Python 3.9 an f-string is one token, so its inner text is counted by its characters. That errs toward refusing. The count, the error token for a name and the stop at the first bad token run on 3.9 alone, so no mutant holds them.
- Verify imports `tools/walk.py` before it reads that file's closure. The file is protected, so what it imports is a protected edit.

## Why

On Python 3.9.6, `ast.parse` crashes the process on a chain of about 116,000 `**` or 150,000 `elif`, so the checks died with no verdict. On 3.12 it raises errors the checks did not catch. A tree of about 950 levels broke the checks' own recursive walks, and one of 250 broke `ast.dump`. A bound over the whole file, as record 1534 sets, was rejected: real files hold far more operators than one line does. The longest line here counts about 2,000, the deepest tree 107.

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
| A tree at the bound is dumped and written, and the reviewers' deep chains are refused | `tests/test_tools.py::Verify.test_a_tree_at_the_bound_on_depth_is_dumped_and_written`, `tools/walk.py`, mutant: "a list of nodes is no level of a tree" |
| A tree too deep to dump or write is refused or told, never a crash | `tests/test_tools.py::Verify.test_a_tree_too_deep_to_dump_or_write_is_refused_where_it_is_read`, `tools/untested.py`, mutant: "a tree too deep for ast.dump ends the check" |
