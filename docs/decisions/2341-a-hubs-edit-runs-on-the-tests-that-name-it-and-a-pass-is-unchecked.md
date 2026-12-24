# 2341. A hub's edit runs on the tests that name it, and a pass is unchecked

Status: accepted. 2026-12-19, the Solution Architect. Issue 2277, its second part. Amends decision 0166's row `The tests run first`, and decision 2298's rows `The tests run first` and `What is left`.

## Decision

| What | Decided | Because |
|---|---|---|
| The tests run first | A path in `HUBS` with a named set runs that set alone; elsewhere, 2298's | All 71 replay hunks over budget or a 600 s ERROR were in these seven |
| The hubs | `HUBS` in `tools/untested.py`: `tools/verify.py` 28, `tools/check_writes.py` 12, `tools/mutants.py` 10, `tools/check_trials.py` 9, `tools/check_purity.py` 6, `tools/walk.py` 4, `tools/untested.py` 2 | In the base's tool, no head moves itself in or out (decision 0023) |
| Joining | A path whose hunks end over budget or a 600 s ERROR on the full reach, in a replay or 589's weekly list | A count of reaching tests tracks no cost, nor do weights (decision 1451) |
| The named set | Its mutant lists' tests, and test methods reaching it, directly or by a module's helper, in cases of modules importing it | Written for it; the helper loop copies `first_tests`' |
| A pass | UNCHECKED, counted as `narrowed`, never warned of; a kill, FLAKY or ERROR stands | A kill needs one test (0166's `A kill`); part of the reach claims no survivor |
| Fail closed | The reach runs where `tools/mutants_of/common.py` or a list is not data, code imports the folder, or a test is unparsable | Decision 2307's `Fail closed` |
| The shares | At the desk on 2298's seven, the guard lifted at old heads: over budget or a 600 s ERROR on 72 of 95 hunks, then 25; killed 17, then 53; 9 now unchecked, all survivors on the whole suite | Gates nothing; CI's first week confirms it on issue 589 |
| Limits | Kept by hand, it goes stale; an unlisted hub runs its reach. A named run past `TIMEOUT` is an ERROR. If CI's first week shows ERRORs outside it, a later record deals the reach into parts | The desk is not CI |

## Why

A hub's hunks ended over budget or in error on every change, hiding survivors.

## Boundaries

| Boundary | Check |
|---|---|
| An edit of a file `HUBS` does not name runs on its reach | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a file HUBS does not name is a hub" |
| An edit of a hub file runs on its named set | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a hub file runs on every test that reaches it" |
| A hub file none names runs on its reach | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a hub file none names is narrowed" |
| A pass of the named set is UNCHECKED | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a pass of the tests that name a hub file is a survivor" |
| A kill by the named set stands | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a kill of the tests that name a hub file is unchecked" |
| A pass of the named set is counted apart | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a narrowed hunk is not counted" |
| A large hunk whose mutants pass the named set is UNCHECKED as narrowed, not over budget | `tests/test_untested.py::test_a_large_hunk_of_a_hub_file_whose_mutants_pass_the_tests_that_name_it_is_unchecked_as_such`, `tools/untested.py`; mutant: "a large hunk unchecked by the tests that name it is over budget" |
| A mutant list names a test for its own target alone | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a mutant of another file names a hub file's tests" |
| A test module that imports the hub's module names its methods | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a test module that imports a hub file's module names no test" |
| A test method that does not reach the hub's module is not named | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a test method that does not reach a hub file's module is named" |
| A class unittest does not run names no test | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a class unittest does not run names a hub file's tests" |
| A test method that reaches the hub's module by a helper is named | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a test method that reaches a hub file's module by a helper is not named" |
| None is named while `tools/mutants_of/common.py` is not data | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a hub file is named with no common.py read as data" |
| None is named while a list is not data | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a list of mutants not data is passed over in naming a hub file's tests" |
| None is named while code outside `tests/` imports `tools/mutants_of/` | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a hub file is named while code imports the lists" |
| None is named while a list is not one `tools/mutants.py` runs | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a list tools/mutants.py would not run is passed over in naming a hub file's tests" |
| None is named while a test module cannot be parsed | `tests/test_untested.py::test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked`, `tools/untested.py`; mutant: "a test module that cannot be read is passed over in naming a hub file's tests" |
| Each hub is a file | `tests/test_untested.py::test_each_hub_is_a_file`, `tools/untested.py`; mutant: "a hub that is no file is listed" |
