# 2625. An opening's apply reads its issue again through its Role's own App

Status: accepted. 2026-12-28, the Solution Architect's ruling on issue 838's issue Run, part (iii); issue 838, pull request 2625. Extends decisions 0064, 0219, 2533 and 2615.

## Decision

`harness/apply_step.py` applies the contract writer's opening, with calls alone; `harness/apply.py` still decides.

| What | Decided |
|---|---|
| The token | Read with the Role's own App, granted `apply.ISSUE_READS`; a pull request's Run keeps `apply.READS` |
| The read again | `harness/work.py`'s `issue`, once, before `job` asks, and only for a Result read; the admitting record the one before |
| The head | The commit the Run was admitted for (decision 0226); an issue has no diff |
| The work | `harness/work.py`'s `work`, with the fetch from the Run's own result folder (decision 2533); none where no branch was told, so `job` refuses `work_not_given` |
| The hold | A push is held to the list at the commit admitted, its bundle from the same folder |
| An issue that moved | `superseded`, `issue_moved` |

Record 2618's Limit, "part (iii), after pull request 2570", is met: part 2a merged, and an opening reads no acceptance results.
Met here as well: decision 2533's first Limit, for an opening alone (a pull request's push keeps decision 2408's lock), and decision 2615's Limits on its caller, its fetch, its token_needs entry and its reader's grant, which `tests/test_token_needs.py` holds for qa-lead's App.

Limits:
- No live opening applies before the Maintainer names the opening Role and gives the apply job qa-lead's key.
- `tests/test_token_needs.py` walks the step whole for each App's mint, so pr-review's entry still lists the push's grant reads, which only an opening reaches.
- An opening's `applied/1` head is the commit admitted, as `read` hands it, not a commit read; only `adapters/closed.py` reads that head, and for a pull request alone.

## Why

Piece (ii) built an opening's Task, but its `apply` gave `job` no work, so any push or draft it asked for was refused. The issue is read again as the pass reads it, so `apply` asks the Kernel what it was asked.

## Boundaries

| Boundary | Check |
|---|---|
| An opening reads through qa-lead's App, given the branch its issue told | `tests/test_steps.py::Apply.test_an_openings_push_goes_through_its_roles_own_app_on_the_branch_its_issue_told`, `harness/apply_step.py`; mutant: "an opening is given no work" |
| An opening's push is held at the commit admitted | `tests/test_steps.py::Apply.test_an_openings_push_goes_through_its_roles_own_app_on_the_branch_its_issue_told`, `harness/apply_step.py`; mutant: "an opening's push is held at no commit" |
| With no Result, the issue is not read | `tests/test_steps.py::Apply.test_an_opening_is_given_no_work_where_it_has_no_result_or_no_branch_told`, `harness/apply_step.py`; mutant: "an opening with no Result reads its issue" |
| An issue that moved is told apart | `tests/test_steps.py::Apply.test_an_opening_whose_issue_moved_or_went_unread_is_told_apart`, `harness/apply_step.py`; mutant: "an issue that moved is a head that moved" |
| An opening's read token is granted the issue's reads | `tests/test_steps.py::Apply.test_an_openings_push_goes_through_its_roles_own_app_on_the_branch_its_issue_told`, `harness/apply_step.py`; mutant: "an opening's read token is a pull request's reads" |
| A pull request's Run is given no work, so pr-review's read token needs no grant to push (`tests/test_token_needs.py`) | `tests/test_steps.py::Apply.test_an_opening_is_given_no_work_where_it_has_no_result_or_no_branch_told`, `harness/apply_step.py`; mutant: "a pull request's Run is given work" |
