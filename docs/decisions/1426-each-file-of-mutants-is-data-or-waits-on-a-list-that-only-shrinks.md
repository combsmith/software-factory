# 1426. Each file of mutants is data, or waits on a list that only shrinks

Status: accepted. 2026-12-02, the Solution Architect and the Factory Builder; issue 1388. Extends record 1394.

## Decision

A file of `tools/mutants_of/` is data, which `check_decisions` reads through ast and never runs. It holds a docstring, at most one `from tools.mutants_of.common import A, B`, and `NAME = value` lines. A value is made of constants, tuples, lists, dicts, names bound above, and `+` of two tuples or two lists. Each name is bound once. `tools/mutants_of/common.py` is data that imports nothing. It is read from its bytes, as an import reads them, and never through a link. A file is bounded in its bytes and in the items it builds. `data` and `conforming` in `tools/check_decisions.py` hold the exact form.

The files not yet data are named in `NOT_DATA`, in the same file. That list only shrinks: a file on it that is data, or that is gone, fails, and adding one edits a protected file. Later parts write those files as data, a few at a time.

Limits:
- The rows are still judged against the list that record 1394's child reads. A later part judges the mutants of data in phase 1 and leaves the rest to phase 2.
- Until the runner reads the files this way too, a test shows that the reader builds what the import builds.
- `tools/check_decisions.py` is protected once pull request 1407 merges.
- `tools/mutants_of/__init__.py` stays code, on the list. Python runs it before any file of the package until the runner reads them as data.

## Why

A file of mutants that runs code at import can blind the merge group's mutant leg. Record 1394's child only narrows that to a misstated list. Data read through ast runs nothing. Plain `ast.literal_eval` was rejected: 91 files share test tuples by name, and inlining them would copy each tuple into every mutant. With names allowed, 176 of the 198 files of mutants are data already.

## Boundaries

| Boundary | Check |
|---|---|
| A file of mutants is data in the one form, within its bounds; any other node, a name bound twice, or `+` of other kinds fails | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data_or_waits_on_the_list`, `tools/check_decisions.py`, mutant: "any other node is data" |
| The list only shrinks: a file on it that is data, or gone, fails, and a file off it must be data | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data_or_waits_on_the_list`, `tools/check_decisions.py`, mutant: "a file on the list that is data passes" |
| The reader builds of each file of data what importing it builds | `tests/test_tools.py::Decisions.test_each_file_of_data_reads_as_the_runner_imports_it`, `tools/check_decisions.py`, mutant: "a tuple is read as a list" |
