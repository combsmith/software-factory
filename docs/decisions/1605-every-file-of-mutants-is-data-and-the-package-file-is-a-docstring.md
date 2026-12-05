# 1605. Every file of mutants is data and the package file is a docstring

Status: accepted. Replaces `docs/decisions/1426-each-file-of-mutants-is-data-or-waits-on-a-list-that-only-shrinks.md`. 2026-12-05, the Solution Architect; issue 1388. The list of files not yet data ends.

## Decision

A file of `tools/mutants_of/` is data, which `check_decisions` reads through ast and never runs. It holds a docstring, at most one `from tools.mutants_of.common import A, B`, and `NAME = value` lines. A value is made of constants, tuples, lists, dicts, names bound above, and `+` of two tuples or two lists. Each name is bound once. `tools/mutants_of/common.py` is data that imports nothing. A file is read from its bytes, as an import reads them, and never through a link. It is bounded in its bytes and in the items it builds. `data` and `conforming` in `tools/check_decisions.py` hold the exact form.

`tools/mutants_of/__init__.py` holds its docstring alone, since Python runs it before any file of the package. `area_named` and `misfiled` moved from it to `tools/mutants.py`, and `NOT_DATA`, the list of files not yet data, is gone.

Limits:
- A row that names a mutant no file of data holds is judged by `later`, as record 1427 says.
- Until the runner reads the files this way too, a test shows that the reader builds what the import builds.

## Why

A file of mutants that runs code at import can blind the merge group's mutant leg. Data read through ast runs nothing. Plain `ast.literal_eval` was rejected: 91 files share test tuples by name, and inlining them would copy each tuple into every mutant. Keeping the package file as code, on the list, was rejected once every other file was data.

## Boundaries

| Boundary | Check |
|---|---|
| A file of mutants is data in the one form, within its bounds; any other node, a name bound twice, or `+` of other kinds fails | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data`, `tools/check_decisions.py`, mutant: "any other node is data" |
| The package file holds its docstring alone | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data`, `tools/check_decisions.py`, mutant: "__init__.py of the mutants may hold code" |
| The reader builds of each file of data what importing it builds | `tests/test_tools.py::Decisions.test_each_file_of_data_reads_as_the_runner_imports_it`, `tools/check_decisions.py`, mutant: "a tuple is read as a list" |
