# 2392. Untested gives its verdict from the head tests' outcomes alone

Status: accepted. 2026-12-22, the Solution Architect, issues 2278 (part 2b) and 2383. Extends decision 2377.

## Decision

| What | Decided | Because |
|---|---|---|
| The verdict half | `python3 -m tools.untested verdict` reads the change by git and ast alone and runs none of the head's code | A change cannot fake the verdict on itself |
| What it reads | Each folder ARTIFACT names in OUTCOMES, whole or not at all: one regular file within OUTCOMES_MOST, held to `untested-outcomes/1`, of this base and head, of hunks it read | A job that ran the head's tests wrote it |
| A hunk with no outcome | UNCHECKED, counted as `not_back`, with why it was left unread | A missing outcome is never read as a pass |
| Its sentences | `said` prints each `why` from its code | No text of the head's reaches the log |
| The bare mode | Writes the tests' outcomes to a folder made after they ran, then gives the verdict from it | One path gives every verdict |
| The write | The tests half clears OUTCOMES_FILE and PART before the fetch, opens PART new and through no link, and moves it over OUTCOMES_FILE once closed; a write that fails unlinks both | A failed run leaves no file: stale, partial or planted |

Limits: the head's tests run as the same user and may forge the file; only the schema and the closed codes hold (decision 0023). In `verdict` mode a link check, not O_NOFOLLOW, guards the read: the artifact is downloaded and no head code runs in its job, a rule waiting on the workflow's split. The bare mode is no boundary. `re.ASCII` in SAFE also skips a short path with a letter outside ASCII, in the bare mode too.

## Why

Issue 2278 splits `untested` so the verdict runs no head code. Decision 2377 writes the outcomes; this reads them whole, as decision 0039 holds. Pull request 2389 changed decision 2377's write, so it is stated here.

## Boundaries

| Boundary | Check |
|---|---|
| An artifact is read whole or left unread | `tests/test_untested.py::Halves.test_an_artifact_is_read_whole_or_left_unread`, `tools/untested.py`; mutant: "the verdict takes the outcomes of another base or head" |
| Only a folder the pattern names, holding one file, is read | `tests/test_untested.py::Halves.test_a_folder_is_read_only_as_one_file_the_pattern_names`, `tools/untested.py`; mutant: "the verdict reads a folder through a link" |
| A hunk whose outcome does not come back is unchecked | `tests/test_untested.py::Halves.test_a_hunk_whose_outcome_does_not_come_back_is_unchecked`, `tools/untested.py`; mutant: "a hunk whose outcome did not come back is killed" |
| A file of mutants that is data is skipped by the verdict too | `tests/test_untested.py::Halves.test_a_file_of_mutants_that_is_data_is_skipped_by_the_verdict_too`, `tools/untested.py`; mutant: "the verdict reads a data file of mutants as code" |
| Record 2307's budget row ended when the skip moved to `judge` | `tests/test_untested.py::Reverts.test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`; mutant: "a file of mutants that is data is read" |
| An artifact that says more mutants ran than there were is left unread | `tests/test_untested.py::Halves.test_an_artifact_is_read_whole_or_left_unread`, `tools/untested.py`; mutant: "an artifact may say more mutants ran than there were" |
| A break other than a newline in a changed line starts no hunk | `tests/test_untested.py::Reverts.test_a_break_other_than_a_newline_in_a_changed_line_starts_no_hunk`, `tools/untested.py`; mutant: "a break other than a newline in the diff starts a hunk" |
