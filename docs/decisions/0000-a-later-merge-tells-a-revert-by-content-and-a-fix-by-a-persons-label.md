# 0000. A later merge tells a revert by content and a fix by a person's label

Status: accepted. 2026-12-23, the Solution Architect; issue 1675, part 3 of 4. Extends decisions 1994 and 1997, which stand as they are.

## Decision

| What | Decided |
|---|---|
| Answers | Each later merge carries reverted, reached, at, issue and defect. The three answers each have a flag in `complete`; under a false flag an answer is None, never told absent. |
| Which merges | Merges to M's base within 60 days after M, read once that window has closed, at most 3000; past the bound every flag is false. Merges out of order, named twice or on another base are refused. |
| Chain | Each merge's parent is the one before it, M first. A break leaves the lines and the fix untold, not the revert. |
| Revert | Asked only where a merge's counts are M's swapped, and M's listed counts match its diff. Told by content: the same files, each side the other's lines in order. A binary file of M's leaves it None. |
| Lines | M's added lines and each Finding's are mapped through each merge. A line removed, replaced or with a line put beside it is reached; one only moved is not. A rename or binary diff of a tracked file leaves them untold. |
| Fix | A merge that reached M's lines and is no revert, closing an issue of the repo created after M whose defect label stands by its latest event, a removal first in a second, put by a User who can write, no App acting. |
| Not whole | References naming a next page or counting other than they list, or another repo's issue or a cut timeline before the fix, leave it None. A wrong shape is `Unanswered` (decision 1994). |

`adapters/later.py` holds the exact form. Limits: the bound, the defect label's name and the date it is kept from are the Maintainer's to set, by the story that wires the later line; with no label, no fix is measured. Issue 1675 closes with part 4, which adds the port's fixture of trial P-86 and its replay test.

## Why

Design section 8.7 asks of each merge whether a later one reverted it, changed its lines or fixed it forward. An author writes every message, title and comment, so none is read: content, place and a person's label are facts no author can claim. The counts keep diffs read to the merges that could be reverts. Only the chain makes a line mapped through the merges M's own; a push to the base between them moves lines that no merge's diff shows.

## Boundaries

| Boundary | Check |
|---|---|
| A revert is told by content, where its counts are swapped | `tests/test_later.py::Later.test_a_revert_is_told_by_content_where_its_counts_are_swapped`, `adapters/later.py`; mutant: "a revert is told by its counts alone" |
| The inverse holds each side to the other's, in order | `tests/test_later.py::Later.test_the_inverse_is_of_the_same_files_each_side_the_others_as_sequences`, `adapters/later.py`; mutant: "the inverse compares added with added" |
| A created file is reverted by its deletion | `tests/test_later.py::Later.test_a_created_file_is_reverted_by_its_deletion`, `adapters/later.py`; mutant: "a created file is left out of the inverse" |
| A merge of other counts is asked no revert | `tests/test_later.py::Later.test_a_merge_of_other_counts_is_never_a_revert_and_its_diff_is_read_for_its_lines_alone`, `adapters/later.py`; mutant: "a revert is asked whatever its counts" |
| A revert never read is None under a false flag | `tests/test_later.py::Later.test_a_revert_whose_diff_never_can_be_read_is_none_under_a_false_flag`, `adapters/later.py`; mutant: "a None answer leaves its flag true" |
| A chain break leaves the lines and the fix untold | `tests/test_later.py::Later.test_a_chain_break_leaves_the_lines_and_the_fix_untold_but_not_the_revert`, `adapters/later.py`; mutant: "a chain break is mapped through" |
| A merge at the window's end is read, the window once closed | `tests/test_later.py::Later.test_a_later_merge_is_read_to_the_windows_end_and_the_window_once_it_closed`, `adapters/later.py`; mutant: "a merge past the window is read" |
| More merges than the bound are not whole | `tests/test_later.py::Later.test_more_merges_than_the_bound_are_not_whole`, `adapters/later.py`; mutant: "one more merge than the bound is read" |
| A line is reached by a change at it or beside it, never by a move | `tests/test_later.py::Later.test_a_line_is_reached_by_a_change_at_it_or_beside_it_never_by_a_move`, `adapters/later.py`; mutant: "a line only moved is reached" |
| An issue created as M merged is no fix | `tests/test_later.py::Later.test_an_issue_made_as_m_merged_is_no_fix`, `adapters/later.py`; mutant: "an issue as old as the merge is a fix" |
| A label an App or a reader put is no person's | `tests/test_later.py::Later.test_a_label_an_app_or_a_reader_placed_is_no_persons`, `adapters/later.py`; mutant: "a labeller below write counts" |
| A cut timeline or references not whole leave the fix None | `tests/test_later.py::Later.test_a_cut_timeline_or_references_not_whole_leave_the_fix_untold`, `adapters/later.py`; mutant: "a cut timeline reads as no label" |
