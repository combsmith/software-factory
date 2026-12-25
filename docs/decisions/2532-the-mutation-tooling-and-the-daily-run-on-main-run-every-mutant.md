# 2532. The mutation tooling and the daily run on main run every mutant

Status: accepted. 2026-12-25, the Solution Architect's ruling on issue 1583, held by two more Boundary rows. Amends decision 1618.

## Decision

Two behaviours of decision 1618 now each have a Boundary row, with no change to the code.

| What | Decided |
|---|---|
| The tooling | A change to a file `RUN_ALL` of `tools/reached.py` lists reaches every mutant: the runner, the selection, what both import, the merge group and the daily run |
| The daily run | Once a day `.github/workflows/mutants-daily.yml` calls `.github/workflows/mutants-all.yml`, which runs every mutant on main's head; a survivor turns the run red |

Limits:
- A red scheduled run calls no person yet. GitHub sends a scheduled run's failure notice only to whoever last edited the schedule (decision 0106), and the schedule's actor is `github-merge-queue[bot]`, so the notice reaches no one. Issue 1583's "calls a person on a survivor" is still owed (issue 2531).
- A change to one file of `tools/mutants_of/`, or one added there, reaches that file's own mutants and those whose target or file of mutants imports it, the loaders `BY_NAME` lists among them, not every mutant. One removed reaches every mutant. This is by design (decision 1618) and narrower than the words of issue 1583. Only the three shared files `RUN_ALL` lists reach every mutant on any change: `tools/mutants_of/__init__.py`, `tools/mutants_of/common.py` and `tools/mutants_of/weights.json`.

## Why

Issue 1583's done-when asks for a boundary test and a mutant for each behaviour. Decision 1618 named only the narrowed run and a fault in it. The tests and mutants for these two behaviours were already on main, but no record named these mutants. The rows could have gone into record 1618, but the two Limits here are new rulings, so they stand in a record of their own.

## Boundaries

| Boundary | Check |
|---|---|
| A change to the mutation tooling reaches every mutant | `tests/test_tools.py::MutantSelection.test_a_change_to_the_runner_the_selection_or_the_merge_group_reaches_every_mutant`, `tools/reached.py`; mutant: "a change to the selection reaches only the mutants it reaches" |
| The daily run on main runs every mutant, called only by its shim | `tests/test_tools.py::Workflows.test_the_daily_full_mutant_run_runs_every_mutant_on_a_schedule_and_its_shim_is_held`, `tools/check_workflows.py`; mutant: "any workflow may call the full mutant run" |
