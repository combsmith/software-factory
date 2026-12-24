# 2307. Untested skips a file of mutants the checks read as data

Status: accepted. 2026-12-19, the Solution Architect, issue 2291. Amends decision 0166's rows `What is read`, `The tests run first` and `The budget`.

## Decision

| What | Decided | Because |
|---|---|---|
| What is read | A file at the top of `tools/mutants_of/`, named as `check_decisions` reads one, that its `data` reads as data at the head, is never read. Each hunk is counted apart, `data_file`. `data_file` in `tools/untested.py` holds the form | Records 1605 and 1608: such a file is data, and the runner imports none |
| No code reads it | A file outside `tests/` and the folder that imports it, under any top folder or cannot be parsed to tell, makes every file there code | No check stops code importing `tools/mutants_of/common.py`; the scan of the head stands in |
| Fail closed | A file `data` refuses, one below the folder or not so named, a package file binding a name, and every file but `tools/mutants_of/__init__.py` while the head's `tools/mutants_of/common.py` is not data, are code | Decision 0023: the base's tool judges what is data |
| The tests run first | None for a file of data: it is never UNCHECKED "no test reaches it" | No test reaches a file no code imports |
| The budget | Skipped whatever the budget: reading it runs nothing, and `data` bounds it | A skip past the budget costs no run |
| Who judges it | `check_decisions` (record 1427) and the merge group's mutant run (record 0182) | They read data; `untested` reads code |

Limits: an entry naming the wrong text or test is the mutant run's. A dynamic import, a read by path, or a use outside Python is not seen.

## Why

`untested` read these files as code, which no test reaches. On the desk replay of record 2298, 224 of 404 hunks, in 12 of 20 pull requests, were such hunks, all UNCHECKED "no test reaches it". Of week 4's 189 pull requests that change Python outside `tests/`, 181 touch that folder. A file that is not data is still read.

## Boundaries

| Boundary | Check |
|---|---|
| A file of mutants that is data is never read, and its hunks are counted apart | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a file of mutants that is data is read" |
| A file of mutants is skipped as data past the budget too | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a file of mutants that is data is read" |
| A file of mutants that is not data is read as code | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a file of mutants that is not data is skipped" |
| A file below the folder, or not named as a module, is read as code | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a file of mutants not named as a module is skipped as data" |
| A file of mutants is read with the head's `tools/mutants_of/common.py`, and is code when that is not data | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a file of mutants is read with the base's common.py" |
| A package file that binds a name is code | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a package file of mutants that binds a name is data" |
| Code that imports the folder makes every file there code | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a file of mutants is skipped as data though code imports the folder" |
| An import of the folder is found in any form | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "an import of the folder of mutants in code is passed over" |
| A file that cannot be parsed is taken to import the folder | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a file that cannot be read is taken to import no file of mutants" |
| A test module's import of the folder leaves it data | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a test module's import of the folder of mutants keeps it from being data" |
| A file outside the folder, though its path holds a like name, is read as code | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a file outside the folder of mutants is skipped as data" |
| A trailer may name a hunk of a file of data | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "a hunk of a file of mutants is no hunk a trailer may name" |
| An import with `tools/` as the top folder is seen | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`, `tools/untested_verdict.py`; mutant: "an import of the folder of mutants from tools/ as the top folder is passed over" |
| Code that reaches the folder through a module in `tests/` makes it code | `tests/test_untested.py::test_code_that_reaches_the_mutants_folder_through_a_test_helper_makes_it_code`, `tools/untested_verdict.py`; mutant: "code that reaches the folder of mutants through a module in tests/ is passed over" |
| A star import loads the modules of a package below the top | `tests/test_untested.py::test_code_that_reaches_the_mutants_folder_through_a_test_helper_makes_it_code`, `tools/untested_verdict.py`; mutant: "a star import below the top package is taken to load none of its modules" |
| A star import loads the modules of its package at any depth | `tests/test_untested.py::test_code_that_reaches_the_mutants_folder_through_a_test_helper_makes_it_code`, `tools/untested_verdict.py`; mutant: "a star import two packages below the top is taken to load none of its modules" |
