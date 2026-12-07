# 1672. An issue transferred or converted to a discussion is read as ended

Status: accepted. 2026-12-06, the Solution Architect; issue 1670. Narrows decisions 0235 and 1145.

## Decision

| What | Decided |
|---|---|
| Transfer | An issue that left ends when its own read is refused as a 301, its timeline and comments each answer 404, and 1145's repo reads hold. It is told as `issue_gone`, key `301`. Other redirects are short. |
| Rename | A renamed repo answers a redirect for the repo itself, so the repo read fails and every issue stays short. No repo id is read. |
| Conversion | `converted_to_discussion` closes an issue, under the window rule of `closed`. Beside it, a `locked` by an actor typed `Organization` is the platform's: no write, not short. |
| Limits | A rename's answers are GitHub's documented ones, not trialled. A transfer to a repo the token can read is untrialled and stays short. |

`adapters/seen.py` holds the exact reads.

## Why

Under 0235 and 1145 both kinds of exit stayed short on every pass until the stamp left the window, so the reconciliation alarm stayed raised for nothing. P-84 showed what REST answers under the Controller's token: a transfer's 301 has an empty address, and its timeline and comments answer 404 (the comments asked without `since`). A conversion is a closed, locked issue with no `closed` event. Telling a transfer by the repo id in its address was rejected: the address is empty.

## Boundaries

| Boundary | Check |
|---|---|
| A 301 with its timeline and comments not found ends the issue and is told; any other redirect or answer, or an unread repo, is short | `tests/test_reconcile.py::test_a_transferred_issue_ends_where_its_timeline_and_comments_are_not_found`, `adapters/seen.py`, mutant: "a 301 ends with its timeline answered" |
| A conversion closes an issue in the window, or of any age once read as gone; a pull request's does not | `tests/test_reconcile.py::test_a_converted_issue_is_read_as_closed_by_its_conversion`, `adapters/seen.py`, mutant: "a conversion is no close" |
| A conversion at a time that cannot be read is short, even once read as gone | `tests/test_reconcile.py::test_a_converted_issue_is_read_as_closed_by_its_conversion`, `adapters/seen.py`, mutant: "an end at an unreadable time closes one read as gone" |
| An organization's lock is no write beside a conversion and short elsewhere | `tests/test_reconcile.py::test_a_converted_issue_is_read_as_closed_by_its_conversion`, `adapters/seen.py`, mutant: "an organization's lock is no write anywhere" |
| The view names a transfer once, its key `301` | `tests/test_reconcile.py::test_an_issue_read_whole_by_its_end_is_named_once_as_information`, `controller/reconcile.py`, mutant: "an issue gone is named as a close" |
