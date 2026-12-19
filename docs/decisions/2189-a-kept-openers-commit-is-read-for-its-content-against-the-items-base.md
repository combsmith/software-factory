# 2189. A kept opener's commit is read for its content against the item's base

Status: accepted. 2026-12-18, the Solution Architect; issue 2062. Extends decisions 2013, 1994 and 2159.

## Decision

| What | Decided |
|---|---|
| Which commits | Each commit a kept opener's thread was opened on (decision 2159), but a read Run's own. |
| The base | `against`, which `final` is read from (decision 2013); with none, each content is none. |
| The head | Takes the item's `final`, none included, unread. |
| The reads | The compare's counts, then its diff held to them; a none rests on the compare read twice alike. |
| Settled none | 300 files or more; a 404 on both reads, the Runs listed whole; a diff at odds twice alike; a binary file no row names, each row with its blob. A 406 `too_large` is the sha hashed. |
| Transient | Any other answer; a 404 on one read, or on a diff's second read; files not read whole, named twice or moved; an end not the item's own, malformed, or with a `final` but no base. |
| The bound | `OPENED`, 100 commits, the head among them, the Maintainer's to set; past it, or with no places, none. |

`adapters/closed.py` `contents` holds the form. Limits: decision 2013's untrialled cases carry over; untrialled too are a base that moved, a fork's commit, how long a commit pushed away is served. An unread Run's thread is read here. A reply read as opener (P-108) is its author's. A Run's kept head (issue 2064) is no second route. The bound's none moves as threads do. What a none writes is not decided here.

## Why

A thread no Lens Run applied needs its opening content (design 8.7). The counts keep a short diff's id from standing for good (decision 1994). P-89 grounds the compare.

## Boundaries

| Boundary | Check |
|---|---|
| A commit reads its diff against the item's base as the trial recorded | `tests/test_adapters.py::Contents.test_a_commit_is_read_against_the_base`, `adapters/closed.py`; mutant: "an opening commit is read against the item's head" |
| The head takes `final`, none included, with no read | `tests/test_adapters.py::Contents.test_the_head_takes_final_unread`, `adapters/closed.py`; mutant: "the head's content is read again" |
| No kept opener, no commit, or a Run's own thread asks nothing | `tests/test_adapters.py::Contents.test_no_opener_or_commit_or_own_asks_nothing`, `adapters/closed.py`; mutant: "a Run's own thread has its commit read" |
| A commit of two threads is read once | `tests/test_adapters.py::Contents.test_a_commit_is_read_once`, `adapters/closed.py`; mutant: "a commit of two threads is read twice" |
| No base gives every commit none, with no read | `tests/test_adapters.py::Contents.test_no_base_gives_none`, `adapters/closed.py`; mutant: "an item with nothing to read against skips the date" |
| 300 files is none with no diff asked; 299 is read | `tests/test_adapters.py::Contents.test_300_files_read_twice_alike_is_none`, `adapters/closed.py`; mutant: "a compare of 300 files is read" |
| A diff too large is the commit's sha hashed | `tests/test_adapters.py::Contents.test_too_large_is_the_shas_content`, `adapters/closed.py`; mutant: "a commit too large to serve is the base's sha hashed" |
| A 404 on both reads, the Runs whole, is none | `tests/test_adapters.py::Contents.test_gone_from_both_reads_is_none`, `adapters/closed.py`; mutant: "a commit's 404 settles with the Runs not listed whole" |
| A diff not found on its second read skips the date | `tests/test_adapters.py::EndedOn.test_a_diff_at_odds_with_its_counts_once_then_whole_or_other_skips_the_date`, `tests/test_adapters.py::Contents.test_gone_from_one_read_skips`, `adapters/closed.py`; mutant: "a diff not found on its second read is a commit gone" |
| A 404 on one read alone skips the date | `tests/test_adapters.py::Contents.test_gone_from_one_read_skips`, `adapters/closed.py`; mutant: "a compare's 404 alone is a commit gone" |
| A diff at odds twice alike, or an unnamed binary file, is none | `tests/test_adapters.py::Contents.test_at_odds_twice_or_binary_is_none`, `adapters/closed.py`; mutant: "an opening commit's diff is not counted against its compare" |
| A refused or malformed compare, or a malformed end, skips the date | `tests/test_adapters.py::Contents.test_a_bad_compare_or_end_skips`, `adapters/closed.py`; mutant: "a compare's files not read give a content" |
| 100 commits are read; 101, or no places, give none | `tests/test_adapters.py::Contents.test_a_hundred_are_read_past_them_none`, `adapters/closed.py`; mutant: "one commit past the bound is read" |
| An item gives `opened` | `tests/test_adapters.py::ClosedItem.test_an_items_runs_are_listed_to_the_floor_whole_in_the_same_call_as_its_reads`, `adapters/closed.py`; mutant: "an item's opening contents are not read" |
| A merged item's `against` is its first parent | `tests/test_adapters.py::EndedOn.test_the_pull_requests_ended_on_a_date_are_read_with_their_final_content_as_the_trial_recorded`, `adapters/closed.py`; mutant: "a merged item's against is its base's commit" |
| An opening commit's blobs are its one compare list's, read with no other | `tests/test_adapters.py::Contents.test_the_blobs_are_the_one_compare_read`, `adapters/closed.py`; mutant: "an opening commit's blobs are read from a compare of their own" |
| A zero blob names no file but a removed row's | `tests/test_adapters.py::Contents.test_a_zero_blob_is_none_but_a_removed_rows`, `adapters/closed.py`; mutant: "a zero blob names a binary file" |
| 300 files moved between two reads skips the date | `tests/test_adapters.py::Contents.test_300_files_read_twice_alike_is_none`, `adapters/closed.py`; mutant: "a none of 300 files rests on one compare read" |
| A second read of 300 files or more that fails skips the date | `tests/test_adapters.py::Contents.test_300_files_read_twice_alike_is_none`, `adapters/closed.py`; mutant: "a compare that answers no 200 is read for its files" |
