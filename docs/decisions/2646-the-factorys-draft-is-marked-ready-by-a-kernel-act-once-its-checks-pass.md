# 2646. The Factory's draft is marked ready by a Kernel act once its checks pass

Status: accepted. 2026-12-28, the Solution Architect; issue 2643, pull request 2646. Amends design §4.1 and settles the head decision 0239 left open. Rests on decisions 0005, 0086, 2627 and 2632.

## Decision

Not the Run's `apply` but a later act marks the draft ready: `mark_ready`, on the issue's Decision.

| What | Decided |
|---|---|
| When it is admitted | The issue is `in_progress` on `linked_draft`, the draft is the Factory's, an author Role is named and its checks pass. |
| What it carries | `pull_request`, the draft's number, and `branch_head`, its head as read with passing checks (issue 1059). Both are the act's alone. |
| What it needs | A told head, else `branch_unreadable`; a contract approved or none, else decision 2632's Hold or deferral. |
| A draft a person took back | Any `converted_to_draft` on the draft's timeline gives nothing, `returned_to_draft`, calling no one (design §4.1). |
| Its brakes | A Run's with no Engine, a Run in flight or not: `max_attempts`, the Run ceiling, unstarted jobs' own bound, one landed spending a Run; then the act ceiling and the Pause. No Run's person ending holds it. |
| Who carries it out | dev-lead's App, granted `pull_requests: write`; else qa-lead's. |
| The harness half | Its ready step re-reads the draft and head, asks the Kernel again, writes once, reads the flag back; a flag already false sends nothing. |

Limits:
- The port reads `contract` only while the draft's checks fail (pull request 2641): every mark ready defers until issue 2644.
- An implementing round on a draft a person took back is still admitted; only the mark ready stops there (issue 2645).
- No comparison of the act with a later Decision, and no deferral on a Run not identified, until the harness half.
- Dormant until an author Role is named.

## Why

Design §4.1 gave the mark ready to the Run's `apply`, so a Run judged its own work done. Passing checks are a fact the Kernel reads, so the act is the Kernel's, braked as a Run with no Engine since it hands the work to review.

## Boundaries

| Boundary | Check |
|---|---|
| Passing checks at a told head on an approved contract, or none, act; a pending draft, a person's or a stranger's gives nothing | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "passing checks mark nothing" |
| The act names the draft and its head, and nothing else does | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `tests/test_tools.py::Examples.test_a_mark_ready_names_the_draft_and_its_head_and_nothing_else_does`, `examples/invalid/issue-decision.a-mark-ready-with-no-head.json`, `examples/invalid/issue-decision.a-head-beside-another-act.json`, `kernel/issue.py`; mutant: "the mark ready names no head" |
| A head not told defers | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "a draft is marked ready with its head unread" |
| A contract not approved or changed holds, one unread defers | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "a draft is marked ready on a contract no person approved" |
| A draft a person took back gives nothing and calls no one | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "a draft a person took back is marked ready" |
| Its failed jobs are held to the attempts and the Run ceiling | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "the mark ready's failed jobs are not held to the attempts" |
| Its spent attempts hold with a Run in flight | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "the mark ready's spent attempts are not asked while a Run is in flight" |
| Its jobs that never started are bound apart | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "the mark ready's jobs that never started are unbounded" |
| It waits at the act ceiling and the Pause | `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "the mark ready is not asked of the act ceiling" |
| A Run listed before its name defers the mark ready once the brakes let it through, as an approval's | `tests/test_issue.py::UnidentifiedRuns.test_an_unidentified_run_defers_the_mark_ready_once_the_brakes_let_it_through`, `kernel/issue.py`; mutant: "an unidentified Run does not defer the mark ready" |
| `still_marked` holds only while the Kernel, asked again, marks the same draft ready at the same head for the same issue and content, each read whole | `tests/test_issue.py::StillMarked.test_only_the_same_mark_ready_at_the_same_head_is_still_wanted`, `kernel/issue.py`; mutant: "the ready step writes on a draft whose head moved" |
| The port reads the draft's contract while its checks pass: a passing draft on an approved contract is marked ready, and a read short defers (issue 2644) | `tests/test_adapters.py::DraftContract.test_a_passing_draft_on_an_approved_contract_is_marked_ready_and_one_read_short_defers`, `adapters/linked.py`; mutant: "a passing draft's contract is not read" |
| No implementing round is admitted on a draft a person took back either; no one is called, ahead of every Hold and deferral of the round (issue 2645) | `tests/test_issue.py::Outcomes.test_no_implementing_round_is_admitted_on_a_draft_a_person_took_back`, `kernel/issue.py`; mutant: "a round is admitted on a draft a person took back" |
| A draft a person took back reads `returned_to_draft` whatever its checks, once they can be read: pending ones call no one either (issue 2683) | `tests/test_issue.py::Outcomes.test_no_implementing_round_is_admitted_on_a_draft_a_person_took_back`, `kernel/issue.py`; mutant: "a draft a person took back is read as linked while its checks are pending" |
| Only a person's conversion to a draft takes it back: an App's leaves the rounds and the mark ready to run, and an unread converter defers (issue 2688) | `tests/test_issue.py::Outcomes.test_no_implementing_round_is_admitted_on_a_draft_a_person_took_back`, `tests/test_issue.py::Outcomes.test_the_factorys_draft_is_marked_ready_once_its_checks_pass_at_a_told_head`, `kernel/issue.py`; mutant: "an App's conversion takes the draft back" |
| A conversion to a draft by an App with a person's token is the person's, the reading that stops work; its marking ready the App's (issues 368, 2688) | `tests/test_adapters.py::Linked.test_a_linked_pull_requests_own_facts_are_read_as_a_pull_requests_are`, `adapters/linked.py`; mutant: "a linked pull request's conversion by an App with a person's token is the App's" |
| An App's or the machine user's conversion moves the issue back to `in_progress` by the platform, bound by the act ceiling (issue 2692) | `tests/test_issue_simulator.py::IssueSimulation.test_an_app_converting_the_factorys_draft_takes_nothing_back`, `lifecycle/issue.json`; mutant: "an App's conversion of the Factory's pull request to a draft is undeclared" |
