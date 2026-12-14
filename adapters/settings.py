"""A repo's settings that decision 0239's grant of `push_commits` rests on, read through the one transport with the token
its caller holds (issue 1901). It decides nothing: whether a setting refuses the grant is a guard's.

- `token_default(transport, repo)`: `GET /repos/{repo}/actions/permissions/workflow`, `read` or `write`.
- `scan_setup(transport, repo)`: `GET /repos/{repo}/code-scanning/default-setup` as P-36 recorded it, `configured` or
  `not-configured`.
- `branch_rules(transport, repo, branch)`: `GET /repos/{repo}/rules/branches/{branch}`, the rules active on a branch,
  each `(type, checks)` in GitHub's order; `checks` holds a required check's `(context, integration_id or None)`.

Each gives `(fact, None)`; any other answer is `(None, code)`, never a guess. Its limits:
the token's answer and the rules' keep GitHub's documented shape until a trial records them; a page of 100 rules or
more is unreadable; a ruleset in evaluate mode is not read; classic protection, checks from outside the workflows and
an App that builds the branches are not read yet."""
from __future__ import annotations

import re

from adapters.github import Unanswered, request
from adapters.rules import REPO

TOKEN_UNREADABLE = "token_default_unreadable"
SCAN_UNREADABLE = "code_scanning_unreadable"
RULES_UNREADABLE = "branch_rules_unreadable"
TOKEN_DEFAULTS = ("read", "write")
SCAN_STATES = ("configured", "not-configured")
REQUIRED = "required_status_checks"
PAGE = 100          # the rules asked for at once; a page that holds as many may have been cut
BRANCH = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")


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


def _named(branch) -> bool:
    """Whether `branch` may name a branch: no empty, dot or `.lock` part, no `..`, no other character."""
    return type(branch) is str and len(branch) <= 255 and BRANCH.fullmatch(branch) is not None and ".." not in branch \
        and "." not in branch.split("/") and not any(part.endswith(".lock") for part in branch.split("/"))


def _checks(rule: dict):
    """A `required_status_checks` rule's checks as `(context, integration_id or None)` pairs, or None if malformed."""
    parameters = rule.get("parameters")
    listed = parameters.get(REQUIRED) if type(parameters) is dict else None
    if type(listed) is not list:
        return None
    checks = []
    # NOSONAR below: a false positive; the line above returns unless `listed` is a list.
    for check in listed:  # NOSONAR
        if type(check) is not dict:
            return None
        context, app = check.get("context"), check.get("integration_id")
        if type(context) is not str or not context or not (app is None or type(app) is int):
            return None
        checks.append((context, app))
    return tuple(checks)


def branch_rules(transport, repo, branch) -> tuple:
    """`(rules, None)`, the rules active on `branch` of `repo` as `(type, checks)` pairs; or `(None, code)`."""
    if not (_askable(repo) and _named(branch)):
        return None, RULES_UNREADABLE
    try:
        answer = transport.send(request("GET", "/repos/%s/rules/branches/%s?per_page=%d" % (repo, branch.replace("/", "%2F"), PAGE)))
    except Unanswered:
        return None, RULES_UNREADABLE
    body = answer["body"]
    if answer["status"] != 200 or type(body) is not list or len(body) >= PAGE:
        return None, RULES_UNREADABLE
    rules = []
    for rule in body:
        kind = rule.get("type") if type(rule) is dict else None
        checks = (_checks(rule) if kind == REQUIRED else ()) if type(kind) is str and kind else None
        if checks is None:
            return None, RULES_UNREADABLE
        rules.append((kind, checks))
    return tuple(rules), None
