# 1914. qa-lead's App opens pull requests here beside the Maintainer

Status: accepted. 2026-12-13, the Solution Architect's ruling on issue 838. Extends record 0102 and amends its rows "Who may open one" and "This repo's list holds the Maintainer alone, by the login and the id the configuration gives them elsewhere".

## Decision

`openers` in `config/hooks.json` lists two accounts: the Maintainer and qa-lead's App, `combsmith-sf-qa-lead[bot]`. The App is listed by its bot account's id, as a payload gives it in `user.id`, never the App's own id. Both are listed by the login and the id `config/controller.json` gives them, the App under `accounts.roles`. The App is qa-lead's because record 0219 names qa-lead's Run to open the draft, and record 0238 has it join before the first live opening.

Record 0244's exemption for a pull request opened before its cutover and reopened stands. No Effect reopens a pull request, and every draft the App opens is opened after that cutover. Record 0244's duty to teach the title's style stays with the opening Run's prompt.

Limits: a holder of the App's token can now open a pull request that passes `commits`, since a commit's name can be forged (record 0087). Review and the ruleset stop it, not this check. Listing the App settles only the opener half of `commits`: the App's own commits name the bot, not the Maintainer, so they still fail on their names (record 0087) until issue 2397 decides how they are held. The App's grants, its Role and its Runs are decided elsewhere.

## Why

A pull request the opening Run opens would fail `commits` on its opener until the App is listed; its commits are a separate matter (issue 2397). Record 0102 has each account join by a record, and its row on this repo's list, frozen, still says the Maintainer alone. Leaving the App's entry to the first live opening was rejected: that pull request would be refused by the check meant to admit it.

## Boundaries

| Boundary | Check |
|---|---|
| This repo's list holds the Maintainer and qa-lead's App, each by the login and the id the configuration gives it elsewhere | `tests/test_tools.py::test_a_pull_request_is_opened_from_this_repo_by_an_account_the_configuration_allows`, `config/hooks.json`; mutant: "qa-lead's App opens no pull request here" |
