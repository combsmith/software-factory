# 2303. A change to a test module is read on its base side too

Status: accepted. 2026-12-19, the Factory Builder, on the Solution Architect's ruling of that day; issue 2246, part of issue 1583. Extends record 2243.

## Decision

A changed test module's removed lines are now judged by record 2243's rule on the base side as well. The merge group's base file is read with `git cat-file blob`, and its classes are spared at the lines each hunk removes. A class is spared only where both sides spare it. The module is reached whole where either side is whole. Every failure falls on that side, so more mutants run, never fewer: git cannot give the base, the base sha is not 40 hex digits, or the path holds a NUL or is quoted in the diff's header. None of these reaches the git read.

This lifts record 2243's Limit on a construct removed from inside a class, such as a `global` or a store to another class's attribute.

Limits:
- A base not in UTF-8 is read as unparseable, so the module is reached whole.
- A construct made inert without removing its line, such as one quoted into a string, is read on the head side only.

## Why

A merge group that took `global X` out of one class could change how the other classes behave, yet only that class was reached. Two outside readers of pull request 2243 found it. A token scan of the removed lines was rejected: it is a second, coarser rule, and would send most edits whole.

## Boundaries

| Boundary | Check |
|---|---|
| A global, a store or a setattr removed from a class reaches the module whole; a removed local store does not | `tests/test_tools.py::MutantSelection.test_a_construct_removed_from_a_class_is_read_on_the_base_side`, `tools/reached.py`, mutant: "the base side of a removal is not read" |
| A base git cannot give reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_construct_removed_from_a_class_is_read_on_the_base_side`, `tools/reached.py`, mutant: "a base git cannot give is read as what it printed" |
| Each failure runs more mutants, never fewer: a base sha not 40 hex digits reaches the module whole, unread | `tests/test_tools.py::MutantSelection.test_a_construct_removed_from_a_class_is_read_on_the_base_side`, `tools/reached.py`, mutant: "a base sha not git's is read" |
| A path with a NUL reaches the module whole, unread | `tests/test_tools.py::MutantSelection.test_a_construct_removed_from_a_class_is_read_on_the_base_side`, `tools/reached.py`, mutant: "a path with a NUL is read" |
| A path the header quotes reaches the module whole, unread | `tests/test_tools.py::MutantSelection.test_a_construct_removed_from_a_class_is_read_on_the_base_side`, `tools/hunks.py`, mutant: "a path the header quotes is read unquoted" |
| The base is read at the merge group's base | `tests/test_tools.py::MutantSelection.test_a_construct_removed_from_a_class_is_read_on_the_base_side`, `tools/reached.py`, mutant: "the base is read at the head" |
| Each hunk's removed lines are read by the base's numbers | `tests/test_tools.py::MutantSelection.test_a_construct_removed_from_a_class_is_read_on_the_base_side`, `tools/hunks.py`, mutant: "a hunk's removed lines start one line late" |
