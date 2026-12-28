# 9999. The Factory's draft is marked ready by a Kernel act once its checks pass

Status: accepted. 2026-12-28, the Solution Architect; issue 2643, pull request 9999. Amends design §4.1 and settles the head decision 0239 left open. Rests on decisions 0005, 0086, 2627 and 2632.

## Decision

Not the Run's `apply` but a later act marks the draft ready: `mark_ready`, on the issue's Decision.

| What | Decided |
|---|---|
| When it is admitted | The issue is `in_progress` on `linked_draft`, the draft is the Factory's, an author Role is named and its checks pass. |
| What it carries | `pull_request`, the draft's number, and `branch_head`, its head as read with passing checks (issue 1059). Both are the act's alone. |
| What it needs | The head told, or it defers `branch_unreadable`. A contract approved or none, or decision 2632's Hold or deferral. |
| A draft a person took back | Any `converted_to_draft` on the draft's timeline gives nothing, `returned_to_draft`, and calls no one: the work is theirs (design §4.1). |
| Its brakes | An approval's: failed jobs held to `max_attempts` and the Run ceiling, then the act ceiling and the Pause. |
| Who carries it out | The author Role's App, dev-lead, granted `pull_requests: write`; qa-lead's App if the Maintainer declines. |
| The harness half | Its ready step re-reads the draft and its head, asks the Kernel again, writes once and reads the flag back. A flag already false sends nothing (§3.6). |

Limits:
- The port reads `contract` only while the draft's checks fail (pull request 2641), so every mark ready defers on `draft_contract_unreadable` until it reads it on passing checks too.
- An implementing round on a draft a person took back is still admitted; only the mark ready stops there.
- No comparison of the act with a later Decision, and no deferral on a Run not identified, until the harness half.
- Dormant while no author Role is named.

## Why

Design §4.1 gave the mark ready to the Run's `apply`, so a Run would judge its own work done. Passing checks are a fact the Kernel reads, so the act is the Kernel's, braked as an approval since it hands the work to review.

## Boundaries

| Boundary | Check |
|---|---|
| Passing checks at a told head on an approved contract, or none, act; a pending draft, a person's or a stranger's gives nothing | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "passing checks mark nothing" |
| The act names the draft and its head, and nothing else does | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `tests/test_tools.py::Examples.test_a_mark_ready_names_the_draft_and_its_head_and_nothing_else_does`, `examples/invalid/issue-decision.a-mark-ready-with-no-head.json`, `kernel/issue.py`; mutant: "the mark ready names no head" |
| A head not told defers | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "a draft is marked ready with its head unread" |
| A contract not approved or changed holds, one unread defers | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "a draft is marked ready on a contract no person approved" |
| A draft a person took back gives nothing and calls no one | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "a draft a person took back is marked ready" |
| Its failed jobs are held to the attempts | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "the mark ready's failed jobs are not held to the attempts" |
| It waits at the act ceiling and the Pause | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "the mark ready is not asked of the act ceiling" |
