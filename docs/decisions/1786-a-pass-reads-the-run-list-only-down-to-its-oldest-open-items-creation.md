# 1786. A pass reads the run list only down to its oldest open item's creation

Status: accepted. 2026-12-08, the Solution Architect ruled; issue 1742. Amends the "What bounds it" row of decision 1741.

## Decision

| What | Decided |
|---|---|
| The floor | The earlier of the oldest creation among the open pull requests and issues the pass listed, and now less `BEHIND`, 35 days. Derived each pass, never stored. |
| Reopened | A reopened item is listed again, so its creation pulls the floor back. |
| The stop | The walk ends at the first page holding a run created before the floor; rows before it are dropped, rows in its second kept. |
| Whole at a floor | The slices' page rules hold, and the ids kept plus the count of runs created before the floor equal the first count. |
| No floor | A creation that is no time, or an issue list read short, hands no floor: the whole list is read, as 1741 reads it. |
| Fail closed | The count below unanswered or no whole number, the sum off, or `SLICES` slices above the floor: not whole, and every Run defers. |
| What bounds it | The runs created since the floor, not the list's age. |

`adapters/records.py::_list` and `records.floor` hold the exact form; `controller/__main__.py` hands the floor.

Limits: the count below asks `created=<F`, which waits on 1741's owed trial. The one-item reads in `harness/` still read the whole list until part 2. `controller/feed.py`'s reach stops at the floor.

## Why

Every pass reads every Role run ever dispatched, so its reads grow without bound and pass 9,991 runs within months. A Run cannot predate its item, so every run older than the oldest open item is on a closed one, and the Kernel's per-item rules never read it. `BEHIND` keeps the cross-item windows: capacity, the automatic pause, reconciliation and active Runs, each shorter. A window by Run time or pass record was rejected: a reopened item would lose its Runs.

## Boundaries

| Boundary | Check |
|---|---|
| A floor below the list reads it as 1741 does, no count asked | `tests/test_adapters.py::Records.test_a_floor_below_the_list_reads_it_as_without_one_and_asks_no_count_below_it`, `adapters/records.py`; mutant: "a floor is crossed by every page" |
| A run in the floor's second kept, one a second before dropped | `tests/test_adapters.py::Records.test_a_run_made_in_the_floors_second_is_kept_and_one_a_second_before_is_dropped`, `adapters/records.py`; mutant: "a run made in the floor's second is dropped" |
| The walk ends at the page crossing the floor, in the first slice or a later one | `tests/test_adapters.py::Records.test_the_walk_ends_at_the_page_that_crosses_the_floor_in_the_first_slice_or_a_later_one`, `adapters/records.py`; mutant: "the walk reads on past the page crossing the floor" |
| Kept plus counted below off the first count is not whole | `tests/test_adapters.py::Records.test_runs_kept_above_the_floor_and_counted_below_it_off_the_first_count_are_not_whole`, `adapters/records.py`; mutant: "the count below the floor is not held to the first count" |
| The count below unanswered or no whole number is not whole | `tests/test_adapters.py::Records.test_a_count_below_the_floor_unanswered_or_no_whole_number_is_not_whole`, `adapters/records.py`; mutant: "a count below the floor unanswered is none" |
| Ten slices above the floor are not whole | `tests/test_adapters.py::Records.test_ten_slices_above_the_floor_are_not_whole`, `tests/test_adapters.py::Records.test_the_tenth_slice_is_read_and_no_eleventh`, `adapters/records.py`; mutant: "what the tenth slice leaves is whole" |
| The floor is the oldest creation, or now less `BEHIND` | `tests/test_controller.py::Floor.test_the_floor_is_the_oldest_creation_or_now_less_behind`, `adapters/records.py`; mutant: "the floor is the newest creation" |
| A creation that is no time hands no floor | `tests/test_controller.py::Floor.test_a_creation_or_a_now_that_is_no_time_gives_no_floor`, `adapters/records.py`; mutant: "a creation that is no time gives a floor" |
| The open issues' creations, a reopened one's too, move the floor | `tests/test_controller.py::Entry.test_the_floor_is_the_oldest_listed_creation_issues_included`, `controller/__main__.py`; mutant: "the open issues' creations do not move the floor" |
| An issue list read short hands no floor | `tests/test_controller.py::Entry.test_a_creation_that_is_no_time_or_an_issue_list_read_short_hands_no_floor`, `controller/__main__.py`; mutant: "an issue list read short still gives a floor" |
| No configured window over Runs reaches past `BEHIND` | `tests/test_controller.py::Floor.test_no_configured_window_over_runs_reaches_past_behind`, `adapters/records.py`; mutant: "the floor stands a day behind now" |
