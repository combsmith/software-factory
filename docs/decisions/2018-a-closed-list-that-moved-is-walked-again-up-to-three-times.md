# 2018. A closed list that moved is walked again, up to three times

Status: accepted. 2026-12-15, the Solution Architect; issue 2011. Extends decision 2010, which stands as it is.

## Decision

| What | Decided |
|---|---|
| Walked again | A list that moved while it was walked is walked again, up to three walks in all, in one call. |
| Moved | The re-read's count or top differs; the count differs between pages or is passed; a number comes twice; an update rises; a list read to its end is short of its count. |
| Not walked again | A page refused, of another repo, with errors or malformed; a pull request that cannot be read; no next page named; a tie past a page; the bound. |
| The wait | Five seconds before each walk again, none before the first or after the last. The caller may hand its own sleep. |
| The signal | The last walk's fault raises `Unanswered`, so the date is skipped (decision 2010). |

`adapters/closed.py` `listed` holds the exact form. Limits: anyone who may comment on a closed pull request, commenting through all three walks, still holds the date. A date past the bound is still skipped with no sign; its signal is the second part of issue 2011.

## Why

Decision 2010 skips a date whenever one comment lands during the walk, so a single timed comment held it. A walk again a few seconds later turns that into sustained commenting, and ends a chance collision. Nothing is read back between runs, so decision 1994's "no attempt is counted" holds. Ports already wait with an injected sleep (decisions 0036 and 0190). A refused status is never walked again, as decision 1138 holds. At worst a date costs 33 list reads and ten seconds of waiting.

## Boundaries

| Boundary | Check |
|---|---|
| A list that moved is walked again, waiting first, and read once it stays put | `tests/test_adapters.py::ClosedList.test_a_closed_list_that_moved_is_walked_again_and_read_once_it_stays_put`, `adapters/closed.py`; mutant: "a closed list is walked again one time fewer" |
| A list that moved on every walk skips the date after the third, with two waits | `tests/test_adapters.py::ClosedList.test_a_closed_list_updated_while_it_was_walked_skips_the_date`, `adapters/closed.py`; mutant: "a closed list waits after its last walk" |
| A list that moved on every walk is walked no more than three times | `tests/test_adapters.py::ClosedList.test_a_closed_list_updated_while_it_was_walked_skips_the_date`, `adapters/closed.py`; mutant: "a closed list is walked again one time more" |
| The wait before a walk again is five seconds | `tests/test_adapters.py::ClosedList.test_a_closed_list_that_moved_is_walked_again_and_read_once_it_stays_put`, `adapters/closed.py`; mutant: "a closed list waits longer before a walk again" |
| A page refused is not walked again | `tests/test_adapters.py::ClosedList.test_a_closed_list_that_moved_is_walked_again_and_read_once_it_stays_put`, `adapters/closed.py`; mutant: "a closed list page refused is walked again" |
| A pull request that cannot be read is not walked again | `tests/test_adapters.py::ClosedList.test_a_closed_list_out_of_order_or_updated_before_its_close_skips_the_date`, `adapters/closed.py`; mutant: "a closed node that cannot be read is walked again" |
| A date's list is walked again with the caller's sleep | `tests/test_adapters.py::EndedOn.test_a_date_whose_list_moved_while_it_was_walked_is_walked_again`, `adapters/closed.py`; mutant: "a date's list waits in real time" |
