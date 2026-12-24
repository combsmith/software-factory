# 2463. The push grant lets code scanning's dynamic run on the base stand

Status: accepted. 2026-12-24, the Solution Architect; issue 2256, after trial P-117 (pull request 2459). Amends, for code scanning's dynamic run alone, decision 0239's first Decision row and its first Boundary row on Actions runs, and 2254's Limits.

## Decision

`adapters/settings.py`'s `workflow_runs` reads each run as `(event, path, branch)`, `branch` its `head_branch`, None where GitHub gives null. A branch that is neither a name nor null is unreadable. `guards/grant.py`'s `ran` takes the grant's base and lets a run stand where its event is `dynamic`, its path is `dynamic/github-code-scanning/codeql` and its own branch is that base. Every other dynamic run refuses, even on the base. `harness/push_loop.py` hands `ran` the base the grant is asked of, for each commit.

The run is judged on its own facts; no argument names the default head. A scan run on a work branch's commit names a pull request's ref or that branch, not the base, and refuses.

Limits: default setup, configured, refuses with `grant_scan_configured` before any run is read, so this applies only once default setup is off. A head the merge queue or a fast-forward made carries scan runs naming its queue or work branch, which refuse until main moves. P-117 read one repo, where `main` alone was protected; a run on another branch refuses. P-117 read only listed runs and no fork's pull request; a run's repository is not read (issue 2464). An absent `head_branch` reads as null. The grant's base is the configured one, not checked against the repo's default branch. No decision keys on a run's `display_title`.

## Why

Decision 0239 refuses the grant where anything the read cannot see builds on the branches, and 2254 left every dynamic run on the default head refusing until main moved, with issue 2256 asking whether code scanning's builds a work branch. P-117 read the canary's 196 listed dynamic runs: code scanning's 150 name `main` or a pull request's ref as their branch, none another. So a scan run naming the base builds no work branch, and refusing it held every grant until main moved.

## Boundaries

| Boundary | Check |
|---|---|
| Code scanning's dynamic run whose branch is the base lets the grant stand | `tests/test_guards.py::Grant.test_code_scannings_dynamic_run_on_the_base_alone_lets_the_grant_stand`, `tests/test_settings.py::Grant.test_the_push_grant_asks_each_commits_actions_runs_and_its_workflows_after_its_reports`, `guards/grant.py`, mutant: "code scanning's dynamic run on the base is refused" |
| Code scanning's dynamic run on a pull request's ref, another branch or none refuses with `grant_run_outside` | `tests/test_guards.py::Grant.test_code_scannings_dynamic_run_on_the_base_alone_lets_the_grant_stand`, `tests/test_settings.py::Grant.test_the_push_grant_asks_each_commits_actions_runs_and_its_workflows_after_its_reports`, `guards/grant.py`, mutant: "code scanning's dynamic run passes on any branch" |
| Any other dynamic run refuses, on the base too, and so does a run of code scanning's path of another event | `tests/test_guards.py::Grant.test_code_scannings_dynamic_run_on_the_base_alone_lets_the_grant_stand`, `guards/grant.py`, mutant: "any dynamic run on the base passes" |
| A run's branch is read as GitHub gives it, null as none; one neither a name nor null is `workflow_runs_unreadable` | `tests/test_settings.py::WorkflowRuns.test_a_commits_actions_runs_are_read_with_each_event_path_and_branch`, `tests/test_settings.py::WorkflowRuns.test_actions_runs_not_read_whole_are_unreadable`, `adapters/settings.py`, mutant: "a run's branch of another type is read" |
| The push loop hands `ran` the base the grant is asked of | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `tests/test_settings.py::Grant.test_the_push_grant_asks_each_commits_actions_runs_and_its_workflows_after_its_reports`, `harness/push_loop.py`, mutant: "the run's branch is handed as the base" |
