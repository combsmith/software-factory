# 2313. A selector names the tests and mutants of the head a change reaches

Status: accepted. 2026-12-19, the Solution Architect, issue 2310 and issue 2295, part 1. Extends decisions 0138, 0110 and 1756. The selector has no caller yet; its switch comes with the next part.

## Decision

`harness/reach.py` names what of the head a change reaches, for reading beside the diff.

| What | Decided |
|---|---|
| Tests | The classes tools/reach_run.py runs first or reaches: its rule copied, as decision 1756 copies; held to it by a test |
| Mutants and checks | Each changed target's mutant entries, read by tools/check_decisions.py's `data`, as the runner reads them; each check's statements naming a changed path |
| Lines | The diff's touched lines are those tools/hunks.py finds in the same change as `-U0`, held so by a test; hunks.py is not called on the Task's diff, which carries context |
| Two forms | Pointers for the review, which has read tools; bodies for the advisory readers, behind a flag to come |
| Read | Parsed once, never imported or run (decision 0138); each file by its plain name through no link, within harness/structure.py's bounds, CHAIN among them, charged to one budget |
| Label | `reach:<content id>`, trust class `outside`, as the diff is (decision 0110) |
| Room | Only the room left; an entry that does not fit is dropped whole, never a cause of `too_large`. Their files are named past it, with kind, span and count, at most 20 of a kind, then counted |

Limits:
- A class unittest does not run as a case may be named too, as may a subclass's base; reach_run's narrowing of both is not copied. An edit inside such a class names it and its users, not its module whole.
- A mutant entry not written out spans its whole list.
- A path git quotes is left out.

## Why

The review barely reads the head beyond the diff, missing tests or mutants the change breaks. Reach_run is not imported: it runs tests and reads git, and is no lens input of the review (decision 0046). One rule for the mutant files, as decision 2243 asks: two readers drift.

## Boundaries

| Boundary | Check |
|---|---|
| A changed target's mutant entries are selected | `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_a_change_reaches_are_selected_in_a_fixed_order`, `harness/reach.py`; mutant: "a mutant entry of a changed target is not selected" |
| A test class importing a changed module at a remove is selected, as reach_run selects it | `tests/test_harness.py::Reach.test_the_test_classes_are_those_tools_reach_run_runs_and_the_lines_those_tools_hunks_reads`, `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_a_change_reaches_are_selected_in_a_fixed_order`, `harness/reach.py`; mutant: "a test module importing a changed module at a remove is not reached" |
| The lines touched are those hunks.py reads | `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_a_change_reaches_are_selected_in_a_fixed_order`, `tests/test_harness.py::Reach.test_the_test_classes_are_those_tools_reach_run_runs_and_the_lines_those_tools_hunks_reads`, `tests/test_harness.py::Reach.test_a_diff_is_read_for_each_path_it_changes_and_the_heads_lines_it_touches`, `harness/reach.py`; mutant: "a run that only removes touches no line" |
| A removed definition or a deleted file selects by its path, as any change does | `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_a_change_reaches_are_selected_in_a_fixed_order`, `tests/test_harness.py::Reach.test_a_diff_is_read_for_each_path_it_changes_and_the_heads_lines_it_touches`, `harness/reach.py`; mutant: "a deleted file is no changed path" |
| The entries are named in a fixed order | `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_a_change_reaches_are_selected_in_a_fixed_order`, `harness/reach.py`; mutant: "the entries are named in the order they were found" |
| A link, a name stepping out of the head, or no regular file is never read | `tests/test_harness.py::Reach.test_a_link_or_a_file_outside_the_head_is_never_read`, `harness/reach.py`; mutant: "a link in the head is followed" |
| An entry over the room is dropped whole | `tests/test_harness.py::Reach.test_an_entry_over_the_room_is_dropped_whole_and_its_file_named`, `harness/reach.py`; mutant: "an entry over the room is kept" |
| The files dropped are named at most 20 of a kind | `tests/test_harness.py::Reach.test_an_entry_over_the_room_is_dropped_whole_and_its_file_named`, `harness/reach.py`; mutant: "each dropped file is named past GROUPS" |
| The text of what a change reaches is `outside` | `tests/test_harness.py::Reach.test_an_entry_over_the_room_is_dropped_whole_and_its_file_named`, `harness/reach.py`; mutant: "the text of what a change reaches is a Role's" |
| The tokens and bytes read are charged to one budget | `tests/test_harness.py::Reach.test_a_file_is_read_only_within_its_bounds`, `harness/reach.py`; mutant: "the tokens parsed are not charged to the head" |
| A file refused past the bytes left is charged what was read of it | `tests/test_harness.py::Reach.test_a_file_refused_past_the_bytes_left_is_charged_what_was_read_of_it`, `harness/reach.py`; mutant: "a refused read is not charged" |
| The head itself is opened through no link | `tests/test_harness.py::Reach.test_a_link_or_a_file_outside_the_head_is_never_read`, `harness/reach.py`; mutant: "the head itself is read through a link" |
| Entries sharing a span are measured from its lines once | `tests/test_harness.py::Reach.test_entries_sharing_a_span_are_measured_from_its_lines_once`, `harness/reach.py`; mutant: "every entry's body is made to be measured" |
| Strings name the changed paths as before, within MATCHES steps; past them, the matching is told stopped | `tests/test_harness.py::Reach.test_strings_are_matched_to_the_changed_paths_as_before_within_a_bound_of_steps`, `harness/reach.py`; mutant: "the steps of matching are never counted" |
| The names a test class may use are gathered once a module | `tests/test_harness.py::Reach.test_the_names_a_test_class_may_use_are_gathered_once_a_module`, `harness/reach.py`; mutant: "the names a class may use are gathered for each class" |
| A definition binding many names is carried once | `tests/test_harness.py::Reach.test_a_definition_binding_many_names_is_carried_once`, `harness/reach.py`; mutant: "a definition is carried again for each name it binds" |
| A file of mutants the runner refuses names none, and its bytes read as data are charged | `tests/test_harness.py::Reach.test_a_file_of_mutants_is_read_from_its_bytes_as_the_runner_reads_it`, `harness/reach.py`; mutant: "a file the runner refuses whole names entries" |
| While any file of mutants or common.py is refused, or a link to a file there, none is named, as the runner; a folder or link to none hides none | `tests/test_harness.py::Reach.test_a_file_of_mutants_is_read_from_its_bytes_as_the_runner_reads_it`, `harness/reach.py`; mutant: "a file of mutants refused leaves the others read" |
| Files of mutants left unread by reach's own bounds alone are told in any order, "too deep" or "too long a number" too, which the runner may read | `tests/test_harness.py::Reach.test_a_file_of_mutants_is_read_from_its_bytes_as_the_runner_reads_it`, `harness/reach.py`; mutant: "a file the runner refuses after one past reach's bound is told as a head bound" |
| The files dropped are told within the room, narrowing the Room row's "named past it" (only the room left): counted by kind, else not told | `tests/test_harness.py::Reach.test_what_a_change_reaches_is_told_within_the_room_whatever_its_files_are_named`, `harness/reach.py`; mutant: "a drop notice is not charged to the room" |
| A kept entry is never given up for a file's name; names yield to counts first | `tests/test_harness.py::Reach.test_what_a_change_reaches_is_told_within_the_room_whatever_its_files_are_named`, `harness/reach.py`; mutant: "a kept entry is given up for a file's name" |
| A star import of a package carries a change through the module that makes it, as reach_run carries it | `tests/test_harness.py::Reach.test_a_star_import_of_a_package_carries_a_change_through_the_module_that_makes_it`, `harness/reach.py`; mutant: "the reach selector carries no change through a star import of a package above it" |
