# 9999. A closed list past its bound is told apart

Status: accepted. 2026-12-15, the Solution Architect; issue 2011. Extends decisions 2010 and 1994, which stand as they are.

## Decision

| What | Decided |
|---|---|
| Told apart | A closed list that goes on past the pages read raises `closed.PastBound`, a kind of `Unanswered`. |
| Not walked again | No walk again ends such a list, so it is never walked again, and it waits for nothing. |
| Nothing else | A page naming no next, a tie past a page, a list that moved and any other fault raise as before, never `PastBound`. |
| Written | Nothing. The date is skipped, as decision 2010 holds; the caller, not built yet, tells it by a reason code. |

`adapters/closed.py` `listed` holds the exact form. Limits: a date past the bound is still never written; it is only seen. The reason code is the caller's to choose when it is built. Raising the bound is not decided here.

## Why

Decision 2010 skips a date past the bound with no sign, and a thousand closed pull requests updated push a date there for good. Decision 1994 reads a lasting fault as transient only until its record expires; this one is lasting from the first walk, so it is told at once. A kind of `Unanswered` keeps every caller that skips on `Unanswered` as it is. No text from GitHub goes into it.

## Boundaries

| Boundary | Check |
|---|---|
| A list past its pages is told past its bound, walked once | `tests/test_adapters.py::ClosedList.test_a_closed_list_past_its_pages_or_naming_no_next_page_skips_the_date`, `adapters/closed.py`; mutant: "a closed list past its pages is walked again" |
| A list naming no next page is not told past its bound | `tests/test_adapters.py::ClosedList.test_a_closed_list_past_its_pages_or_naming_no_next_page_skips_the_date`, `adapters/closed.py`; mutant: "a closed list naming no next page is told past its bound" |
| A list past its pages, and a date past the bound, is told so to the caller of `listed` and of `ended_on` | `tests/test_adapters.py::ClosedList.test_a_closed_list_past_its_pages_or_naming_no_next_page_skips_the_date`, `tests/test_adapters.py::EndedOn.test_a_date_past_the_lists_bound_is_told_so_and_not_walked_again`, `adapters/closed.py`; mutant: "a closed list past its pages is told as any other" |
