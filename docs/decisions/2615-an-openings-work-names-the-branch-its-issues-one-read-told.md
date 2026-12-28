# 2615. An opening's work names the branch its issue's one read told

Status: accepted. 2026-12-28, the Solution Architect's split of issue 838's issue Run, part two; issue 838, pull request 2615. Extends decisions 0064, 0226 and 1208, and builds rows decisions 0219 and 0225 left waiting on `harness/work.py`.

## Decision

`harness/work.py` reads an issue's Run's item again and gives `harness/apply.py`'s `job` an opening's `work`.

| What | Decided |
|---|---|
| The read again | `issue` reads the issue as the pass does, through the Run's own credential (decision 0064) |
| The spans | The Runs are held to the pass record that admitted the Run, and that record is the one before; with none, the spans are unread and the Kernel defers |
| The tracking issue | A read not answered, the Factory's, never the item's |
| The branch | The issues port tells the work branch whose head it read, or none (decision 1208); `work` names that branch and that head, from the one read |
| The commit | `admitted_at` is the admission's branch head, else its base head: a push lands on it, never on this read (decision 0226) |
| The work | The reader, branch, head, the Role's App's login, the Runs as listed, and no contract judged |
| Not given | No branch told, an implementing Run's, another Role's or no App name: none, which `job` refuses, `work_not_given` |

Limits:
- Nothing calls it yet: `harness/apply_step.py` and `harness/read.py` wire it later; `issue_not_built` still stops an issue's Run.
- The fetch is not set: decision 2533's first Limit stands.
- An implementing Run's work is not built here (stories S8 and S9).
- The token of the Role's own App is `apply_step`'s mint; this names its login alone.
- Whether the reader App's grant covers every read `adapters/issues.py`'s `read` reaches is not verified.
- The `applied/1` head of an issue's Run is the admitted commit, piece (iii)'s to check.
- The entry in `tests/test_token_needs.py` is classed in piece (iii), after pull request 2570.

## Why

Decision 0225 left the branch a Role pushes to waiting on the issues port, and decision 0219 the branch half of its row on this file. One read tells both the branch and its head, so they cannot disagree.

## Boundaries

| Boundary | Check |
|---|---|
| The Runs are listed for the issue | `tests/test_work.py::Read.test_the_issue_is_read_again_as_the_pass_reads_it`, `harness/work.py`; mutant: "the issue's Runs are listed as a pull request's" |
| The Runs are held to the admitting record | `tests/test_work.py::Read.test_the_issue_is_read_again_as_the_pass_reads_it`, `harness/work.py`; mutant: "the issue's Runs are not held to the record that admitted the Run" |
| The admitting record is the one before | `tests/test_work.py::Read.test_the_issue_is_read_again_as_the_pass_reads_it`, `harness/work.py`; mutant: "the record before is not handed to the issues port" |
| What is no pass record is no record before | `tests/test_work.py::Read.test_the_issue_is_read_again_as_the_pass_reads_it`, `harness/work.py`; mutant: "what is no pass record is handed as the record before" |
| The run list stops at the issue's creation | `tests/test_work.py::Read.test_the_issues_own_creation_is_the_floor`, `harness/work.py`; mutant: "the run list is read with no floor" |
| The tracking issue is a read not answered | `tests/test_work.py::Read.test_each_read_that_fails_is_named_by_its_stage`, `harness/work.py`; mutant: "the tracking issue is told as the item's own fault" |
| A read that told no branch tells no work | `tests/test_work.py::Read.test_no_branch_told_tells_no_work`, `harness/work.py`; mutant: "a read that told no branch tells work" |
| The port tells only the branch whose head it read | `tests/test_adapters.py::Branches.test_the_issues_port_tells_the_branch_whose_head_it_read`, `adapters/issues.py`; mutant: "the port tells a branch whose head it did not read" |
| The work names the head the read told | `tests/test_work.py::Read.test_the_issue_is_read_again_as_the_pass_reads_it`, `harness/work.py`; mutant: "the work names no head" |
| A push lands on the admission's branch head first | `tests/test_work.py::Work.test_the_push_lands_on_the_admitted_commit`, `harness/work.py`; mutant: "the admission's base head is put before its branch head" |
| An implementing Run is given no work | `tests/test_work.py::Work.test_anything_but_the_contract_writers_opening_is_given_no_work`, `harness/work.py`; mutant: "an implementing Run is given work" |
| Another Role's opening is given no work | `tests/test_work.py::Work.test_anything_but_the_contract_writers_opening_is_given_no_work`, `harness/work.py`; mutant: "another Role's opening is given work" |
