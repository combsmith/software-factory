# 2517. The push grant lets a scan run stand only if its head repo is the repo

Status: accepted. 2026-12-24, the Solution Architect and the Maintainer; issue 2464, after the re-read of trial P-117. Amends decision 2463's Decision and Limits, for code scanning's dynamic run alone.

## Decision

`adapters/settings.py`'s `workflow_runs` reads each run as `(event, path, branch, home)`, `home` its `head_repository`'s `full_name`, None where GitHub gives no repository or no name. `guards/grant.py`'s `ran` takes the repo the grant is asked of, and lets code scanning's dynamic run on the base stand only where its `home` is that repo, as GitHub writes it. One from another repo, or from none, refuses with `grant_run_outside`. `harness/push_loop.py` hands `ran` the repo it reads. All else in decision 2463 stands.

Limits: P-117's re-read was of one repo and the runs it lists. No fork's pull request was read, so what a fork's scan run gives as its branch and repository is not known. A repo named in another case than GitHub writes it refuses. `home` is read of every run and judged of a dynamic one alone. The fields show what a run names, not what it checked out.

## Why

Decision 2463 admitted a scan run by its branch's name alone, and a fork's branch can bear the base's name; its Limits left the run's repository unread (issue 2464). Decision 0239 refuses the grant where the read cannot see what builds on the branches, so a run not shown to be the repo's own refuses. P-117's re-read found all 199 dynamic runs the canary lists, 152 of them code scanning's, naming the canary as their head repository, none missing; so the rule holds back no grant seen there. `adapters/passes.py` and `adapters/records.py` already count a run only where its head repository is the repo.

## Boundaries

| Boundary | Check |
|---|---|
| Code scanning's dynamic run on the base lets the grant stand only where its head repository is the repo the grant is asked of | `tests/test_guards.py::Grant.test_code_scannings_run_on_the_base_from_another_head_or_none_refuses_the_grant`, `guards/grant.py`, mutant: "code scanning's run on the base passes from any head" |
| One whose head repository is another repo, or none, refuses with `grant_run_outside` | `tests/test_guards.py::Grant.test_code_scannings_run_on_the_base_from_another_head_or_none_refuses_the_grant`, `guards/grant.py`, mutant: "code scanning's run on the base passes from no head" |
| A run's head repository is read as GitHub gives it, null or absent as none; another type or an empty name is `workflow_runs_unreadable` | `tests/test_settings.py::WorkflowRuns.test_a_commits_actions_runs_are_read_with_each_event_path_and_branch`, `tests/test_settings.py::WorkflowRuns.test_actions_runs_not_read_whole_are_unreadable`, `adapters/settings.py`, mutant: "a run's head repository's name of another type is read" |
| `ran` handed a repo that is no text is `grant_unreadable` | `tests/test_guards.py::Grant.test_runs_or_paths_in_no_shape_the_port_gives_are_unreadable`, `guards/grant.py`, mutant: "a repo no repository's name is judged" |
| The push loop hands `ran` the repo it reads | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `tests/test_settings.py::Grant.test_the_push_grant_asks_each_commits_actions_runs_and_its_workflows_after_its_reports`, `harness/push_loop.py`, mutant: "the runs are judged as another repo's" |
