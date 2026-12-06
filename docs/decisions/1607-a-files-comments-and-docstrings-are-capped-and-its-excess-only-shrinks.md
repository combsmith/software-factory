# 1607. A file's comments and docstrings are capped, and its excess only shrinks

Status: accepted. 2026-12-05, the Solution Architect ruled, adopted by the Factory Builder; issue 1606. Extends `docs/decisions/1555-each-agentsmd-is-held-to-a-cap-of-words-and-one-over-it-only-shrinks.md`.

## Decision

`tools/check_prose.py` caps a block of a Python file: a run of comment lines on their own at 40 words, a function's or a class's docstring at 40, a module's docstring at 150. Words are counted as `tools/check_context.py` counts a record's.

A file's excess is the words over the caps, summed across its blocks. It may not grow past the same path's excess at the merge base, read as `tools/check_decisions.py` reads it. A path new to the base starts at none. Every `*.py` file is held, tests too; `tools/mutants.py` and the files of `tools/mutants_of/` that `tools/check_decisions.py` holds to be data are left out. There is no marker to escape the check.

Limits: a comment after code on its line, a bare string and a `.pyi` file are not counted. A renamed or split file counts as new. A file may grow one block while trimming another. Words are counted, not clarity.

## Why

Of the last 60 merged pull requests, prose in the diff outweighed code and tests, and 39% of function docstrings ran over 40 words. Agents read it on every task in the file. A sweep of the 170k words already over the caps was rejected: 25 to 40 pull requests for no change in behaviour. An escape marker was rejected, since it becomes a habit.

## Boundaries

| Boundary | Check |
|---|---|
| A comment block of 41 words is over by one, and one of 40 is not | `tools/check_prose.py`, `tests/test_tools.py::test_each_block_is_held_to_its_own_cap_of_words`, mutant: "a comment block of 41 words passes" |
| A function's docstring is held to 40 words, not the module's 150 | `tools/check_prose.py`, `tests/test_tools.py::test_each_block_is_held_to_its_own_cap_of_words`, mutant: "a function takes the module's cap" |
| A module's docstring of 151 words is over by one | `tools/check_prose.py`, `tests/test_tools.py::test_each_block_is_held_to_its_own_cap_of_words`, mutant: "a module's docstring of 151 words passes" |
| A file may keep or lower its excess at the base, never raise it | `tools/check_prose.py`, `tests/test_tools.py::test_a_file_over_its_caps_may_not_grow_past_its_excess_at_the_base`, mutant: "the base's excess is ignored" |
| A new file over a cap is refused | `tools/check_prose.py`, `tests/test_tools.py::test_a_file_over_its_caps_may_not_grow_past_its_excess_at_the_base`, mutant: "a new file takes a ceiling" |
| A test file is held, and the files of mutants are not | `tools/check_prose.py`, `tests/test_tools.py::test_a_file_over_its_caps_may_not_grow_past_its_excess_at_the_base`, mutant: "the tests are not read" |
| A base that cannot be read, or no `.git` in GitHub Actions, is refused; an export elsewhere is skipped | `tools/check_prose.py`, `tests/test_tools.py::test_a_base_that_cannot_be_read_is_refused_and_an_export_is_not_compared`, mutant: "a base that cannot be read passes" |
