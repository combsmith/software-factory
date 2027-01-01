# 2747. A fix is pushed at the head its Decision was made on

Status: accepted. 2027-01-01, the Solution Architect; issue 2572, pull request 2747. Extends decisions 2708, 2718, 2729, 2736 and 2740; discharges 2740's first Limit, 2736's last, 2729's fourth, and 2708's first for a fix.

## Decision

`harness/apply_step.py` gives `job` the author Role's `fix-findings` work on a pull request, at the head its Decision was made on, so decision 2740's hold now guards a live push.

| What | Decided |
|---|---|
| Which Run | A pull request's `fix-findings` of the Kernel's `author_role`; any other is applied as before |
| Its token | Its Role's own App, granted a pull request's reads and the grant its push reads, `apply.FIX_READS` |
| Its work | `work.fixing` of the one read again, with the Run's result folder to fetch from |
| Its head | The head its pass read the facts at, `read_head`; any other, or none, whatever the Result's status, is `head_moved` |
| Its hold | The pull request's base, read at that head, open, marked ready and on the default branch, or `head_moved` |

Limits:
- No App, key or manifest exists for `dev-lead`, and `author_role` names none: both are the Maintainer's, so no fix runs yet.
- The base is read once, at the hold.

## Why

A fix pushes onto a branch a person reviews. It is held where its Decision was made, so it never answers a head the Kernel did not read.

## Boundaries

| Boundary | Check |
|---|---|
| A fix's push lands on its pull request's head, held at its base | `tests/test_steps.py::Apply.test_a_fixs_push_lands_on_its_pull_requests_head_held_at_its_base`, `harness/apply_step.py`; mutant: "a fix is given no work" |
| A fix's token holds the grant its push reads | `tests/test_steps.py::Apply.test_a_fixs_push_lands_on_its_pull_requests_head_held_at_its_base`, `harness/apply_step.py`; mutant: "a fix's read token holds no grant" |
| A fix's work fetches from its Run's folder | `tests/test_steps.py::Apply.test_a_fixs_push_lands_on_its_pull_requests_head_held_at_its_base`, `harness/apply_step.py`; mutant: "a fix's work fetches from no folder" |
| A fix is told its work by the one read | `tests/test_steps.py::Apply.test_a_fixs_push_lands_on_its_pull_requests_head_held_at_its_base`, `harness/apply_step.py`; mutant: "a fix's read tells it nothing" |
| A fix at another head than its Decision's is superseded | `tests/test_steps.py::Apply.test_a_fix_whose_pull_request_moved_is_superseded`, `harness/apply_step.py`; mutant: "a fix is pushed at a head its Decision was not made on" |
| A fix's pull request closed, retargeted or a draft is superseded | `tests/test_steps.py::Apply.test_a_fix_whose_pull_request_moved_is_superseded`, `harness/apply_step.py`; mutant: "a fix is pushed to a pull request closed, retargeted or a draft" |
| A ready pull request is not a draft | `tests/test_steps.py::Apply.test_a_fix_whose_pull_request_moved_is_superseded`, `harness/apply_step.py`; mutant: "a ready pull request may be a draft" |
| A ready pull request is open | `tests/test_steps.py::Apply.test_a_fix_whose_pull_request_moved_is_superseded`, `harness/apply_step.py`; mutant: "a ready pull request may be closed" |
| A ready pull request is on the default branch | `tests/test_steps.py::Apply.test_a_fix_whose_pull_request_moved_is_superseded`, `harness/apply_step.py`; mutant: "a ready pull request may be on another branch" |
| Only the author Role's fix is applied as one | `tests/test_steps.py::Apply.test_a_fix_whose_pull_request_moved_is_superseded`, `harness/apply_step.py`; mutant: "another Role's fix-findings is a fix" |
| The author Role's Run of another Intent is no fix | `tests/test_steps.py::Apply.test_a_fix_whose_pull_request_moved_is_superseded`, `harness/apply_step.py`; mutant: "the author Role's Run of any Intent is a fix" |
| A fix whose Result did not complete is held at its head too | `tests/test_steps.py::Apply.test_a_fix_whose_pull_request_moved_is_superseded`, `harness/apply_step.py`; mutant: "a fix whose Result did not complete is held at no head" |
| A fix's token reaches every read it makes | `tests/test_token_needs.py::TokenNeeds.test_a_fix_granted_its_reads_holds_every_read_it_reaches`, `harness/apply.py`; mutant: "a fix's reads hold no grant" |
| The contract writer's fix, were it the author Role, is granted no push read and is held at its head | `tests/test_steps.py::Apply.test_the_contract_writers_fix_is_granted_no_push_read`, `harness/apply_step.py`; mutant: "the contract writer's fix is granted a push's reads" (issue 2755) |
