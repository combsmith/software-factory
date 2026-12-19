# 0000. A selector names the tests and mutants of the head a change reaches

Status: accepted. 2026-12-19, the Solution Architect, issue 2310, "pr-review: the Role barely explores the head it reviews", and part 1 of issue 2295, "harness: show the advisory readers the tests a diff reaches, behind a flag". Extends decisions 0138 and 0110. The selector has no caller yet; its switch, under decision 0185, comes with the next part.

## Decision

`harness/reach.py` names what of the head a change reaches, for a reader to read beside the diff.

| What | Decided |
|---|---|
| Selected | Test classes that name a changed path or name, or that a touched target's mutants name; then the mutant entries of each touched target; then the checks naming a changed path. A fixed order |
| Two forms | Pointers for the review, which reads them with its read tools: path, line span, kind and what matched. Bodies for the advisory readers, behind a flag still to come |
| Read | Parsed and never imported or run (decision 0138); each file by its name, through no link, under the head |
| Label | The Task's text `reach:<content id>`, trust class `outside`, as the diff is (decision 0110) |
| Room | Only the room left of the prompt; an entry that does not fit is dropped whole and named, never a cause of `too_large` |

Limits:
- A name is matched as text, so a test reading another module's name of the same spelling is selected only if it imports the changed module.
- A mutant whose target or tests are built by code, not data, is not found.
- A path git quotes is left out.
- The names of dropped entries are carried beyond the room, as the Task's `omitted` is.

## Why

The review takes 3 to 9 turns and barely reads the head beyond the diff, so it can miss a test or a mutant the change breaks. The advisory readers, diff-only, missed such breaks in the 12-19 bake-off. Words alone were rejected: the list is what makes the read load-bearing. Bodies for the review were rejected: it has the read tools.

## Boundaries

| Boundary | Check |
|---|---|
| A touched target's mutant entries are selected | `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_naming_a_changed_path_or_name_are_selected_in_a_fixed_order`, `harness/reach.py`; mutant: "a mutant entry of a touched target is not selected" |
| A test class reading a changed name is selected only where its module imports the changed one | `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_naming_a_changed_path_or_name_are_selected_in_a_fixed_order`, `harness/reach.py`; mutant: "a test class reading a changed name of a module it does not import is selected" |
| The entries are named in a fixed order | `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_naming_a_changed_path_or_name_are_selected_in_a_fixed_order`, `harness/reach.py`; mutant: "the entries are named in the order they were found" |
| A removed line touches the head's line it falls before | `tests/test_harness.py::Reach.test_a_diff_is_read_for_each_path_it_changes_and_the_heads_lines_it_touches`, `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_naming_a_changed_path_or_name_are_selected_in_a_fixed_order`, `harness/reach.py`; mutant: "a removed line touches nothing" |
| A link, or a name stepping out of the head, is never read | `tests/test_harness.py::Reach.test_a_link_or_a_file_outside_the_head_is_never_read`, `harness/reach.py`; mutant: "a link in the head is followed" |
| An entry over the room is dropped whole | `tests/test_harness.py::Reach.test_an_entry_over_the_room_is_dropped_whole_and_named`, `harness/reach.py`; mutant: "an entry over the room is kept" |
| A dropped entry is named | `tests/test_harness.py::Reach.test_an_entry_over_the_room_is_dropped_whole_and_named`, `harness/reach.py`; mutant: "a dropped entry is not named" |
| The text of what a change reaches is `outside` | `tests/test_harness.py::Reach.test_an_entry_over_the_room_is_dropped_whole_and_named`, `harness/reach.py`; mutant: "the text of what a change reaches is a Role's" |
| A file is read and built only within its bounds | `tests/test_harness.py::Reach.test_a_file_is_read_only_within_its_bounds`, `harness/reach.py`; mutant: "what a file of mutants builds is unbounded" |
