# 1946. A replaced record may name a file that is gone

Status: accepted. 2026-12-14, the Solution Architect's ruling on issue 1935. Extends records 0013 and 1825.

## Decision

A record whose Status's first paragraph opens "Status: replaced by" and a backtick may name, in its fixed words, a path, a test or a module that is no longer in this repo. `_references` in `tools/check_context.py` holds the exact form.

| Part of a replaced record | Read for what exists |
|---|---|
| The paragraph the Status opens, to its first blank line | Yes: the record that replaces it must exist. |
| The last cell of each table line under Boundaries | Yes: a Check cell may still change, so a name that is gone has a fix. |
| The title, the rest of the Status, the Decision, the Why, a Boundary cell | No. |

An accepted record is read whole, as is every other document. A bare issue number is still refused, and every Boundaries row still names a check that exists.

Limits: every replaced record gains this at once, whatever it named when it was accepted. A row added to a replaced record is read in its Check cell alone. In an export, where `tools/check_decisions.py` is skipped, a Status written "replaced by" and anything in backticks frees the record's other words.

## Why

A file a record named could never be deleted. `tools/check_decisions.py` fixes a record's Decision, and the context check refused a path that was gone, replaced or not. Record 1894 met it first: its early job was retired and the record replaced, yet removing the job's tool failed the checks. A stub kept to satisfy the check was rejected: dead code would stay, with its tests and mutants, and cost every merge group. Freeing the whole record was rejected: a Check cell and the Status can still be put right, and an exemption fails closed wherever an edit is possible.

## Boundaries

| Boundary | Check |
|---|---|
| A replaced record's Decision or Boundary cell names a path, test or module that is gone | `tests/test_tools.py::Context.test_a_replaced_record_may_name_a_file_that_is_gone`, `tools/check_context.py`; mutant: "a replaced record may name no file that is gone" |
| An accepted record that names one is refused | `tests/test_tools.py::Context.test_a_replaced_record_may_name_a_file_that_is_gone`, `tools/check_context.py`; mutant: "a record still accepted may name a file that is gone" |
| "Replaced" without "by", or past the first paragraph, frees nothing | `tests/test_tools.py::Context.test_a_replaced_record_may_name_a_file_that_is_gone`, `tools/check_context.py`; mutant: "a Status that says replaced by anywhere frees a record's words" |
| A replaced record's Check cell that names one is refused | `tests/test_tools.py::Context.test_a_replaced_record_may_name_a_file_that_is_gone`, `tools/check_context.py`; mutant: "a replaced record's Check cell may name a file that is gone" |
| A replaced record whose Status names a record that is gone is refused | `tests/test_tools.py::Context.test_a_replaced_record_may_name_a_file_that_is_gone`, `tools/check_context.py`; mutant: "a replaced record's Status may name a record that is gone" |
| Another document that opens "Status: replaced by" is read whole | `tests/test_tools.py::Context.test_a_replaced_record_may_name_a_file_that_is_gone`, `tools/check_context.py`; mutant: "any document that says replaced by may name a file that is gone" |
| A Status run into a heading, and a fenced table under Boundaries, are read as `tools/check_decisions.py` lets them change | `tests/test_tools.py::Context.test_a_replaced_record_may_name_a_file_that_is_gone`, `tools/check_context.py`; mutant: "a replaced record's Status ends at a heading" |
