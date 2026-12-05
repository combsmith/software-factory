# 1604. A new record's Status names the Maintainer or the Solution Architect

Status: accepted. 2026-12-05, the Solution Architect, adopted by the Factory Builder; issue 1603. Extends `docs/decisions/1166-a-new-record-is-a-short-why-log-held-to-a-word-budget.md`.

## Decision

From this record on, `tools/check_context.py` refuses a record whose Status names neither "the Maintainer" nor "the Solution Architect". The Factory Builder alone is not enough. Only the Status's first paragraph is read, as `tools/check_decisions.py` reads it, and words in backticks name no one. A Status later set to "replaced by" is left alone.

A record is for a ruling between alternatives, which `docs/development.md` defines. A fix, a hardened reading, a refactor, a data move or a speed-up goes in the pull request's Why, or at most in a new Boundary row on the record it serves.

Limits: the check reads that a ruler is named, not that they ruled, nor that the change needed a record. The rest of the definition is a practice.

## Why

Four of the last nine records, all on hardening a check, named the Factory Builder alone. They restated fixes that the code and the tests already hold, and each cost every later reader. A refusal of records from pull requests that touch only tools or tests was rejected: the body cap and the AGENTS.md cap are such pull requests, and both were real rulings.

## Boundaries

| Boundary | Check |
|---|---|
| From this record on, a Status that names neither the Maintainer nor the Solution Architect is refused | `tools/check_context.py`, `tests/test_tools.py::test_from_the_cutover_a_records_status_names_the_maintainer_or_the_solution_architect`, mutant: "a new record's Status may name no ruler" |
| A record before this one may name the Factory Builder alone | `tools/check_context.py`, `tests/test_tools.py::test_from_the_cutover_a_records_status_names_the_maintainer_or_the_solution_architect`, mutant: "a record before the ruler's cutover must name one" |
| A ruler named only in backticks is no ruler | `tools/check_context.py`, `tests/test_tools.py::test_from_the_cutover_a_records_status_names_the_maintainer_or_the_solution_architect`, mutant: "a ruler named in backticks counts" |
