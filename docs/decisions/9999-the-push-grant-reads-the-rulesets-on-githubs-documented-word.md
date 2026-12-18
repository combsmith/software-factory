# 9999. The push grant reads the rulesets on GitHub's documented word

Status: accepted. 2026-12-18, the Solution Architect; issue 1967. Amends decision 0239's Boundary rows on the grant's reads and on rulesets: the push loop reads the rulesets before a trial records the list.

## Decision

`harness/push_loop.py`'s `granted` reads the repo's rulesets, its organisation's among them, after default setup and before a branch's rules. `guards/grant.py`'s `evaluated` judges them. A read that fails refuses first, by its own code.

That the list shows a ruleset in evaluate mode to a token with `metadata: read` alone rests on GitHub's documented word. Its OpenAPI schema `repository-rule-enforcement` says evaluate "is only available with GitHub Enterprise".

The residual risk is a ruleset in evaluate mode that the token is never shown: the grant would stand with no error. It is accepted while no granted repo's organisation can create one, since none has Enterprise.

Trial P-110 is owed before `push_commits` is granted in any Enterprise organisation, or if the plan changes. If the Maintainer's attempt does create a ruleset in evaluate mode, this ruling lapses, and P-110 runs before the grant is relied on again.

Limits: what a token is shown is not read; the trial's test waits, `tests/test_settings.py::Waiting.test_an_evaluate_mode_ruleset_is_listed_as_a_trial_recorded_it`.

## Why

Decision 0239's guard refused a ruleset in evaluate mode, but nothing asked for the list, so no ruleset ever refused. Issue 1967 held the call until a trial on the canary showed the list. The canary's organisation has no Enterprise plan, so the trial cannot make the ruleset it would read. Waiting left every ruleset the token is shown unjudged.

## Boundaries

| Boundary | Check |
|---|---|
| A ruleset of branches in evaluate mode refuses a push or an opening by the guard's code | `tests/test_settings.py::Grant.test_the_push_grant_asks_the_rulesets_after_default_setup_and_before_a_branchs_rules`, `harness/push_loop.py`, mutant: "the rulesets are read and not judged" |
| A list not read whole refuses by the read's own code | `tests/test_settings.py::Grant.test_the_push_grant_asks_the_rulesets_after_default_setup_and_before_a_branchs_rules`, `harness/push_loop.py`, mutant: "the rulesets are not read" |
| The rulesets are read after default setup and before a branch's rules | `tests/test_settings.py::Grant.test_the_push_grant_asks_the_rulesets_after_default_setup_and_before_a_branchs_rules`, `harness/push_loop.py`, mutant: "the rulesets are read after a branch's rules" |
