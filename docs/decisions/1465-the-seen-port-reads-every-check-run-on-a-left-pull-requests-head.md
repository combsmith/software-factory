# 1465. The seen port reads every check run on a left pull request's head

Status: accepted. 2026-12-02, the Factory Builder; issue 1443. Extends record 1444.

## Decision

The seen port lists the check runs on the head of a pull request that left with `filter=all`. It reads every run, one that a later run of its name replaced among them. A run is a write only where it started inside the window from `since`; an earlier one is left out, as before.

The facts port keeps reading the head's status rollup, which holds the latest run of each name in each check suite. A replaced run is not the head's outcome, so the Kernel needs none.

`_check_runs` in `adapters/seen.py` and `read` in `adapters/checks.py` hold the exact forms.

Limits:
- An open pull request's replaced runs are reconciled only once it leaves, and then only those started inside the window.
- A status run the Controller made twice on one head is now seen; one whose Effect holds no key is unmatched.
- Only the head a pull request left on is read: runs on its earlier heads are not.

## Why

GitHub's default list keeps only the latest run of each name in each suite, so a Factory App's replaced run was never matched to an Effect, and never alarmed. Pull request 1436's head listed 107 runs by default and 110 with `filter=all`. `adapters/effects.py` already reads with `filter=all`, as trial P-12 found. Moving the facts port to every run was rejected: a replaced failing run would read as the head's outcome.

## Boundaries

| Boundary | Check |
|---|---|
| A left pull request's replaced check run is read, and is a write when it started inside the window | `tests/test_reconcile.py::SeenPort.test_a_left_items_replaced_check_run_is_seen_inside_the_window_alone`, `adapters/seen.py`, mutant: "a left item's check runs are the latest of each name in each suite" |
| A replaced run that started before the window is no write, and the read stays whole | `tests/test_reconcile.py::SeenPort.test_a_left_items_replaced_check_run_is_seen_inside_the_window_alone`, `adapters/seen.py`, mutant: "a check run started before the window is a write" |
| The facts port keeps the latest run of a name in each suite, never the replaced one | `tests/test_adapters.py::Contract.test_the_facts_port_keeps_the_latest_run_of_a_name_in_each_suite`, `adapters/checks.py`, mutant: "the checks port keeps one run of each name" |
