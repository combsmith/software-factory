# 1953. A Run's Result is no larger than `verify` reads

Status: accepted. 2026-12-14, the Solution Architect; issue 1938. Amends the hand-over row of `docs/decisions/0219-a-run-that-writes-code-hands-over-a-patch-by-its-digest-apply-alone-pushes-and-the-items-own-checks-on-the-draft-are-its-build.md`: the Result beside the patch has a bound of its size.

## Decision

A Result's file is at most `RESULT_LARGEST`, four mebibytes; the bound that counts is the reader's.

| What | Decided |
|---|---|
| The reader | `verify` reads at most the bound and one byte of the Result's file, through no link or linked folder, and refuses one larger as `result_unreadable`. `apply` writes nothing. |
| The writer | The `run` job writes no Result larger: it writes a failed one, `result_invalid`, with the Run's usage and no patch. |
| The patch | No bound: `effect/1` holds its text to 200,000 characters. |
| The folder | No bound. What the Engine's process adds is uploaded and unpacked, and opened by no job. |
| A download | Each of the four, one in `verify` and three in `apply`, has one minute. One that hangs fails its step and its job, and the Run ends `environment` (design section 3.10) but as the limits say. |
| `apply`'s Result | `apply` downloads it only where `verify` succeeded; otherwise the outcome is `run_failed` or `verify_failed`. |

Limits:
- A disk filled by an over-filled folder fails the job, perhaps with no outcome.
- `apply` reads the Result's file whole, after `verify`; that an artifact's bytes hold under its id is GitHub's word.
- The patch's fetch owes its bound when built.
- An upload has only its job's limit: a hung upload of the outcome leaves none.
- Cut, the reader's outcome's download makes a superseded Run `environment`; the advice's leaves the Result applied without advice and its failed job read as an attempt (issue 1964).
- That a `uses:` step's limit fails as a `run:` step's did in trial P-42 is inferred; P-100 is owed.

## Why

The Engine's process runs as the step's own user in a folder made before it starts, so no check inside the `run` job holds against it. The reading job it cannot reach. The writer's bound makes an honest Result too large say why.

## Boundaries

| Boundary | Check |
|---|---|
| `verify` takes a Result of the bound and refuses one a byte larger | `tests/test_steps.py::Verify.test_verify_takes_the_results_digest`, `harness/verify.py`; mutant: "verify takes a Result of any size" |
| `verify` follows no link at the Result's name | `tests/test_steps.py::Verify.test_verify_takes_the_results_digest`, `harness/verify.py`; mutant: "verify follows a link at the Result's name" |
| Each download has its own minute | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "verify's download of the Result runs to its job's limit" |
| `apply` unpacks only a Result `verify` passed | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply unpacks a Result verify did not pass" |
| The job writes a Result of the bound and, past it, a failed one with the Run's usage and no patch | `tests/test_harness.py::Job.test_the_job_writes_no_result_larger_than_verify_takes`, `harness/run.py`; mutant: "the job writes a Result of any size" |
