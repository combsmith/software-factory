# 0000. A run list past the thousand GitHub serves is read on in slices

Status: accepted. 2026-12-08, the Solution Architect's ruling of 2026-12-08; issue 1737. Amends the "What bounds it" row of decision 0199; L-53's rule stands.

## Decision

| What | Decided |
|---|---|
| Slice 0 | Today's read, unchanged. A list counting no more than `SERVED` is read exactly as before, and no call names a creation. |
| The next slice | Past `SERVED`, the runs created at or before the oldest second the slice before gave: an inclusive bound, so a run of that second not yet served is read. |
| Rows | Kept in the order first seen, newest first, each id once. |
| Whole | Each slice's count held on its pages, each slice gave as many as it serves with no id twice, and the ids over all number the first count. |
| Fail closed | Not whole, and the read ends, where a full slice does not move below its bound, any of its creations is no time, or `SLICES` slices were read and more remain. |
| What bounds it | One item's read, 0199's row, is now bounded by `SLICES` times `SERVED`, 10,000 runs of one workflow, not by `SERVED`. |

`adapters/records.py::_list` holds the exact form.

Limits: whether GitHub's `created` filter gives exactly the runs at or before a second, that second's included, rests on a desk probe. A trial is owed; until then the inclusive bound's row waits on its fixture. Each 100 runs adds a page to the pass's runs stage; the follow-on issue bounds the read by the oldest open item.

## Why

On 2026-12-08 the review workflow's list counted 992 runs, and past 1,000 every pass would defer every Run. A window by creation was rejected: the Kernel reads an item's Runs of any age, for its Run ceiling and its Holds, and the oldest open item predates the list. Deleting old runs was rejected: it destroys the only evidence of what those Runs did. Read in slices, a list is whole by L-53's meaning again, and wherever the filter misbehaves the ids fall short or the walk stalls, so it fails closed.

## Boundaries

| Boundary | Check |
|---|---|
| At `SERVED` exactly, no slice by creation is asked | `tests/test_adapters.py::Records.test_a_list_of_no_more_than_github_serves_is_read_as_today`, `adapters/records.py`; mutant: "a list of exactly 1,000 is sliced" |
| One past, in the 1,000th's second: read at or before it, each once, whole. The inclusive bound waits on the owed trial's fixture | `tests/test_adapters.py::Records.test_a_list_one_past_what_github_serves_is_read_on_at_or_before_its_oldest_second`, `adapters/records.py`; mutant: "the next slice starts below the oldest second" |
| The bound is the oldest second of the slice | `tests/test_adapters.py::Records.test_a_list_one_past_what_github_serves_is_read_on_at_or_before_its_oldest_second`, `adapters/records.py`; mutant: "T is the newest row's" |
| A run given in two slices is listed once | `tests/test_adapters.py::Records.test_a_list_one_past_what_github_serves_is_read_on_at_or_before_its_oldest_second`, `adapters/records.py`; mutant: "a run read twice is listed twice" |
| A list past `SERVED` is read on, not stopped short, and a later slice's failed Run and Run in progress are read as the first's | `tests/test_adapters.py::Records.test_a_list_one_past_what_github_serves_is_read_on_at_or_before_its_oldest_second`, `tests/test_adapters.py::Records.test_a_failed_run_and_a_run_in_progress_in_a_later_slice_are_read_as_in_the_first`, `adapters/records.py`; mutant: "the list stops at the first slice" |
| Each slice walks on from its own oldest, newest first | `tests/test_adapters.py::Records.test_a_list_is_walked_on_from_each_slices_own_oldest_newest_first_and_each_page_stamped`, `adapters/records.py`; mutant: "the second slice's bound is used for every later one" |
| Every page of every slice is stamped | `tests/test_adapters.py::Records.test_a_list_is_walked_on_from_each_slices_own_oldest_newest_first_and_each_page_stamped`, `adapters/records.py`; mutant: "a slice's reads are not stamped" |
| A full slice that does not move is not whole, and ends the read | `tests/test_adapters.py::Records.test_a_full_slice_that_does_not_move_below_its_bound_ends_the_read_not_whole`, `adapters/records.py`; mutant: "a slice that does not move is read as whole" |
| Ids short of the first count are not whole | `tests/test_adapters.py::Records.test_slices_whole_each_alone_but_short_of_the_first_count_are_not_whole`, `adapters/records.py`; mutant: "the slices are whole whatever the first count" |
| A later slice whose count moved is not whole | `tests/test_adapters.py::Records.test_a_later_slice_whose_count_moved_between_its_pages_is_not_whole`, `adapters/records.py`; mutant: "a later slice's count is not held" |
| A later slice that gives a run twice is not whole | `tests/test_adapters.py::Records.test_a_later_slice_that_gives_a_run_twice_is_not_whole`, `adapters/records.py`; mutant: "a run repeated across pages is whole" |
| A slice short of its own count is not whole | `tests/test_adapters.py::Records.test_a_later_slice_short_of_its_own_count_is_not_whole`, `adapters/records.py`; mutant: "a slice is whole short of its count" |
| A bound that is no time is never sent | `tests/test_adapters.py::Records.test_a_full_slice_whose_oldest_creation_is_no_time_sends_no_bound_and_is_not_whole`, `adapters/records.py`; mutant: "a bound that is no time is sent" |
| The tenth slice is read, no eleventh, not whole | `tests/test_adapters.py::Records.test_the_tenth_slice_is_read_and_no_eleventh`, `adapters/records.py`; mutant: "the slices are read without bound" |
| A later slice unanswered is unanswered | `tests/test_adapters.py::Records.test_a_later_slice_unanswered_is_unanswered`, `adapters/records.py`; mutant: "a slice unanswered is an empty slice" |
