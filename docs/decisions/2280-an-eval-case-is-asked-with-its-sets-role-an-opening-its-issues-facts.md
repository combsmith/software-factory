# 2280. An eval case is asked with its set's Role; an opening, its issue's facts

Status: accepted. 2026-12-19, the Solution Architect; issue 2253. Amends the rows "The Task" and "A case that is no Run's" of decision 0120, as decision 0150 keeps them. Serves decision 1203.

## Decision

A case's Task is given `roles/<role>.json`, `<role>` being the Role of the set the plan read, not `roles/pr-review.json` alone. A set with no manifest that reads stops the step, `manifest_unreadable`, as a missing one did; a case of another Role is `not_this_set`. An opening case's facts are its issue's, `issue-facts/1`, unfilled; it carries no diff and no `opening` field, is admitted at the facts' branch as the Kernel admits one, and its head is that branch's, or the base where none is pushed. `eval-case/1` types facts by Intent: an opening's are `issue-facts/1`, any other's `facts/1`, and only an opening is of an issue; the job reads a case's facts by the same kind, so facts of the wrong kind are `facts_not_current`.

Limits: no Role opens pull requests yet, so the test uses a fixture manifest, and the example's expected answer is a review's shape, a placeholder until an opening's answer is defined. The reviewer's check that an opening's item is an issue is unreachable and has no mutant: whole `facts/1` carries no `complete.branch` or `branch_head`, so `readable_head` refuses it, and broken facts are refused by `from_admission`.

## Why

An opening case asked with the reviewer's manifest measures a Task no live opening Run is given (design §3.14). Decision 1203 makes an opening Role wait on an eval case, so this cannot wait on one.

## Boundaries

| Boundary | Check |
|---|---|
| An opening is asked with its set's Role's manifest | `harness/eval/run.py`, `tests/test_evals.py::EvalJob.test_an_opening_case_builds_its_task_at_its_facts_branch_as_a_live_one_is`; mutant: "every set is asked with the reviewing Role's manifest" |
| A case of another Role than the set's is `not_this_set` | `harness/eval/run.py`, `tests/test_evals.py::EvalJob.test_an_opening_case_builds_its_task_at_its_facts_branch_as_a_live_one_is`; mutant: "a case of another Role than the set's is asked" |
| The step asks with the plan's Role | `harness/eval/run.py`, `tests/test_evals.py::EvalJob.test_the_step_gives_each_case_the_release_dispatched_and_a_fresh_run`; mutant: "the step asks with the default Role's manifest" |
| An issue's facts are held to `issue-facts/1` | `harness/eval/__init__.py`, `tests/test_evals.py::EvalJob.test_an_opening_case_builds_its_task_at_its_facts_branch_as_a_live_one_is`; mutant: "an issue's facts are held to facts/1" |
| An issue's case carries no diff | `harness/eval/__init__.py`, `tests/test_evals.py::EvalJob.test_an_opening_case_builds_its_task_at_its_facts_branch_as_a_live_one_is`; mutant: "an issue's case may carry a diff" |
| A set with no manifest stops the step | `harness/eval/run.py`, `tests/test_evals.py::EvalJob.test_an_opening_case_builds_its_task_at_its_facts_branch_as_a_live_one_is`; mutant: "a set with no manifest is asked" |
| An opening's head is its branch's | `harness/eval/run.py`, `tests/test_evals.py::EvalJob.test_an_opening_case_builds_its_task_at_its_facts_branch_as_a_live_one_is`; mutant: "an opening case's head may be other than its branch's" |
| An opening's facts are `issue-facts/1` alone | `schemas/eval-case.schema.json`, `tests/test_evals.py::EvalJob.test_an_opening_case_builds_its_task_at_its_facts_branch_as_a_live_one_is`; mutant: "an opening's facts are held to facts/1 as well" |
| Any other Intent's facts are `facts/1` | `schemas/eval-case.schema.json`, `tests/test_evals.py::TheSet.test_a_case_dropped_under_evals_in_any_file_is_caught`; mutant: "another Intent's facts are held to no schema" |
| Only an opening is of an issue | `schemas/eval-case.schema.json`, `tests/test_evals.py::TheSet.test_a_case_dropped_under_evals_in_any_file_is_caught`; mutant: "a review may be of an issue" |
