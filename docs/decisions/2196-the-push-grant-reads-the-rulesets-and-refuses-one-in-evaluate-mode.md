# 2196. The push grant reads the rulesets and refuses one in evaluate mode

Status: accepted. 2026-12-18, the Solution Architect; issue 1967. Amends decision 0239's Boundary rows on the grant's reads and on rulesets: the push loop reads the rulesets before a trial records the list.

## Decision

`harness/push_loop.py`'s `granted` reads the repo's rulesets, its organisation's among them, after default setup and before a branch's rules. `guards/grant.py`'s `evaluated` judges every ruleset listed. A read that fails refuses first, by its own code.

Whether a token with `metadata: read` alone is shown a ruleset in evaluate mode is untested until trial P-110 runs.

The acceptance rests on evaluate mode being GitHub Enterprise's alone. GitHub's OpenAPI schema `repository-rule-enforcement` says evaluate "is only available with GitHub Enterprise". That quote supports the residual risk, not what the token is shown.

The residual risk is a ruleset in evaluate mode that the token is never shown: the grant would stand with no error. It is accepted while no granted repo's organisation can create one, since none has Enterprise.

P-110 is owed before `push_commits` is granted in any Enterprise organisation, or if the plan changes. The Maintainer's attempt to create an organisation ruleset in evaluate mode on the canary's branches is asked for P-110, on issue 1967. If that attempt succeeds, this ruling lapses, and P-110 runs before the grant is relied on again.

Limits: no check reads an organisation's plan, so a move to Enterprise is held only by P-110 being owed; what a token is shown is not read; the trial's test waits, `tests/test_settings.py::Waiting.test_an_evaluate_mode_ruleset_is_listed_as_a_trial_recorded_it`. It reads P-110's list only where the exchange's `as` name ends `permissions ` and then exactly the grant's `metadata: read`.

## Why

Decision 0239's guard refused a ruleset in evaluate mode, but nothing asked for the list, so no ruleset ever refused. Issue 1967 held the call until a trial on the canary showed the list. The canary's organisation has no Enterprise plan, so the trial cannot make the ruleset it would read. Waiting left every ruleset the token is shown unjudged.

## Boundaries

| Boundary | Check |
|---|---|
| A ruleset of branches in evaluate mode, first or later in the list, refuses the grant by the guard's code | `tests/test_settings.py::Grant.test_the_push_grant_asks_the_rulesets_after_default_setup_and_before_a_branchs_rules`, `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `harness/push_loop.py`, mutant: "the first ruleset alone is judged" |
| A list not read whole refuses the grant by the read's own code | `tests/test_settings.py::Grant.test_the_push_grant_asks_the_rulesets_after_default_setup_and_before_a_branchs_rules`, `harness/push_loop.py`, mutant: "a failed read of the rulesets gives the guard's code, not its own" |
| The rulesets are read after default setup and before a branch's rules | `tests/test_settings.py::Grant.test_the_push_grant_asks_the_rulesets_after_default_setup_and_before_a_branchs_rules`, `harness/push_loop.py`, mutant: "the rulesets are read after a branch's rules" |
