# 2377. Untested writes its head-test outcomes as closed codes

Status: accepted. 2026-12-22, the Solution Architect, issue 2278, part 2a. Extends decision 0166.

## Decision

| What | Decided | Because |
|---|---|---|
| The tests half | `python3 -m tools.untested tests` writes each outcome of the head's tests to OUTCOMES_FILE, in the folder OUTCOMES of the base's checkout | The verdict half reads this file and runs none of the head's code |
| Where it writes | Constants alone. The tool makes the folder, opens it through no link, and writes the file new | No caller names a path, so none can point the write elsewhere |
| The file | `schemas/untested-outcomes.schema.json`: a hunk's key, its outcome, `by`, and a `why` that is a code; `coded` in `tools/untested.py` holds the map | No text of the head's reaches a verdict |
| A `why` not known | `run_failed`, or `none` when empty | An unknown start is a failed run |
| Who is written | A hunk the run gave `by`, one the export wrote apart too; a path past the schema's length is skipped as unsafe | Every written outcome fits the schema |
| The bare mode | Unchanged, but for a path of more than 300 characters, now unsafe there too; the workflow still runs it | The verdict half and its record follow |
| A finding a code change can remove | Fixed in the code, never set aside by a waiver | A waiver hides the next real finding on its file |

Limits: the file is not yet read across jobs. The head's tests run as the same user, and may move the folder or forge the file; the closed codes alone hold (decision 0023).

## Why

Issue 2278 splits `untested` so that the verdict never runs code of the head's. The half that runs the head's tests hands over one file; a closed code for each `why` keeps the head's text out of it. A folder named on the command line drew a path-injection finding; a constant path removes its cause, so the drafted waiver was dropped.

## Boundaries

| Boundary | Check |
|---|---|
| Each outcome is written with its fallbacks, its `why` as a code | `tests/test_untested.py::Outcomes.test_each_why_is_written_as_a_code_with_the_fallbacks_it_tried`, `tools/untested.py`; mutant: "a why the run gave in words is written as none" |
| A hunk unreached or unexported is written with its code | `tests/test_untested.py::Outcomes.test_a_hunk_unreached_or_unexported_is_written_with_its_code`, `tools/untested.py`; mutant: "a hunk the export writes apart is never written for the verdict" |
| Only an outcome the head's tests gave is written | `tests/test_untested.py::Outcomes.test_a_hunk_unreached_or_unexported_is_written_with_its_code`, `tools/untested.py`; mutant: "an outcome the head's tests did not give is written" |
| A path the schema cannot hold is skipped | `tests/test_untested.py::Outcomes.test_a_path_the_outcomes_cannot_hold_is_skipped_as_unsafe`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a path longer than the outcomes' schema lets one be is run" |
| The outcomes are written through no link | `tests/test_untested.py::Job.test_the_tests_mode_writes_through_no_link_and_refuses_a_linked_folder_before_any_test_runs`, `tools/untested.py`; mutant: "the outcomes' folder is opened through a link" |
| A failed fetch leaves no outcomes | `tests/test_untested.py::Job.test_each_half_reads_its_arguments_then_the_event_and_only_the_verdict_writes_a_summary`, `tools/untested.py`; mutant: "a failed fetch leaves an earlier run's outcomes" |
| A failed write leaves no file | `tests/test_untested.py::Outcomes.test_outcomes_that_fail_as_they_are_written_leave_no_file_behind`, `tools/untested.py`; mutant: "the outcomes are written in place, where a failed write leaves half of them" |
| A hunk past the schema's line numbers is skipped, counted with the unsafe paths as `unsafe_path` | `tests/test_untested.py::Outcomes.test_a_hunk_past_the_line_numbers_the_outcomes_hold_is_skipped_as_unsafe`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a hunk past the line numbers the outcomes hold is run" |
