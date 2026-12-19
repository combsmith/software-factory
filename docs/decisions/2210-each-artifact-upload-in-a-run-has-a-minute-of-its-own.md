# 2210. Each artifact upload in a Run has a minute of its own

Status: accepted. 2026-12-18, the Solution Architect; issue 1958. Amends the Limits of `docs/decisions/1962-each-artifact-download-in-a-run-has-a-minute-of-its-own.md`, whose upload with only its job's limit now has a minute, and of `docs/decisions/1953-a-runs-result-is-no-larger-than-verify-reads.md`, whose folder the Engine fills can now fail `run` at its upload. Cites `docs/decisions/0049-a-reviewing-run-that-leaves-a-criterion-uncovered-has-not-reported-and-one-that-ran-and-left-no-outcome-is-an-attempt.md`, `docs/decisions/0098-each-job-the-factory-writes-stops-its-own-work-under-a-step-limit-so-that-a-job-too-long-fails-and-is-never-cancelled.md` and `docs/decisions/2085-a-uses-step-stopped-at-its-own-minute-fails-as-a-run-step-does.md`.

## Decision

Each artifact upload in `.github/workflows/run-jobs.yml` has one minute.

| What | Decided |
|---|---|
| An upload | Each of the eight (`run` four, `verify` one, `apply` three) has one minute. One that hangs fails its step, as a download does (decision 2085); steps that run always still run. |
| The jobs' limits | `run` has 65 minutes: 59 for its steps, four uploads and two for the checkout. `apply` has 15: 11, two later uploads and two for the checkout. `verify` keeps 10. |
| The outcome | A hung `applied` upload no longer runs `apply` to its job's limit; the outcome's upload is still reached. A Run that fails so is an attempt (decision 0049); a cancelled one was none. |

Limits:
- A hang inside the upload action is not shown: trial P-100 stopped a `node24` JavaScript action and a composite action (decision 2085).
- A step may overrun its minute by seconds; in `run` and `apply` only the job's margin of two minutes holds that.
- An upload cut after the service finished may leave its artifact.
- A folder the Engine fills past what a minute uploads now fails `run` at the upload, where its job's limit held it before.
- `applied` that hangs after a successful apply makes an attempt, and any Intent whose apply succeeded so is admitted again.
- `LATE` in `controller/reconcile.py` is an hour, but `apply` may write 90 minutes after its Run began, where it was 87 (issue 2212).

## Why

An upload that never ends runs to its job's limit, where the job, cut, concludes cancelled (decision 0098); `apply` cut so leaves no outcome, no attempt (decision 0049). Failed at its step in `apply`, the Run is an attempt, bound by `max_attempts`; in `run` or `verify`, `apply` still writes `environment`, no attempt (decision 0098). A minute outlasts a four-mebibyte Result (decision 1953). Issue 2211 owes the other jobs' uploads.

## Boundaries

| Boundary | Check |
|---|---|
| Each upload has its own minute, and the jobs' limits hold it | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply's upload of the outcome runs to its job's limit" |
| A hung `applied` upload fails its step, and `apply` still uploads the outcome | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply's upload of what it applied runs to its job's limit" |
| A failed `applied` upload, where `apply` named no fault, is no attempt but `environment`, `upload_failed` (decision 2251) | `tests/test_steps.py::Apply.test_a_failed_upload_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "the applied upload is not read" |
| Each upload of the approving act has its own minute, and its job's 10 minutes hold it (issue 2211) | `tests/test_tools.py::Workflows.test_the_approving_act_holds_the_approvers_token_alone`, `.github/workflows/approve-job.yml`; mutant: "the approving act's upload of the outcome runs to its job's limit" |
| Each upload of the queue act has its own minute, and its job's 10 minutes hold it (issue 2211) | `tests/test_tools.py::Workflows.test_the_queue_acts_job_holds_its_key_the_jobs_reads_and_the_pause_word_for_word`, `.github/workflows/queue-job.yml`; mutant: "the queue act's upload of the outcome runs to its job's limit" |
