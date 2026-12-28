# 2639. A reviewer is configured when installed on all repos and not suspended

Status: accepted. 2026-12-28, the Solution Architect; issue 401, part 3c. Extends decisions 2622, 2629 and 2633: it reads the reviewers and CodeRabbit's file their Limits left unread.

## Decision

| What | Decided |
|---|---|
| This part | `adapters/readiness.py` reads the reviewers and CodeRabbit's switch. `controller/consumers.py` takes no file as CodeRabbit's default. |
| Configured | A reviewer is configured when its App is installed on all the organisation's repos and not suspended. |
| Reviewers unread | An App on selected repos, a suspension of another shape or a name with no slug leaves every reviewer null. One refused Apps read nulls both facts. |
| CodeRabbit's file | `.coderabbit.yaml` is read at the default branch's head, down `reviews`, `auto_approvals`, `enabled`. Lines under other keys are passed over. A file of the other name makes it unread. |
| Unread lines | A tab in the indentation, a BOM, a merge key or a control character. At a level of the path: a line no plain key, a key twice, or a quote or flow left open. |
| The switch | Keys above it hold a mapping alone. It is `true` or `false`, with a comment at most. Only `false` clears the code; no file or key reads `true`. |

Limits: an App installed but not set up further, such as an unbound Sonar project, reads configured. A selected App is unread here but installed for decision 2633; each errs toward a code. Which file and branch CodeRabbit reads is untrialled. A file CodeRabbit cannot parse may read `false`; decision 0092's Kernel rule is the backstop. Nothing calls the port yet; the call waits on the Controller App's grant, a trial of its token's view of security_and_analysis and of the org's installations, and the Consumer entries' place.

## Why

Two of decision 2622's facts had no read, so no pass named them. Counting a selected App configured was rejected: it may miss the repo, yet read ready. Nothing may be installed, so YAML is read by lines, and each form a lenient reader could read otherwise is unread.

## Boundaries

| Boundary | Check |
|---|---|
| A reviewer is configured only on all repos and not suspended | `tests/test_readiness.py::Reviewers.test_a_reviewer_is_configured_only_when_installed_on_all_repos_and_not_suspended`, `adapters/readiness.py`; mutant: "a suspended reviewer is configured" |
| A reviewer not known to be configured leaves every reviewer unread | `tests/test_readiness.py::Reviewers.test_a_reviewer_not_known_to_be_configured_leaves_every_reviewer_unread`, `adapters/readiness.py`; mutant: "a reviewer on selected repos is configured" |
| A refused Apps read leaves the reviewers unread too | `tests/test_readiness.py::Read.test_one_read_refused_leaves_only_its_own_facts_unread`, `adapters/readiness.py`; mutant: "a refused Apps read leaves the reviewers none" |
| Only an explicit `false` turns CodeRabbit's approvals off | `tests/test_readiness.py::CodeRabbit.test_only_an_explicit_false_turns_coderabbits_approvals_off`, `adapters/readiness.py`; mutant: "a line under a key off the path is read" |
| A file the line reader cannot tell is unread | `tests/test_readiness.py::CodeRabbit.test_a_coderabbit_file_a_line_reader_cannot_tell_is_unread`, `adapters/readiness.py`; mutant: "a quote off the path left open is read" |
| CodeRabbit's other file name makes it unread | `tests/test_readiness.py::CodeRabbit.test_a_coderabbit_file_a_line_reader_cannot_tell_is_unread`, `adapters/readiness.py`; mutant: "CodeRabbit's other file name is passed over" |
| A CodeRabbit setting null is unread, never no file | `tests/test_consumers.py::Unread.test_a_coderabbit_setting_unread_is_named_unread`, `controller/consumers.py`; mutant: "a CodeRabbit setting not read is taken for no file" |
