# 2718. An implementing Run's apply reads its draft again through its Role's App

Status: accepted. 2026-12-31, the Solution Architect; I-29's apply half, issue 2571, pull request 2718. Extends decisions 0188, 0219, 0242, 2625, 2708 and 2716.

## Decision

`harness/apply_step.py` applies the author Role's implementing Run, as decision 2625 applies an opening; `harness/apply.py` still decides.

| What | Decided |
|---|---|
| Which Run | An issue's `implement` of the Kernel's `author_role`, as `harness/read.py` asks it (decision 2716) |
| The token | The author's own App, granted `apply.ISSUE_READS`; with no key in the apply job, `app_not_in_apply` before any mint |
| The read again | `harness/work.py`'s `issue`, once, keeping the drafts' approved contracts |
| The work | `work.implementing`'s: the chosen draft's branch, head and `judged`, all from that one read; none for a draft not chosen, refused `work_not_given` (decision 2625) |
| The parent | The chosen draft's head; one not the admission's `branch_head` is `opening_branch_elsewhere` (issue 2169) |
| The hold | The list at the draft's base, read through the read token at the head the one read told, an open draft on the default branch; never at that Role-pushed head |
| The bundle | From the Run's own result folder, as an opening's (decision 2533) |
| A draft or issue that moved | `superseded`: `head_moved` for a draft its hold reads at another head, retargeted, closed or marked ready, `issue_moved` for the issue |

Record 2716's third Limit and decision 2708's first are met.

Limits:
- No live implementing Run applies before the Maintainer registers dev-lead's App, gives the apply job its key and names `author_role`.
- `tests/test_token_needs.py` walks no implementing Run: no App in `config/apps.json` implements yet.
- The draft's base is read once, at the hold; a base that moves after it is not seen, as with a review's push.

## Why

Earlier pieces built an implementing Run's work and its Task, but `apply` refused the Run as `issue_not_built`. Its push lands on a draft a Role pushed, so the list it is held to is read at the draft's base, never at its head. The parent and the contract come from the one read that chose the draft, so they cannot disagree.

## Boundaries

| Boundary | Check |
|---|---|
| The author's implementing Run is applied | `tests/test_steps.py::Apply.test_an_implementing_runs_push_lands_on_its_draft_held_at_the_drafts_base`, `harness/apply_step.py`; mutant: "apply asks with no author" |
| Its read token is granted the issue's reads | `tests/test_steps.py::Apply.test_an_implementing_runs_push_lands_on_its_draft_held_at_the_drafts_base`, `harness/apply_step.py`; mutant: "an implementing Run's read token is a pull request's reads" |
| It is given work from the one read | `tests/test_steps.py::Apply.test_an_implementing_runs_push_lands_on_its_draft_held_at_the_drafts_base`, `harness/apply_step.py`; mutant: "an implementing Run is given no work" |
| Its push is held at the draft's base | `tests/test_steps.py::Apply.test_an_implementing_runs_push_lands_on_its_draft_held_at_the_drafts_base`, `harness/apply_step.py`; mutant: "an implementing push is held at the draft's head" |
| Its `judged` is the one read's | `tests/test_steps.py::Apply.test_an_implementing_runs_push_lands_on_its_draft_held_at_the_drafts_base`, `harness/apply_step.py`; mutant: "an implementing push is judged by no contract" |
| Its parent is the head the one read told | `tests/test_steps.py::Apply.test_an_implementing_run_whose_draft_or_issue_moved_is_told_apart`, `harness/apply_step.py`; mutant: "an implementing push's parent is the admission's, not the one read's" |
| A draft that moved is told apart from an issue that moved | `tests/test_steps.py::Apply.test_an_implementing_run_whose_draft_or_issue_moved_is_told_apart`, `harness/apply_step.py`; mutant: "a moved draft is an issue that moved" |
| A draft not chosen keeps the admitted parent | `tests/test_steps.py::Apply.test_an_implementing_run_whose_draft_or_issue_moved_is_told_apart`, `harness/apply_step.py`; mutant: "a draft not chosen has no parent" |
| A draft retargeted from the default branch is a head that moved | `tests/test_steps.py::Apply.test_an_implementing_run_whose_draft_or_issue_moved_is_told_apart`, `harness/apply_step.py`; mutant: "a retargeted draft's push is held at its new base" |
| A draft closed or marked ready since its read is a head that moved | `tests/test_steps.py::Apply.test_an_implementing_run_whose_draft_or_issue_moved_is_told_apart`, `harness/apply_step.py`; mutant: "a draft marked ready is pushed to as a draft" |
| Its bundle is its own folder's | `tests/test_steps.py::Apply.test_an_implementing_runs_push_lands_on_its_draft_held_at_the_drafts_base`, `harness/apply_step.py`; mutant: "an implementing push's bundle is fetched from no folder" |
