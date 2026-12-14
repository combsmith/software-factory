"""A repo's settings that decision 0239's grant of `push_commits` rests on, read through the one transport with the token
its caller holds (issue 1901, part 1). It decides nothing: whether a setting refuses the grant is a guard's.

- `token_default(transport, repo)`: the permission a workflow's `GITHUB_TOKEN` has where no `permissions:` names one,
  `GET /repos/{repo}/actions/permissions/workflow`: `("read", None)` or `("write", None)`.
- `scan_setup(transport, repo)`: code scanning's default setup, `GET /repos/{repo}/code-scanning/default-setup`, as
  P-36 recorded it: `("configured", None)` or `("not-configured", None)`.

Any other answer, a 403 or a 404 among them, is `(None, code)`, never a guess. Its limits: the token's answer is held to
GitHub's documented shape until a trial records it; the default branch's rules, checks from outside the workflows and an
App that builds the branches are not read here yet."""
from __future__ import annotations

from adapters.github import Unanswered, request
from adapters.rules import REPO

TOKEN_UNREADABLE = "token_default_unreadable"
SCAN_UNREADABLE = "code_scanning_unreadable"
TOKEN_DEFAULTS = ("read", "write")
SCAN_STATES = ("configured", "not-configured")


def _field(transport, path: str, key: str, words: tuple):
    """The word `key` holds in a 200's object answer to `GET path`, where it is one of `words`; else None."""
    try:
        answer = transport.send(request("GET", path))
    except Unanswered:
        return None
    body = answer["body"]
    if answer["status"] != 200 or not isinstance(body, dict):
        return None
    word = body.get(key)
    # Held to `str` before it is compared, so that no value's own equality runs.
    return word if type(word) is str and word in words else None


def _askable(repo) -> bool:
    """Whether `repo` names a repo, `owner/name`, so may be asked."""
    return type(repo) is str and REPO.fullmatch(repo) is not None and repo.split("/")[1] not in (".", "..")


def token_default(transport, repo) -> tuple:
    """`(word, None)`, the repo's default permission for `GITHUB_TOKEN`, `read` or `write`; or `(None, code)`."""
    word = _field(transport, "/repos/%s/actions/permissions/workflow" % repo, "default_workflow_permissions",
                  TOKEN_DEFAULTS) if _askable(repo) else None
    return (word, None) if word is not None else (None, TOKEN_UNREADABLE)


def scan_setup(transport, repo) -> tuple:
    """`(state, None)`, code scanning's default setup, `configured` or `not-configured`; or `(None, code)`."""
    state = _field(transport, "/repos/%s/code-scanning/default-setup" % repo, "state",
                   SCAN_STATES) if _askable(repo) else None
    return (state, None) if state is not None else (None, SCAN_UNREADABLE)
