# 2474. A later merge tells a revert by content and a fix by a person's label

Status: accepted. 2026-12-23, the Solution Architect; issue 1675, part 3 of 4. Extends decisions 1994 and 1997, which stand as they are.

## Decision

| What | Decided |
|---|---|
| Answers | Reverted, reached and defect each have a flag, saying what `by` leaves out; an entry's answer is its own. `lines` is None where M's file is unplaced. |
| Merges | To M's base, within 60 days, read once that window closed; at most 3000, past which no flag holds. M's own second counts only by the chain; M again, disorder or a repeat is refused. |
| Chain | Each merge's parent is the one before, M's first; a break leaves lines and fix untold. |
| Revert | Asked only where counts are M's swapped and M's are its diff's, else None; by content, each side the other's lines in order. An M binary or without lines: None. |
| Lines | M's added lines and each Finding's, mapped through each merge, are reached where removed or beside an insertion alone; a replacement reaches no neighbour. A rename or binary diff leaves them untold. |
| Fix | A merge told no revert, at M's lines, closing an issue of the repo made after M whose defect label a writing User, no App, put last in timeline order; another repo's is passed over, without case. |
| Not whole | Lists past one page, an issue named twice, a cut timeline, or a label last unlabeled or out of time order leave the fix None; a wrong shape is `Unanswered` (decision 1994). |

Limits: the bound, the label and its date are the Maintainer's; no label, no fix. A reference the token never reads may skip its date (untrialled). An App's relabel is no person's; an inverse elsewhere is a revert; an unrelated later defect issue an author names, at M's lines, counts a fix.

## Why

A closing reference, from the author's keyword or a hand link, is trusted only with place and a person's label; no message or title is read.

## Boundaries

| Boundary | Check |
|---|---|
| A revert is told by content, where its counts are swapped | `tests/test_later.py::Later.test_a_revert_is_told_by_content_of_swapped_counts`, `adapters/later.py`; mutant: "a revert is told by its counts alone" |
| M's counts not its diff's tell no revert and measure no fix | `tests/test_later.py::Later.test_ms_counts_off_its_diff_tell_no_revert_nor_fix`, `adapters/later.py`; mutant: "M's counts not its diff's still tell no revert" |
| An M binary or without lines tells no revert, and so no fix | `tests/test_later.py::Later.test_a_binary_or_lineless_m_tells_no_revert_nor_fix`, `adapters/later.py`; mutant: "a fix is asked while the revert is untold" |
| A revert never read is None under a false flag | `tests/test_later.py::Later.test_a_revert_never_read_is_none_under_a_false_flag`, `adapters/later.py`; mutant: "a None answer leaves its flag true" |
| A chain break leaves the lines and the fix untold | `tests/test_later.py::Later.test_a_chain_break_leaves_lines_and_fix_untold`, `adapters/later.py`; mutant: "a chain break is mapped through" |
| One of M's own second is later only by the chain | `tests/test_later.py::Later.test_merges_out_of_order_twice_or_off_base_are_refused`, `adapters/later.py`; mutant: "a merge of M's own second off the chain is read" |
| More merges than the bound are not whole | `tests/test_later.py::Later.test_more_merges_than_the_bound_are_not_whole`, `adapters/later.py`; mutant: "one more merge than the bound is read" |
| A replacement reaches no neighbour; an insertion reaches both | `tests/test_later.py::Later.test_a_line_is_reached_at_or_beside_never_by_a_move`, `adapters/later.py`; mutant: "a replacement reaches its neighbours" |
| Another repo's issue is passed over, names compared without case | `tests/test_later.py::Later.test_another_repo_or_label_is_passed_over`, `adapters/later.py`; mutant: "another repo's issue is read" |
| A label an App or a reader put is no person's | `tests/test_later.py::Later.test_a_label_an_app_or_a_reader_placed_is_no_persons`, `adapters/later.py`; mutant: "a labeller below write counts" |
| The carried label is put at its last event, in time order | `tests/test_later.py::Later.test_the_label_is_put_at_its_last_event_in_order`, `adapters/later.py`; mutant: "events out of time order are read" |
| A cut timeline, or references or labels not whole, leave the fix None | `tests/test_later.py::Later.test_lists_not_whole_leave_the_fix_untold`, `adapters/later.py`; mutant: "an issue named twice is whole" |
| Past the bound, the merges within it are still mapped and measured | `tests/test_later.py::Later.test_merges_within_the_bound_are_mapped_and_measured_past_it`, `adapters/later.py`; mutant: "past the bound no merge within it is mapped" |
| A person's label is told after a fix left untold; the flag stays false | `tests/test_later.py::Later.test_a_persons_label_is_told_after_a_fix_left_untold`, `adapters/later.py`; mutant: "a fix told after one left untold makes the flag whole" |
| A file with no lines left passes a later diff that cannot place it | `tests/test_later.py::Later.test_a_file_with_no_lines_left_is_passed_where_a_later_diff_cannot_place_it`, `adapters/later.py`; mutant: "a file with no lines left must be placed" |
| A 200 answer with errors or of the wrong shape is unanswered, with no status | `tests/test_later.py::Later.test_a_reference_of_a_wrong_shape_is_unanswered`, `adapters/later.py`; mutant: "a 200 that is no answer keeps its status" |
