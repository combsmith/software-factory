# 2605. An issue asks for a contract only by a person's `factory:contract` label

Status: accepted. 2026-12-28, the Solution Architect, on the Maintainer's handover of 2026-12-26 ('Make contracts opt-in: gate mandatory contract-first workflow on factory:contract'); issue 2570. Amends decision 0047's rows 'When an issue asks for a contract' and 'Slice 1'.

## Decision

A contract is opt-in. `adapters/acceptance.py` already reads the label alone, and `kernel/derive.py` reads an absent contract as none, so neither the port's reads nor the Kernel change.

| What | Decided |
|---|---|
| The label alone asks | An issue asks for a contract only while a person's `factory:contract` label stands on it, read as 0047 reads it. |
| No Intent asks on its own | `fix` and `implement` ask nothing, though the issue Lifecycle now runs `implement`. With no label, `acceptance` is null and whole. |
| A new Intent | Every Intent a Lifecycle runs is still named in a test, so a new one is ruled on whether it asks before it runs. |
| Who opens the draft | `qa-lead` still opens every draft, asked for a contract or not (decision 0219). |

Limits:
- The contract read is still unbuilt, so a pull request whose issue a person labelled still defers.
- The port takes no Intent, so none can ask. The Intent test names the Intents `kernel/issue.py` and `adapters/records.py` list, and `implement` by hand: one the Kernel admits outside them passes unruled, as `implement` did.
- Any person with write access may end the ask by removing the label, as 0047 reads it.

## Why

Under 0047's Intent half, every routine issue would wait on `qa-lead`'s contract and a person's approval of it once `implement` runs. The Maintainer made contracts opt-in: a person asks where done needs stating, and the item's own checks hold the rest (0219). Decision 0025's contract, where one is asked, is read as before.

## Boundaries

| Boundary | Check |
|---|---|
| Only a person's standing label asks; one an App placed asks nothing | `tests/test_adapters.py::Acceptance.test_an_issue_asks_for_a_contract_only_by_a_persons_label`, `adapters/acceptance.py`; mutant: "the label GitHub lists asks, whoever placed it" |
| An unlabelled issue, though labels named `fix` or `implement` stand on it, reads `acceptance` null and whole | `tests/test_adapters.py::Acceptance.test_no_intent_asks_for_a_contract_on_its_own`, `adapters/acceptance.py`; mutant: "a label named for an Intent asks" |
| Every Intent a Lifecycle runs, `implement` among them, is named, so a new one fails until it is ruled | `tests/test_adapters.py::Acceptance.test_every_intent_a_lifecycle_runs_is_ruled_on_whether_it_asks_for_a_contract`, `adapters/records.py`; mutant: "a dequeue's Run is read as no pull request's" |
| `qa-lead`'s one Intent pushes and opens the draft | `tests/test_tools.py::Authority.test_qa_lead_pushes_and_opens_a_pull_request_and_raises_nothing`, `roles/qa-lead.json`; mutant: "qa-lead's opening Intent pushes no commit" |
| `mark-ready` asks for no contract either; the Intent test names the records port's own lists, so no Intent is named by hand (issue 2689) | `tests/test_adapters.py::Acceptance.test_every_intent_a_lifecycle_runs_is_ruled_on_whether_it_asks_for_a_contract`, `tests/test_adapters.py::Records.test_a_run_name_is_read_whole_or_not_at_all`, `adapters/records.py`; mutant: "a mark-ready Run's name is placed on no item" |
