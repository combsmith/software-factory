# 2279. The release dispatcher is the opener the hooks name as the Maintainer

Status: accepted. 2026-12-19, the Solution Architect; issue 2174. Extends decisions 2113 and 0102, which stand as they are.

## Decision

| What | Decided |
|---|---|
| The pin | `release_problems` refuses every `.github/workflows/release.yml` unless `config/hooks.json` reads, and exactly one of its `openers` has `accounts.maintainer.login`, at `accounts.maintainer.id` |
| By login | The opener is found by the Maintainer's login, not by the whole list, since decision 0102 adds the Factory's App to the list later |
| No code owner | No code owner or ruleset path is added for `config/controller.json`: decision 0108 rules out a path owned by the Maintainer alone |

## Why

Record 2113 holds the dispatcher to the configured id, and nothing held that id to the Maintainer. The list of openers is the copy GitHub proves: the commits job reads each pull request's opener against it, so a wrong id there fails every pull request he opens. `config/hooks.json` is a model Lens's input, so moving the id now needs a person's approval (decision 0052).

Limits: nothing in a repo proves the id is the person. A person's change that also edits `tools/check_workflows.py` to drop the pin needs no second person's approval: the check is protected (decision 0240) but no model Lens's input. A hand merge as the machine user (decision 0198) meets no person's wait.

## Boundaries

| Boundary | Check |
|---|---|
| The dispatcher's id is the id of the opener the hooks name as the Maintainer | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_dispatchers_id_is_the_opener_the_hooks_list_names`; mutant: "the release's Maintainer need not be the opener the hooks name" |
| A list of openers that cannot be read refuses any file | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_dispatchers_id_is_the_opener_the_hooks_list_names`; mutant: "an unreadable list of openers passes the release" |
| An opener of another login is not the Maintainer | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_the_dispatchers_id_is_the_opener_the_hooks_list_names`; mutant: "the Maintainer's login is not compared with the hooks'" |
| A Maintainer's login that is no text, or is empty, names no opener (issue 2297) | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_a_login_that_is_no_text_or_is_empty_names_no_opener`; mutant: "a login that is no text or is empty may name an opener" |
| A login that is no text names no opener, though it is not empty (issue 2297) | `tools/check_workflows.py`, `tests/test_release_workflow.py::test_a_login_that_is_no_text_or_is_empty_names_no_opener`; mutant: "a login that is no text may name an opener" |
| The live configuration names the Maintainer the release and the hooks name | `config/controller.json`, `tests/test_release_workflow.py::test_the_live_file_is_the_shape_and_keeps_every_other_rule`; mutant: "the configuration names another account the Maintainer" |
