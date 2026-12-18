# 2134. The identity hook reads every gh command but a known read as a write

Status: accepted. 2026-12-17, the Solution Architect; issue 1949. Amends the Limits of decision 1951: a write gh gives no kind no longer passes alone. 0005 and 0041 stand.

## Decision

`tools/hooks/identity.py` reads every gh command as a write made as the Maintainer, except a read of `GH_READS`, a command of `GH_LOCAL` and a `gh api` that reads. A verb gh adds later is a write too.

| What | Decided |
|---|---|
| An option before the verb | A command is a read only when every option before its verb is one of `GH_VALUED`. Another may take the next word, so `gh -X PUT api` is a write. |
| Another host | A write to a host other than github.com refuses as `account_unreadable`. The host is read from `--hostname`, `-R`, `GH_HOST`, `GH_REPO`, a URL argument, or `gh repo`'s `HOST/OWNER/REPO`. api.github.com and its kin are github.com. |
| `gh auth` | Its status, switch and setup-git read, so the machine user can switch back; login, logout, refresh and token write, as do `auth status -t` and `config get oauth_token`, which print the credential. Beside a write it still refuses. |

It also closes a gap already on main: `gh api -fbody=x`, a field given its value attached, is a write.

Limits: the hook is a helper (0041). A gh write given as text to a program it cannot read, such as xargs, passes when its verb is not `pr`, `release` or `api`. An unlisted read refuses as the machine user. Unread: a host from the checkout's git remote, from a variable the command does not set, or from a URL after an option not of `GH_BOOLEAN` (`gh pr comment -b URL 7`); another command's `HOST/OWNER/REPO` argument, which may be a branch; an alias's arguments, its URL among them. `gh config list` prints no credential.

## Why

A session left on the machine user's login could comment, close or label as that account, though 0005 gives it the approval alone. A closed list of write verbs was rejected: each verb gh adds would pass unread.

## Boundaries

| Boundary | Check |
|---|---|
| A gh command the hook does not list is a write, made as the Maintainer | `tests/test_hooks.py::test_every_gh_command_but_a_known_read_is_a_write_made_as_the_maintainer`, `tools/hooks/identity.py`; mutant: "a gh command the hook does not know writes unread" |
| A listed read, `gh auth status`, `switch` or `setup-git` among them, passes as the machine user | `tests/test_hooks.py::test_a_gh_command_that_writes_nothing_to_github_passes_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "a known read of gh is dropped from the list" |
| An unknown option before the verb makes it a write | `tests/test_hooks.py::test_every_gh_command_but_a_known_read_is_a_write_made_as_the_maintainer`, `tools/hooks/identity.py`; mutant: "an option before the verb that may take a word is read past" |
| A write to another host refuses, whoever writes | `tests/test_hooks.py::test_a_gh_write_to_another_host_is_refused_whoever_writes`, `tools/hooks/identity.py`; mutant: "a gh write to another host passes as its account, unread" |
