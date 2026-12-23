# 2408. qa-lead is an author whose one Intent opens the pull request

Status: accepted. 2026-12-13 and 2026-12-23, the Solution Architect; issue 1902 and issue 1904.

## Decision

`roles/qa-lead.json` is an `author` that writes through `combsmith-sf-qa-lead`. Its one Intent, `open-pull-request`, permits `push_commits` and `open_pull_request`. It spends from `gate`, is held to `evals/qa-lead`, and runs at tier `deep`.

An author that reviews nothing has an empty scope and raises nothing. The manifest lists no `shadows` until a shadow Intent exists, though `config/authority.json` names qa-lead the shadow of `functional`.

Its instructions (issue 1905) stand in for the vendored test-architecture workflows of design section 4.8, since no Run holds a tool that runs code (decision 0239). Its development set has no case yet (issue 1903). Its two paths join `protected` in `config/hooks.json` before the Role is named (issue 1908).

Limits: no Intent names the Role yet. `open-pull-request` stays null in `config/defaults.json` until the Maintainer names it by hand, last (issue 1902); a check refuses that naming until its writer exists (decision 0215). Until issue 1908 lands, only prose holds the order of protecting before naming, with three locks: that null, `fetch_bundle` raising, and apply's App fixed to pr-review. The manifest does make qa-lead a pusher, so its Runs defer while GitHub's limit holds (decision 1269).

## Why

The opening Run admits `open-pull-request`, but no Task can be built for an Intent no manifest holds. Tier `deep` was chosen because the Run reads source and tests before it returns a contract and failing tests as one patch. A standard Run spends most of its turns reading (decision 0138), and an empty eval set gives no usage to argue a tighter bound. A scope following design section 5.3 was rejected: it would declare a Lens the Role does not hold.

## Boundaries

| Boundary | Check |
|---|---|
| qa-lead is an author that raises nothing, and its one Intent pushes and opens a pull request at tier `deep` | `tests/test_tools.py::Authority.test_qa_lead_pushes_and_opens_a_pull_request_and_raises_nothing`, `roles/qa-lead.json`; mutant: "qa-lead's opening Intent pushes no commit" |
| qa-lead's Lens has an empty scope that is never always on | `tests/test_tools.py::Authority.test_qa_lead_pushes_and_opens_a_pull_request_and_raises_nothing`, `roles/qa-lead.json`; mutant: "qa-lead's Lens is always on" |
| qa-lead's manifest lists no `shadows` while it has no shadow Intent | `tests/test_tools.py::Authority.test_qa_lead_pushes_and_opens_a_pull_request_and_raises_nothing`, `roles/qa-lead.json`; mutant: "qa-lead shadows functional with no shadow Intent" |
| qa-lead cannot be named while its manifest or own files are left to a push | `tests/test_tools.py::Authority.test_each_role_the_configuration_names_has_its_files_out_of_a_pushs_reach`, `tools/check_authority.py`; mutant: "a named Role's files may be left to a push" |
| The contract is `acceptance/<number>.json`, of the issue, with checks of kind `test` or `human` alone; no record yet fixes where the contract's reader looks | `tests/test_evals.py::EvalJob.test_the_contract_is_told_its_file_its_item_and_only_the_kinds_a_lens_reports`, `roles/qa-lead/prompt.md`; mutant: "the contract may name a kind no Lens reports" |
| qa-lead writes failing tests alone, never the code they test, and gives no verdict | `tests/test_evals.py::EvalJob.test_the_contract_is_told_to_write_failing_tests_alone_and_give_no_verdict`, `roles/qa-lead/prompt.md`; mutant: "the patch may carry the code its tests test" |
| qa-lead's push adds files alone, changing none already there; only the prompt holds this until issue 2433 | `tests/test_evals.py::EvalJob.test_the_contract_is_told_to_write_failing_tests_alone_and_give_no_verdict`, `roles/qa-lead/prompt.md`; mutant: "the patch may change a file already there" |
| An issue that asks nothing is refused as `task_not_a_review`, until an author has a code of its own (issue 2434) | `tests/test_evals.py::EvalJob.test_the_contract_is_told_when_to_refuse_and_when_to_ask_for_the_draft_alone`, `roles/qa-lead/prompt.md`; mutant: "an issue that asks nothing gets an invented criterion" |
| A Task that left the issue out is refused alike, until the Harness refuses it first (issue 2434) | `tests/test_evals.py::EvalJob.test_the_contract_is_told_when_to_refuse_and_when_to_ask_for_the_draft_alone`, `roles/qa-lead/prompt.md`; mutant: "a contract is written from part of the issue" |
| The draft-alone Run refuses alike when the issue was left out | `tests/test_evals.py::EvalJob.test_the_contract_is_told_when_to_refuse_and_when_to_ask_for_the_draft_alone`, `roles/qa-lead/prompt.md`; mutant: "the draft-alone Run writes from part of the issue" |
| A Task that left out only other texts still gets what it asks for | `tests/test_evals.py::EvalJob.test_the_contract_is_told_when_to_refuse_and_when_to_ask_for_the_draft_alone`, `roles/qa-lead/prompt.md`; mutant: "a contract is refused when other texts were left out" |
| The contract never protects a file already there that the issue asks to change | `tests/test_evals.py::EvalJob.test_the_contract_is_told_its_file_its_item_and_only_the_kinds_a_lens_reports`, `roles/qa-lead/prompt.md`; mutant: "the contract may protect a file the issue asks to change" |
| The contract always protects itself and its own test files | `tests/test_evals.py::EvalJob.test_the_contract_is_told_its_file_its_item_and_only_the_kinds_a_lens_reports`, `roles/qa-lead/prompt.md`; mutant: "the contract may leave out its own test files" |
