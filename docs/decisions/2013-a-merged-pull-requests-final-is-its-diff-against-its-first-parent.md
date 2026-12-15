# 2013. A merged pull request's final is its diff against its first parent

Status: accepted. 2026-12-15, the Solution Architect; issue 2001. Extends decision 1994, which stands as it is.

## Decision

| What | Decided |
|---|---|
| The date | A merge is of the UTC date of its `mergedAt`; a close unmerged, of its `closedAt`. |
| The base of `final` | A merge's diff is from its merge commit's first parent; a close's from its `baseRefOid`. |
| The read | `adapters/pull.py` `diff`, strict, with the list's head and counts; one too large to serve is its head's id. |
| Settled none, by the merge | No merge commit or first parent, or a merge commit that is its head. |
| Settled none, by the read | A diff read twice alike, at odds with its counts; a compare answered 404, diff and files; a binary file no row of the whole files names. |
| Still transient | Any other answer or unreadable field; a diff at odds once, then other; files not read. |

Limits: trial P-102 does not show `baseRefOid` wrong: pull request 150's, its opening base, gave its first parent's diff, as a three-dot compare starts at the merge base. One closed unmerged reads its `baseRefOid` as the base at its last push (P-29, 3.3's `base.sha`), untrialled for GraphQL. Not trialled: a rebase merge, a head that merged its base in, a retarget, a reopen, a diff too large. Recommended before the daily job serves any repo: the merged-its-base-in trial, on one closed unmerged, recording whether `baseRefOid` moves on a push and whether its own diff equals the compare; before one allowing rebase merges, the rebase-merge trial. Reads: at most a thousand listed; each once, twice with a binary file, again at odds.

## Why

An outcome line compares each Finding's content with `final`, so `final` must be the change the pull request made. Design 3.3 takes the diff against the base branch's head; after a merge the merge commit's first parent stands for that head. The last Run's content id would miss a later push.

## Boundaries

| Boundary | Check |
|---|---|
| Each pull request ended on the date is read with its final content, as the trial recorded | `tests/test_adapters.py::EndedOn.test_the_pull_requests_ended_on_a_date_are_read_with_their_final_content_as_the_trial_recorded`, `adapters/closed.py`; mutant: "a merged pull request's final is read against its base at its opening" |
| A merge is dated by its merge, a close by its close, within the UTC day | `tests/test_adapters.py::EndedOn.test_a_pull_request_is_dated_by_its_merge_or_unmerged_by_its_close_in_its_utc_day`, `adapters/closed.py`; mutant: "a pull request ended in the next day's first second is on the date" |
| One closed unmerged is read from its `baseRefOid` | `tests/test_adapters.py::EndedOn.test_a_closed_pull_request_is_read_against_its_base_and_a_merged_one_against_its_first_parent`, `adapters/closed.py`; mutant: "a closed pull request is read as a merge" |
| A merge with no first parent, or that is its own head, has no final | `tests/test_adapters.py::EndedOn.test_a_merge_with_no_first_parent_or_that_is_its_own_head_has_no_final`, `adapters/closed.py`; mutant: "a merge that is its own head is read against its parent" |
| A diff too large to serve is its head's content | `tests/test_adapters.py::EndedOn.test_a_diff_too_large_to_serve_is_its_heads_content`, `adapters/closed.py`; mutant: "a diff too large to serve skips its date" |
| A final that may yet be read skips the date | `tests/test_adapters.py::EndedOn.test_a_final_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "a final whose diff disagrees with its counts is whole" |
| A diff twice alike and at odds with its counts has no final | `tests/test_adapters.py::EndedOn.test_a_diff_twice_alike_and_at_odds_with_its_counts_has_no_final`, `adapters/closed.py`; mutant: "a diff at odds with its counts skips its date" |
| A diff at odds with its counts once, then whole or other, skips the date | `tests/test_adapters.py::EndedOn.test_a_diff_at_odds_with_its_counts_once_then_whole_or_other_skips_the_date`, `adapters/closed.py`; mutant: "a diff at odds with its counts once is settled" |
| A compare gone, by its diff and its files, has no final | `tests/test_adapters.py::EndedOn.test_a_compare_gone_by_its_diff_and_its_files_has_no_final`, `adapters/closed.py`; mutant: "a compare gone skips the date" |
| A diff refused as not found whose compare answers skips the date | `tests/test_adapters.py::EndedOn.test_a_diff_refused_as_not_found_whose_compare_answers_skips_the_date`, `adapters/closed.py`; mutant: "a diff's 404 alone is a compare gone" |
| A binary file no row names has no final | `tests/test_adapters.py::EndedOn.test_a_binary_file_no_row_names_has_no_final_and_one_named_has`, `adapters/closed.py`; mutant: "a binary file no row names skips the date" |
| A binary file's blob that may yet be read skips the date | `tests/test_adapters.py::EndedOn.test_a_binary_files_blob_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "a compare's files not read leave a binary file's id as sent" |
