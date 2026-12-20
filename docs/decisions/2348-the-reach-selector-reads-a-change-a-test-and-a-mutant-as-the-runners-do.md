# 2348. The reach selector reads a change, a test and a mutant as the runners do

Status: accepted. 2026-12-20, the Solution Architect, adopted by the Factory Builder; issue 2327, rows 7 to 14. Extends decision 2313.

## Decision

| What | Decided |
|---|---|
| A change with no hunk | A mode, binary or empty file change is named by its `diff --git` header where both names are one and printable; a copy as a move is. It touches no line. An empty name names nothing |
| A removed blank line | Code at no top, as tools/hunks.py reads it |
| Helpers and decorators | An async def carries a change as a def does; a class owns every line of its decorators. tools/reach_run.py's copy of the rule changes with it |
| A mutant's span | The first tuple of five led by its description whose parts written out are its own; else its list's. Only tuples a mutant run leads are read, keyed once by their parts: a match is a lookup per mask |
| A last line | Shown with a newline, and measured so |
| Order | The modules one name binds are read sorted, so the match is the same under every hash seed |

Limits: a header of two names, with no move or copy lines, names neither. A tuple that copies a mutant's written parts, with other names in the rest, may give its span.

## Why

The selector named fewer tests than reach_run runs, a span not the mutant's, or a match that changed between runs. Each of rows 7 and 9 to 14 held on main; row 8 had been fixed by pull request 2343. Row 12's rule was checked on every mutant on main: none of 17,574 moves.

## Boundaries

| Boundary | Check |
|---|---|
| A change with no hunk is named by its header | `tests/test_harness.py::Reach.test_a_change_with_no_hunk_is_read_by_its_header`, `harness/reach.py`; mutant: "the reach selector reads no path from the header of a change with no hunk" |
| A copy with no hunk names both paths | `tests/test_harness.py::Reach.test_a_change_with_no_hunk_is_read_by_its_header`, `harness/reach.py`; mutant: "the reach selector reads no path from a copy with no hunk" |
| A removed blank line touches no line 0 | `tests/test_harness.py::Reach.test_the_test_classes_are_those_tools_reach_run_runs_and_the_lines_those_tools_hunks_reads`, `harness/reach.py`; mutant: "the reach selector reads a removed blank line as code at the top" |
| An async helper carries a change | `tests/test_harness.py::Reach.test_an_async_helper_carries_a_change_as_a_def_does`, `harness/reach.py`; mutant: "the reach selector carries no change through an async helper" |
| reach_run's copy: an async helper carries a change | `tests/test_harness.py::Reach.test_an_async_helper_carries_a_change_as_a_def_does`, `tools/reach_run.py`; mutant: "reach_run carries no change through an async helper" |
| A decorator over many lines is its class's own | `tests/test_harness.py::Reach.test_a_decorator_over_many_lines_is_its_classs_own`, `harness/reach.py`; mutant: "the reach selector gives a class one line for each decorator" |
| reach_run's copy: a decorator over many lines is its class's own | `tests/test_harness.py::Reach.test_a_decorator_over_many_lines_is_its_classs_own`, `tools/reach_run.py`; mutant: "reach_run gives a class one line for each decorator" |
| A mutant spans only a tuple written out as its own | `tests/test_harness.py::Reach.test_a_mutant_spans_only_a_tuple_written_out_as_its_own`, `harness/reach.py`; mutant: "the reach selector takes any tuple led by a mutant's description for its span" |
| A last line with no newline is shown and measured with one | `tests/test_harness.py::Reach.test_a_last_line_with_no_newline_is_shown_and_measured_with_one`, `harness/reach.py`; mutant: "the reach selector shows a last line with no newline as it is" |
| A match is the same whatever the hash seed | `tests/test_harness.py::Reach.test_a_match_is_the_same_whatever_the_hash_seed`, `harness/reach.py`; mutant: "the reach selector matches the modules a name binds in the order of their hashes" |
| An empty name names no path | `tests/test_harness.py::Reach.test_a_change_with_no_hunk_is_read_by_its_header`, `harness/reach.py`; mutant: "the reach selector names an empty path" |
| An unprintable header names no path | `tests/test_harness.py::Reach.test_a_change_with_no_hunk_is_read_by_its_header`, `harness/reach.py`; mutant: "the reach selector names a path from an unprintable header" |
| Tuples under one key give the first | `tests/test_harness.py::Reach.test_a_mutant_spans_only_a_tuple_written_out_as_its_own`, `harness/reach.py`; mutant: "the reach selector takes the latest tuple under one key for a mutant's span" |
| Matches under two masks give the first | `tests/test_harness.py::Reach.test_a_mutant_spans_only_a_tuple_written_out_as_its_own`, `harness/reach.py`; mutant: "the reach selector takes the latest of a mutant's matches for its span" |
| A tuple no mutant run is led by is never evaluated; a match is lookups | `tests/test_harness.py::Reach.test_a_mutant_is_matched_by_lookups_not_by_each_tuple_read`, `harness/reach.py`; mutant: "the reach selector reads every tuple led by a description, though no mutant it runs has it" |
| A tuple with a part no mutant holds, as an int, is never keyed | `tests/test_harness.py::Reach.test_a_mutant_is_matched_by_lookups_not_by_each_tuple_read`, `harness/reach.py`; mutant: "the reach selector keys a tuple by parts no mutant holds, whose hashes may collide" |
