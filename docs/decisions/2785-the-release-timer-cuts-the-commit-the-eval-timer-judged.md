# 2785. The release timer cuts the commit the eval timer judged

Status: accepted. 2027-01-02, the Solution Architect and the Factory Builder; issue 2657, part 3 of issue 2654. Amends decisions 0076 and 2113: a scheduled cut is of the eval's commit.

## Decision

release.yml keeps its schedule and its condition. On the schedule, `release/move.py` cuts the commit that `timed_head` in `adapters/candidate.py` names, never `main`'s head.

| What | Decided |
|---|---|
| The commit | That of the newest scheduled run of eval.yml, by its path, only where it completed, succeeded and is a first attempt |
| Nothing to cut | The run failed, was skipped, still runs or was run again: `eval_gate_closed`. Its commit is a Release: `already_released`. An older run is never read instead |
| A list not read | `step_unreadable` |
| How it ends | Nothing is written and the run is red, as for every refused cut |
| The timer | `41 6 * * 2-6`, one tick after each weekday's eval |
| The notes | The index is left out, `index_of_another_commit`, where the checkout is not the commit cut (amends decision 2728's index row) |
| A dispatch | The Maintainer's, of its own run's commit, as before |

Limits:
- The timer waits on no eval. A later start than any measured leaves that commit uncut.
- A list GitHub answers late can name the run before; the gate still judges its commit for the next patch.
- A Release tagged between the scheduled eval's start and its plan is not seen: an older commit could then be cut as the newer Release. The gate refuses every later tag.
- A gate set is judged by dispatches alone, so once one is named no scheduled cut passes (decision 2717).

## Why

The cut's timer took `main`'s head, which no eval had judged once anything merged after it.

GitHub starts these timers hours late. Three evals due at 19:37Z started at 00:37Z and 00:54Z; twelve releases due at 06:41Z started from 13:16Z to 17:11Z. An eval may run two hours, so a tick soon after could come first.

Waking on the eval's end, `workflow_run`, was rejected: decision 1378 refuses it beside a secret.

## Boundaries

| Boundary | Check |
|---|---|
| A scheduled cut is of the eval's commit | `tests/test_release_step.py::Step.test_the_schedules_cut_is_of_the_commit_the_newest_scheduled_eval_judged`, `release/move.py`; mutant: "the schedule cuts main's head" |
| A dispatch is of its own run's commit | `tests/test_release_step.py::Step.test_the_schedules_cut_is_of_the_commit_the_newest_scheduled_eval_judged`, `release/move.py`; mutant: "a dispatch is of the scheduled eval's commit" |
| Nothing to cut writes nothing, by its code | `tests/test_release_step.py::Step.test_the_schedule_with_nothing_to_cut_writes_nothing_and_says_why`, `release/move.py`; mutant: "a scheduled eval that did not pass is asked as a commit" |
| An older eval is never cut instead | `tests/test_release_step.py::Candidate.test_the_newest_scheduled_evals_commit_is_read_from_its_list_or_not_at_all`, `adapters/candidate.py`; mutant: "an older scheduled eval that passed is cut" |
| A list read in part stops the cut | `tests/test_release_step.py::Candidate.test_the_newest_scheduled_evals_commit_is_read_from_its_list_or_not_at_all`, `adapters/candidate.py`; mutant: "a list of scheduled evals read in part is read" |
| Another workflow's run is never read as the eval's | `tests/test_release_step.py::Candidate.test_the_newest_scheduled_evals_commit_is_read_from_its_list_or_not_at_all`, `adapters/candidate.py`; mutant: "another workflow's run is among the scheduled evals" |
| An index of another commit is left out, and said | `tests/test_release_step.py::Notes.test_the_checkouts_index_is_left_out_of_a_cut_of_another_commit`, `release/move.py`; mutant: "the checkout's index is under the notes of a cut of another commit" |
