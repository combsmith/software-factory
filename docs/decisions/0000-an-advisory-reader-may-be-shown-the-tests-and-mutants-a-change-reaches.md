# 0000. An advisory reader may be shown the tests and mutants a change reaches

Status: accepted. 2026-12-19, the Solution Architect, issue 2295, part 1 of 3. Amends decision 0224's row "What it is asked"; extends decision 2313. The flag and its wiring come in part 2.

## Decision

Behind one flag, off by default, an advisory reader is asked a third data part: what of the head the change reaches.

| What | Decided |
|---|---|
| What it is asked | 0224's row, plus, with the flag on, `harness/reach.py`'s `select` with bodies, after the diff. The reader still has no tool |
| Order | The edited test classes, then the classes reaching a change, each whole; then the mutant entries of each changed target, then the checks naming a changed path. No whole file and no record |
| Source and trust | The head folder the read step unpacks, parsed as data and never run (decisions 0138, 0142). The text is `outside`, inside the Run's own markers. The selector and the flag are the Factory's (decision 0023) |
| Room | Only what is left of the reader's `prompt_characters` after the rules and the diff. An entry that does not fit is dropped whole and named. It never causes `too_large` |
| Placement | In `harness/`, not `tools/reach_run.py` imported: reach_run also runs the head's tests, which the Harness never does |
| Spend | `advisory_worst_case_usd` does not move: it already prices the whole `prompt_characters` (decisions 0243, 1881). Only real spend rises, and the day's ceiling counts it |
| Measuring | Replayed at the desk, as 0224's "The switch" asks, never on live Runs or held-out heads: 12 merged heads with advisory Results on record. Flag off is the recorded Result; flag on is one new read per reader. The Maintainer approves the spend |

Limits: one read per arm is noisy; a large diff leaves little or no room; the selector copies reach_run's rule, held to it by a test.

## Why

A diff-only reader cannot see a change break a test or a mutant in a file the diff leaves alone. In the bake-off of 2026-12-19, a read that could open files caught several such breaks. Read tools were rejected, as 0224 keeps the readers tool-free. Records are left out as too large: 0224 alone is about 50KB.

## Boundaries

| Boundary | Check |
|---|---|
| An edited test class leads the tests | `tests/test_harness.py::Reach.test_the_tests_mutants_and_checks_a_change_reaches_are_selected_in_a_fixed_order`, `harness/reach.py`; mutant: "an edited test class is named in its file's order, after classes a change reaches" |
| An entry over the room is dropped whole and named | `tests/test_harness.py::Reach.test_an_entry_over_the_room_is_dropped_whole_and_its_file_named`, `harness/reach.py`; mutant: "an entry over the room is kept" |
| The text of what a change reaches is `outside` | `tests/test_harness.py::Reach.test_an_entry_over_the_room_is_dropped_whole_and_its_file_named`, `harness/reach.py`; mutant: "the text of what a change reaches is a Role's" |
