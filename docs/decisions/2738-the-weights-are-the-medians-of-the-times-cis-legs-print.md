# 2738. The weights are the medians of the times CI's legs print

Status: accepted. 2026-12-31, the Solution Architect; issue 2651. Extends decisions 1451, 2650 and 2672.

## Decision

Each leg of `make tests` prints its tests' times after they run, on one line of their own. A test is timed from the end of the test before, so a class's or a module's setup is its first test's. Only tests of `TIMED_MS` or more are printed. The simulators' second run, on the shards' 40 seeds, prints its own line.

`tools/weigh.py` reads the logs of several runs, saved at a desk, and prints the weights. A row is the median of its test's times over the runs, in tenths, kept at two seconds or more. A simulator's row is its 40-seed time, in place of decision 2672's leg time divided by 8.5. A class's or a module's row is kept as it is.

The times never reach `dealt`: the tool writes no file, and a pull request of its own commits the weights. `Timed` and `took` in `tools/verify.py`, and `rows` in `tools/weigh.py`, hold the exact form.

Limits:
- The runner's speed stays in each time; the median only damps it.
- Re-timing is still done by hand, at a desk.
- A class's or a module's row is not re-timed.

## Why

On run 52438634707 the rows were right in sum but wrong one by one, by 0.2 to 4.5 times. Decision 1451 kept re-measuring a desk script until a second re-measure was needed, and decision 2672 was that second one. It shared each leg's total among its tests, so a class's setup fell on no row. Re-running a pull request's own legs to time it was rejected: it would tune the weights against the legs it deals.

## Boundaries

| Boundary | Check |
|---|---|
| A test is timed from the end of the test before | `tests/test_tools.py::Verify.test_a_leg_prints_each_tests_time_from_the_end_of_the_one_before`, `tools/verify.py`, mutant: "a test's time runs from the leg's start" |
| A leg prints its tests' times after they run | `tests/test_tools.py::Verify.test_a_leg_prints_each_tests_time_from_the_end_of_the_one_before`, `tools/verify.py`, mutant: "a leg prints no times" |
| The simulators' second run prints its own times | `tests/test_tools.py::Verify.test_a_leg_prints_each_tests_time_from_the_end_of_the_one_before`, `tools/verify.py`, mutant: "the second run prints no times" |
| The times' line is never read as a check's answer | `tests/test_tools.py::Verify.test_a_leg_prints_each_tests_time_from_the_end_of_the_one_before`, `tools/verify.py`, mutant: "a leg's times read as a check's answer" |
| A row is the median over the runs, a run that printed none of it counting 0 | `tests/test_tools.py::Weigh.test_a_row_is_the_median_of_its_tests_times_over_the_runs`, `tools/weigh.py`, mutant: "a run that printed none of a test is left out of its median" |
| A simulator's row is its 40-seed time | `tests/test_tools.py::Weigh.test_a_row_is_the_median_of_its_tests_times_over_the_runs`, `tools/weigh.py`, mutant: "a test of the simulators is timed by its first run" |
| A class's or a module's row is kept | `tests/test_tools.py::Weigh.test_a_row_is_the_median_of_its_tests_times_over_the_runs`, `tools/weigh.py`, mutant: "a class's row is dropped" |
| The times never reach `dealt`: the weights are printed, never written | `tests/test_tools.py::Weigh.test_the_weights_are_printed_and_no_file_is_written`, `tools/weigh.py`, mutant: "the weights are written to the file the legs deal by" |
| A module's row is kept beside its tests' rows (issue 2651) | `tests/test_tools.py::Weigh.test_a_row_is_the_median_of_its_tests_times_over_the_runs`, `tools/weigh.py`, mutant: "a module's row is dropped" |
| A log whose legs printed only empty times is still a run's (issue 2651) | `tests/test_tools.py::Weigh.test_the_weights_are_printed_and_no_file_is_written`, `tools/weigh.py`, mutant: "a log whose legs printed only empty times is refused" |
| A log of the simulators' second run alone is refused, even with times (issue 2753) | `tests/test_tools.py::Weigh.test_the_weights_are_printed_and_no_file_is_written`, `tools/weigh.py`, mutant: "a log is weighed when its simulators' second run holds a time" |
