# 2632. No implementing Run is admitted on a contract no person approved

Status: accepted. 2026-12-28, the Solution Architect; I-29 at the implementing admission, issue 2631, pull request 2632. Extends decisions 0025 and 0217.

## Decision

Each linked pull request in `issue-facts/1` may carry `contract`: how its acceptance contract stands at its head. `kernel/issue.py` reads it in `_implementing`, after the rounds' brake and the draft's head.

| What | Decided |
|---|---|
| `approved` or `none` | The round is admitted. `none`: the issue asks for no contract. |
| `not_approved` | Held, `contract_not_approved`, and a person is called. |
| `changed` | Held, `contract_changed`, and a person is called. |
| Missing, null or another word | Deferred, `draft_contract_unreadable`, never a Run. |
| Where it is read | Only where a round would be admitted: the Factory's draft, an author Role named, its checks failing. |

Limits:
- No port fills `contract` yet, so every round defers until one does. The rule stays dormant while `config/defaults.json` names no author Role.
- The Kernel trusts the port's word for whose approval stands. The port half builds `contract` by calling `kernel/derive.py`'s `contract_reading` on the draft's own pull request facts (`acceptance`, `reviews`, `content_id`) with the Kernel's configuration, as `adapters/draft_checks.py` does.
- The port gives null unless the draft's `acceptance` and `reviews` pass `facts_incomplete` and `unreadable_reviews`; then it maps: `acceptance` null to `none`; a reading of None with a contract to `approved`; `contract_not_approved` and `contract_changed` to their words; every other reading to null, which defers. `acceptance_no_reporter` so defers silently: an accepted gap.
- `none` is true only where no person with write access placed `factory:contract` (decision 2605).
- The issue simulator owes the invariant "no implementing admission on a contract not approved" once the port fills `contract`.
- Once the draft is ready, `contract_reading` judges the contract again in full.

## Why

An implementing round was admitted whenever the Factory's draft failed its checks, so a Role could work against a contract no person approved, which I-29 forbids. The pull request side held this; the issue side did not. Carrying the contract and its reviews on each entry was rejected: one word suffices.

## Boundaries

| Boundary | Check |
|---|---|
| An approved contract, or none asked, admits the round; one not approved or changed holds the issue for a person, a Run in flight or none | `tests/test_issue.py::Outcomes.test_no_implementing_run_is_admitted_on_a_contract_no_person_approved`, `kernel/issue.py`; mutant: "a contract no person approved admits an implementing Run" |
| A state missing, null or in no known word defers, and in words is no fact | `tests/test_issue.py::Outcomes.test_no_implementing_run_is_admitted_on_a_contract_no_person_approved`, `examples/invalid/issue-facts.a-contract-state-in-words.json`, `kernel/issue.py`; mutant: "a contract's state in no known word admits an implementing Run" |
| The state is read after the rounds' brake and the draft's head, and nowhere a round would not be admitted | `tests/test_issue.py::Outcomes.test_no_implementing_run_is_admitted_on_a_contract_no_person_approved`, `kernel/issue.py`; mutant: "the contract is read before the draft's head" |
