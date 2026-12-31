# 2706. An issue's read keeps each draft's approved contract outside its facts

Status: accepted. 2026-12-31, the Solution Architect; I-29's work half, part one, issue 2571, pull request 2706. Extends decisions 0234 and 2641.

## Decision

The issues port's one read keeps, for each linked draft, the contract a person approved, so that an implementing Run's push can be held to it; the facts never carry it.

| What | Decided |
|---|---|
| The keep | `adapters/contract.py` keeps `(contract, its path)`, decoded at the approving review's commit, only once its read is whole, never before a part that may still fall short |
| The thread | `adapters/draft_contract.py` keeps it by the draft's number, whatever the word; `adapters/linked.py` and `issues.told` pass on `contracts`, given by the caller |
| Outside the facts | The kept contract never enters `issue-facts/1`; a read with no `contracts` keeps nothing |

Limits:
- Nothing reads the kept contracts until the record "An implementing Run's work names its draft and the approved contract".
- An approval dismissed between the read and a later push is not seen.
- The contract's bytes are held within decision 0234's bounds.

## Why

A push must be judged by the contract a person approved, never the one in the tree it pushes. `adapters/contract.py` already decodes that contract to digest it, so the read that tells the word keeps it, and no second read can disagree.

## Boundaries

| Boundary | Check |
|---|---|
| A contract is kept only from a whole read | `tests/test_adapters.py::ApprovedContract.test_a_whole_read_keeps_the_contract_a_person_approved_at_its_commit`, `adapters/contract.py`; mutant: "a contract is kept from a read not whole" |
| A whole read keeps the contract a person approved | `tests/test_adapters.py::ApprovedContract.test_a_whole_read_keeps_the_contract_a_person_approved_at_its_commit`, `adapters/contract.py`; mutant: "a whole read keeps no contract" |
| The contract is kept under the draft's own number | `tests/test_adapters.py::DraftContract.test_the_contract_read_is_the_issues_own_at_the_drafts_head`, `adapters/draft_contract.py`; mutant: "the draft's contract is kept under another number" |
| A draft whose read kept nothing keeps nothing | `tests/test_adapters.py::DraftContract.test_the_contract_read_is_the_issues_own_at_the_drafts_head`, `adapters/draft_contract.py`; mutant: "a draft whose read kept nothing keeps under its number" |
| The linked read keeps each draft's contract | `tests/test_adapters.py::DraftContract.test_only_a_failing_or_passing_drafts_contract_is_read`, `adapters/linked.py`; mutant: "the linked entry keeps no draft's contract" |
| The issue's one read keeps each draft's contract | `tests/test_adapters.py::DraftContract.test_a_passing_draft_on_an_approved_contract_is_marked_ready_and_one_read_short_defers`, `adapters/issues.py`; mutant: "the issues port keeps no draft's contract" |
| A pull request's asking issue keeps its approved contract (issue 2572) | `tests/test_adapters.py::AcceptanceContract.test_the_asking_issues_approved_contract_is_kept_beside_the_answer`, `adapters/acceptance.py`; mutant: "the asking issue's read keeps into nothing" |
| Acceptance hands that read the caller's keep | `tests/test_adapters.py::AcceptanceContract.test_the_asking_issues_approved_contract_is_kept_beside_the_answer`, `adapters/acceptance.py`; mutant: "acceptance hands its read nothing to keep into" |
| A pull request's snapshot keeps it beside its facts | `tests/test_adapters.py::Snapshot.test_a_snapshot_keeps_the_approved_contract_beside_its_facts_once_whole`, `adapters/facts.py`; mutant: "the snapshot keeps no approved contract" |
| The snapshot keeps it only once whole | `tests/test_adapters.py::Snapshot.test_a_snapshot_keeps_the_approved_contract_beside_its_facts_once_whole`, `adapters/facts.py`; mutant: "the snapshot keeps the approved contract before it is whole" |
| The snapshot hands acceptance its keep | `tests/test_adapters.py::Snapshot.test_a_snapshot_keeps_the_approved_contract_beside_its_facts_once_whole`, `adapters/facts.py`; mutant: "the snapshot hands acceptance nothing to keep into" |
| A snapshot out of `facts/1` keeps nothing | `tests/test_adapters.py::Snapshot.test_a_snapshot_keeps_the_approved_contract_beside_its_facts_once_whole`, `adapters/facts.py`; mutant: "the snapshot keeps the approved contract before its schema is checked" |
| Keeping the contract leaves the facts' acceptance as read | `tests/test_adapters.py::Snapshot.test_a_snapshot_keeps_the_approved_contract_beside_its_facts_once_whole`, `adapters/facts.py`; mutant: "a snapshot asked to keep the contract drops its acceptance" |
