# 9999. The reach workflow runs only the tests a change reaches, in one job

Status: accepted. Replaces `docs/decisions/1894-an-early-advisory-check-names-what-a-head-breaks-before-the-legs-do.md`. 2026-12-13, the Solution Architect's ruling on issue 1900.

## Decision

The workflow `reach` runs `tools/reach_run.py` only, in one job, on every pull request. 2026-12-14: the `early` job is retired, superseded by the checks of pull request 1898. Its tool stays in the repo, run by no job, until a check lets a replaced record name a file that is gone; issue 1900 stays open for its removal.

| What | Decided |
|---|---|
| Where | One job, `run`; it runs the base's tool on an export of the head in its last step, so nothing runs after the head's code. |
| What it holds | A token of `contents: read` alone, no secret, no cache; in no job's `needs`. |
| Merge group | It runs, as the queue rule asks, and the tool says it did not. |
| Time | It starts no test past 4 minutes and cuts a run at 3 more; its step has 8, its job 10. |
| Concurrency | None: only the required check's workflow may hold one; a superseded push costs at most its budget. |
| Output | The job's summary, a `::warning` on the line, and a `reach/1` line of codes. It is no Run input and no Kernel fact. |
| Its value | Speed and a named cause: the six legs still fail a red test it finds. |
| Stop rule | Advisory for a month from 2026-12-12, then a ruling. If the live median lead over the first red leg is under 3 minutes, the job is dropped. |

Limits: silence is never "clean"; a selection that misses prints nothing. Queue wait may exceed the gain. What would bring `early` back: a fault it named that the checks miss.

## Why

The replaced record measured `early` by its lead over the first red leg. Since pull request 1898, the first phase of `make checks` fails a stale mutant and an unheld row, the faults `early` named. So its lead is nil by construction, and a second job only spends minutes. Waiting for the month's ruling was rejected: the measure could show nothing else. The tests the change reaches still fail minutes before the legs do, so `run` keeps its month.

## Boundaries

| Boundary | Check |
|---|---|
| The workflow has one job, the one that runs the tests the change reaches | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "a second job runs beside the one that runs the head's tests" |
| The job checks out the base, so the tool it runs is the base's | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the job that runs the head's tests checks out the head" |
| No step runs after the head's tests, even one written with its dash alone on a line | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "a step runs after the head's tests" |
| The head's tests run with no token in their environment | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the head's tests are run beside a token" |
| A run is cut a minute before its step's time, so the step reports | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `tools/reach_run.py`; mutant: "a run may be cut past the step's time" |
| The workflow's token can only read | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the workflow's token may write" |
| The job is given the pull request's base, head and event, and nothing else | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the head's tests are given the base as the head" |
