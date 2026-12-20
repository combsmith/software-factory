# 2334. Untested writes its head-test outcomes as closed codes

Status: accepted. 2026-12-19, the Solution Architect, issue 2278, part 2a. Extends decision 0166.

## Decision

| What | Decided | Because |
|---|---|---|
| The tests half | `python3 -m tools.untested tests OUT` runs the head's tests as the bare mode does and writes each outcome to a file in the folder OUT, which must exist | The verdict half reads this file and runs none of the head's code |
| The file | `schemas/untested-outcomes.schema.json`: a hunk's key, its outcome, `by`, and a `why` that is a code; `coded` in `tools/untested.py` holds the map | No text of the head's reaches a verdict |
| A `why` not known | `run_failed`, or `none` when empty | An unknown start is a failed run, never words |
| Who is written | A hunk the run gave `by`, including one the export wrote apart (`unexported`); a path past the schema's length is skipped as unsafe | Every written outcome fits the schema |
| The bare mode | Unchanged, but for a path of more than 300 characters, now unsafe there too; the workflow still runs it | The verdict half and its record follow |

Limits: the file is not yet read across jobs. A process the head's tests leave running may rewrite it; the verdict, not this half, keeps the head's text out by the schema (decision 0023).

## Why

Issue 2278 splits `untested` so that the verdict never runs code of the head's. The half that runs the head's tests hands over one file; a closed code for each `why` keeps the head's text out of it. The verdict half came in the same pull request first and was cut out to fit the review budget.

## Boundaries

| Boundary | Check |
|---|---|
| Each outcome is written with its fallbacks, its `why` as a code | `tests/test_untested.py::Outcomes.test_each_why_is_written_as_a_code_with_the_fallbacks_it_tried`, `tools/untested.py`; mutant: "a why the run gave in words is written as none" |
| A hunk unreached or unexported is written with its code | `tests/test_untested.py::Outcomes.test_a_hunk_unreached_or_unexported_is_written_with_its_code`, `tools/untested.py`; mutant: "a hunk the export writes apart is never written for the verdict" |
| Only an outcome the head's tests gave is written | `tests/test_untested.py::Outcomes.test_a_hunk_unreached_or_unexported_is_written_with_its_code`, `tools/untested.py`; mutant: "an outcome the head's tests did not give is written" |
| A path the schema cannot hold is skipped | `tests/test_untested.py::Outcomes.test_a_path_the_outcomes_cannot_hold_is_skipped_as_unsafe`, `tools/untested.py`; mutant: "a path longer than the outcomes' schema lets one be is run" |
| The tests half needs a folder to write to | `tests/test_untested.py::Job.test_the_tests_mode_reads_its_arguments_then_the_event_and_writes_no_summary`, `tools/untested.py`; mutant: "the head's tests run with no folder to write their outcomes to" |
