# 0000. Untested skips a file of mutants the checks read as data

Status: accepted. 2026-12-19, the Solution Architect, issue 2291. Amends decision 0166's rows `What is read`, `The tests run first` and `The budget`.

## Decision

| What | Decided | Because |
|---|---|---|
| What is read | A file directly in `tools/mutants_of/` that the base's `check_decisions.data` reads as data at the head, with the head's `tools/mutants_of/common.py`, is never read. Each hunk of it is counted apart, `data_file`. `data_file` in `tools/untested.py` holds the form | Records 1605 and 1608: such a file is data, and no code imports it |
| Fail closed | A file that `data` refuses, one below the folder, and every file when the head's `tools/mutants_of/common.py` is not data, is read as code, as before | Decision 0023: the base's tool judges what is data |
| The tests run first | None, for a file of data: its hunks are never run, so never UNCHECKED "no test reaches it" | No test can reach a file that nothing imports |
| The budget | A file of data is skipped whatever the budget: reading it runs nothing, and `data` bounds its bytes and items | A skip past the budget costs no run |
| Who judges it | Its entries stay judged by `check_decisions` (record 1427) and by the merge group's mutant run (record 0182) | Those read data; `untested` reads code |

Limits: a change of an entry that names the wrong text or test is caught by the mutant run, not here.

## Why

`untested` read each hunk of these files as code, and no test reaches one. On the desk replay of record 2298, 224 of 404 hunks, in 12 of 20 pull requests, were such hunks, all UNCHECKED "no test reaches it". Of week 4's 189 pull requests that change Python outside `tests/`, 181 touch that folder. Reading their entries for literals alone was kept for a file that is not data.

## Boundaries

| Boundary | Check |
|---|---|
| A file of mutants that is data is never read, and its hunks are counted apart | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`; mutant: "a file of mutants that is data is read" |
| A file of mutants is skipped as data past the budget too | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`; mutant: "a file of mutants is skipped as data only within the budget" |
| A file of mutants that is not data is read as code | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`; mutant: "a file of mutants that is not data is skipped" |
| A file below the folder of mutants is read as code | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`; mutant: "a file below the folder of mutants is skipped as data" |
| A file of mutants is read with the head's `tools/mutants_of/common.py`, and is code when that is not data | `tests/test_untested.py::test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read`, `tools/untested.py`; mutant: "a file of mutants is read with the base's common.py" |
