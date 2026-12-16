# 2033. One walk of the closed list reads every due date, to fifty pages

Status: accepted. 2026-12-16, the Solution Architect, the Maintainer taking the ruling; issue 2025. Extends decisions 2010 and 2020, which stand as they are, and walks again as decision 2018 holds.

## Decision

| What | Decided |
|---|---|
| The bound | `LISTED_PAGES` is 50 pages of 100: 5,000 nodes and 51 requests a try, of three tries (decision 2018): 153 and two waits at worst. |
| One walk | `closed.ended` walks the list once, back to the oldest date given, for every date. `ended_on` is its one-date case. |
| Past the bound | A date whose first second is later than the oldest update read is whole; any other is `closed.PAST_BOUND`, a sentinel as `artifacts.EXPIRED` is. `listed` and `ended_on` raise `PastBound`. |
| Per date | An item that may yet be read leaves out its own date alone; its date sends no other diff. |
| The horizon | `controller/days.py` `HORIZON` is 89 days in `ready`'s measure. `due` leaves out a date past it and `past` names it; none is walked, and `files` writes none. |
| Codes | Past the horizon is `past_retention`, here; past the bound is `past_bound`, by issue 2004's reader. |
| A person called | A date `past_bound` on its day 76 or later and not past the horizon raises `past_bound_expiring` and calls a person, in decision 1239's form. |

Limits: no caller reads `ended`, `due` or `past` before issue 2004's job, so until then neither code nor the alert is told, as under decision 2020. Order past the 1,000th node rests on the port's own check at run time (decision 2030).

## Why

The `later` stage reads dates 61 days old (decision 1687, design section 8.7); this repo's first 1,000 closed pull requests reach back about 55 days, read from page 10's last cursor (`trials/P-103.json`). Fifty pages reach about 275 days. One walk costs the reads of the oldest date alone. Section 8.7's Retention row reads a Run between 61 and about 89 days after the merge, as records expire at 90, so a date past 89 could not be read whole anyway.

## Boundaries

| Boundary | Check |
|---|---|
| A walk past ten pages reads whole, its pages as the trial read them | `tests/test_adapters.py::ClosedWalk.test_a_walk_past_ten_pages_reads_whole_its_pages_and_numbers_as_the_trial_read_them`, `adapters/closed.py`; mutant: "a closed list is read to ten pages" |
| The 50th page is read and no 51st | `tests/test_adapters.py::ClosedWalk.test_the_fiftieth_page_is_read_and_no_fifty_first`, `adapters/closed.py`; mutant: "a closed list is read a page past its bound" |
| Each date is taken from one walk, its requests counted | `tests/test_adapters.py::ClosedWalk.test_each_date_of_a_run_is_taken_from_one_walk_back_to_the_oldest`, `adapters/closed.py`; mutant: "the closed list is walked once for each date" |
| Past the bound, a date the walk read past is whole, one at the last update read is not | `tests/test_adapters.py::ClosedWalk.test_past_its_bound_the_dates_the_walk_read_past_are_whole_and_the_rest_past_bound`, `adapters/closed.py`; mutant: "a date at the last update read past the bound is whole" |
| An item that may yet be read costs its own date alone | `tests/test_adapters.py::ClosedWalk.test_an_item_that_may_yet_be_read_skips_its_own_date_alone`, `adapters/closed.py`; mutant: "an item that may yet be read skips every date" |
| A date past the horizon is not walked, and is named `past_retention` | `tests/test_days.py::Due.test_a_date_past_the_horizon_is_not_walked_and_is_named_past_retention`, `controller/days.py`; mutant: "a date past the horizon is walked" |
| A date whose diff is refused sends one diff, then no other | `tests/test_adapters.py::ClosedWalk.test_a_date_whose_diff_is_refused_costs_one_request_and_no_more`, `adapters/closed.py`; mutant: "a date whose diff is refused reads its other items" |
| A date past the horizon has no file, though read whole | `tests/test_days.py::Files.test_a_date_past_the_horizon_has_no_file_though_read_whole`, `controller/days.py`; mutant: "a date past the horizon has a file" |
