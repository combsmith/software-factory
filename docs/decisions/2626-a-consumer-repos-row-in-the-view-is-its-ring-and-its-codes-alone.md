# 2626. A Consumer repo's row in the view is its ring and its codes alone

Status: accepted. 2026-12-28, the Solution Architect; issue 401, part 2. Extends decision 2622.

## Decision

| What | Decided |
|---|---|
| The document | `view-consumers/1`, `schemas/view-consumers.schema.json`: a document of the pass, carrying its pass and Release as `view-meta/1` and `view-items/1` do. Its counter-examples are in `examples/invalid/`. |
| A row | One to each Consumer repo, by name with case ignored: the repo, its ring and its sorted codes, each once. No code means ready. A repo given twice, in any case, is refused. |
| The codes | An enum that a test holds equal to `controller/consumers.py`'s `CODES`, so the table carries no text. |
| The builder | `controller/consumers.py`, `view`, pure: entries and their codes in, the document out. |

Limits: nothing calls the builder in a pass, nor writes the view's file, nor validates it where it is written. Nothing reads the facts from GitHub, and no Consumer has an entry file.

## Why

Design section 8.4 names the view's file of Consumer repos as each Consumer repo's ring and what its readiness check finds missing. Fixing its shape first sets the contract the reads and the wiring must meet. Codes alone keep the published view free of text from outside, as the rest of the feed is.

## Boundaries

| Boundary | Check |
|---|---|
| Rows in the order of the repo's name, case ignored | `tests/test_consumers.py::Table.test_the_table_holds_each_repo_by_name_with_its_ring_and_sorted_codes`, `controller/consumers.py`; mutant: "the table orders its repos by case" |
| The table's codes are the comparison's codes | `tests/test_consumers.py::Table.test_the_tables_codes_are_the_comparisons_codes`, `controller/consumers.py`; mutant: "the comparison has a code the table cannot carry" |
| Codes sorted once; ring carried | `tests/test_consumers.py::Table.test_the_table_holds_each_repo_by_name_with_its_ring_and_sorted_codes`, `controller/consumers.py`; mutant: "the table keeps a code given twice" |
| A repo given twice, in any case, is refused | `tests/test_consumers.py::Table.test_a_repo_given_twice_in_any_case_is_refused`, `controller/consumers.py`; mutant: "the table takes a repo given twice" |
