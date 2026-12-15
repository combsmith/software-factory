# 9999. A merged pull request's final is its diff against its first parent

Status: accepted. 2026-12-15, the Solution Architect; issue 2001. Extends decision 1994, which stands as it is.

## Decision

| What | Decided |
|---|---|
| The date | A merged pull request is of the UTC date of its `mergedAt`, one closed unmerged of its `closedAt`. |
| The base of `final` | A merged one's diff is read from its merge commit's first parent; one closed unmerged from its `baseRefOid`. |
| The read | `adapters/pull.py` `diff` reads it, with the list's head and counts. A diff too large to serve is its head's content id. |
| Settled none | A merge with no merge commit or no first parent, or whose merge commit is its head. |
| Still transient | Any answer but 200 or a 406 too large; a diff at odds with its counts; a field that does not read. |

`adapters/closed.py` `ended_on` holds the exact form. Limits: trial P-102 does not show `baseRefOid` wrong. Its pull request 150 kept its opening base as `baseRefOid`, yet that compare gave the same diff as the first parent, since a three-dot compare starts at the merge base. The first parent is chosen on design section 3.3, not on an observed failure. Not trialled: a rebase merge, a head that merged its base in, a retarget or reopen, a diff too large to serve. `parents(first: 1)` does not count the parents. One closed, reopened and closed again may get lines on two dates. A rebase-merge trial and a merged-its-base-in trial are recommended before the daily job serves a repo that allows rebase merges.

## Why

An outcome line compares each Finding's content with `final`, so `final` must be the change the pull request made. After a merge the base branch's head holds the change, so a compare from it shows none. The merge commit's first parent is the base the change landed on. The last Run's content id was rejected, since a push after that Run would be missed.

## Boundaries

| Boundary | Check |
|---|---|
| Each pull request ended on the date is read with its final content, as the trial recorded | `tests/test_adapters.py::EndedOn.test_the_pull_requests_ended_on_a_date_are_read_with_their_final_content_as_the_trial_recorded`, `adapters/closed.py`; mutant: "a merged pull request's final is read against its base at its opening" |
| A merge is dated by its merge, a close by its close, within the UTC day | `tests/test_adapters.py::EndedOn.test_a_pull_request_is_dated_by_its_merge_or_unmerged_by_its_close_in_its_utc_day`, `adapters/closed.py`; mutant: "a pull request ended in the next day's first second is on the date" |
| One closed unmerged is read from its `baseRefOid` | `tests/test_adapters.py::EndedOn.test_a_closed_pull_request_is_read_against_its_base_and_a_merged_one_against_its_first_parent`, `adapters/closed.py`; mutant: "a closed pull request is read as a merge" |
| A merge with no first parent, or that is its own head, has no final | `tests/test_adapters.py::EndedOn.test_a_merge_with_no_first_parent_or_that_is_its_own_head_has_no_final`, `adapters/closed.py`; mutant: "a merge that is its own head is read against its parent" |
| A diff too large to serve is its head's content | `tests/test_adapters.py::EndedOn.test_a_diff_too_large_to_serve_is_its_heads_content`, `adapters/closed.py`; mutant: "a diff too large to serve skips its date" |
| A final that may yet be read skips the date | `tests/test_adapters.py::EndedOn.test_a_final_that_may_yet_be_read_skips_the_date`, `adapters/closed.py`; mutant: "a final whose diff disagrees with its counts is whole" |
