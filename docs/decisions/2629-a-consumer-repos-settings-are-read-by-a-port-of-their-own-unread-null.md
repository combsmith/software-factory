# 2629. A Consumer repo's settings are read by a port of their own, unread null

Status: accepted. 2026-12-28, the Solution Architect; issue 401, part 3a. Extends decision 2622.

## Decision

| What | Decided |
|---|---|
| The port | `adapters/readiness.py` reads the facts decision 2622's comparison takes, with its caller's token. It decides nothing. |
| Its name | Rows of decisions 0004 and 0068 are waiting on `adapters/consumer.py` for other reads. A file of that name would end their wait, so this port takes another. |
| This part | The default branch, the two scripts, the code owners, the workflow token, the review rule and the required checks. |
| One commit | Each file is read at the default branch's head, so one commit answers for all of them. |
| Absent or unread | A file is absent only on GitHub's own 404 for it. Any other answer leaves the fact null, which the comparison names unread. |
| Code owners | The first file GitHub would use is read, from `.github/`, the root, then `docs/`. None found means no owner. Lines break on newlines, fields on spaces and tabs. |

Limits: environments, secret scanning, fork approval and installed Apps are not read yet, nor CodeRabbit's file. Nothing calls the port. Classic branch protection and a rule's bypass are not read. Two review rules on a branch are unread. So is a code owners line with an escape, a `#` past its start, or a space but a space or a tab. A code owner's write access and a team's visibility are not read. A code owners file that is a symlink or a submodule is unread. A script the token may not see reads as absent.

## Why

A pass cannot tell a Repo owner what their repo lacks until something reads the repo. Reading each fact apart, as null where GitHub does not answer it whole, keeps decision 2622's rule that unread is never ready. Taking that name was rejected: it would turn two waiting rows into claims about work this file does not do.

## Boundaries

| Boundary | Check |
|---|---|
| A ready repo's facts are what the comparison takes | `tests/test_readiness.py::Read.test_a_ready_repos_facts_are_read_as_the_comparison_takes_them`, `adapters/readiness.py`; mutant: "a line's carriage return is kept" |
| Every file is read at the default branch's head | `tests/test_readiness.py::Read.test_every_file_is_read_at_the_default_branchs_head`, `adapters/readiness.py`; mutant: "the files are read at the default branch by name" |
| Only GitHub's own 404 makes a script absent | `tests/test_readiness.py::Scripts.test_a_script_not_read_as_one_file_is_unread`, `adapters/readiness.py`; mutant: "a 404 of any message is an absent file" |
| The first code owners file found is read | `tests/test_readiness.py::CodeOwners.test_the_first_code_owners_file_github_finds_is_read`, `adapters/readiness.py`; mutant: "the last code owners file found is read" |
| A code owners file not read whole is unread, never the next | `tests/test_readiness.py::CodeOwners.test_a_code_owners_file_not_read_whole_is_unread_never_the_next`, `adapters/readiness.py`; mutant: "a code owners file unread passes to the next" |
| Two review rules on a branch are unread | `tests/test_readiness.py::ReviewRule.test_a_review_rule_not_read_whole_or_given_twice_is_unread`, `adapters/readiness.py`; mutant: "two review rules read as the first" |
| A scanning tool is a required check | `tests/test_readiness.py::RequiredChecks.test_each_required_check_and_scanning_tool_is_named`, `adapters/readiness.py`; mutant: "the scanning tools are not required checks" |
