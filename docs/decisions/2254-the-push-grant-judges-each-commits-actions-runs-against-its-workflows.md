# 2254. The push grant judges each commit's Actions runs against its workflows

Status: accepted. 2026-12-18, the Solution Architect; 2026-12-19, the Factory Builder, on the rebase over decision 2231. Issue 1930. Re-points decision 0239's first Boundary row to the runs read.

## Decision

`harness/push_loop.py`'s `granted` reads, for each commit after its reports, its Actions runs and the workflows at it, and judges them by `guards/grant.py`'s `ran`. No run beside an Actions suite that ran is unreadable. The workflows are read even where there is no run, so a commit with none to read fails closed.

Limits: a run is matched by its path, not the text that ran. Another repo's required workflow whose run gives a path seen here passes; an active `workflows` rule's refusal holds it. A pull request's merge ref runs the base's workflow files only where the base's list holds `.github/workflows/`. The need `read:grant.runs` grants no App anything: the opening Role's App holding `actions: read` is the Maintainer's, and stays owed.

A dynamic run on the default head, a Pages deployment or a Dependabot update among them, refuses every grant until main moves, and again at each scheduled update that finds main unmoved; for good where Pages builds from the default branch, as decision 0239's first Decision row holds; issue 2256 asks whether one builds no work branch. The runs are read on one page, so a head with 100 runs or more refuses until it moves, the default head until main moves (issue 2257). The runs are matched against the Actions suites only as no run beside a suite that ran; their counts are not compared (issue 2258).

## Why

Decision 0239 refuses the grant where anything the read cannot see builds on a branch. Code scanning's dynamic run, as P-35 recorded it, is one. Parts 1 and 2 built the read and the judge; nothing asked them.

## Boundaries

| Boundary | Check |
|---|---|
| A commit's run of no workflow seen at it, or a dynamic run, refuses the grant; no run beside an Actions suite that ran is unreadable | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `tests/test_settings.py::Grant.test_the_push_grant_asks_each_commits_actions_runs_and_its_workflows_after_its_reports`, `harness/push_loop.py`, mutant: "no run beside an Actions suite that ran is taken as none" |
| The workflows are read where a commit has no run, and a failed read refuses | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `tests/test_settings.py::Grant.test_the_push_grant_asks_each_commits_actions_runs_and_its_workflows_after_its_reports`, `harness/push_loop.py`, mutant: "no run skips the read of the workflows" |
