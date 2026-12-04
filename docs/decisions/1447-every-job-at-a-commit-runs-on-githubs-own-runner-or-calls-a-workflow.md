# 1447. Every job at a commit runs on GitHub's own runner or calls a workflow

Status: accepted. 2026-12-02, the Solution Architect; issue 1380. Narrows decision 1390's Limits, where a job with no secret ran anywhere.

## Decision

At a commit, the workflows guard refuses a push where any job of any workflow, secret or not, runs on a runner that no label of `HOSTED` names, word for word. A job that calls a workflow, naming no runner or steps of its own, passes here, and the workflow it calls is read where it stands. An expression, a `group:` mapping or a list, mixed or not, is refused as unreadable.

`_runner` and `refusal_at` in `guards/workflows.py` hold the exact form. Every job here runs on `ubuntu-24.04` or calls a workflow.

Limits:
- A call to another repo's workflow, or to the home repo's at a tag, is not followed.
- It reads the pushed commit's workflows. A pull request's run takes the base's too; handing those to the guard is its caller's.
- A larger runner of GitHub's under a label of its own needs a protected edit of `HOSTED`.
- There is no exception for one repo yet.

## Why

Record 1390 holds a job that holds a secret to GitHub's own runner. A job with no secret, started from a Role's work branch, could still run on a self-hosted runner. A later secret job on the same runner would then meet what that code left behind. A refusal of only the jobs that share a runner was rejected: the guard cannot see which runner a label reaches.

## Boundaries

| Boundary | Check |
|---|---|
| A job with no secret on a runner that no label of `HOSTED` names, in any workflow of the commit, refuses the push | `tests/test_guards.py::Gated.test_a_listed_workflow_no_work_branch_can_start_passes_whole`, `guards/workflows.py`, mutant: "a job that holds no secret runs anywhere at a commit" |
| A call that names a runner or steps of its own is refused | `tests/test_guards.py::Gated.test_a_listed_workflow_no_work_branch_can_start_passes_whole`, `guards/workflows.py`, mutant: "a call that names a runner of its own passes" |
| A job that calls a workflow passes the runner rule, and this repo's own workflows pass | `tests/test_guards.py::Gated.test_this_repos_own_workflows_pass_against_its_own_list`, `guards/workflows.py`, mutant: "a job that calls a workflow is held to a runner" |
