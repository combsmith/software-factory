# 2135. `apply` uploads the advisory cost the run job handed on

Status: accepted. 2026-12-17, the Solution Architect; issue 1846, after trial P-104. Decision 0224 gains a row that points here.

## Decision

The advise step hands on each cost as its output `cost` before writing it: the worst case first, its own at its end; unable to, it asks no one. `apply`, after checkout, writes it as it is (`harness/handed.py`) under `always()`, and, once that passed, uploads it as `advice-cost` with `overwrite: true`. Where the output is empty it writes the worst case instead, a document that is no `advice-cost/1`, unless the run job says its Engine step was skipped: an empty output is no word that no reader was asked, since a step after the Engine can have the runner drop it. With the Engine skipped no such step ran, and the run job's own stands. With a folder there it fails; nothing goes up.

Limits:
- A deleted `advice-cost` reads at the worst case (issue 2071); one created after `apply`'s is untried (issue 2127).
- A step after the Engine can have the runner drop the job's `commit` too, or lose the job before its outputs; `apply` then skips, and the run job's `advice-cost` stands (issue 2137). Not tried.
- Where the writer fails, the run job's own stands (issue 2137); a failed upload may have deleted it: the worst case. Both fail `apply`.
- An advise step stopped before its first hand-on counts at the worst case once the Engine runs.
- That the runner drops a masked output is the readers' report, not a trial's.

## Why

P-104: outputs survive a stop, and a later job's `overwrite: true` replaces the artifact; the Engine's step cannot change another step's output. The writer judges nothing, lest a planted value stand: the pass reads a malformed one as none (0224). Rejected: an output of `unasked` to tell a Run that stopped early from one whose output was dropped, since that output can be dropped as well.

## Boundaries

| Boundary | Check |
|---|---|
| The advise step hands on its worst case before its first ask; one it cannot hand on stops it before any ask | `tests/test_advise.py::test_the_step_hands_on_the_runs_cost_before_its_first_ask_and_again_as_it_ends`, `harness/advise.py`; mutant: "the step hands on no cost before its first ask" |
| It hands on its own cost as it ends, whatever ended it | `tests/test_advise.py::test_the_step_hands_on_the_runs_cost_before_its_first_ask_and_again_as_it_ends`, `harness/advise.py`; mutant: "the step hands on no cost as it ends" |
| Each cost is handed on before the file is written | `tests/test_advise.py::test_the_step_hands_on_the_runs_cost_before_its_first_ask_and_again_as_it_ends`, `harness/advise.py`; mutant: "the step writes the cost file before it hands the cost on" |
| `apply` writes the worst case where none was handed on, and it is no cost | `tests/test_advise.py::test_apply_writes_the_cost_the_run_job_handed_on_as_it_is`, `harness/handed.py`; mutant: "apply says no reader was asked where none was handed on" |
| It writes one unless the Engine step was skipped | `tests/test_tools.py::test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply trusts an empty cost once the Engine ran" |
| It writes none where the Engine step was skipped | `tests/test_tools.py::test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply writes the worst case where the Engine was skipped" |
| It writes the cost as it is, whatever its size | `tests/test_advise.py::test_apply_writes_the_cost_the_run_job_handed_on_as_it_is`, `harness/handed.py`; mutant: "apply cuts a cost past what the pass reads to fit" |
| It writes only into a new folder | `tests/test_advise.py::test_apply_writes_the_cost_the_run_job_handed_on_as_it_is`, `harness/handed.py`; mutant: "apply writes the cost into a folder already there" |
| The run job hands the cost on as its output | `tests/test_tools.py::test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "the run job hands on no cost" |
| `apply` uploads it over the run job's `advice-cost` | `tests/test_tools.py::test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply uploads the cost beside the run job's, not over it" |
| A late finalise left a second artifact beside `apply`'s (P-106): two of a name are none and not whole, so the cost counts at the worst case. Replacement is untried | `tests/test_adapters.py::test_trial_p106s_two_artifacts_of_one_name_are_not_whole`, `adapters/artifacts.py`; mutant: "two outcomes are read as one" |
| It writes it whatever failed before, first but for its checkout | `tests/test_tools.py::test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply writes no cost once a step before failed" |
| The upload goes up only where the write passed | `tests/test_tools.py::test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply uploads a file its writer did not write" |
| The upload has a limit of its own | `tests/test_tools.py::test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "the cost's upload has no limit of its own" |
| A workflow with no output stops the step before any ask | `tests/test_advise.py::test_the_step_hands_on_the_runs_cost_before_its_first_ask_and_again_as_it_ends`, `harness/advise.py`; mutant: "the step asks with no output to hand the cost on" |
| An upload that finds no file fails | `tests/test_tools.py::test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "apply passes a cost it could not write" |
