# 2627. dev-lead's instructions and its empty set come before its manifest

Status: accepted. 2026-12-28, the Solution Architect's ruling on issue 2571's first piece; issue 2571, pull request 2627. Extends decisions 0217, 0219 and 0242, and copies record 2408's split for qa-lead.

## Decision

`roles/dev-lead/prompt.md` is the instructions of `dev-lead`, the author of every commit after the opening one (design sections 4.1 and 9.1), for its one Intent, `implement`. `evals/dev-lead/cases.json` is that Intent's development set, with no case. No manifest comes with them: it waits on dev-lead's App, which the Maintainer registers.

| What | Decided |
|---|---|
| The round | On the Factory's draft, at its head, while its checks fail (decision 0217), unshown which (0219): one push, one commit |
| The target | The tests the contract names; the code they test changes, never a test already there. The issue adds no criterion |
| What it may not touch | The contract's `protected_paths`, any workflow, a check's configuration, any secret |
| What it answers | One `push_commits`; no Finding, no verdict, no ready mark |
| The set | `dev-lead`, `implement`, count 0, no `gate`: a development set (decision 0164) |

Limits:
- No manifest or `author_role` names dev-lead, so nothing runs these instructions yet.
- They name no refusal: a Task with no opening is handed `task_not_a_review`; a round with nothing to change waits on dev-lead's own code, which comes with the wiring in `harness/`.
- `roles/dev-lead/` joins `config/hooks.json` with the manifest, as qa-lead's did (record 2422).
- `harness/work.py` gives work to qa-lead alone. `harness/apply.py` hands another Role's push the judged contract, whose protected paths `harness/push.py` refuses; dev-lead's work must name the approved one. FR-14's guard on existing tests is not built.
- No rule of `kernel/issue.py` holds design invariant I-29 at admission yet, and the contract is read at the draft's head.

## Why

Trial P-120 hands dev-lead's instructions to five issues before `harness/work.py` builds its Task, so the instructions come first. A gate Intent names an eval set of its own Role and Intent, so the set comes before the manifest, as it did for qa-lead.

## Boundaries

| Boundary | Check |
|---|---|
| The development set of `implement` is listed, of its own Role and Intent | `tests/test_evals.py::TheSet.test_the_manifest_counts_its_cases_and_holds_no_case`, `tools/check_examples.py`; mutant: "the dev-lead set is not held" |
| The round is told the contract's tests are its target, never its to change | `tests/test_evals.py::EvalJob.test_the_implementing_run_is_told_the_contracts_tests_are_its_target_and_not_its_to_change`, `roles/dev-lead/prompt.md`; mutant: "the implementing Run may change the tests to pass" |
| The round is told no path the contract protects is its | `tests/test_evals.py::EvalJob.test_the_implementing_run_is_told_the_contracts_tests_are_its_target_and_not_its_to_change`, `roles/dev-lead/prompt.md`; mutant: "the implementing Run may change a protected path" |
| The round adds nothing unasked and gives no verdict | `tests/test_evals.py::EvalJob.test_the_implementing_run_is_told_to_add_nothing_unasked_and_give_no_verdict`, `roles/dev-lead/prompt.md`; mutant: "the implementing Run may give a verdict", "the implementing Run may change a test already there" |
| The round asks for its push alone, and never marks the draft ready | `tests/test_evals.py::EvalJob.test_the_implementing_run_is_told_to_ask_for_its_push_alone`, `roles/dev-lead/prompt.md`; mutant: "the implementing Run may mark its draft ready" |
