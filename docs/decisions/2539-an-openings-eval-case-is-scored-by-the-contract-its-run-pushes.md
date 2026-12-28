# 2539. An opening's eval case is scored by the contract its Run pushes

Status: accepted. 2026-12-25, the Solution Architect; issue 1906. Extends decision 2408, decision 2437 and decision 2442.

## Decision

An eval case of the Intent `open-pull-request` expects a contract or a refusal, never a Finding. Its `expected` is `{verdict: contract, tests_least}` or `{verdict: refused, reason: issue_asks_nothing}`, typed by the Intent in `schemas/eval-case.schema.json`. qa-lead has no rubric: an author raises nothing (design 3.14, decision 2408).

`tools/eval_result.py` reads the push as `harness/apply.py` does before any mint, with no tree: its Effects, Findings and draft by `_effects`, its Dispositions by `_dispositions`, then `bundle.names` and `guards/contracted.py`'s `named`, `created` and `refusal`. A refusal fails the case by its own code (decision 0156). The contract the guards pass must then be `acceptance/1` for the case's issue, protect its own file and each test's, give the kinds `test` and `human` alone, give each criterion's id once, and hold at least `tests_least` tests. A refusal passes by its status and code, with nothing written.

A case whose fields disagree with its verdict is unreadable. So is one whose branch the Kernel cannot read, or asking a contract of an opening whose branch is pushed, which may only ask for the draft (decision 0238).

Limits: a well-shaped contract that misreads its issue passes. A test file the admitted tree holds, and the bundle's digest, are not held. The eval job's `kind_of` and the report's codes do not know an opening's answer yet, so a set of such cases ends short and fails closed; a follow-on issue maps them. Nothing floors a criterion of the opening set.

## Why

The scorer read review Findings alone, so decision 2408's prompt-only rows had no eval. Reading the push through the live guards, and the Result through `apply`'s private checks, called on purpose, keeps one reading of both (decisions 2437, 2442). A list of kinds per case was rejected: with only `test` and `human` given, a count of tests is the one true bound.

## Boundaries

| Boundary | Check |
|---|---|
| An opening's case is scored by its contract against no rubric; one whose fields are another verdict's, or whose branch is not told or is pushed, scores nothing | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "an opening's case is scored as a review's", "an opening's case is held to a rubric", "an opening's answer may give a field of another verdict", "a contract is asked of an opening whose branch is pushed", "an opening whose branch is not told is scored" |
| A refusal passes only by the code its case expects, with nothing written | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "a refusal that writes passes", "a refusal by another code passes" |
| A Result not completed, with no draft or patch, or that the live checks refuse, fails by their code | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "a contract that did not complete is scored", "an opening that asks for no draft passes", "a push with no patch is read", "a patch with no UTF-8 form passes", "a patch no section of which is read passes", "a Result apply would refuse whole passes", "a Result whose Disposition apply would refuse passes", "a push whose contract the guard refuses passes" |
| The contract is `acceptance/1` of the case's issue, protects its own file and each test's, and gives the kinds a Lens reports and the tests its case asks for | `tests/test_evals.py::Scoring.test_an_opening_is_scored_by_its_contract`, `tools/eval_result.py`; mutant: "a contract off its schema passes", "a contract that gives a criterion's id twice passes", "a contract of another item passes", "a contract that leaves a test unprotected passes", "a contract that leaves itself unprotected passes", "a contract may give a kind no Lens reports", "a contract may give one test fewer than its case asks", "a test given twice counts twice" |
| The eval job counts a contract as `finding` and a refusal as `met`, so the Limit naming this follow-on is out of date. Limits: issues 2606 and 2607 | `tests/test_evals.py::EvalJob.test_an_openings_contract_counts_as_a_finding_and_its_refusal_as_met`, `harness/eval/__init__.py`; mutant: "an opening's contract counts among the clean ones", "an opening's refusal counts among those that expect a Finding", "an opening's case is of no kind", "an opening's case counts in a review's set", "a review's case counts in a set of openings", "an opening's refusal by another code is no code of the report", "an opening's unpushed contract is no fault code of a gate set's report" |
