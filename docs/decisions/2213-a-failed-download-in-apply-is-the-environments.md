# 2213. A failed download in `apply` is the environment's

Status: accepted. 2026-12-18, the Solution Architect; issue 1964. Amends the third limit of `docs/decisions/1962-each-artifact-download-in-a-run-has-a-minute-of-its-own.md`: its advice half no longer holds; its reader-outcome half stands. Decision 0224 gains a row that points here.

## Decision

`apply`'s three downloads have the ids `result`, `reader` and `advice`, and the outcome step is handed each one's outcome as `RESULT_DOWNLOAD`, `READER_DOWNLOAD` and `ADVICE_DOWNLOAD`. Where the outcome kept is this Run's and this Release's and names no fault, and any of the three is exactly `failure`, `harness/outcome.py` writes `environment`, `download_failed`, and keeps `engine_started`.

| What | Decided |
|---|---|
| A fault `apply` named | It stands |
| `success`, `skipped`, `cancelled`, empty or any other word | Says nothing |
| No outcome `apply` recorded | Still `apply_failed` |
| The Run ceiling | Counted, as `engine_started` is kept (decisions 0201, 0202) |

Limits:
- A deleted artifact and a cut download are not told apart: both are `failure`, and a deleted advice is read as `environment`.
- Two such Runs in the window can raise the automatic pause, which stops no act, as for `engine_timeout` (design section 3.10).
- A hang inside `actions/download-artifact` itself is still unshown (decision 2085).
- Which download failed is in the job's log alone; one code serves all three.
- With `advisory_hand_over` on, which it is not, a Finding adopted through an annotation of an advice whose download failed is refused, `adopted_surface_not_on_item`, a fault named that stands.

## Why

A failed download fails its job, and a failed Run with no fault named is read as an attempt (decision 0049), so an outage was charged to the item. `harness/outcome.py` already holds that a failed job leaves a fault named, and runs even where `harness/apply_step.py` was cut. Letting the job pass was rejected: decisions 0224 and 1962 refuse `continue-on-error`. A step that can delete the advice can already fail the `run` job, so the delete gains nothing new. This would change if a trial showed an item reaching the pause more cheaply by a delete, or issue 2130 changed how a missing record is read.

## Boundaries

| Boundary | Check |
|---|---|
| A failed download, where `apply` named no fault, is `environment`, `download_failed` | `tests/test_steps.py::Apply.test_a_failed_download_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "a failed download leaves the outcome none" |
| A fault `apply` named stands | `tests/test_steps.py::Apply.test_a_failed_download_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "a failed download overrides the fault apply named" |
| Only `failure` is read as failed | `tests/test_steps.py::Apply.test_a_failed_download_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "a download skipped or cancelled is read as failed" |
| Whether the Engine started is kept | `tests/test_steps.py::Apply.test_a_failed_download_names_the_environment_where_apply_named_no_fault`, `harness/outcome.py`; mutant: "a failed download drops whether the Engine started" |
| The outcome step is handed each download's outcome | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "the outcome step is handed nothing of the advice's download" |
