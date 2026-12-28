# 2633. A field's visibility sets the grant a Consumer repo's read asks

Status: accepted. 2026-12-28, the Solution Architect; issue 401, part 3b. Extends decisions 2629 and 2622: it reads four settings 2629's Limits left unread.

## Decision

| What | Decided |
|---|---|
| This part | `adapters/readiness.py` reads secret scanning and push protection, the fork approval policy, the environments with their own branches, and the organisation's installed Apps. |
| The grant | A read asks the permission that shows its field, not only its endpoint's. `security_and_analysis` shows to an admin's view alone, so the repo's read asks Administration beside Metadata. `tests/test_token_needs.py` classes each read. |
| Whole or unread | A list is read on one page, short of 100, with no next link and its count met. A status is `enabled` or `disabled`, a policy one GitHub documents. Anything else leaves the fact null. |
| One read, one fact | A refused read leaves only its own facts null. |
| Selected Apps | An App installed on selected repositories counts as installed on this one. Its slug and permissions alone are kept. |

Limits: whether an App's token sees `security_and_analysis` is untrialled; a trial comes before a pass calls the check. A selected App that writes security events but does not reach the repo raises `app_writes_security_events`, which no setting of the repo clears. CodeRabbit selected elsewhere still asks for its file. A private repo's fork approval stays unread. A user's repo has no Apps read. The reviewers and CodeRabbit's file are not read yet, and nothing calls the port.

## Why

A Repo owner can fix only what the pass can name, and decision 2622 names four settings no read gave. Reading a field with the grant its endpoint lists would leave it unseen and call it unread forever. Reading a selected App as absent was rejected: it could report ready while that App writes security events.

## Boundaries

| Boundary | Check |
|---|---|
| A ready repo's new facts are what the comparison takes | `tests/test_readiness.py::Read.test_a_ready_repos_facts_are_read_as_the_comparison_takes_them`, `adapters/readiness.py`; mutant: "an App's permissions are dropped" |
| A refused read leaves only its own facts null | `tests/test_readiness.py::Read.test_one_read_refused_leaves_only_its_own_facts_unread`, `adapters/readiness.py`; mutant: "a refused environments read empties the list" |
| A status other than a switch is unread | `tests/test_readiness.py::Scanning.test_a_scanning_status_not_shown_as_a_switch_is_unread`, `adapters/readiness.py`; mutant: "any scanning status is read" |
| A list not read whole is unread | `tests/test_readiness.py::Environments.test_environments_not_read_whole_are_unread`, `adapters/readiness.py`; mutant: "a full page of a list is read" |
| An environment's own branches are read only under its own list | `tests/test_readiness.py::Environments.test_an_environments_own_branches_are_read_only_where_its_policy_lists_them`, `adapters/readiness.py`; mutant: "every environment's branches are read" |
| An environment's name is quoted whole | `tests/test_readiness.py::Environments.test_an_environments_name_is_quoted_whole_in_its_path`, `adapters/readiness.py`; mutant: "an environment's slash is kept in its path" |
| An App not read whole is unread | `tests/test_readiness.py::Apps.test_apps_not_read_whole_are_unread`, `adapters/readiness.py`; mutant: "an App's levels are not held to words" |
