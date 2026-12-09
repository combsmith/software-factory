# 1786. A pass reads the run list only down to its oldest open item's creation

Status: accepted. 2026-12-08, the Solution Architect ruled; issue 1742. Amends the "What bounds it" row of decision 1741.

## Decision

| What | Decided |
|---|---|
| The floor | The earlier of the oldest listed open item's creation, and now less `BEHIND`, 45 days, not SA-1742's 35. Derived each pass, never stored. |
| Reopened | A reopened item, listed again, pulls the floor back. |
| The stop | The walk ends at the first page holding a run below the floor, dropping those below. |
| Whole at a floor | The page rules hold and kept ids plus the count below equal the first count. |
| No floor | A creation not a time, or an issue list read short: the whole list, as 1741 does. |
| Fail closed | The count below unanswered or no whole number, the sum off, or `SLICES` slices above the floor: not whole. |
| What bounds it | The runs created since the floor, not the list's age. |

`adapters/records.py::_list` and `records.floor` hold the exact form; `controller/__main__.py` hands the floor, `harness/reread.py` and `harness/read.py` their own item's.

Limits: the count below's `created=<F` waits on 1741's owed trial. `controller/feed.py`'s reach stops at the floor. The stop takes GitHub's newest-creation-first order. An opening Run (issue 342) predates its pull request, so falls below a floor its issue does not set; dormant while no opener is set, issue 1792. Below the floor, `run_unnamed` (and its count toward `runs_unnamed`) and `runs_never_started` age out with no person's act, narrowing 0036 and 0116; issue 1793. An act's floor can sit above its pass's: `runs_unnamed` and `runs_never_started` count fewer.

## Why

Every pass reads every run ever dispatched, past 9,991 within months. A run older than the oldest open item is on a closed one, which no per-item rule reads. `BEHIND` keeps the cross-item windows. A re-run keeps its creation, starting up to 30 days on, so `BEHIND` stands 30 days past the longest; the Builder ruled the departure. A window by Run time was rejected: a reopened item loses its Runs.

## Boundaries

| Boundary | Check |
|---|---|
| A floor below the list reads it as 1741 does, no count asked | `tests/test_adapters.py::Records.test_a_floor_below_the_list_reads_it_as_without_one_and_asks_no_count_below_it`, `adapters/records.py`; mutant: "a floor is crossed by every page" |
| A run in the floor's second kept, one a second before dropped | `tests/test_adapters.py::Records.test_a_run_made_in_the_floors_second_is_kept_and_one_a_second_before_is_dropped`, `adapters/records.py`; mutant: "a run made in the floor's second is dropped" |
| The walk ends at the page crossing the floor, in the first slice or a later one | `tests/test_adapters.py::Records.test_the_walk_ends_at_the_page_that_crosses_the_floor_in_the_first_slice_or_a_later_one`, `adapters/records.py`; mutant: "the walk reads on past the page crossing the floor" |
| Kept plus counted below off the first count is not whole | `tests/test_adapters.py::Records.test_runs_kept_above_the_floor_and_counted_below_it_off_the_first_count_are_not_whole`, `adapters/records.py`; mutant: "the count below the floor is not held to the first count" |
| A crossing slice not whole, or repeating a run, is not whole | `tests/test_adapters.py::Records.test_a_crossing_slice_not_whole_or_repeating_a_run_is_not_whole_whatever_the_count_below`, `adapters/records.py`; mutant: "a crossing slice not whole is whole by its count below" |
| The count below unanswered or no whole number is not whole | `tests/test_adapters.py::Records.test_a_count_below_the_floor_unanswered_or_no_whole_number_is_not_whole`, `adapters/records.py`; mutant: "a count below the floor unanswered is none" |
| Ten slices above the floor are not whole | `tests/test_adapters.py::Records.test_ten_slices_above_the_floor_are_not_whole`, `tests/test_adapters.py::Records.test_the_tenth_slice_is_read_and_no_eleventh`, `adapters/records.py`; mutant: "what the tenth slice leaves is whole" |
| The floor is the oldest creation, or now less `BEHIND` | `tests/test_controller.py::Floor.test_the_floor_is_the_oldest_creation_or_now_less_behind`, `adapters/records.py`; mutant: "the floor is the newest creation" |
| A creation that is no time hands no floor | `tests/test_controller.py::Floor.test_a_creation_or_a_now_that_is_no_time_gives_no_floor`, `adapters/records.py`; mutant: "a creation that is no time gives a floor" |
| The open issues' creations, a reopened one's too, move the floor | `tests/test_controller.py::Entry.test_the_floor_is_the_oldest_listed_creation_issues_included`, `controller/__main__.py`; mutant: "the open issues' creations do not move the floor" |
| An issue list read short hands no floor | `tests/test_controller.py::Entry.test_a_creation_that_is_no_time_or_an_issue_list_read_short_hands_no_floor`, `controller/__main__.py`; mutant: "an issue list read short still gives a floor" |
| No configured window over Runs reaches within 30 days of `BEHIND` | `tests/test_controller.py::Floor.test_no_configured_window_over_runs_reaches_past_behind`, `adapters/records.py`; mutant: "the floor stands no re-run behind the longest window" |
| A one-item read hands its own item's creation, or no floor where it is unread | `tests/test_steps.py::Reread.test_the_read_again_hands_its_own_items_creation_as_the_floor`, `tests/test_steps.py::Reader.test_the_reader_writes_the_tasks_inputs`, `harness/reread.py`; mutant: "the read again hands the run list no floor" |
