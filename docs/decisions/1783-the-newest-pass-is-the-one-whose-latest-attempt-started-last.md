# 1783. The newest pass is the one whose latest attempt started last

Status: accepted. 2026-12-08, the Solution Architect's ruling on issue 1764, after trial P-94.

## Decision

`adapters/passes.py` `records` reads one page of the poller's runs, whatever their status.

| What | Decided |
|---|---|
| Order | The poller's runs by `run_started_at`, newest first, ties by id. |
| Not completed | Any other run not completed makes the records unread, but a first attempt created after this one, itself a first attempt, is passed over. |
| Own run | A page without this pass's own run, or a run whose times, status or attempt cannot be read, is unread. |
| Count | A count ahead of its rows is refused whatever was found. A full page under a larger count is not torn. A page naming a run twice is unread. |
| Re-run's record | A re-run whose record was made before it started, or that lists none, even past its retention, is unread. |
| `behind` | The same page and order, none of the deferrals. |

`adapters/passes.py` `records` holds the exact form.

Limits: a re-run of a pass more than 100 runs back is not seen. Trial P-94 read lists 0, 4 and 13 with `status=completed`: their tests rule on its rows, not replay them. It never read the unfiltered list one second after the re-run (list 4), nor a minute after attempt 2 completed.

## Why

A re-run of an older pass could make the next pass read old records. Trial P-94 showed the completed list leaving a re-run out while it ran, then listing it at its first place, behind newer runs. Only the unfiltered list showed it running. `updated_at` was rejected as the order: nothing bounds what else moves it. The count rule closes a page that held two passes before a gap. A record is read by run, not attempt, so a failed re-run could pass off its first attempt's record.

## Boundaries

| Boundary | Check |
|---|---|
| A completed re-run is the newest pass | `tests/test_adapters.py::PassRecords.test_on_p94s_rows_a_completed_rerun_is_the_newest_pass`, `adapters/passes.py`; mutant: "the passes are ordered by their creation" |
| A re-run still running makes the records unread | `tests/test_adapters.py::PassRecords.test_trial_p94_a_rerun_still_running_makes_the_records_unread`, `adapters/passes.py`; mutant: "a pass not completed is passed over" |
| A count ahead of its rows is refused, two found or not | `tests/test_adapters.py::PassRecords.test_on_p94s_rows_a_count_ahead_of_its_rows_is_refused_whatever_was_found`, `adapters/passes.py`; mutant: "a count ahead of its rows is refused only when fewer than two were found" |
| A full page under a larger count is read | `tests/test_adapters.py::PassRecords.test_the_last_two_records_are_found_behind_twenty_cancelled_passes`, `adapters/passes.py`; mutant: "a full page under a larger count is torn" |
| A re-run listing a record made before it started is unread | `tests/test_adapters.py::PassRecords.test_on_p94s_rows_a_rerun_listing_an_earlier_attempts_record_is_unread`, `adapters/passes.py`; mutant: "a record made before its run's latest attempt started is read" |
| A page naming a run twice is unread | `tests/test_adapters.py::PassRecords.test_on_p94s_rows_a_list_naming_a_run_twice_is_unread`, `adapters/passes.py`; mutant: "a list naming a run twice is read" |
| A page without this pass's own run is unread | `tests/test_adapters.py::PassRecords.test_on_p94s_rows_a_list_without_this_passs_own_run_is_unread`, `adapters/passes.py`; mutant: "a list without this pass's own run is read" |
| Passes started together are ordered by id | `tests/test_adapters.py::PassRecords.test_on_p94s_rows_passes_started_together_are_ordered_by_id`, `adapters/passes.py`; mutant: "the passes tied in their start are ordered by the list" |
| A re-run created after this pass makes the records unread | `tests/test_adapters.py::PassRecords.test_on_p94s_rows_a_list_without_this_passs_own_run_is_unread`, `adapters/passes.py`; mutant: "a later re-run is passed over" |
| A re-run that lists none, even past its retention, is unread | `tests/test_adapters.py::PassRecords.test_on_p94s_rows_a_rerun_listing_an_earlier_attempts_record_is_unread`, `adapters/passes.py`; mutant: "a re-run's record past its retention ends the reading" |
| A run whose times, status or attempt cannot be read makes the records unread | `tests/test_adapters.py::PassRecords.test_on_p94s_rows_a_list_without_this_passs_own_run_is_unread`, `adapters/passes.py`; mutant: "a run whose start cannot be read is read" |
| `behind` reads the same page newest first | `tests/test_adapters.py::PassRecords.test_on_p94s_rows_a_completed_rerun_is_the_newest_pass`, `adapters/passes.py`; mutant: "the records behind are read in the list's order" |
