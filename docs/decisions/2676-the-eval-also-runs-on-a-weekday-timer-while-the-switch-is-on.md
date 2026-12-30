# 2676. The eval also runs on a weekday timer while the switch is on

Status: accepted. 2026-12-29, the Solution Architect; issue 2656, part 2 of issue 2654. Amends decision 0053's job row: the eval is no longer "not on a timer".

## Decision

eval.yml runs on the Maintainer's dispatch, as before, and on a weekday schedule; `EVAL_SCHEDULE` and `EVAL_IF` in `tools/check_workflows.py` hold its form, and `timed` in `harness/eval/__init__.py` its plan.

| What | Decided |
|---|---|
| The timer | `37 19 * * 1-5`: weekdays, off the hour and outside 06:00 to 09:00 Pacific. |
| The switch | A scheduled run's job runs only while `FACTORY_RELEASE_AUTO` is `true` and no Pause is set, as the release's schedule does, and on its first attempt alone. |
| What it judges | The next patch of `next`'s major, as a scheduled cut names it, with the review Intent's set; a dispatch still names both. |
| A commit done | The plan stops before any credential where the commit is a Release or the eval job has another run on it, a skipped one among them. |
| Unread | A tag list, run list missing the run itself, ring file or run id not read whole stops the plan. |
| Its token | The job's own, `actions: read` and `contents: read`, given to the plan alone. |

Limits:
- Inert until the Maintainer sets `FACTORY_RELEASE_AUTO`; the switch, and the timer's spend, are his.
- A merge between the eval and the cut's timer goes unevaluated; issue 2657, which chains the cut to this eval, lands before the switch.
- `vars` merges org and repo, so a repo value of `FACTORY_PAUSED` hides the org's (issue 2186).
- A stop fails the run: a red run, and a trace closing the commit's scheduled path (decision 2662); a dispatch still serves.
- The guard spares the spend only; the gate's is decision 2662's trace.

## Why

A cut on its timer waits on an eval run that only the Maintainer started, so an unattended cut never had its evidence. 0053 kept the eval off a timer for its spend; the switch keeps that spend his, and a commit is evaluated once.

## Boundaries

| Boundary | Check |
|---|---|
| The schedule is the one cron, word for word | `tests/test_evals.py::TheSet.test_the_eval_workflow_names_each_credential_in_one_step_alone`, `tools/check_workflows.py`; mutant: "the eval job may run on any schedule" |
| A scheduled run waits on the switch, no Pause and a first attempt | `tests/test_evals.py::TheSet.test_the_eval_workflow_names_each_credential_in_one_step_alone`, `tools/check_workflows.py`; mutant: "the eval job's condition is free" |
| The job's token reads the actions and the contents, and writes nothing | `tests/test_evals.py::TheSet.test_the_eval_workflow_names_each_credential_in_one_step_alone`, `tools/check_workflows.py`; mutant: "the eval job may write the actions" |
| A scheduled run names the next patch itself | `tests/test_evals.py::EvalJob.test_a_scheduled_run_names_the_next_patch_and_stops_on_a_commit_released_or_evaluated`, `harness/eval/__init__.py`; mutant: "a scheduled run judges the dispatch's Release" |
| A released commit is not evaluated | `tests/test_evals.py::EvalJob.test_a_scheduled_run_names_the_next_patch_and_stops_on_a_commit_released_or_evaluated`, `harness/eval/__init__.py`; mutant: "a released commit is evaluated again" |
| A commit with another eval run is not evaluated | `tests/test_evals.py::EvalJob.test_a_scheduled_run_names_the_next_patch_and_stops_on_a_commit_released_or_evaluated`, `harness/eval/__init__.py`; mutant: "a commit with another eval run is evaluated again" |
| The run itself is not counted | `tests/test_evals.py::EvalJob.test_a_scheduled_run_names_the_next_patch_and_stops_on_a_commit_released_or_evaluated`, `adapters/candidate.py`; mutant: "a scheduled run counts itself" |
| A run list not read whole stops the plan | `tests/test_evals.py::EvalJob.test_a_scheduled_run_names_the_next_patch_and_stops_on_a_commit_released_or_evaluated`, `adapters/candidate.py`; mutant: "a list of eval runs read in part is read" |
| A run list without the run itself stops the plan | `tests/test_evals.py::EvalJob.test_a_scheduled_run_names_the_next_patch_and_stops_on_a_commit_released_or_evaluated`, `adapters/candidate.py`; mutant: "a list of eval runs without the run itself is read" |
| A run id not read whole stops the plan | `tests/test_evals.py::EvalJob.test_a_scheduled_run_names_the_next_patch_and_stops_on_a_commit_released_or_evaluated`, `harness/eval/__init__.py`; mutant: "a scheduled run's id need not be read" |
| A tag list not read stops the plan | `tests/test_evals.py::EvalJob.test_a_scheduled_run_names_the_next_patch_and_stops_on_a_commit_released_or_evaluated`, `harness/eval/__init__.py`; mutant: "a scheduled run's tags need not be read" |
