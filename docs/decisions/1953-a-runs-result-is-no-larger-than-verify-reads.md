# 1953. A Run's Result is no larger than `verify` reads

Status: accepted. 2026-12-14, the Solution Architect; issue 1938. Amends the hand-over row of `docs/decisions/0219-a-run-that-writes-code-hands-over-a-patch-by-its-digest-apply-alone-pushes-and-the-items-own-checks-on-the-draft-are-its-build.md`: the Result beside the patch has a bound of its size.

## Decision

A Result's file is at most `RESULT_LARGEST`, four mebibytes; the bound that counts is the reader's.

| What | Decided |
|---|---|
| The reader | `verify` reads at most the bound and one byte of the Result's file, through no link or linked folder, and refuses one larger as `result_unreadable`. `apply` writes nothing. |
| The writer | The `run` job writes no Result larger: it writes a failed one, `result_invalid`, with the Run's usage and no patch. |
| The patch | No bound here: `effect/1` holds its text to 200,000 characters. |
| The folder | No bound. What the Engine's process adds is uploaded and unpacked, and opened by no job. |
| A download | Each of the four, one in `verify` and three in `apply`, has a minute of its own. One that hangs fails its step, and the Run ends `environment` (design section 3.10). |
| `apply`'s Result | `apply` downloads the Result only where `verify` succeeded (decision 0004); otherwise the outcome is `verify_failed`. |

Limits:
- A folder over-filled with other files, downloaded within the minute, is still unpacked in `apply`; a full disk fails the job, perhaps with no outcome.
- `apply` reads the Result's file whole, once `verify` succeeded on the same artifact; that an artifact's bytes hold under its id is GitHub's word.
- The patch's fetch owes its bound when built.
- An upload has only its job's limit: a hung upload of the outcome leaves none. `apply`'s three downloads hung leave its steps nine of ten minutes.
- Trial P-42 tried a `run:` step's limit; that a `uses:` step's fails alike is inferred; P-100 is owed.

## Why

The Engine's process runs as the step's own user in a folder made before it starts, so no check inside the `run` job holds against it. The reading job it cannot reach. The writer's bound makes an honest Result too large say why. The figure is `advice/1`'s own.

## Boundaries

| Boundary | Check |
|---|---|
| `verify` takes a Result of the bound and refuses one a byte larger | `tests/test_steps.py::Verify.test_verify_takes_the_results_digest`, `harness/verify.py`; mutant: "verify takes a Result of any size" |
| `verify` follows no link at the Result's name | `tests/test_steps.py::Verify.test_verify_takes_the_results_digest`, `harness/verify.py`; mutant: "verify follows a link at the Result's name" |
| Each download has its own minute | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "verify's download of the Result runs to its job's limit" |
| `apply` unpacks only a Result `verify` passed | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply unpacks a Result verify did not pass" |
| The job writes a Result of the bound and, past it, a failed one with the Run's usage and no patch | `tests/test_harness.py::Job.test_the_job_writes_no_result_larger_than_verify_takes`, `harness/run.py`; mutant: "the job writes a Result of any size" |
