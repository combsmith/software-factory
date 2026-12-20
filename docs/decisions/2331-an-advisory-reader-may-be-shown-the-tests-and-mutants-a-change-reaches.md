# 2331. An advisory reader may be shown the tests and mutants a change reaches

Status: accepted. 2026-12-19, the Solution Architect, issue 2295. Amends decision 0224's row "What it is asked"; extends decision 2313, whose selector it adopts. The flag and its wiring come later.

## Decision

Behind one flag, off by default, an advisory reader is asked a third data part: what of the head the change reaches.

| What | Decided |
|---|---|
| What it is asked | 0224's row, plus, with the flag on, `harness/reach.py`'s `select` with bodies, after the diff. The reader still has no tool |
| Order | The edited test classes, then the classes reaching a change, each whole; then the mutant entries of each changed target, then the checks. No whole file, no record |
| Source and trust | The head folder the read step unpacks, parsed as data, never run (decisions 0138, 0142). The text is `outside`, inside the Run's markers. The selector and the flag are the Release's own (decision 0006) |
| Room | What is left of `prompt_characters` after the instruction, rules, diff and markers. The whole part, drop notices too, fits it, never `too_large`: row 6 of issue 2327, fixed with issue 2318. The flag's wiring waits for that fix's merge |
| Placement | In `harness/`: `tools/reach_run.py` also runs the head's tests, which the Harness never does |
| Spend | `advisory_worst_case_usd` does not move: it already prices the whole `prompt_characters` (decisions 0243, 1881) |
| Measuring | A desk replay on 12 merged heads with advisory Results on record, never a live Run or a held-out case. Flag off is the recorded Result; on, one new read per reader. The Maintainer approves the spend |

Limits: one read per arm is noisy; a large diff leaves little room; the selector copies reach_run's rule, held to it by a test.

## Why

A diff-only reader cannot see a change break a test or a mutant in a file the diff leaves alone. The bake-off of 2026-12-19 overtakes 0224's finding that wider context caught no more: a read that could open files caught such breaks. Read tools stay out, as 0224 rules. Records stay out as too large.

## Boundaries

| Boundary | Check |
|---|---|
| An edited test class leads the tests | `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_a_change_reaches_are_selected_in_a_fixed_order`, `harness/reach.py`; mutant: "an edited test class is named in its file's order, after classes a change reaches" |
| An entry over the room is dropped whole and named | `tests/test_harness.py::Reach.test_an_entry_over_the_room_is_dropped_whole_and_its_file_named`, `harness/reach.py`; mutant: "an entry over the room is kept" |
| The text of what a change reaches is `outside` | `tests/test_harness.py::Reach.test_an_entry_over_the_room_is_dropped_whole_and_its_file_named`, `harness/reach.py`; mutant: "the text of what a change reaches is a Role's" |
| The whole part, drop notices too, fits the room: row 6 of issue 2327, built after issue 2318 | `tests/test_harness.py::Reach.test_what_a_change_reaches_is_told_within_the_room_whatever_its_files_are_named`, `harness/reach.py`; mutant: "a drop notice is not charged to the room" |
