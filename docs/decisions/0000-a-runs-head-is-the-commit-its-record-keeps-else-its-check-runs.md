# 0000. A Run's head is the commit its record keeps, else its check run's

Status: accepted. 2026-12-18, the Solution Architect; issue 2064. Extends decision 2068, and amends its rows on the read and on a head settled as none.

## Decision

| What | Decided |
|---|---|
| The field | `applied/1` may keep `head`, a full commit: the commit apply read, on the content its Run was admitted on. It is optional; a record without it is read as before. |
| The read, amended | A Run's head is the `head` its record keeps, where that is a full commit, and no check run is read for it. Else it is the commit of the check run its apply landed, as decision 2068 reads it. |
| Settled none, amended | A Run whose record keeps a head has that head, though it landed no check run. Else a head settled as none stays as decision 2068 has it. |
| No cross-check | A kept head is not compared with its check run's commit. A record that keeps none is read as decision 2068 reads it. One whose head is not a full commit is malformed, and refused whole as any is; `posted_on` passes over such a value too. |
| The order | This reader comes first. The writer, in `harness/`, is cut at least one Release later, since an earlier Release's reader refuses a record with a field it does not know. Once the writer is cut, `next` is not rolled back past this reader's Release. |

`adapters/closed.py` `posted_on` holds the exact form, and `schemas/applied.schema.json` the field. Limits: no apply writes the field yet, so nothing changes until its writer lands. A kept head is the record's word alone; it is not checked against GitHub. The writer keeps it only where its read again found the content it was admitted on; its own record says so.

## Why

Most later Runs land no check run, so decision 2068 settles their heads as none and their outcomes are never read. Apply reads the item's head before it acts. Keeping that head lets the outcome job compare the Run with no read of GitHub, for any Run whose record keeps one.

## Boundaries

| Boundary | Check |
|---|---|
| A head the record keeps is the Run's head, over its check run's commit | `tests/test_adapters.py::PushedLines.test_a_head_the_record_keeps_is_the_runs_head_and_no_check_run_is_read`, `adapters/closed.py`; mutant: "a head the record keeps is passed over" |
| A kept head that is no full commit is not taken | `tests/test_adapters.py::PushedLines.test_a_head_the_record_keeps_is_the_runs_head_and_no_check_run_is_read`, `adapters/closed.py`; mutant: "a head the record keeps that is no full commit is taken" |
| A kept head longer than a commit is not taken | `tests/test_adapters.py::PushedLines.test_a_head_the_record_keeps_is_the_runs_head_and_no_check_run_is_read`, `adapters/closed.py`; mutant: "a head the record keeps is taken by its first 40 characters" |
| A Run whose record keeps a head has no check run read | `tests/test_adapters.py::PushedLines.test_a_head_the_record_keeps_is_the_runs_head_and_no_check_run_is_read`, `adapters/closed.py`; mutant: "a head the record keeps still has its check run read" |
