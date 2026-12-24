# 2493. Untested hands the head tests' seconds to the verdict

Status: accepted. 2026-12-24, the Solution Architect, issue 2466. Extends decisions 0166, 2377 and 2405.

## Decision

| What | Decided | Because |
|---|---|---|
| The artifact | `untested-outcomes/1` gains a required integer `seconds`, 0 to 2160, in place | Both halves run the base's tools, so no reader of an older form is left (decision 0023) |
| The bound | 2160 is `head-tests`' limit of 36 minutes; `SECONDS_MOST` in `tools/untested_verdict.py` holds it | No run of the tests can last longer |
| The writer | `head_tests` in `tools/untested.py` times the tests and cuts the figure to the bound | It never writes a file the schema refuses |
| The verdict | `returned` gives the most seconds of the artifacts it takes; an unread one adds nothing | The line tells how long the head's tests ran |
| No artifact taken | The `untested/1` line leaves `seconds` out, and the summary says no time | A guessed figure would read as a real one |

Limits: the figure is the tests' time as the tests job reports it; a forged artifact may give any figure within the bound.

## Why

Since the split of the jobs (decision 2405), the line timed the verdict's job alone. On a run whose tests took 1,059 s, it said 2 s. The month's list in issue 589 reads this figure, so it lost the one sign of a run near its budget. A zero for a missing figure was rejected: it reads as a fast run.

## Boundaries

| Boundary | Check |
|---|---|
| The tests half writes its seconds, cut to the bound | `tests/test_untested.py::Outcomes.test_the_tests_half_writes_its_seconds_cut_to_their_bound`, `tools/untested.py`; mutant: "the tests half writes its seconds past their bound" |
| An artifact without seconds, or past the bound, is unread | `tests/test_untested.py::Halves.test_an_artifact_without_its_seconds_or_past_their_bound_is_left_unread`, `schemas/untested-outcomes.schema.json`; mutant: "untested-outcomes/1 takes an artifact without its seconds" |
| The line's seconds are the artifact's | `tests/test_untested.py::Halves.test_the_lines_seconds_are_the_most_an_artifact_taken_gives`, `tools/untested_verdict.py`; mutant: "the line's seconds are not the artifact's" |
| With no artifact taken, the line gives no seconds | `tests/test_untested.py::Halves.test_with_no_artifact_taken_the_line_gives_no_seconds`, `tools/untested_verdict.py`; mutant: "with no artifact taken the line still gives seconds" |
| With several artifacts, the line gives the most | `tests/test_untested.py::Halves.test_the_lines_seconds_are_the_most_an_artifact_taken_gives`, `tools/untested_verdict.py`; mutant: "with several artifacts the line gives the fewest seconds" |
