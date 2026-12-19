# 2251. A failed upload in `apply` is the environment's

Status: accepted. 2026-12-19, the Solution Architect; issue 2242. Amends the Outcome row and the fifth limit of `docs/decisions/2210-each-artifact-upload-in-a-run-has-a-minute-of-its-own.md`: a failed `applied` upload is no longer an attempt. Extends `docs/decisions/2213-a-failed-download-in-apply-is-the-environments.md` to `apply`'s two uploads before the outcome step.

## Decision

`apply`'s upload of the cost has the id `cost` and its upload of `applied` the id `applied`; the outcome step is handed each one's outcome as `COST_UPLOAD` and `APPLIED_UPLOAD`. Where the outcome kept is this Run's and this Release's, names no fault, no download failed, and either upload is exactly `failure`, `harness/outcome.py` writes `environment`, `upload_failed`, and keeps `engine_started`.

| What | Decided |
|---|---|
| A fault `apply` named | It stands |
| A failed download as well | `download_failed`, told first |
| `success`, `skipped`, `cancelled`, empty or any other word | Says nothing |
| No outcome `apply` recorded | Still `apply_failed` |

Limits:
- The outcome's own upload runs after the outcome step, so its failure leaves no outcome and is still an attempt (decision 0049).
- Such a Run is bound by the Run ceiling and the automatic pause, not by `max_attempts` (decisions 0201, 0202), as for `engine_timeout`.
- Its writes may have landed with no `applied/1` read, so the Intent is admitted again and reconciliation can raise `write_unmatched` (decision 0061).
- Which upload failed is in the job's log alone; one code serves both.
- Where the cost's upload failed, the pass reads the run job's `advice-cost`, which a step after the Engine could have replaced (issue 1846).

## Why

A failed upload fails its job, and a failed Run with no fault named is read as an attempt (decision 0049), so an outage was charged to the item, the harm decision 2213 ended for downloads. A new code, not `download_failed`, keeps one term to one meaning; `reason` is a pattern, and no reader branches on it. Letting the job pass was rejected: decisions 0224 and 1962 refuse `continue-on-error`. This would change if a reader needed to tell which artifact failed.

## Boundaries

| Boundary | Check |
|---|---|
| A failed upload, where `apply` named no fault, is `environment`, `upload_failed` | `tests/test_steps.py::Apply.test_a_failed_upload_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "a failed upload leaves the outcome none" |
| A fault `apply` named stands | `tests/test_steps.py::Apply.test_a_failed_upload_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "a failed upload overrides the fault apply named" |
| A failed download is told first | `tests/test_steps.py::Apply.test_a_failed_upload_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "a failed upload is told before a failed download" |
| Only `failure` is read as failed | `tests/test_steps.py::Apply.test_a_failed_upload_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "an upload skipped or cancelled is read as failed" |
| Whether the Engine started is kept | `tests/test_steps.py::Apply.test_a_failed_upload_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "a failed upload drops whether the Engine started" |
| Both uploads are read | `tests/test_steps.py::Apply.test_a_failed_upload_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "the applied upload is not read" |
| The cost's upload is read | `tests/test_steps.py::Apply.test_a_failed_upload_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "the cost's upload is not read" |
| A failed cost upload, which `overwrite` can leave with no `advice-cost`, is read as none, never nought | `tests/test_adapters.py::Artifacts.test_a_review_runs_advisory_cost_is_read_as_an_outcome_is_and_never_guessed`, `adapters/artifacts.py`; mutant: "an advisory cost not read is nought" |
| The outcome step is handed each upload's outcome | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "the outcome step is handed nothing of the applied upload" |
| The outcome step is handed the cost's upload | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "the outcome step is handed nothing of the cost's upload" |
| The approving act's outcome step is handed its applied upload's outcome (issue 2276) | `tests/test_tools.py::Workflows.test_the_approving_act_holds_the_approvers_token_alone`, `.github/workflows/approve-job.yml`; mutant: "the approving act's outcome step is handed nothing of its applied upload" |
| The queue act's outcome step is handed its applied upload's outcome (issue 2276) | `tests/test_tools.py::Workflows.test_the_queue_acts_job_holds_its_key_the_jobs_reads_and_the_pause_word_for_word`, `.github/workflows/queue-job.yml`; mutant: "the queue act's outcome step is handed nothing of its applied upload" |
