# 1962. Each artifact download in a Run has a minute of its own

Status: accepted. 2026-12-14, the Solution Architect; issue 1938. Amends the Limits of `docs/decisions/1953-a-runs-result-is-no-larger-than-verify-reads.md`: a download that does not end is no longer owed, and `apply` unpacks no Result `verify` refused.

## Decision

Each artifact download in `.github/workflows/run-jobs.yml` has one minute.

| What | Decided |
|---|---|
| A download | Each of the four, one in `verify` and three in `apply`, has one minute. One that hangs fails its step and its job, and the Run ends `environment` (design section 3.10) except as the limits say. |
| The job's budget | A `uses:` step's own limit is spent from its job's, as a `run:` step's is; `apply` has eleven minutes. |
| `apply`'s Result | `apply` downloads it only where `verify` succeeded; otherwise the outcome is `run_failed` or `verify_failed`. |

Limits:
- A step with no limit of its own, such as a checkout, is held only by its job's; the check keeps it two minutes of the budget.
- An upload has only its job's limit: a hung upload of the outcome leaves none.
- Cut, the reader's outcome's download makes a superseded Run `environment`; the advice's leaves the Result applied without advice and its failed job read as an attempt (issue 1964).
- That a `uses:` step's limit fails as a `run:` step's did in trial P-42 is inferred; P-100 is owed.

## Why

A download that never ends runs to its job's limit of ten minutes, and the job cancelled there leaves no outcome. A minute is far past what a four-mebibyte Result takes. Letting a job go on past a failed download was rejected: decision 0224 and `tools/check_workflows.py` refuse `continue-on-error`.

## Boundaries

| Boundary | Check |
|---|---|
| Each download has its own minute | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "verify's download of the Result runs to its job's limit" |
| A `uses:` step's limit is spent from its job's | `tests/test_tools.py::Workflows.test_each_run_step_stops_under_a_limit_of_its_own_below_its_jobs`, `tools/check_workflows.py`; mutant: "a uses: step's limit is not spent from its job's" |
| `apply` unpacks only a Result `verify` passed | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply unpacks a Result verify did not pass" |
