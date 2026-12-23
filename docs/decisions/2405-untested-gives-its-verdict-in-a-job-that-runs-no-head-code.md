# 2405. Untested gives its verdict in a job that runs no head code

Status: accepted. 2026-12-22, the Solution Architect; issues 2278 (part 3) and 2399. Extends decisions 0166, 2377 and 2392.

## Decision

| What | Decided | Because |
|---|---|---|
| The workflow | `head-tests` runs `python3 -m tools.untested tests` and uploads OUTCOMES_FILE as `untested-outcomes-tests`; `untested` checks out the base, downloads that artifact by its name and runs `python3 -m tools.untested verdict` | No code of the head's runs where the verdict is given |
| A failed tests job | The verdict's job runs under `if: always()`, and a hunk with no outcome is UNCHECKED | A failed or forged run reads as unchecked, never as skipped |
| Its hold | `tools/check_workflows.py` holds `.github/workflows/untested.yml` word for word, comments aside, as UNTESTED_FILE, so its modes' words are spared the install rule | A step added to the verdict's job fails the checks |
| The bare mode | Removed: a run that names neither mode prints its usage and exits 2 | Record 2392's bare mode was no boundary, and nothing runs it now |
| The weekly line | A run that fails prints `untested/1` with its error in `verdict` mode alone | The weekly list counts one last line a run |

Limits: on a pull request GitHub runs the head's copy of the workflow, so a change to it gives its own run's verdict. verify runs the head's copy of the check, so it passes only with both changed, a protected edit a person reviews (decision 0023).

## Why

Record 2392 left a rule waiting on the split: its `verdict` mode reads the artifact by a link check, since no head code runs in its job. This makes that so. The bare mode ran the head's tests and gave the verdict in one process, so it goes.

## Boundaries

| Boundary | Check |
|---|---|
| The verdict's job runs none of the head's code | `tests/test_tools.py::Workflows.test_the_advisory_checks_verdict_runs_none_of_the_heads_code`, `tools/check_workflows.py`; mutant: "the advisory check is not held" |
| `.github/workflows/untested.yml` is held by its name | `tests/test_tools.py::Workflows.test_the_advisory_checks_verdict_runs_none_of_the_heads_code`, `tools/check_workflows.py`; mutant: "untested.yml is not held by its name" |
| The verdict's job checks out the base | `tests/test_untested.py::Job.test_the_verdicts_job_runs_none_of_the_heads_code`, `.github/workflows/untested.yml`; mutant: "the verdict's job checks out the head" |
| A run that names no mode is refused | `tests/test_untested.py::Job.test_each_half_reads_its_arguments_then_the_event_and_only_the_verdict_writes_a_summary`, `tools/untested.py`; mutant: "a run with no mode runs" |
| Only the verdict gives the weekly line | `tests/test_untested.py::Job.test_each_half_reads_its_arguments_then_the_event_and_only_the_verdict_writes_a_summary`, `tools/untested.py`; mutant: "a failed run of the head's tests gives the weekly list a line" |
| The verdict mode starts git alone, and one tar on git archive's output | `tests/test_untested.py::Halves.test_the_verdict_mode_runs_git_alone_and_tar_on_git_archives_output`, `tests/test_untested.py::Job.test_each_half_reads_its_arguments_then_the_event_and_only_the_verdict_writes_a_summary`, `tools/untested.py`; mutant: "the verdict half runs the head's tests" |
