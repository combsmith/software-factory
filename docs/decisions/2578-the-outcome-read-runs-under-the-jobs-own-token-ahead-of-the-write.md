# 2578. The outcome read runs under the job's own token ahead of the write

Status: accepted. 2026-12-27, the Solution Architect; issue 2004. Extends decisions 2171 and 2230 and narrows their limits; decision 0035 stands.

## Decision

| What | Decided |
|---|---|
| The token | `adapters/outcome_step.py` reads under the job's own token, `GITHUB_TOKEN`, with reads alone. No App key is held, so `.github/workflows/pass.yml` stays the one holder of the Controller's. |
| Ahead of the write | The step runs the read and writes `outcome-handoff/1` to a file. Publishing waits on the view App (issue 1686). |
| The dates | Two given dates, each a file's date, the first not after the last; else the three days ending yesterday. |
| What it prints | One `DATE code` line for each date skipped, then its own code, never a fault's text. |
| What fails the step | A date skipped for any code but `past_bound` and `past_retention`; the handoff is still written. |
| The handoff kept | The step's workflow, the next change, keeps the file 90 days, the longest an artifact is kept. |
| Not ruled | A publish step that reads an earlier run's handoff. |

Limits: no workflow runs the step yet, so nothing grants its reads or calls a person; the reads its token needs are written down, not read from a workflow. The job's token reads its own repo alone, and its rate budget is shared with the pass. Whether every read `adapters/closed.py` makes answers that token as it answers an App's is shown only by live runs. A fault a later run would mend turns one run red.

## Why

The read and the join had never run live; a fault found only after the view App lands leaves no room before the oldest Runs expire about 2027-02-08. 0035 keeps each key in one job, and a second holder of the Controller's would sit beside closed pull requests' diffs. A run late in a date's life holds its lines in an artifact for up to 90 more days. A lasting skip leaves the three-day window, so a fault calls a person (L-48).

## Boundaries

| Boundary | Check |
|---|---|
| With no dates it reads the last three days, under the job's token, as the configuration names the Runs | `tests/test_outcome_step.py::OutcomeStep.test_with_no_dates_it_reads_the_last_three_days_under_the_jobs_own_token`, `adapters/outcome_step.py`; mutant: "the trailing read ends today" |
| Two dates given are read; anything else reads nothing | `tests/test_outcome_step.py::OutcomeStep.test_given_two_dates_it_reads_those_and_anything_else_reads_nothing`, `adapters/outcome_step.py`; mutant: "one date given is read" |
| A date past the bound in its last days fails the step | `tests/test_outcome_step.py::OutcomeStep.test_a_date_past_the_bound_in_its_last_days_fails_the_step_with_its_code`, `adapters/outcome_step.py`; mutant: "a date past the bound in its last days passes the step" |
| A date skipped for a fault fails the step, and the handoff is still written | `tests/test_outcome_step.py::OutcomeStep.test_a_date_skipped_for_a_fault_fails_the_step_and_the_handoff_is_written`, `adapters/outcome_step.py`; mutant: "a date skipped for a fault passes the step" |
| No token, or a handoff already there, reads nothing | `tests/test_outcome_step.py::OutcomeStep.test_with_no_token_or_a_handoff_already_there_nothing_is_read`, `adapters/outcome_step.py`; mutant: "a handoff already there is read over" |
| A fault prints a code and never its text | `tests/test_outcome_step.py::OutcomeStep.test_a_fault_prints_a_code_and_never_its_text`, `adapters/outcome_step.py`; mutant: "a fault of the read stops the step with no code" |
| `.github/workflows/outcomes.yml` runs the step under four reads and no secret, uploads the handoff even when the step fails, and only its daily shim calls it | `tests/test_tools.py::Workflows.test_the_daily_outcome_read_is_held_word_for_word_and_only_its_shim_calls_it`, `tools/check_workflows.py`; mutant: "the outcome read is held to no template" |
| With no arguments, a dispatch's dates are read from the step's env, and arguments given win | `tests/test_outcome_step.py::OutcomeStep.test_with_no_arguments_it_reads_the_dates_its_environment_gives`, `adapters/outcome_step.py`; mutant: "the dates of the environment are never read" |
