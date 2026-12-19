# 2214. The hour an item credit is kept is held to the queue act's job

Status: accepted. 2026-12-18, the Solution Architect; issue 2212 (controller: LATE is an hour, shorter than a Run's three jobs' limits). Extends decision 1996, which stands as it is.

## Decision

| What | Decided |
|---|---|
| The hour | `LATE` stays an hour. It bounds only an item credit, an enqueue's or a dequeue's, which only a Run of a queue act earns (decision 1966). That Run's one writing job is `queue`, at ten minutes. |
| The bound | The `queue` job waits on no other job, and its limit, in minutes, times sixty is no more than `LATE`. A test holds both, reading the job under `jobs:` in the text `tools/check_workflows.py` holds `.github/workflows/queue-job.yml` to. |
| Not the bound | The `run`, `verify` and `apply` jobs of `.github/workflows/run-jobs.yml`, and the pass job: no write of theirs is matched by its item. |

Limits: the slack past the job's limit is all that covers a wait for a runner or in the item's lane, which a Role's Run on the same item can hold for as long as its own jobs' limits; past it a real write alarms, as decision 1996's Limits accept. The test reads `main`, so a raised limit binds the Release only from the next cut. The hour moves if the `queue` job's limit passes it, if the queue act gains a job before its write, or if another Run may vouch for a write matched by its item.

## Why

Issue 2212 read the hour against a Run of `.github/workflows/run-jobs.yml`, whose three jobs can write about 87 minutes after it began. No such Run is credited with an item, so the hour holds; what was owed is a check that it still covers the job that is.

## Boundaries

| Boundary | Check |
|---|---|
| The hour is no shorter than the queue act's job | `tests/test_tools.py::Workflows.test_the_hour_an_item_credit_is_kept_is_no_shorter_than_the_queue_acts_job`, `controller/reconcile.py`; mutant: "the hour is shorter than the queue act's job" |
