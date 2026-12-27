# 2586. A listed App's own commits name its bot, and GitHub as committer

Status: accepted. 2026-12-27, the Solution Architect's ruling on issue 2397, after trial P-116 failed the shape of 2026-12-23. Extends records 0087 and 1914, and amends record 0041's row "The commits GitHub makes" and record 0087's row "What the `commits` job holds".

## Decision

The pull request's opener, read as record 0102 reads it, fixes the one identity each commit it carries must name.

| Opener | Each commit | The queue's head |
|---|---|---|
| The Maintainer, by `maintainer.login`, or an opener the check refuses | The Maintainer as author and committer, as before | The Maintainer as author |
| A listed account GitHub types `Bot`, its login ending `[bot]` | Its bot as author, `<id>+<login>@users.noreply.github.com`, and `GitHub <noreply@github.com>` as committer | Its bot as author |
| Any other listed account | Refused: no rule holds its commits | Refused |

A pull request mixing the Maintainer's commits with its App's is refused. The opener's own refusal still prints beside these.

Limits:
- The bot's name and GitHub's are as forgeable as the Maintainer's; review and the ruleset stop a forger, as record 0087 accepts.
- GitHub's signature on the App's commits is not read. Whether to read it is the Maintainer's call.
- A merge of the base into the App's draft, as "update branch" makes, is mixed and refused.
- P-116 used the trial-author App and one commit; a refusal at qa-lead's first opening calls for a trial.

## Why

P-116 recorded what GitHub names on a commit an App's token makes by the git data API, as `adapters/push.py` sends it: the bot as author, GitHub as committer. The queue's squash names the same. Setting both names in `adapters/push.py` was rejected: the Harness would then write the one identity GitHub now writes. Allowing mixed pull requests was rejected: a desk push onto a Role's draft goes around its guards.

## Boundaries

| Boundary | Check |
|---|---|
| A listed App's commits name its bot and GitHub | `tests/test_tools.py::Workflows.test_every_commit_a_pull_request_carries_is_the_maintainers`, `tools/commits_are_the_maintainers.py`; mutant: "a listed App's commits are held to the Maintainer" |
| The App's bot does not pass on the Maintainer's pull request | `tests/test_tools.py::Workflows.test_every_commit_a_pull_request_carries_is_the_maintainers`, `tools/commits_are_the_maintainers.py`; mutant: "an App's bot passes on a pull request the Maintainer opened" |
| The bot is its own committer nowhere | `tests/test_tools.py::Workflows.test_every_commit_a_pull_request_carries_is_the_maintainers`, `tools/commits_are_the_maintainers.py`; mutant: "a bot's commit passes with the bot as its own committer" |
| A listed account that is no App is held to no one | `tests/test_tools.py::Workflows.test_every_commit_a_pull_request_carries_is_the_maintainers`, `tools/commits_are_the_maintainers.py`; mutant: "a listed account that is neither passes" |
| The job holds the commits by the opener it read | `tests/test_tools.py::Workflows.test_every_commit_a_pull_request_carries_is_the_maintainers`, `tools/commits_are_the_maintainers.py`; mutant: "the job holds every commit to the Maintainer" |
