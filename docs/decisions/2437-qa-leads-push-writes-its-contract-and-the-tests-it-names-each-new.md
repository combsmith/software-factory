# 2437. qa-lead's push writes its contract and the tests it names, each new

Status: accepted. 2026-12-23, the Solution Architect; issue 2433. Extends decision 2079's table of owners and decision 2408.

## Decision

A push by qa-lead writes `acceptance/<issue>.json` and the file of each `test` criterion of that contract, exactly those, none of them a file the admitted tree holds; it removes and reads nothing. `guards/contracted.py` holds it. Each test's file is one `tests/test_*.py` module that discovery imports: no conftest, no package file, no name that shadows the standard library.

`push_beyond_contract` and `push_contract_unread` are the Role's, counted as its attempt; the pushed contract is its own text, never the person's `contract_unreadable`. `guards/judged.py`'s `tests` is the one reading of a ref.

Limits: no step of the Harness calls the guard yet; the wiring amends record 2408's prompt-only row, keeps the base's list on this push, gives it no judged contract, and reads `contract` from the bytes it writes. What a new test does when verify runs it is not held here. The schema's example names a Consumer's test below `tests/`, refused until the Consumer's manifest gives a location, by a record of its own. That the contract names its own issue and protects itself is the prompt's. A reopened issue whose contract merged ends at the attempts' Hold.

## Why

Without the guard, an issue's text could steer qa-lead to change Kernel code or delete a test it does not own; the base's list alone refuses a path today. Design section 4.8 has qa-lead write the contract and failing tests first, and a test already on a green base shows nothing, so each is new. The prompt puts each test where the repository's test discovery finds it; `tools/verify.py` finds them directly under `tests/` (design 1.2; decisions 0020 and 0215). A Harness-parsed list of tests would be a second reading of a ref.

## Boundaries

| Boundary | Check |
|---|---|
| qa-lead's push writes its contract and each test's file, exactly | `tests/test_guards.py::Contracted.test_qa_leads_push_writes_its_contract_and_the_tests_it_names_alone_each_new`, `guards/contracted.py`; mutant: "any path may be written beside the contract and its tests" |
| A file the admitted tree holds is never changed or removed | `tests/test_guards.py::Contracted.test_qa_leads_push_writes_its_contract_and_the_tests_it_names_alone_each_new`, `guards/contracted.py`; mutant: "a file the tree holds may be changed or removed" |
| A contract of no shape is the Role's own code | `tests/test_guards.py::Contracted.test_a_contract_issue_or_push_in_no_shape_is_refused_under_its_owners_code`, `guards/contracted.py`; mutant: "a contract of no shape is a path beyond it" |
| Both new codes are the Role's | `tests/test_adapters.py::Push.test_every_code_of_the_patch_guard_and_the_port_names_whose_it_is`, `adapters/push.py`; mutant: "a path beyond qa-lead's contract is a person's" |
| A test's file is read once per contract | `tests/test_guards.py::Judged.test_tests_names_the_file_of_each_test_criterion_once_in_order`, `guards/judged.py`; mutant: "a test's file is given twice" |
| A test's file is one `tests/test_*.py` name | `tests/test_guards.py::Contracted.test_a_test_is_one_test_file_under_tests_where_verify_finds_it`, `guards/contracted.py`; mutant: "a test of no module's name is pushed" |
| qa-lead is not named to open pull requests until `harness/push.py` calls the guard's refusal | `tests/test_tools.py::Authority.test_qa_lead_named_to_open_pull_requests_waits_on_its_push_guard`, `tools/check_authority.py`; mutant: "a push that imports the guard need never call its refusal" |
