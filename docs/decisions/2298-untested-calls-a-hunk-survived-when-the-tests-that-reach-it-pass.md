# 2298. Untested calls a hunk survived when the tests that reach it pass

Status: accepted. 2026-12-19, the Solution Architect. Issue 2277, its first part. Amends decision 0166's rows `The tests run first` and `The budget`, and its Boundary row `Elsewhere, each module that reaches the hunk at any remove runs first, but the slow ones`, for which this record's `A slow module that reaches the edit is named, last` holds.

## Decision

| What | Decided | Because |
|---|---|---|
| The tests run first | Those 0166 names. When they pass, the edit is SURVIVED; the whole suite never runs after them | The suite outlasts `TIMEOUT`, so a miss ended as a 600 s ERROR, never SURVIVED: 67 times in week 4 |
| The slow modules | Every reaching `SLOW` module runs together in one process under one `TIMEOUT`, after the rest have passed, never begun past the budget | 0166 left them to the whole suite |
| No test reaches it | An edit no test reaches is UNCHECKED, "no test reaches it", never parsed or run, counted apart as `unreached` | With no suite after them, an empty selection would pass and call it a survivor |
| The budget | 20 minutes, as in 0166; no run begins past it but a kill's confirmation. The suite is never read | 0166's rule, the whole suite gone from it |
| The shares | At the desk, on the 20 most budget-heavy of week 4's 81 failing pull requests: over budget or a 600 s ERROR on 252 of seven's 287 hunks before, 48 after; in 7 of the 20, from 20 | Issue 2277: the share is named. The table is on issue 589 |
| No reach, survivors | "No test reaches it" on 224 of 404 hunks, all in `tools/mutants_of/`. 14 SURVIVED; on the whole suite 10 survived, 4 were FLAKY, none killed. Over 2 killed would have held this | No record set a false-survivor rate |
| What is left | Files nearly the whole suite reaches, as `tools/verify.py`, are issue 2277's second part; the data files, issue 2291 | Their reaching tests outlast `TIMEOUT` |
| Confirmed | CI's first week confirms these desk figures in a comment on issue 589 | The desk is not CI |

## Why

A change should fail `untested` on a survivor, not on the budget, or it cannot be required (issue 589).

## Boundaries

| Boundary | Check |
|---|---|
| A pass of the tests that reach an edit is SURVIVED, and the whole suite never runs | `tests/test_untested.py::test_a_pass_of_the_tests_that_reach_an_edit_is_a_survivor_and_the_whole_suite_never_runs`, `tools/untested.py`; mutant: "a pass of the tests that reach an edit runs the whole suite" |
| A run given no tests is no pass | `tests/test_untested.py::test_a_pass_of_the_tests_that_reach_an_edit_is_a_survivor_and_the_whole_suite_never_runs`, `tools/untested.py`; mutant: "an edit given no tests passes" |
| The slow modules run after the rest and never begin past the budget | `tests/test_untested.py::test_the_slow_modules_run_after_the_rest_and_never_begin_past_the_budget`, `tools/untested.py`; mutant: "a slow module runs among the rest" |
| The slow modules do not run after the rest fail | `tests/test_untested.py::test_the_slow_modules_run_after_the_rest_and_never_begin_past_the_budget`, `tools/untested.py`; mutant: "the slow modules run after the rest fail" |
| A module `SLOW` names is slow | `tests/test_untested.py::test_the_slow_modules_run_after_the_rest_and_never_begin_past_the_budget`, `tools/untested.py`; mutant: "no module is slow" |
| A slow module that reaches the edit is named, last | `tests/test_untested.py::test_a_hunk_elsewhere_names_each_module_that_reaches_it_the_slow_ones_last`, `tools/untested.py`; mutant: "a slow module is left out" |
| An edit no test reaches is UNCHECKED and never run | `tests/test_untested.py::test_an_edit_no_test_reaches_is_unchecked_and_never_run`, `tools/untested.py`; mutant: "an edit no test reaches runs the tests" |
| An edit no test reaches is counted apart | `tests/test_untested.py::test_an_edit_no_test_reaches_is_unchecked_and_never_run`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "an edit no test reaches is not counted apart" |
| An edit no test reaches is UNCHECKED for that reason before it is parsed | `tests/test_untested.py::test_an_edit_no_test_reaches_is_unreached_before_it_is_parsed`, `tools/untested.py`; mutant: "an edit no test reaches is parsed first" |
| An uncovered edit no test reaches is warned of on its lines, as a survivor is | `tests/test_untested.py::test_a_large_hunk_no_test_reaches_is_unreached_and_warned_of`, `tests/test_untested.py::test_an_edit_no_test_reaches_is_unreached_before_it_is_parsed`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "an edit no test reaches is not warned of" |
