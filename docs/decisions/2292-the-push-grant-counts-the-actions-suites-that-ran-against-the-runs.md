# 2292. The push grant counts the Actions suites that ran against the runs

Status: accepted. 2026-12-19, the Solution Architect; issue 2258, after trial P-111. Extends decision 2254 and re-points its first Boundary row here; its sentence that the counts are not compared no longer holds.

## Decision

`guards/grant.py`'s `ran` takes a commit's suites and the Actions App's id beside its runs. Where more of the Actions App's suites ran, a count above zero, than the runs number, the runs are unreadable; fewer suites pass. It judges the shape first, then the count, then each run. `harness/push_loop.py` passes the suites it read for `reported`, and no longer judges no run beside a suite that ran itself.

Limits: a suite's count is its jobs', not its runs', so it counts once whatever the count. A suite with no run is not counted. A hidden run offset by a listed run whose suite has no check run passes; matching `check_suite_id` would close it, in the port.

## Why

P-111 recorded, at three reads of one commit, before and after a re-run of all of one run's jobs and of another's failed jobs alone, three Actions suites that ran and three runs; a re-run kept its suite and raised its `run_attempt`. So a run the read misses shows as a suite with no run beside it, where decision 2254 caught it only when no run was read at all. More runs than suites is not refused: every listed run is still judged, and P-111 read only completed runs. A queued run, or one that failed at startup or awaits approval, may show beside a suite that counts none, and decision 0239 reads again as the pushed commit's runs start.

## Boundaries

| Boundary | Check |
|---|---|
| More Actions suites that ran than runs is unreadable; fewer pass; a suite with no run, or another App's, is not counted; P-111's reads pass | `tests/test_guards.py::Grant.test_more_actions_suites_that_ran_than_runs_are_unreadable`, `tests/test_settings.py::Grant.test_a_commits_actions_suites_that_ran_number_its_runs_as_p111_recorded_them`, `guards/grant.py`, mutant: "more Actions suites that ran than runs pass" |
| The count is judged before each run | `tests/test_guards.py::Grant.test_more_actions_suites_that_ran_than_runs_are_unreadable`, `guards/grant.py`, mutant: "the runs are judged before the count" |
| The push loop passes the commit's suites and the Actions App's id | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `tests/test_settings.py::Grant.test_the_push_grant_asks_each_commits_actions_runs_and_its_workflows_after_its_reports`, `harness/push_loop.py`, mutant: "no run beside an Actions suite that ran is taken as none" |
