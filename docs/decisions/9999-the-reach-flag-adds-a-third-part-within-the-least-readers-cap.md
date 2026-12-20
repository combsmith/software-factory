# 9999. The reach flag adds a third part within the least reader's cap

Status: accepted. 2026-12-20, the Solution Architect, issue 2295, part 2. Extends decision 2331: its flag, its room and its counts. The flag stays off until the desk replay is measured.

## Decision

With `advisory_reach` true in `config/harness.json`, `harness/advise.py` gives each advisory reader a third data part after the diff.

| What | Decided |
|---|---|
| The flag | A boolean beside `advisory`, held by `schemas/harness.schema.json`; absent, false or any other value adds nothing. The committed file holds false |
| The part | `harness/reach.py`'s `select` with bodies, inside the Run's code markers, kept entries then drop notices |
| The room | The least valid `prompt_characters` among the readers, less the UTF-8 bytes of the two parts and the third part's markers. One prompt serves every reader |
| Left out whole | No room: the selector is not asked. Over the least cap, a missing head, or a fault in the selector: the two parts alone, as decision 0224 gives them. It never costs a reader its read |
| The counts | One stderr line a Run, with the flag on: `harness.advise: reach bytes= kept= dropped= left_out=`, in counts and one code, as decision 2320's line. No Decision, Result or the Controller reads it |
| The instruction | `roles/pr-review/advisory-reader.md` names the third part, and a broken test or mutant as a finding on the changed file |

Limits: one small cap starves the part for every reader; the guard leaves the part out whole rather than trimming it; no check holds that a Run's log is kept.

## Why

Decision 2331 left the flag, the room and the counts to this part. One prompt keeps one select a Run; per-reader prompts would cost a select each, for caps that are equal today. The guard holds "never `too_large`" in the advise step, whatever the selector's notices add. The Controller should not read the counts, so they stay out of `advice-cost/1`.

## Boundaries

| Boundary | Check |
|---|---|
| The part is added only where the flag is true | `harness/advise.py`, `tests/test_advise.py::Advise.test_with_the_reach_flag_on_each_reader_is_shown_what_the_change_reaches_after_the_diff`; mutant: "a reach flag that is no boolean adds the third part" |
| The room is the least reader's cap | `harness/advise.py`, `tests/test_advise.py::Advise.test_with_the_reach_flag_on_each_reader_is_shown_what_the_change_reaches_after_the_diff`; mutant: "the third part's room is the largest reader's cap" |
| The counts are of UTF-8 bytes | `harness/advise.py`, `tests/test_advise.py::Advise.test_with_the_reach_flag_on_each_reader_is_shown_what_the_change_reaches_after_the_diff`; mutant: "the bytes the third part adds are counted as characters" |
| No room asks no selector | `harness/advise.py`, `tests/test_advise.py::Advise.test_the_third_part_is_left_out_whole_where_it_has_no_room_overflows_or_its_head_cannot_be_read`; mutant: "the selector is asked with no room left" |
| A part over the least cap is left out | `harness/advise.py`, `tests/test_advise.py::Advise.test_the_third_part_is_left_out_whole_where_it_has_no_room_overflows_or_its_head_cannot_be_read`; mutant: "a third part over the least cap is sent" |
| A fault in the selector leaves each reader asked | `harness/advise.py`, `tests/test_advise.py::Advise.test_the_third_part_is_left_out_whole_where_it_has_no_room_overflows_or_its_head_cannot_be_read`; mutant: "a head the selector cannot read leaves no reader asked" |
