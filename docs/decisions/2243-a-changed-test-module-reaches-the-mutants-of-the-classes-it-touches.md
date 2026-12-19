# 2243. A changed test module reaches the mutants of the classes it touches

Status: accepted. 2026-12-19, the Factory Builder, on the Solution Architect's ruling of that day; issue 1583, part 4. Extends record 1618.

## Decision

On a merge group, a changed test module reaches a mutant naming it only through its tests' classes. A class is reached when a touched line is in it, from its first decorator on; so is a top-level class or def naming a reached name.

The module is reached whole when a touched line is outside every class, a removed line was top-level, touched lines cross two classes, another top-level statement names a reached name, a module fixture is reached, a reached def or class writes outside its scope (`global`, `nonlocal`, `setattr`, `delattr`, a walrus, a store to an attribute or item of a top-level name) or calls, decorates with or augments one on import, it imports `*`, a lone carriage return ends a line, no line is read, or it fails to parse. A mutant naming the module whole or a class not at its top level, of a target in `FOLLOWED`, or reached otherwise too, is reached as before.

An unreadable diff runs every mutant.

Limits:
- A subclass, base or helper in another module is not followed; record 1618's daily full run catches it.
- A construct removed from inside a class is not read until issue 2246 reads the base side.
- A name reached by text, `getattr`, `globals()`, a local alias or a parameter, and state set at run time are not read: the marks are syntax (record 0215).
- A mutating call inside a method is not read as a write, nor what an import does beyond the class body, nor a def or lambda the class body calls.

## Why

A merge group editing one class of `tests/test_tools.py` ran every mutant naming its tests. `tools/reach_run.py` already ran only a changed test module's touched classes; this reads the same lines. A second reader was rejected: the two would drift.

## Boundaries

| Boundary | Check |
|---|---|
| A touched class reaches the mutants naming it and the classes naming it, not the others | `tests/test_tools.py::MutantSelection.test_a_changed_test_module_reaches_the_mutants_naming_the_classes_its_lines_are_in_and_those_naming_them`, `tools/reached.py`, mutant: "a changed test module reaches no mutant naming a class it does not reach" |
| A line outside every class, a run across two, or a global reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a line outside every class reaches no class" |
| Any other top-level statement naming a reached name, or a write outside its scope, reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a statement not a def or a class naming a reached class carries it nowhere" |
| A store to an attribute of a name the module binds, or a walrus, reaches the module whole; one of a local name does not | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a store to an attribute or item of a module's name reaches only the classes carried" |
| No line read reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a test module with no line read reaches no class" |
| A diff of lines that cannot be read runs every mutant | `tests/test_tools.py::MutantSelection.test_the_lines_are_read_from_the_merge_group_and_a_fault_runs_every_mutant`, `tools/reached.py`, mutant: "a diff of lines git could not give is read as no line" |
| A mutant of a target in `FOLLOWED` is reached as before | `tests/test_tools.py::MutantSelection.test_a_changed_test_module_reaches_the_mutants_naming_the_classes_its_lines_are_in_and_those_naming_them`, `tools/reached.py`, mutant: "a mutant of the gate, the brakes or coverage is reached by a test module's classes alone" |
| A module fixture, `__getattr__` or `__dir__` a change reaches reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a module's fixture a change reaches runs for the classes carried alone" |
| A call, decorator or augmented store on a top-level name run on import reaches the module whole; a call in a method does not | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a call on a module's name that runs on import reaches only its class" |
| A bare decorator rooted at a top-level name reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a bare decorator is not read to its name" |
| An augmented store to a top-level name in a class body reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "an augmented store to a module's name reaches only its class" |
| A name a `global` binds in any def counts as a top-level name | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a name a global binds alone is not read as the module's" |
| A class keyword, `metaclass=` among them, rooted at a top-level name reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a class's keyword, its metaclass among them, is not read as run on import" |
| A class keyword with no name at its root, such as `**{...}` or a conditional, reaches the module whole | `tests/test_tools.py::MutantSelection.test_a_test_module_is_reached_whole_where_a_line_is_outside_its_classes_or_a_class_holds_a_global`, `tools/reached.py`, mutant: "a class's keyword with no name at its root is not read as run on import" |
| The lines are read as committed, never through a text conversion | `tests/test_tools.py::MutantSelection.test_the_lines_are_read_from_the_merge_group_and_a_fault_runs_every_mutant`, `tools/reached.py`, mutant: "the lines are read through a text conversion" |
| A change to the reader of the lines reaches every mutant | `tests/test_tools.py::MutantSelection.test_a_change_to_the_runner_the_selection_or_the_merge_group_reaches_every_mutant`, `tools/reached.py`, mutant: "a change to the reader of a diff's lines reaches only the mutants it reaches" |
