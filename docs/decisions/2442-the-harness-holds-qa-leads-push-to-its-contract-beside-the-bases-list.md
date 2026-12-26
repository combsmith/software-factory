# 2442. The Harness holds qa-lead's push to its contract beside the base's list

Status: accepted. 2026-12-23, the Solution Architect; issue 2439. Extends decision 2437 and decision 2408.

## Decision

`harness/apply.py` tells qa-lead's push its issue as `contracted`, and gives it no judged contract. Every other Role's push is told no issue and keeps its judged contract. `guards/contracted.py`'s `ROLE` names the Role. A contracted push on an item that is no issue is refused before any token is minted.

`harness/push.py` asks `contracted.refusal` in the step `contracted`, after `listed` and before `base` in `harness/push_loop.py`'s `ORDER`. It reads the contract from the bytes this push writes at `acceptance/<issue>.json`. A file that is absent, not UTF-8, not JSON, too deep to read, or holding a fraction or exponent beyond a float or a key given twice gives `push_contract_unread`. The base's list still holds the push, and is asked first. A push told both an issue and a judged contract is `push_not_permitted`, with nothing sent.

Limits: the Harness now holds what decision 2408's prompt-only row left to the prompt, that qa-lead's push adds files alone. A second contracted Role needs a manifest field, under a schema record of its own. The opening keeps its judged contract. qa-lead pushes once: at a second push its contract is in the admitted tree, so the push is refused. A pushed contract is not yet bounded in size, and it is checked only after the push's token is minted (issue 2443).

## Why

Until now only the prompt held qa-lead's push to new files, so an issue's text could steer it to change code it does not own. A judged contract would protect qa-lead's own contract and tests from the push that writes them. Keying on the kind `author` was rejected: dev-lead is an author whose push keeps its judged contract. A manifest field was rejected as a schema change that no second Role needs yet.

## Boundaries

| Boundary | Check |
|---|---|
| qa-lead's push lands its contract and its test, and is refused beyond them | `tests/test_harness.py::Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list`, `harness/push.py`; mutant: "qa-lead's push is held to the base's list alone" |
| The contract is read from the pushed bytes; one of no JSON is unread | `tests/test_harness.py::Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list`, `harness/contract.py`; mutant: "a pushed contract holding no JSON value is read" |
| A contract too deep to read is unread | `tests/test_harness.py::Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list`, `harness/contract.py`; mutant: "a pushed contract too deep to read raises" |
| A contract holding a fraction or exponent beyond a float is unread | `tests/test_harness.py::Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list`, `harness/contract.py`; mutant: "a pushed contract holding no finite number is read" |
| A contract giving a key twice is unread | `tests/test_harness.py::Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list`, `harness/contract.py`; mutant: "a pushed contract giving a key twice is read" |
| A contract holding a byte of no text is unread | `tests/test_harness.py::Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list`, `harness/contract.py`; mutant: "a pushed contract holding a byte of no text is read" |
| A push told its issue and a judged contract sends nothing | `tests/test_harness.py::Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list`, `harness/push.py`; mutant: "a push told its issue and a judged contract goes on" |
| The contract's step stands after the base's list, before the first write | `tests/test_harness.py::PushLoop.test_the_checks_before_the_first_write_are_asked_in_their_order_and_none_is_skipped`, `harness/push_loop.py`; mutant: "qa-lead's contract is no check before the first write" |
| Only qa-lead's push is told its issue, with no judged contract | `tests/test_apply.py::Job.test_qa_leads_push_is_told_its_issue_and_no_judged_contract`, `harness/apply.py`; mutant: "qa-lead's push is told no issue" |
| `ROLE` is the name in qa-lead's manifest | `tests/test_guards.py::Contracted.test_the_role_it_holds_is_qa_leads_by_its_manifest`, `guards/contracted.py`; mutant: "the Role it holds is named apart from qa-lead's manifest" |
| qa-lead's push on a pull request is refused before any mint | `tests/test_apply.py::Job.test_qa_leads_push_is_told_its_issue_and_no_judged_contract`, `harness/apply.py`; mutant: "qa-lead's push on a pull request is sent" |
| qa-lead's push whose names go beyond its contract is refused before any mint (issue 2443) | `tests/test_apply.py::Job.test_qa_leads_push_whose_names_go_beyond_its_contract_is_refused_before_any_mint`, `harness/apply.py`; mutant: "qa-lead's push beyond its contract by its names is sent to the mint" |
| Names are refused before the mint by the code the full refusal gives | `tests/test_guards.py::Contracted.test_names_that_go_beyond_its_contract_are_refused_as_its_full_refusal_would`, `guards/contracted.py`; mutant: "names beyond the contract and its tests are let through before the mint" |
| A contract past its bytes is unread before it is decoded | `tests/test_harness.py::Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list`, `harness/contract.py`; mutant: "a pushed contract past its bytes is read" |
| A contract holding a whole number of too many digits is unread | `tests/test_harness.py::Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list`, `harness/contract.py`; mutant: "a pushed contract's number of too many digits is read" |
| A bundle's section other than a new file's is beyond before the mint (issue 2453) | `tests/test_guards.py::Contracted.test_a_bundle_is_refused_before_the_mint_unless_each_section_makes_a_new_file`, `guards/contracted.py`; mutant: "a bundle's section other than a new file's is let through before the mint" |
| qa-lead's bundle of more than its contract's new files is refused before any mint | `tests/test_apply.py::Job.test_qa_leads_bundle_of_more_than_its_contracts_new_files_is_refused_before_any_mint`, `harness/apply.py`; mutant: "qa-lead's bundle of more than its contract's new files is sent to the mint" |
| qa-lead's bundle of a test its contract leaves out is refused before any mint | `tests/test_apply.py::Job.test_qa_leads_bundle_of_more_than_its_contracts_new_files_is_refused_before_any_mint`, `harness/apply.py`; mutant: "qa-lead's bundle of a test its contract leaves out is sent to the mint" |
| Stale Limits sentence: the contract is read from the bundle before the mint. Any refusal that depends on the admitted tree comes only after it, before any write | `tests/test_apply.py::Job.test_qa_leads_bundle_of_more_than_its_contracts_new_files_is_refused_before_any_mint`, `harness/apply.py`; mutant: "qa-lead's bundle's own contract is read as none before the mint" |
