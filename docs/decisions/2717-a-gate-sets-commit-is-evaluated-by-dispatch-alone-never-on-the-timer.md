# 2717. A gate set's commit is evaluated by dispatch alone, never on the timer

Status: accepted. 2026-12-31, the Solution Architect; issue 2661. Extends decisions 2662 and 2676; decision 0169's pool stays dispatches only.

## Decision

A scheduled eval run stops before any credential where the commit's configuration names a gate set. `timed` in `harness/eval/__init__.py` holds the stop.

| What | Decided |
|---|---|
| The pool | Dispatches alone, as `_dispatches` in `adapters/candidate.py` reads them. |
| The timer | A scheduled plan stops, `gate_set_named`, where `config/harness.json` at the commit has the key `gate_set`, whatever its value. |
| Unread | A configuration not read as an object stops the plan, `config_unreadable`. |
| The cut | A person dispatches a gate set's eval three times on the commit, as the release skill says; a person's dispatch is the override (ruling 4′ on issue 197). |

Limits:
- A gate set's evidence never comes from the timer; that a person starts each dispatch is the release skill's practice, which no check holds.
- Each weekday tick on such a commit still starts and fails a run: a red run of minutes, with no model spend.
- Several timed runs per commit would need the Maintainer's ruling.

## Why

One timed run a day cannot reach the pool's least of three runs, so each tick would pay for a run that never counts. Pooling timed runs in `_dispatches` was rejected: a pool chosen without a person is a best of several (decision 0169).

## Boundaries

| Boundary | Check |
|---|---|
| A scheduled run stops where the configuration names a gate set | `tests/test_evals.py::EvalJob.test_a_scheduled_run_stops_where_the_configuration_names_a_gate_set`, `harness/eval/__init__.py`; mutant: "a scheduled run evaluates a gate set's commit" |
| A configuration not read as an object stops the plan | `tests/test_evals.py::EvalJob.test_a_scheduled_run_stops_where_the_configuration_names_a_gate_set`, `harness/eval/__init__.py`; mutant: "a scheduled run reads a configuration of no object" |
