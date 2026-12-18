# 2134. The identity hook reads every gh command but a known read as a write

Status: accepted. 2026-12-17, the Solution Architect; issue 1949. Amends the Limits of decision 1951: a write gh gives no kind no longer passes alone. 0005 and 0041 stand.

## Decision

`tools/hooks/identity.py` reads every gh command as a write made as the Maintainer, except a read of `GH_READS`, a command of `GH_LOCAL` and a `gh api` that reads. A verb gh adds later is a write too.

| What | Decided |
|---|---|
| An option before the verb | A command is a read only when every option before its verb is one of `GH_VALUED`. Another may take the next word, so `gh -X PUT api` is a write. |
| Another host | A write that names a host other than github.com, by `--hostname`, `-R` (`HOST/OWNER/REPO`, a URL or `user@HOST:OWNER/REPO`), `GH_HOST`, `GH_REPO` a URL given as its argument (`gh pr comment URL`) or `gh repo`'s `HOST/OWNER/REPO` argument, refuses as `account_unreadable`. |
| `gh auth` | Its status, switch, token and setup-git read, so the machine user can switch back; login, logout and refresh write. Beside a write it still refuses. |

Limits: the hook is a helper (0041). A gh write given as text to a program it cannot read, such as xargs, still passes when its verb is not `pr`, `release` or `api`. A read not on the lists reads the account, and refuses as the machine user. Only a host the command or the environment names is read: not one taken from the checkout's git remote, nor one in a URL given after an option, which may be its value: `gh pr comment -b URL 7`. Another command's `HOST/OWNER/REPO` argument is not read, since it may be a branch: `gh pr comment a/b/c`. Nor is a host held in a variable the command does not set.

## Why

A session left on the machine user's login could comment, close or label as that account, though 0005 gives it the approval alone. A closed list of write verbs was rejected: each verb gh adds would pass unread.

## Boundaries

| Boundary | Check |
|---|---|
| A gh command the hook does not list is a write, made as the Maintainer | `tests/test_hooks.py::test_every_gh_command_but_a_known_read_is_a_write_made_as_the_maintainer`, `tools/hooks/identity.py`; mutant: "a gh command the hook does not know writes unread" |
| A listed read, or `gh auth`, passes as the machine user | `tests/test_hooks.py::test_a_gh_command_that_writes_nothing_to_github_passes_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "a known read of gh is dropped from the list" |
| An unknown option before the verb makes it a write | `tests/test_hooks.py::test_every_gh_command_but_a_known_read_is_a_write_made_as_the_maintainer`, `tools/hooks/identity.py`; mutant: "an option before the verb that may take a word is read past" |
| A write to another host refuses, whoever writes | `tests/test_hooks.py::test_a_gh_write_to_another_host_is_refused_whoever_writes`, `tools/hooks/identity.py`; mutant: "a gh write to another host passes as its account, unread" |
