# 9999. An opening's eval case is scored by the contract its Run pushes

Status: accepted. 2026-12-25, the Solution Architect; issue 1906. Extends decision 2408, decision 2437 and decision 2442.

## Decision

An eval case of the Intent `open-pull-request` expects a contract or a refusal, never a Finding. Its `expected` is `{verdict: contract, tests_least}` or `{verdict: refused, reason: issue_asks_nothing}`, typed by the Intent in `schemas/eval-case.schema.json`. A review's keeps its shape. qa-lead has no rubric: an author raises nothing (design 3.14, decision 2408).

`tools/eval_result.py` reads the push as `harness/apply.py` does before any mint, with no tree: `bundle.names`, then `guards/contracted.py`'s `named`, `created` and `refusal`, and the draft's text by `harness/open_draft.py`. A refusal fails the case by its own code, as decision 0156 passes `finding_not_in_hunk` through. The contract the guards pass must then be `acceptance/1` for the case's issue, protect its own file and each test's, give the kinds `test` and `human` alone, and hold at least `tests_least` criteria of kind `test`. A refusal passes by its status and code, with nothing written.

A case whose fields disagree with its verdict is unreadable. So is one asking a contract of an opening whose branch is pushed, which may only ask for the draft (decision 0238).

Limits: a well-shaped contract that misreads its issue passes. A test file the admitted tree holds, and the bundle's digest, are not held. The eval job's `kind_of` and the report's codes do not know an opening's answer yet, so a set of such cases ends short and fails closed; a follow-on issue maps them. Nothing floors a criterion of the opening set.

## Why

The scorer read review Findings alone, so no case of qa-lead's could be scored, and decision 2408's prompt-only rows had no eval. Reading the push through the live guards keeps one reading of the contract (decisions 2437, 2442). A list of kinds per case was rejected: only `test` and `human` may be given, so a count of tests is the one bound a case can state truly.

## Boundaries

| Boundary | Check |
|---|---|
| An opening's case is scored by its contract, never as a review | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "an opening's case is scored as a review's" |
| An opening's case is held to no rubric | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "an opening's case is held to a rubric" |
| An answer giving a field of another verdict scores nothing | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "an opening's answer may give a field of another verdict" |
| A contract asked of an opening whose branch is pushed scores nothing | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "a contract is asked of an opening whose branch is pushed" |
| A refusal passes only with nothing written, by the code the case expects | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "a refusal that writes passes", "a refusal by another code passes" |
| A Result that did not complete, or asks for no draft, fails | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "a contract that did not complete is scored", "an opening that asks for no draft passes" |
| A draft or a push the live guards refuse fails by their code | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "a draft apply would not write passes", "a push whose contract the guard refuses passes" |
| The contract is `acceptance/1` of the case's issue | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "a contract off its schema passes", "a contract of another item passes" |
| The contract protects its own file and each test's | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "a contract that leaves a test unprotected passes", "a contract that leaves itself unprotected passes" |
| The contract gives the kinds a Lens reports, and the tests its case asks for | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "a contract may give a kind no Lens reports", "a contract may give one test fewer than its case asks" |
