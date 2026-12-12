# 0000. An early advisory check names what a head breaks before the legs do

Status: accepted. 2026-12-12, the Solution Architect's ruling S1. Copies record 0166's `untested` workflow part by part (0023); advisory for a month, then a ruling on keeping it.

## Decision

A workflow of its own, `reach`, runs `tools/reach_early.py` and `tools/reach_run.py` on every pull request.

| What | Decided |
|---|---|
| Where | Two jobs, each checking out the base and running the base's tool on an export of the head in its one and last step, so nothing runs after the head's code. |
| What it holds | `contents: read`, no secret, no token, no cache; in no job's `needs`. |
| Merge group | It runs, as the queue rule asks, and the tools say they did not. |
| Time | `run` starts no test past 4 minutes and cuts a run at 4 more: its step has 8 minutes and its job 10. `early` has 6 and 8. |
| Concurrency | None: only the required check's workflow may hold a group. A superseded push's run costs at most its budget. |
| Output | The job's summary, a `::warning` on the line, and a `reach/1` line of codes. It is no Run input and no Kernel fact. |
| Its value | Speed and a named cause: the six legs still fail what it finds. |
| Stop rule | If the live median lead over the first red leg is under 3 minutes, the job is dropped at the month's ruling. |

Limits: silence is never "clean"; a selection that misses prints nothing. `early` reads the head from the base checkout's fetch, and says `head_unreadable` where a fork's head is not in it. Queue wait can exceed the whole gain. The lead was estimated at the desk at about 8 minutes, on four fault heads; the first two weeks' check runs give the real one.

## Why

The six legs fail a stale mutant, an unheld row or a red test about 9 to 12 minutes in, with a test log as the cause. This check names the mutant, row or test minutes sooner. A job inside `.github/workflows/verify.yml` would be part of the required check, so advisory means its own file.

## Boundaries

| Boundary | Check |
|---|---|
| The early job runs the base's tool, not the head's checkout | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the early job checks out the head" |
| The job that runs the head's tests checks out the base | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the job that runs the head's tests checks out the head" |
| No step runs after the head's tests, which have 8 minutes | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "a step runs after the head's tests" |
| The head's tests run with no token beside them | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the head's tests are run beside a token" |
