# 2344. The reach flag adds a third part within the least reader's cap

Status: accepted. 2026-12-20, the Solution Architect, issue 2295, part 2. Extends decision 2331: its flag, its room and its counts, and amends its Room row. The flag stays off until the desk replay is measured.

## Decision

With `advisory_reach` true in `config/harness.json`, `harness/advise.py` gives each advisory reader a third data part after the diff.

| What | Decided |
|---|---|
| The flag | A boolean, held by `schemas/harness.schema.json`; absent or any other value adds nothing. The committed file holds false |
| The part | `harness/reach.py`'s `select` with bodies, between the Run's code markers: kept entries, then drop notices |
| The room | The least valid `prompt_characters`, less the UTF-8 bytes of the two parts and the markers. One prompt serves every reader. Where the part overflows it, the selector is asked once more, less its notices' bytes; never a third time |
| Left out whole | No room asks no selector. Still over the cap, a missing head, or a fault in the selector or its text: the two parts alone. No reader loses its read |
| The counts | One stderr line for a Run whose prompt is built, with the flag on: `harness.advise: reach bytes= kept= dropped= left_out=`, as decision 2320's line. Nothing else reads it |
| The instruction | `roles/pr-review/advisory-reader.md` names the third part and, where it is given, a broken test or mutant as a finding |

Limits: one small cap starves the part for every reader; the part is left out whole, never trimmed; no check holds that a Run's log is kept; the selector opens the head by its path, not the held folder, so the flag stays off until issue 2345 lands.

## Why

One prompt keeps a Run to one select, or two; the caps are equal today. The selector fits its notices in the room (issue 2327, row 6), in the Task's units; reserving their worst case would starve the part, as paths are unbounded. The second ask and the guard hold "never `too_large`" in this step, whatever the selector gives. The Controller should not read the counts, so they stay out of `advice-cost/1`.

## Boundaries

| Boundary | Check |
|---|---|
| The part is added only where the flag is true | `harness/advise.py`, `tests/test_advise.py::Advise.test_with_the_reach_flag_on_each_reader_is_shown_what_the_change_reaches_after_the_diff`; mutant: "a reach flag that is no boolean adds the third part" |
| The room is the least reader's cap | `harness/advise.py`, `tests/test_advise.py::Advise.test_with_the_reach_flag_on_each_reader_is_shown_what_the_change_reaches_after_the_diff`; mutant: "the third part's room is the largest reader's cap" |
| The counts are of UTF-8 bytes | `harness/advise.py`, `tests/test_advise.py::Advise.test_with_the_reach_flag_on_each_reader_is_shown_what_the_change_reaches_after_the_diff`; mutant: "the bytes the third part adds are counted as characters" |
| No room asks no selector | `harness/advise.py`, `tests/test_advise.py::Advise.test_the_third_part_is_left_out_whole_where_it_has_no_room_overflows_or_its_head_cannot_be_read`; mutant: "the selector is asked with no room left" |
| A part over the least cap is left out | `harness/advise.py`, `tests/test_advise.py::Advise.test_the_third_part_is_left_out_whole_where_it_has_no_room_overflows_or_its_head_cannot_be_read`; mutant: "a third part over the least cap is sent" |
| A fault in the selector leaves each reader asked | `harness/advise.py`, `tests/test_advise.py::Advise.test_the_third_part_is_left_out_whole_where_it_has_no_room_overflows_or_its_head_cannot_be_read`; mutant: "a head the selector cannot read leaves no reader asked" |
| Notices over the room ask the selector once more, less their bytes | `harness/advise.py`, `tests/test_advise.py::Advise.test_where_the_notices_overflow_the_room_the_selector_is_asked_once_more_less_their_bytes`; mutant: "the second pass is given the same room" |
