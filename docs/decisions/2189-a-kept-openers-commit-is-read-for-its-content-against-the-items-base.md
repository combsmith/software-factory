# 2189. A kept opener's commit is read for its content against the item's base

Status: accepted. 2026-12-18, the Solution Architect; issue 2062. Extends decisions 2013, 1994 and 2159, which stand as they are.

## Decision

| What | Decided |
|---|---|
| Which commits | Each distinct commit a thread was opened on, its opener kept (decision 2159), but a read Run's own Finding's, as `outcomes` reads it. |
| The base | `against`, the commit `final` is read from (decision 2013); where none, every content is none. |
| The head | Takes the item's `final`, none included, unread. |
| The reads | The compare's counts, then its diff held to them, as decision 2013 reads the head. A none rests on the compare read again alike. |
| Settled none | 300 files or more; a 404 on both reads, the Runs listed whole; a diff at odds twice alike; a binary file no row names, each row with its blob. A 406 `too_large` is the sha hashed. |
| Transient | Any other answer; a 404 on one read alone, or on a diff's second read; files not read whole, named twice or moved; an end not the item's own, malformed, or with a `final` but no base. |
| The bound | `OPENED`, 100 commits of one item, its head among them, the Maintainer's to set; past it, or with no places, the map is none. |

`adapters/closed.py` `contents` holds the exact form. Limits: decision 2013's untrialled cases carry over. Untrialled: a base that moved (P-89's first head stands in), a fork's commit, how long GitHub serves a commit pushed away. A thread of an unread Run is read here. A reply read as opener (P-108) is its author's. A Run's kept head (issue 2064) is no second route. The bound's none moves as threads do. What a none writes is not decided here.

## Why

A thread no Lens Run applied needs its opening content (design 8.7), which no other read gives. The count check makes the read whole, since a short diff's id would stand for good (decision 1994). P-89 grounds the compare.

## Boundaries

| Boundary | Check |
|---|---|
| A commit reads its diff against the item's base as the trial recorded | `tests/test_adapters.py::Contents.test_an_opening_commit_is_its_diff_against_the_items_base_as_the_trial_recorded`, `adapters/closed.py`; mutant: "an opening commit is read against the item's head" |
| The head takes `final`, none included, with no read | `tests/test_adapters.py::Contents.test_the_heads_commit_takes_the_items_final_and_is_not_read`, `adapters/closed.py`; mutant: "the head's content is read again" |
| No kept opener, no commit, or a Run's own thread asks nothing | `tests/test_adapters.py::Contents.test_a_thread_of_no_kept_opener_or_commit_or_a_runs_own_asks_nothing`, `adapters/closed.py`; mutant: "a Run's own thread has its commit read" |
| A commit of two threads is read once | `tests/test_adapters.py::Contents.test_a_commit_two_threads_were_opened_on_is_read_once`, `adapters/closed.py`; mutant: "a commit of two threads is read twice" |
| No base gives every commit none, with no read | `tests/test_adapters.py::Contents.test_an_item_with_nothing_to_read_against_gives_each_commit_none_but_the_heads`, `adapters/closed.py`; mutant: "an item with nothing to read against skips the date" |
| 300 files is none with no diff asked; 299 is read | `tests/test_adapters.py::Contents.test_a_compare_of_three_hundred_files_has_no_content_and_no_diff_is_asked`, `adapters/closed.py`; mutant: "a compare of 300 files is read" |
| A diff too large is the commit's sha hashed | `tests/test_adapters.py::Contents.test_a_commit_too_large_to_serve_is_its_shas_content`, `adapters/closed.py`; mutant: "a commit too large to serve is the base's sha hashed" |
| A 404 on both reads, the Runs whole, is none | `tests/test_adapters.py::Contents.test_a_commit_gone_from_both_reads_in_the_job_that_listed_the_runs_whole_has_no_content`, `adapters/closed.py`; mutant: "a commit's 404 is settled where the Runs were not listed whole" |
| A diff not found on its second read skips the date | `tests/test_adapters.py::EndedOn.test_a_diff_at_odds_with_its_counts_once_then_whole_or_other_skips_the_date`, `adapters/closed.py`; mutant: "a diff not found on its second read is a commit gone" |
| A 404 on one read alone skips the date | `tests/test_adapters.py::Contents.test_a_commit_gone_from_one_read_alone_skips_the_date`, `adapters/closed.py`; mutant: "a compare's 404 alone is a commit gone" |
| A diff at odds twice alike, or an unnamed binary file, is none | `tests/test_adapters.py::Contents.test_a_diff_at_odds_with_its_compare_twice_alike_or_of_a_binary_file_unnamed_has_no_content`, `adapters/closed.py`; mutant: "an opening commit's diff is not counted against its compare" |
| A refused or malformed compare, or a malformed end, skips the date | `tests/test_adapters.py::Contents.test_a_compare_refused_or_not_read_whole_or_an_end_malformed_skips_the_date`, `adapters/closed.py`; mutant: "a compare's files not read give a content" |
| 100 commits are read; 101, or no places, give none | `tests/test_adapters.py::Contents.test_a_hundred_commits_are_read_and_past_them_or_with_no_places_none_is`, `adapters/closed.py`; mutant: "one commit past the bound is read" |
| An item gives `opened` | `tests/test_adapters.py::ClosedItem.test_an_items_runs_are_listed_to_the_floor_whole_in_the_same_call_as_its_reads`, `adapters/closed.py`; mutant: "an item's opening contents are not read" |
| A merged item's `against` is its first parent | `tests/test_adapters.py::EndedOn.test_the_pull_requests_ended_on_a_date_are_read_with_their_final_content_as_the_trial_recorded`, `adapters/closed.py`; mutant: "a merged item's against is its base's commit" |
