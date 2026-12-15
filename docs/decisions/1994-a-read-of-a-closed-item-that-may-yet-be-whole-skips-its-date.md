# 1994. A read of a closed item that may yet be whole skips its date

Status: accepted. 2026-12-15, the Solution Architect; issue 1676. Extends decision 1687, which stands as it is.

## Decision

| What | Decided |
|---|---|
| The test | A fault is transient only if it ends without a person; else settled. When unsure, the date is skipped. |
| Transient | No answer; 401, 403, 429 or 5xx; GraphQL errors in a 200; a listed zip's 404; a listing holding another name or an entry malformed; bytes not as listed; a Run not completed; any fault not named settled. |
| Settled | Expired; a required record unlisted; a record malformed, over its bounds or another Run's; another Lens's Finding; a name used twice; threads past the pages read; a diverged or renaming compare. |
| A 404 | A 404 on a run or a compare is settled only in the job that read the item's runs list whole. |
| An Override | Also settled: a re-run pass, a runner clock behind GitHub's, a read in the merge's second, too many records, a side missing once the window closed. No pass yet past an open window is transient. |
| The signal | A transient fault raises `Unanswered`, with GitHub's status where it answered, and the date is skipped. A settled one is None, written `unreadable`. |
| Order | Runs whose starts are tied or are no time are each `unreadable`, in the order of their names, once all have completed. |
| Limits | A lasting fault read as transient skips its date until its record expires at 90 days, or, met before expiry shows, until the date leaves the job's range unwritten. No attempt is counted. |

## Why

Under write-once a line is never corrected, so an `unreadable` written for a passing fault stands for good. `recorded` gave None both for a Run past retention and for one GitHub did not answer. Counting attempts needs a read back, which decision 1687 refuses. Expiry, or the job's range, bounds the wait.

## Boundaries

| Boundary | Check |
|---|---|
| A Run's record GitHub did not answer, or answered with a status that passes, skips the date | `tests/test_adapters.py::Closed.test_a_runs_record_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "a status that passes reads as the Run gone" |
| A listed zip that GitHub does not serve skips the date | `tests/test_adapters.py::Closed.test_a_runs_record_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "a zip download refused as not found reads as the Run gone" |
| Bytes not as listed skip the date | `tests/test_adapters.py::Closed.test_a_runs_record_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "bytes not as listed read as unreadable" |
| A Run not completed skips the date | `tests/test_adapters.py::Closed.test_a_runs_record_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "at close, a Run still running is read" |
| A Run gone from GitHub is unreadable | `tests/test_adapters.py::Closed.test_a_runs_record_that_will_never_be_read_is_unreadable`, `adapters/closed.py`; mutant: "a Run gone from GitHub skips the date" |
| A record past retention is unreadable | `tests/test_adapters.py::Closed.test_a_runs_record_that_will_never_be_read_is_unreadable`, `adapters/closed.py`; mutant: "a record past retention records nothing" |
| Runs whose order cannot be told are each unreadable, by name | `tests/test_adapters.py::Closed.test_runs_whose_order_cannot_be_told_are_each_unreadable_in_the_order_of_their_names`, `adapters/closed.py`; mutant: "runs whose order cannot be told make the list none" |
| A compare not answered, refused or not read whole, or a head not known, skips the date | `tests/test_adapters.py::PushedLines.test_a_compare_is_read_only_where_the_later_head_descends_and_both_reads_agree`, `adapters/closed.py`; mutant: "a compare not read whole maps nothing" |
| A diff GitHub refuses, even as not found, skips the date | `tests/test_adapters.py::PushedLines.test_a_compare_is_read_only_where_the_later_head_descends_and_both_reads_agree`, `adapters/closed.py`; mutant: "a diff refused as not found reads as a head gone" |
| A compare's 404 is a head gone only where the item's runs were read whole in the same job | `tests/test_adapters.py::PushedLines.test_a_later_head_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "a compare's 404 reads as a head gone where the runs were not read whole" |
| A compare diverged or behind, or a diff that renames, maps nothing | `tests/test_adapters.py::PushedLines.test_a_compare_whose_later_head_never_descends_or_that_renames_maps_nothing`, `adapters/closed.py`; mutant: "a compare behind the earlier head skips the date" |
| A later Run's outcome that may yet be read, or a later Run no GitHub run names, skips the date | `tests/test_adapters.py::PushedLines.test_a_later_runs_outcome_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "a later outcome not read whole shows nothing" |
| A later Run's outcome that will never be read shows nothing that Run found | `tests/test_adapters.py::PushedLines.test_a_later_runs_outcome_that_will_never_be_read_shows_nothing`, `adapters/closed.py`; mutant: "a later Run's run gone skips the date" |
| A rename the compare does not say skips the date | `tests/test_adapters.py::PushedLines.test_a_compare_whose_later_head_never_descends_or_that_renames_maps_nothing`, `adapters/closed.py`; mutant: "a rename the compare does not say is settled" |
| A head behind itself, or behind by nothing, skips the date | `tests/test_adapters.py::PushedLines.test_a_compare_whose_later_head_never_descends_or_that_renames_maps_nothing`, `adapters/closed.py`; mutant: "a compare behind by nothing is settled" |
| Threads GitHub did not answer, or not read whole, skip the date | `tests/test_adapters.py::Closed.test_threads_places_that_may_yet_be_read_whole_skip_the_date`, `adapters/closed.py`; mutant: "threads GitHub refused are none" |
| Threads past the pages read are unreadable | `tests/test_adapters.py::Closed.test_threads_past_the_pages_read_are_none`, `adapters/closed.py`; mutant: "threads past the pages read skip the date" |
| A pass record or a window of passes that may yet be read whole skips the date | `tests/test_adapters.py::Closed.test_a_pass_record_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "a pass record's zip refused as not found reads as the pass gone" |
| A pass gone, past retention, malformed or over its bounds is unreadable | `tests/test_adapters.py::Closed.test_the_passes_either_side_are_found_by_when_they_read`, `adapters/closed.py`; mutant: "a pass gone from GitHub skips the date" |
| An open window skips the date, even with both sides found | `tests/test_adapters.py::Closed.test_a_pass_record_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "an open window with both sides found reads the Override" |
| A window of more passes than one page lists is unreadable | `tests/test_adapters.py::Closed.test_a_window_of_more_passes_than_one_page_lists_is_none`, `adapters/closed.py`; mutant: "a window of more passes than one page lists skips the date" |
| A page of passes short of a count over a page, or a pass of the window not completed, skips the date | `tests/test_adapters.py::Closed.test_a_pass_record_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "a pass of the window still running is passed over" |
| A compared Run given no head, or a head that is no commit, skips the date; a Run no compare reads needs none | `tests/test_adapters.py::PushedLines.test_a_compared_run_given_no_head_skips_the_date`, `adapters/closed.py`; mutant: "heads that are no map are read as one" |
| An item's Runs are listed to its floor, whole, in the same call as its reads | `tests/test_adapters.py::ClosedItem.test_an_items_runs_are_listed_to_the_floor_whole_in_the_same_call_as_its_reads`, `adapters/closed.py`; mutant: "an item's Runs are listed past the floor" |
| An old item's Runs are listed back to 35 days before its creation | `tests/test_adapters.py::ClosedItem.test_an_old_items_runs_are_listed_back_to_its_creation`, `adapters/closed.py`; mutant: "an item's floor forgets its creation" |
| An item's read asks no Run's outcome | `tests/test_adapters.py::ClosedItem.test_an_items_runs_are_listed_to_the_floor_whole_in_the_same_call_as_its_reads`, `adapters/closed.py`, `adapters/records.py`; mutant: "an item's read downloads the failed Runs' outcomes" |
| An item's Runs not listed whole skip the date | `tests/test_adapters.py::ClosedItem.test_an_item_whose_runs_were_not_listed_whole_skips_the_date`, `adapters/closed.py`; mutant: "an item's Runs not listed whole are read" |
| An item whose creation or job's time is no time skips the date | `tests/test_adapters.py::ClosedItem.test_an_item_whose_runs_cannot_be_floored_or_given_heads_skips_the_date`, `adapters/closed.py`; mutant: "an item's Runs with no floor are listed in full" |
| A merged item's Override is read at the job's time | `tests/test_adapters.py::ClosedItem.test_a_merged_items_override_is_read_at_the_jobs_time`, `adapters/closed.py`; mutant: "an item's override is read at the merge's time" |
| An item's Runs are read for each Lens asked and no other; only the owner's rulings are given | `tests/test_adapters.py::ClosedItem.test_each_lens_asked_has_its_runs_read_but_only_the_owners_rulings_are_given`, `adapters/closed.py`; mutant: "an item's Runs are read of its owner's Lens alone" |
| A merged item's settled Override, true or false, is given | `tests/test_adapters.py::ClosedItem.test_a_merged_items_settled_override_is_given`, `adapters/closed.py`; mutant: "an item's settled override is dropped" |
