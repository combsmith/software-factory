# 2196. The push grant's rulesets read lands unwired until trial P-110

Status: accepted. 2026-12-18, the Factory Builder, narrowing the Solution Architect's ruling of 2026-12-18 on issue 1967 to what the issue accepts. Keeps decision 0239's ruleset rows as they stand: the push loop does not ask for the rulesets yet.

## Decision

`adapters/settings.py`'s `rulesets` and `guards/grant.py`'s `evaluated` stay as decision 0239 holds them, but `harness/push_loop.py`'s `granted` does not call them. The call is wired under issue 1967, after trial P-110, in a later part.

P-110 is a canary trial of the list of rulesets, read with a token that holds only the grant's need for it, `read:grant.rules` in `config/apps.json`. The trial's test takes the list from P-110 alone, and only from an exchange whose `as` is an App's or a workflow's token named with exactly that permission after its last word `permissions`. That token is narrower than the issue run's, which `harness/apply.py`'s `ISSUE_READS` mints with every read of the run, where issue 1967 asks for the token the grant mints: the run's token holds that permission too, so a list read with that permission alone is the stronger evidence. The test stays pending until P-110 is recorded, and so does `tests/test_settings.py::Waiting.test_the_push_grant_asks_the_rulesets`, which the later part drives.

Limits: P-110 needs an organisation ruleset in evaluate mode on the canary's branches, which is the Maintainer's to make and may not be possible without GitHub Enterprise; until then, no ruleset refuses the grant. That a trial's `as` names the token it was read with is the trial's word, not read.

## Why

Issue 1967 says the call is not wired until a canary trial, read with the grant's token, shows the list names a ruleset in evaluate mode. A record added with the call may not lower that acceptance itself, so the read lands without the call. The trial's test was made stricter, so that no other trial's list, or one read with a wider token, can satisfy it.

## Boundaries

| Boundary | Check |
|---|---|
| The push grant asks for no rulesets until trial P-110 is recorded: it reads default setup, each branch's rules and each commit's reports, and nothing more | `tests/test_harness.py::PushLoop.test_the_grant_reads_each_branchs_rules_then_each_commits_reports_and_the_first_refusal_wins`, `harness/push_loop.py`, mutant: "the grant asks for the rulesets before trial P-110"; the call once P-110 is recorded, not held yet: `tests/test_settings.py::Waiting.test_the_push_grant_asks_the_rulesets` |
