# 2010. A list of closed pull requests is whole only if its top stays put

Status: accepted. 2026-12-15, the Solution Architect; issue 2001. Extends decision 1994, which stands as it is.

## Decision

| What | Decided |
|---|---|
| The read | GraphQL lists merged and closed pull requests, newest updated first, in pages of 100. It stops at the first one updated before the date. |
| Whole only if | Each page is this repo's, with no errors and the same count. Each number comes once, updates never rise, and none precedes its close or merge. It holds at most its count, all of it if read to its end. |
| The re-read | After the walk, the top is read again: the nodes tied with its update, and one more. Its count and those nodes' numbers and updates must be the walk's, in order. |
| The bound | Ten pages at most. A list that goes on past them is not whole. |
| The signal | A list not whole raises `Unanswered`, so the date is skipped (decision 1994). |

`adapters/closed.py` `listed` holds the exact form. Limits: a repo busy while it is listed skips the date until a quieter run. Anyone who may comment on a closed pull request, commenting during every run's walk, holds every pending date until its records expire. By updating a thousand closed pull requests, the same person pushes a date past the bound for good. An update to the top pull request in the second of its last one is not seen. The page cursor is never read as a time.

## Why

A list read short would leave a pull request that ended on a date out for good. A pull request updated during the walk moves above the cursor, so a later page never shows it. Trial P-102 saw this: a comment after the walk moved a closed pull request to the top, with the count unchanged. Search was rejected, since its index lags, its count is inexact and it stops at 1,000. REST gives no count.

## Boundaries

| Boundary | Check |
|---|---|
| The list is read page by page back to its time, that very second included | `tests/test_adapters.py::ClosedList.test_the_closed_list_is_read_page_by_page_back_to_its_time_as_the_trial_recorded`, `adapters/closed.py`; mutant: "the closed list stops only before its time's very second" |
| A list whose top or count moved by the re-read skips the date | `tests/test_adapters.py::ClosedList.test_a_closed_list_updated_while_it_was_walked_skips_the_date`, `adapters/closed.py`; mutant: "a closed list updated while it was walked is whole" |
| A pull request updated in the top's second, below it, or a tie past a page skips the date | `tests/test_adapters.py::ClosedList.test_a_closed_list_whose_head_tied_with_its_top_moved_skips_the_date`, `adapters/closed.py`; mutant: "a closed list re-reads its top alone" |
| A page of another repo, with errors or refused skips the date | `tests/test_adapters.py::ClosedList.test_a_closed_list_page_not_of_this_repo_or_with_errors_skips_the_date`, `adapters/closed.py`; mutant: "a closed list page of another repo is read" |
| A list counted apart between pages, or naming a number twice, skips the date | `tests/test_adapters.py::ClosedList.test_a_closed_list_counted_apart_or_naming_one_twice_skips_the_date`, `adapters/closed.py`; mutant: "a closed list naming one twice is whole" |
| A list read to its end short of its count, or a page longer than asked, skips the date | `tests/test_adapters.py::ClosedList.test_a_closed_list_read_to_its_end_short_of_its_count_skips_the_date`, `adapters/closed.py`; mutant: "a closed list read to its end short of its count is whole" |
| Updates that rise, or one before its close or merge, skip the date | `tests/test_adapters.py::ClosedList.test_a_closed_list_out_of_order_or_updated_before_its_close_skips_the_date`, `adapters/closed.py`; mutant: "a closed list out of order is whole" |
| A list past ten pages, or a page naming no next one, skips the date | `tests/test_adapters.py::ClosedList.test_a_closed_list_past_its_pages_or_naming_no_next_page_skips_the_date`, `adapters/closed.py`; mutant: "a closed list past its pages is whole" |
