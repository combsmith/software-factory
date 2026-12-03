# 1520. A sum of lists in a file of mutants is counted once, by its items

Status: accepted. 2026-12-03, the Solution Architect; issue 1388. Extends record 1495, whose bound on items it amends.

## Decision

`data` in `tools/check_decisions.py` reads a sum of lists whole, in `_summed`. Each list it adds is counted as it is built, and the list it makes is counted once, by its items. It walks the sum with a stack of its own.

| Kept | How |
|---|---|
| The bound | `DATA_ITEMS` stays 50,000 items. |
| Doubling | Each use of a name still counts it whole, so lists doubled by names are refused at that bound. |
| Tuples and texts | A sum of tuples is still counted at each `+` its source writes, and texts never join. |
| The reader | It still builds what the import builds, on every file. |

Limits:
- There is no second adjustment. A file still refused is over the bound, and is split or written smaller.
- A sum that parses but is longer than Python compiles (some thousands of values on Python 3.9) reads as data, but its import fails, and so does the check that the reader builds what the import builds.

## Why

Record 1495 let MUTANTS be a sum of lists and comprehensions, but the count took each `+` result again. A chain of n lists cost the sum of its prefixes, so the P-12 file, 9,908 items in 98 joins, counted 733,804. Read whole, it counts 38,655. Writing about 150k characters of rows out to work around a counting artefact was rejected.

## Boundaries

| Boundary | Check |
|---|---|
| A long sum of lists is counted once per item, past Python's own stack | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data_or_waits_on_the_list`, `tools/check_decisions.py`, mutant: "a sum of lists is counted at each +" |
| Lists doubled by a name are still refused at the bound | `tests/test_tools.py::Decisions.test_a_file_of_mutants_is_data_or_waits_on_the_list`, `tools/check_decisions.py`, mutant: "a name is counted once however often it is used" |
