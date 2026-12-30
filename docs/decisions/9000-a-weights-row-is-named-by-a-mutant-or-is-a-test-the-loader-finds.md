# 9000. A weights row is named by a mutant or is a test the loader finds

Status: accepted. 2026-12-30, the Solution Architect; issue 2652. Extends decisions 2650 and 1451: which rows `tools/mutants_of/weights.json` may hold.

## Decision

A row of `tools/mutants_of/weights.json` is named by some mutant, or is the exact id of a test the loader finds. `make tests` deals such a test by its row, as decision 2650 says, though no mutant names it. A class or module row that no mutant names is refused: it weighs none of its tests. A stale row is refused, as decision 1451 said.

`tests/test_tools.py::Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names` holds the exact form.

Limits:
- Rows are timed from CI's legs: each leg's total is shared among its tests by a desk run. A row of the simulators is its test's leg time divided by 8.5. A test whose time does not grow with its seeds keeps its 40-seed row, because a leg/8.5 row would under-weight it on the shards.

## Why

Decision 1451 refused a row that no mutant names, to catch stale rows, when the mutant shards alone read the file. Decision 2650 made every test the loader finds a reader, but tests that no mutant names kept the floor, and 89 of them take over 5 s on CI. On run 52659429598 a leg was cut at its 22 minutes. Rows only for tests a mutant names were rejected: replayed, the slowest leg stayed at 884 s.

## Boundaries

| Boundary | Check |
|---|---|
| A row is named by a mutant or is a test the loader finds | `tests/test_tools.py::Mutants.test_the_shards_are_dealt_by_the_weight_of_what_each_mutant_names`, `tools/mutants_of/weights.json`, mutant: "a row of a class no mutant names is kept" |
