# 2708. An implementing Run's work names its draft and the approved contract

Status: accepted. 2026-12-31, the Solution Architect; I-29's work half, issue 2571, pull request 2708. Extends decisions 0219, 0242, 2615, 2627, 2632, 2641 and 2706.

## Decision

`harness/work.py` gives `job` an implementing Run's work: its draft and the contract a person approved, from its issue's one read. The word `job` admits on again and the contract it hands the push come from that same read.

| What | Decided |
|---|---|
| The keep | `adapters/contract.py` keeps `(contract, its path)` at the approving review's commit, after a whole read (decision 2706) |
| The thread | `draft_contract` keeps it by the draft's number, through `linked` and `issues.told`, into `work.issue`; never into `issue-facts/1` |
| The drafts | `told["drafts"]`: each linked draft whose head was read, its head, word and contract kept |
| Which draft | `told["drafts"][admit["pull_request"]]`, held by `draft_head`; one not told gives no work |
| Word and contract | `approved` needs a contract kept from the issue's own file, its item the admitted issue; `none` needs none kept; else no work |
| Who | The Kernel's `author_role`, never `contracted.ROLE`, for `implement`, its App named |
| The work | The draft's own head, never `told["branch"]`, the login, the Runs and `judged` |
| 2615's row | "An implementing Run is given no work" now reads: only through `implementing`; its mutant sends that admit down the opening's path, which gives the contract writer work |

Limits:
- Nothing calls it yet: `harness/read.py` and `harness/apply_step.py` wire it later; `issue_not_built` stops an issue's Run.
- Decision 2533's first Limit, the fetch not set, and decision 2641's first Limit stand.
- dev-lead's App is not registered: no login, no work.
- With no next opening's branch told, `told` is None: no work.
- An approval dismissed between the read and the push is not seen.
- A read again may find a newer person's approval: accepted, as the Kernel decides on that read.
- The contract's bytes are held within decision 0234's bounds.

## Why

`job` decides again on `work.issue`'s own facts (`apply._still`, `issue.still_admitted`), so the word, the contract handed to `judged` and the draft's head come from one read and cannot disagree.

## Boundaries

| Boundary | Check |
|---|---|
| The drafts carry the contract the read kept | `tests/test_work.py::Read.test_each_drafts_head_word_and_approved_contract_come_from_the_one_read`, `harness/work.py`; mutant: "the drafts are told no contract kept" |
| The work is the admitted draft's | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "the work names another draft than the admitted one" |
| A draft not on the issue's work branch is given no work | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "a draft not told on the issue's work branch is given work" |
| An approved word needs a contract kept | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "a contract the read did not keep judges the push" |
| The word none needs nothing kept | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "a contract kept beside the word none is read past" |
| Another word is given no work | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "a contract in another word is judged as none asked" |
| The contract is the issue's own file | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "a contract from another file judges the push" |
| The contract is the admitted issue's | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "another issue's contract judges the push" |
| The push is judged by the contract kept | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "an implementing Run is judged by no contract" |
| The work names the draft's own branch | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "an implementing Run's work names the next opening's branch" |
| The contract writer never implements | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "the contract writer implements" |
| Only `implement` is given a draft's work | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "another Intent on a draft is given work" |
| A Role with no name is given no work | `tests/test_work.py::Work.test_anything_but_the_contract_writers_opening_is_given_no_work`, `harness/work.py`; mutant: "a Role with no name is given work" |
| What is no draft's number names no draft | `tests/test_work.py::Work.test_an_implementing_run_is_given_the_contract_a_person_approved`, `harness/work.py`; mutant: "what is no draft's number names a draft" |
| A fix is told its facts, Runs and kept contract by its read again, and its branch by that read's pull request at the same head | `tests/test_steps.py::Reread.test_a_fix_is_told_its_branch_head_runs_and_contract_from_the_one_read`, `harness/reread.py`; mutant: "a fix is told a branch at another head than the snapshot's" |
| A fix's push is judged by the contract its read kept | `tests/test_work.py::Fixing.test_a_fix_is_given_its_pull_requests_branch_and_the_contract_a_person_approved`, `harness/work.py`; mutant: "a fix on an unapproved contract is given work" |
| A fix is given only its issue's work branch | `tests/test_work.py::Fixing.test_a_fix_is_given_only_the_work_branch_of_the_issue_its_pull_request_was_opened_for`, `harness/work.py`; mutant: "a fix is given another issue's branch" |
| A fix whose facts ask no contract needs them read whole | `tests/test_work.py::Fixing.test_a_fix_is_given_its_pull_requests_branch_and_the_contract_a_person_approved`, `harness/work.py`; mutant: "a fix's contract read short is read as none asked" |
| Only the author Role's fix on a pull request is given work | `tests/test_work.py::Fixing.test_only_the_author_roles_fix_on_a_pull_request_is_given_work`, `harness/work.py`; mutant: "the contract writer fixes" |
| A fix is given work only on the admitted pull request | `tests/test_work.py::Fixing.test_a_fix_is_given_only_the_work_branch_of_the_issue_its_pull_request_was_opened_for`, `harness/work.py`; mutant: "a fix is given work on another pull request" |
| A fix is told the number its read read | `tests/test_steps.py::Reread.test_a_fix_is_told_its_branch_head_runs_and_contract_from_the_one_read`, `harness/reread.py`; mutant: "a fix is told no number" |
| A fix's read takes a branch only from a repo mapping | `tests/test_steps.py::Reread.test_a_fix_is_told_its_branch_head_runs_and_contract_from_the_one_read`, `harness/reread.py`; mutant: "a fix's read takes a repo of any shape" |
| A Kernel that names its author blank gives no fix work | `tests/test_work.py::Fixing.test_only_the_author_roles_fix_on_a_pull_request_is_given_work`, `harness/work.py`; mutant: "a Kernel that names its author blank fixes" |
