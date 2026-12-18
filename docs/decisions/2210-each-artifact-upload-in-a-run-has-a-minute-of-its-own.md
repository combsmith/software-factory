# 2210. Each artifact upload in a Run has a minute of its own

Status: accepted. 2026-12-18, the Solution Architect; issue 1958. Amends the Limits of `docs/decisions/1962-each-artifact-download-in-a-run-has-a-minute-of-its-own.md`, whose upload with only its job's limit now has a minute, and of `docs/decisions/1953-a-runs-result-is-no-larger-than-verify-reads.md`, whose folder the Engine fills can now fail `run` at its upload. Cites `docs/decisions/0049-a-reviewing-run-that-leaves-a-criterion-uncovered-has-not-reported-and-one-that-ran-and-left-no-outcome-is-an-attempt.md`, `docs/decisions/0098-each-job-the-factory-writes-stops-its-own-work-under-a-step-limit-so-that-a-job-too-long-fails-and-is-never-cancelled.md` and `docs/decisions/2085-a-uses-step-stopped-at-its-own-minute-fails-as-a-run-step-does.md`.

## Decision

Each artifact upload in `.github/workflows/run-jobs.yml` has one minute.

| What | Decided |
|---|---|
| An upload | Each of the eight, four in `run`, one in `verify` and three in `apply`, has one minute. One that hangs fails its step, as a download's does (decision 2085), and the job goes on to the steps that run always. |
| The jobs' limits | `run` has 65 minutes: its steps' 59, a minute for each of its four uploads, and two for the checkout. `apply` has 15: its 11 and a minute for each of its later uploads. `verify` keeps 10. |
| The outcome | A hung upload of `applied` no longer runs `apply` to its job's limit, so the outcome's upload is still reached. A Run that fails so is an attempt (decision 0049); a cancelled one was none. |

Limits:
- A hang inside the upload action itself is not shown; trial P-100 stopped a script step.
- A step may overrun its minute by seconds; the job's spare minutes hold that.
- An upload cut after the service finished it may leave its artifact.
- A folder the Engine fills past what a minute uploads now fails `run` at the upload, where its job's limit held it before.
- `applied` that hangs after a successful apply makes an attempt, and the item's review is admitted again.

## Why

An upload that never ends runs to its job's limit, and the job cancelled there leaves no outcome and is no attempt, so the Run can repeat with no bound. A minute is far past what a four-mebibyte Result takes (decision 1953). `.github/workflows/approve-job.yml` and `.github/workflows/queue-job.yml` are left to a later issue.

## Boundaries

| Boundary | Check |
|---|---|
| Each upload has its own minute, and the jobs' limits hold it | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply's upload of the outcome runs to its job's limit" |
