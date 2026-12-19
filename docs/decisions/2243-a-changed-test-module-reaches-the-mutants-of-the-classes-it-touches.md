# 2243. A changed test module reaches the mutants of the classes it touches

Status: accepted. 2026-12-19, the Factory Builder, on the Solution Architect's ruling of that day; issue 1583, part 4. Extends record 1618.

## Decision

On a merge group, a test module the change touches reaches a mutant naming it only through the classes its tests are in. A class is reached when a touched line is in it, from its first decorator to its last line, or when it names a class or a top-level name that is reached. `spares` in `tools/reached.py` holds the form.

The module is reached whole, as before, when a touched line is outside every class, a removed line was at the top level, a run of touched lines crosses two classes, a touched class holds `global` or `nonlocal`, no line of it is read, or it does not parse. A mutant that names the module whole, or a class that is not at its top level, is reached by any edit of it. A mutant of a target in `FOLLOWED`, or one the module reaches through its target or its own file, is reached as before.

The lines are read from the merge group's base and head with `tools/reach_run.py`'s flags and reader, now `tools/hunks.py`, which reaches every mutant. A diff of lines that cannot be read runs every mutant.

Limits:
- A subclass, base or helper in another module is not followed, as record 1618 does not follow a test module's imports. The daily full run catches what this misses.
- A name reached by text, `getattr`, `globals()` or `setattr` on the module, state a class sets at run time, and what a class body does when it is imported are not read.

## Why

A merge group editing one class of `tests/test_tools.py` ran every mutant naming any of its tests. `tools/reach_run.py` already ran only a changed test module's touched classes; this reads the same lines for the mutants. A reader of its own in `tools/reached.py` was rejected: the two would drift.

## Boundaries

| Boundary | Check |
|---|---|
| A touched class reaches the mutants naming it and the classes naming it, not the others | `tests/test_tools.py::MutantSelection.test_a_changed_test_module_reaches_the_mutants_naming_the_classes_its_lines_are_in_and_those_naming_them`, `tools/reached.py`, mutant: "a changed test module reaches no mutant naming a class it does not reach" |
| A line outside every class, a run across two, or a global reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a line outside every class reaches no class" |
| No line read reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a test module with no line read reaches no class" |
| A diff of lines that cannot be read runs every mutant | `tests/test_tools.py::MutantSelection.test_the_lines_are_read_from_the_merge_group_and_a_fault_runs_every_mutant`, `tools/reached.py`, mutant: "a diff of lines git could not give is read as no line" |
| A mutant of a target in `FOLLOWED` is reached as before | `tests/test_tools.py::MutantSelection.test_a_changed_test_module_reaches_the_mutants_naming_the_classes_its_lines_are_in_and_those_naming_them`, `tools/reached.py`, mutant: "a mutant of the gate, the brakes or coverage is reached by a test module's classes alone" |
| A change to the reader of the lines reaches every mutant | `tests/test_tools.py::MutantSelection.test_a_change_to_the_runner_the_selection_or_the_merge_group_reaches_every_mutant`, `tools/reached.py`, mutant: "a change to the reader of a diff's lines reaches only the mutants it reaches" |
