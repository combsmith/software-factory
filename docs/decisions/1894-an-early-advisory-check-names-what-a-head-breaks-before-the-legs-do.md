# 1894. An early advisory check names what a head breaks before the legs do

Status: replaced by `docs/decisions/9999-the-reach-workflow-runs-only-the-tests-a-change-reaches-in-one-job.md`, which holds the rule in force.

## Decision

A workflow of its own, `reach`, runs `tools/reach_early.py` and `tools/reach_run.py` on every pull request.

| What | Decided |
|---|---|
| Where | Two jobs; each runs the base's tool on an export of the head in its last step, so nothing runs after the head's code. |
| What it holds | A token of `contents: read` alone, no secret, no cache; in no job's `needs`. |
| Merge group | It runs, as the queue rule asks, and the tools say they did not. |
| Time | `run` starts no test past 4 minutes and cuts a run at 3 more; its step has 8, its job 10. `early` has 6 and 8. |
| Concurrency | None: only the required check's workflow may hold one; a superseded push costs at most its budget. |
| Output | The job's summary, a `::warning` on the line, and a `reach/1` line of codes. It is no Run input and no Kernel fact. |
| Its value | Speed and a named cause: the six legs still fail what it finds. |
| Stop rule | If the live median lead over the first red leg is under 3 minutes, the job is dropped at the month's ruling. |

Limits: silence is never "clean"; a selection that misses prints nothing. `early` reads the head from the base checkout's fetch, and says `head_unreadable` where the head is on no branch, as a fork's is. Queue wait may exceed the gain. The lead, about 8 minutes on four fault heads, is a desk estimate; the first two weeks' runs give the real one.

## Why

The six legs fail a stale mutant, an unheld row or a red test about 9 to 12 minutes in, with a test log as the cause. This check names the mutant, row or test minutes sooner. A job inside `.github/workflows/verify.yml` would be part of the required check, so advisory means its own file.

## Boundaries

| Boundary | Check |
|---|---|
| The early job runs the base's tool, not the head's checkout | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "a second job runs beside the one that runs the head's tests" |
| The job that runs the head's tests checks out the base | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the job that runs the head's tests checks out the head" |
| No step runs after the head's tests, even one written with its dash alone on a line | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "a step runs after the head's tests" |
| The head's tests run with no token in their environment | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the head's tests are run beside a token" |
| A run is cut a minute before its step's time, so the step reports | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `tools/reach_run.py`; mutant: "a run may be cut past the step's time" |
| The workflow's token can only read | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the workflow's token may write" |
| Each job is given the pull request's base, head and event, and nothing else | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "the head's tests are given the base as the head" |
| The early scan's step has 6 minutes, past its own limit of 5 | `tests/test_reach_run.py::Job.test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it`, `.github/workflows/reach.yml`; mutant: "a second job runs beside the one that runs the head's tests" |
