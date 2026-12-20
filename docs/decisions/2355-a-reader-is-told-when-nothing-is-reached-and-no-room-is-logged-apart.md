# 2355. A reader is told when nothing is reached, and no room is logged apart

Status: accepted. 2026-12-20, the Solution Architect, issue 2350, part of issue 2295. Extends decisions 2344 (its counts) and 2331 (the selector's notices).

## Decision

Where nothing in the head reaches the paths a change touches, `harness/reach.py`'s `select` gives one notice, "none was reached", in the room like any other.

| What | Decided |
|---|---|
| The notice | `NONE` in `harness/reach.py`. A change that touches no path counts as nothing reached |
| A search cut short | Its stop or unnamed notices are sent, and never "none was reached". A file past reach's own bounds, not a file of mutants, is told as files not named |
| Nothing told | `select` gives no entry and no notice only where even its notices have no room |
| The counts | `harness/advise.py` logs `left_out=none_reached` where the notice alone is sent; else as decision 2344 |

Limits: with `advisory_reach` off nothing changes, as decision 2344's flag test holds. The log cannot tell an empty diff from one whose paths nothing reaches. A file of mutants a fault leaves unread is told as files beside its mutants notice: telling more is safe.

## Why

The selector gave nothing in two cases: no room, and nothing reached. The step logged both as `no_room`, and no reader was told that nothing was reached when that was true. The selector sizes every notice, so it sizes this one too; a reason code beside its two lists, or a text built by the step, would split that sizing across two modules and two units.

## Boundaries

| Boundary | Check |
|---|---|
| Nothing reached is sent within the room | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "a change whose paths nothing reaches is told as no room" |
| A change that touches no path is told nothing reached | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "a change that touches no path is told as no room" |
| No room tells nothing | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "the notice that none was reached is told past the room" |
| A search cut short has no "none was reached" | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "a search stopped is told as nothing reached" |
| A file past reach's bounds is told | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "a file read past reach's bounds is left untold" |
| A file refused past its bytes is told | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "a file refused past its bytes is left untold" |
| A file refused past its tokens is told | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "a file refused past its tokens is left untold" |
| Every refusal but no Python is told | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "only reach's old three bounds are told" |
| A file of another encoding is told | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "a file of another encoding is left untold" |
| A cut is told whatever file is walked last | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "a cut is forgotten at the next file" |
| A file a fault leaves unread is told | `harness/reach.py`, `tests/test_harness.py::Reach.test_nothing_reached_is_told_within_the_room_and_a_select_that_tells_nothing_had_no_room`; mutant: "a file unread by a fault is left untold" |
| Nothing reached is logged as `none_reached` | `harness/advise.py`, `tests/test_advise.py::Advise.test_where_nothing_is_reached_each_reader_is_told_so_within_the_room`; mutant: "nothing reached is logged as a part sent" |
| A search cut short is logged as a part sent | `harness/advise.py`, `tests/test_advise.py::Advise.test_where_nothing_is_reached_each_reader_is_told_so_within_the_room`; mutant: "a search stopped is logged as nothing reached" |
