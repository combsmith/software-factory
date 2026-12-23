# 2437. qa-lead's push writes its contract and the tests it names, each new

Status: accepted. 2026-12-23, the Solution Architect; issue 2433. Extends decision 2079's table of owners and decision 2408.

## Decision

A push by qa-lead writes `acceptance/<issue>.json` and the file of each `test` criterion of that contract, exactly those. `guards/contracted.py` holds it. None of them is a file the admitted tree holds, and the push removes and reads nothing. A contract with no `test` criterion is pushed alone.

`push_beyond_contract` and `push_contract_unread` are the Role's, counted as its attempt. The pushed contract is the Role's own text, so it never takes the person's `contract_unreadable`. An issue or changes in no shape stay `push_not_permitted`, and a tree unread `push_tree_unreadable`.

`guards/judged.py`'s `tests` reads a test's file, the one reading of a ref.

Limits: no step of the Harness calls the guard yet, so only the prompt holds qa-lead's push until that wiring lands; that pull request amends record 2408's prompt-only row. A ref may name any new path, even another issue's contract or a new file under `kernel/` the list does not name, so only the base's list and the contract's approval stand behind where a test lives. The wiring keeps the base's list on this push, gives it no judged contract, and reads `contract` from the bytes it writes at `acceptance/<issue>.json`. That the contract names its own issue and protects itself is the prompt's. A reopened issue whose contract merged ends at the attempts' Hold.

## Why

Without the guard, an issue's text could steer qa-lead to change Kernel code or delete a test it does not own: only the base's protected list refuses a path today. Design section 4.8 has qa-lead write the contract and failing tests first. A test already on a green base passes and shows nothing, so each test file is new. A list of tests parsed by the Harness was rejected: a second reading of a ref is a second place to go wrong.

## Boundaries

| Boundary | Check |
|---|---|
| qa-lead's push writes its contract and each test's file, exactly | `tests/test_guards.py::Contracted.test_qa_leads_push_writes_its_contract_and_the_tests_it_names_alone_each_new`, `guards/contracted.py`; mutant: "any path may be written beside the contract and its tests" |
| A file the admitted tree holds is never changed or removed | `tests/test_guards.py::Contracted.test_qa_leads_push_writes_its_contract_and_the_tests_it_names_alone_each_new`, `guards/contracted.py`; mutant: "a file the tree holds may be changed or removed" |
| A contract of no shape is the Role's own code | `tests/test_guards.py::Contracted.test_a_contract_issue_or_push_in_no_shape_is_refused_under_its_owners_code`, `guards/contracted.py`; mutant: "a contract of no shape is a path beyond it" |
| Both new codes are the Role's | `tests/test_adapters.py::Push.test_every_code_of_the_patch_guard_and_the_port_names_whose_it_is`, `adapters/push.py`; mutant: "a path beyond qa-lead's contract is a person's" |
| A test's file is read once per contract | `tests/test_guards.py::Judged.test_tests_names_the_file_of_each_test_criterion_once_in_order`, `guards/judged.py`; mutant: "a test's file is given twice" |
