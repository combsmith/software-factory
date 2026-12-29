# 2662. Scheduled evals count for the gate only if each succeeded first time

Status: accepted. 2026-12-29, the Solution Architect; issue 2655, part 1 of issue 2654. Extends decisions 0073 (ruling 4″) and 0169.

## Decision

Until a gate set is named, the gate reads the newest successful eval run on the commit, a dispatch or a scheduled run; `_run` in `adapters/candidate.py` holds the form.

| What | Decided |
|---|---|
| A dispatch | Counts at any attempt, as before: a dispatch is the Maintainer's own, and best of several stays open (0169's residual). |
| A scheduled run | Counts as a dispatch does, if every scheduled run on the commit is a first attempt that succeeded. |
| A trace | Any other scheduled run on the commit, failed, running or tried again, leaves a trace: no scheduled run then counts; a dispatch still does. |
| An attempt with no number | A scheduled run whose `run_attempt` is no integer closes the list, `eval_not_run`. |
| Any other event | Closes the list, `eval_not_run`, as before. |

Limits:
- No workflow runs the eval on a timer yet, so this changes no cut; a timer's spend, which 0053 refuses, is the Maintainer's.
- A gate set's pool still lists dispatches alone, so unattended cuts stop once a set is named (issue 2661).
- One flaky scheduled failure stops unattended cuts on that commit until `main` moves or the Maintainer dispatches.
- Past 100 runs on a commit the list is not read whole and nothing counts, a dispatch included; issue 2656's timer runs at most once a commit, well under that.

## Why

A cut waits on the Maintainer's dispatch, though ruling 4′ makes a person's approval an override only. A scheduled run that fails must leave a trace, as 0169 has it, or a later tick on the same commit makes the gate the best of several with no person. Only a dispatch, the Maintainer's own, may try a commit again. Closing the whole gate on a trace was rejected: the trace closes only the scheduled path, so the Maintainer's dispatch still serves.

## Boundaries

| Boundary | Check |
|---|---|
| A scheduled run counts while every one on the commit succeeded on its first attempt | `tests/test_release_step.py::Candidate.test_scheduled_evals_count_only_if_each_on_the_commit_succeeded_on_its_first_attempt`, `adapters/candidate.py`; mutant: "a scheduled eval is no evidence" |
| A scheduled run tried again closes the scheduled path | `tests/test_release_step.py::Candidate.test_scheduled_evals_count_only_if_each_on_the_commit_succeeded_on_its_first_attempt`, `adapters/candidate.py`; mutant: "a scheduled eval tried again counts" |
| A failed scheduled run closes the scheduled path | `tests/test_release_step.py::Candidate.test_scheduled_evals_count_only_if_each_on_the_commit_succeeded_on_its_first_attempt`, `adapters/candidate.py`; mutant: "a failed scheduled eval leaves no trace" |
| A scheduled run still running closes the scheduled path | `tests/test_release_step.py::Candidate.test_scheduled_evals_count_only_if_each_on_the_commit_succeeded_on_its_first_attempt`, `adapters/candidate.py`; mutant: "a scheduled eval still running leaves no trace" |
| A dispatch counts beside a failed scheduled run | `tests/test_release_step.py::Candidate.test_scheduled_evals_count_only_if_each_on_the_commit_succeeded_on_its_first_attempt`, `adapters/candidate.py`; mutant: "a dispatch beside a failed scheduled eval is passed over" |
| A scheduled run's attempt told by no integer closes the list | `tests/test_release_step.py::Candidate.test_scheduled_evals_count_only_if_each_on_the_commit_succeeded_on_its_first_attempt`, `adapters/candidate.py`; mutant: "a scheduled eval's attempt need not be a number" |
| A dispatch's attempt is not asked | `tests/test_release_step.py::Candidate.test_scheduled_evals_count_only_if_each_on_the_commit_succeeded_on_its_first_attempt`, `adapters/candidate.py`; mutant: "a dispatch's attempt is asked" |
