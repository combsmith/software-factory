# 2455. The push grant refuses a repo with a branch ruleset in evaluate mode

Status: accepted. Replaces `docs/decisions/2196-the-push-grants-rulesets-read-lands-unwired-until-trial-p-110.md`, 2026-12-23, the Solution Architect; issue 1967.

## Decision

`harness/push_loop.py`'s `granted` reads the repo's rulesets once, with `adapters/settings.py`'s `rulesets`, and refuses on `guards/grant.py`'s `evaluated` code. A failed read refuses first, by its own code. Decision 0239's ruleset rows say what refuses; this record says when the grant asks.

The read comes after default setup and its refusal, and before each branch's rules. A ruleset in evaluate mode means a branch's active rules were read without it, so it refuses before they are judged. Both a push and an opening reach it, since `harness/open_draft.py` asks the same grant. The read is `read:grant.rules`, `metadata: read`, which `config/apps.json` already names.

Limits: whether the list shows a ruleset in evaluate mode, the repo's or its organisation's, to a token with `metadata: read` alone is unverified until trial P-110, which issue 2454 holds; until then a list that leaves such a ruleset out grants the push. No check reads the organisation's plan. A ruleset in evaluate mode aimed at another branch refuses too, as the pairs carry no branch.

## Why

Decision 2196 left the call unwired until P-110. But unwired, every list grants, so wiring only adds refusals. P-110 needs an organisation ruleset in evaluate mode, which GitHub offers on Enterprise alone, and the trial page holds it before a grant there, not before the call. The issue's acceptance was amended by the Factory Builder to state this limit, with the trial moved to issue 2454.

## Boundaries

| Boundary | Check |
|---|---|
| A push and an opening are refused where the repo lists a ruleset of branches in evaluate mode, by the guard's code | `tests/test_settings.py::Rulesets.test_the_push_grant_asks_the_rulesets_and_refuses_on_the_guards_code`, `tests/test_harness.py::Push.test_the_loop_refuses_on_each_check`, `tests/test_harness.py::Opening.test_each_check_refuses_before_anything_is_sent`, `harness/push_loop.py`, mutant: "the grant asks no rulesets" |
| A list not read whole refuses by the read's own code, before the guard | `tests/test_settings.py::Rulesets.test_the_push_grant_asks_the_rulesets_and_refuses_on_the_guards_code`, `harness/push_loop.py`, mutant: "a failed rulesets read is judged as none" |
| The rulesets are read once, after default setup and before each branch's rules | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `tests/test_settings.py::Grant.test_the_push_grant_asks_each_commits_actions_runs_and_its_workflows_after_its_reports`, `harness/push_loop.py`, mutant: "the rulesets are read before default setup" |
