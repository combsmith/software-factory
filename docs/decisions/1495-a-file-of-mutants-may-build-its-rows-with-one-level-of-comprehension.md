# 1495. A file of mutants may build its rows with one level of comprehension

Status: accepted. 2026-12-03, the Solution Architect; issue 1388. Extends record 1426.

## Decision

A file of data in `tools/mutants_of/` may also use three forms, which `data` in `tools/check_decisions.py` reads through ast:

| Form | What it allows |
|---|---|
| A comprehension | A list comprehension with one `for` over a tuple written out or a name bound to one, into a name or a tuple of names. No `if`, no second `for`, no comprehension within it. |
| A formatted text | Inside a comprehension only: `"text" % x`, where the text holds `%s` alone and x is a name its `for` binds, a constant, or a tuple of those. |
| A sum | A value, MUTANTS among them, may add lists and comprehensions with `+`. Texts still never join. |

Any call, attribute or definition is still refused, and so is anything that reads the target file. A mutant's old and new text is written out, or formatted from texts written out. The bounds on items and bytes count what a comprehension builds and each text it formats.

Limits:
- This is the last widening. A file that still does not fit is written out as literals.
- The reader stays total: one level, over tuples written out. Evasion crafted inside this protected reader is out of scope.

## Why

The last five files on `NOT_DATA` build their rows from shared templates. Writing them all out would copy rows across files and split several pull requests past their size. Running them was rejected, since a file that runs code can blind the mutant leg. A narrow form keeps them as data that runs nothing.

## Boundaries

| Boundary | Check |
|---|---|
| One level of comprehension over a tuple is data; an `if`, a second `for`, nesting or a list to run over fails | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data_or_waits_on_the_list`, `tools/check_decisions.py`, mutant: "a comprehension may hold another" |
| A text is formatted only inside one, with `%s` alone, from its names and constants | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data_or_waits_on_the_list`, `tools/check_decisions.py`, mutant: "% may format a text that holds more than %s" |
| MUTANTS may be a sum of lists and comprehensions | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data_or_waits_on_the_list`, `tools/check_decisions.py`, mutant: "+ never joins two lists" |
| The bounds count each text a comprehension formats | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data_or_waits_on_the_list`, `tools/check_decisions.py`, mutant: "a formatted text is not counted" |
| The reader builds of each new form what the import builds | `tests/test_tools.py::Decisions.test_each_file_of_data_reads_as_the_runner_imports_it`, `tools/check_decisions.py`, mutant: "% takes its values in turn from the last" |
