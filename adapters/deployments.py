"""A move of a Channel, recorded as GitHub keeps a deployment, through the one transport (decision 0044; #197's ruling
4′): one Deployment of the commit to the Channel's environment, described by the Release's name, and its status
`success` once the Channel was read back on it. It decides nothing, and is asked only after the move was read back.
It hands back the Deployment's id, or None when either write was not answered as GitHub answers. A Deployment whose
status was not made is left with none; the step stops there, and a run again makes another.

`served` reads whether a Channel served a commit, for a promotion (issue 2573): a Deployment of it by the release App
with a success status by that App, each told by its account's id and type. A later move marks it inactive, so a
Release rolled back off `next` still reads as served."""
from __future__ import annotations

import re

from adapters.github import Unanswered, request

ENVIRONMENTS = {"next": "factory-next", "stable": "factory-stable"}    # each Channel's, by its name
MOST = 100          # a commit's Deployments, and a Deployment's statuses, read on one page; a full page is not whole
PAGE = 4            # the newest Deployments a cut's fixture reads of its environment, as the skill asks
LISTED = 30         # the statuses on a first page no `per_page` asks, as a fixture reads them; a full page is not whole
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


def record(transport, repo: str, commit: str, release: str, environment: str):
    """The id of the Deployment of `commit` as `release` to `environment`, its status `success`; None otherwise."""
    made = {"ref": commit, "task": "deploy", "auto_merge": False, "required_contexts": [], "environment": environment,
            "description": release, "transient_environment": False, "production_environment": False}
    try:
        answer = transport.send(request("POST", "/repos/%s/deployments" % repo, body=made))
        body = answer["body"]
        ident = body.get("id") if answer["status"] == 201 and isinstance(body, dict) else None
        if type(ident) is not int or ident < 1 or body.get("sha") != commit \
                or body.get("environment") != environment:
            return None
        answer = transport.send(request("POST", "/repos/%s/deployments/%d/statuses" % (repo, ident),
                                        body={"state": "success", "environment": environment}))
    except Unanswered:
        return None
    body = answer["body"]
    if answer["status"] != 201 or not isinstance(body, dict) or body.get("state") != "success":
        return None
    return ident


def _listed(transport, path: str):
    """The list GitHub answers at `path`, or None where it is not one, or fills the page."""
    try:
        answer = transport.send(request("GET", "%s%sper_page=%d" % (path, "&" if "?" in path else "?", MOST)))
    except Unanswered:
        return None
    found = answer["body"]
    if answer["status"] != 200 or not isinstance(found, list) or len(found) >= MOST \
            or not all(isinstance(item, dict) for item in found):
        return None
    return found


def _by(item: dict, creator: tuple) -> bool:
    """Whether `creator`, an account's `(id, type)`, made `item`; a login, which an account can change, tells no one."""
    made = item.get("creator")
    return isinstance(made, dict) and type(made.get("id")) is int and (made["id"], made.get("type")) == creator


def served(transport, repo: str, commit: str, environment: str, creator: tuple) -> tuple:
    """`(since, whole)`: when the first Deployment of `commit` to `environment` that `creator`, `(id, type)`, made and
    marked success was made, or None where there is none; `whole` False where any answer, or `creator`, cannot be read."""
    if not (isinstance(creator, tuple) and len(creator) == 2 and type(creator[0]) is int and creator[0] > 0
            and isinstance(creator[1], str)):
        return None, False
    made = _listed(transport, "/repos/%s/deployments?sha=%s&environment=%s" % (repo, commit, environment))
    if made is None:
        return None, False
    ours = [d for d in made if _by(d, creator)]
    if not all(type(d.get("id")) is int and d["id"] > 0 and d.get("sha") == commit
               and d.get("environment") == environment and isinstance(d.get("created_at"), str)
               and TIME.fullmatch(d["created_at"]) for d in ours):
        return None, False
    for deployment in sorted(ours, key=lambda d: d["created_at"]):
        statuses = _listed(transport, "/repos/%s/deployments/%d/statuses" % (repo, deployment["id"]))
        if statuses is None:
            return None, False
        if any(status.get("state") == "success" and _by(status, creator) for status in statuses):
            return deployment["created_at"], True
    return None, True


def pair(found: list, ident, off) -> tuple:
    """`(ident, the id moved off)` on the page `found`: `ident` listed once, and the one just below it where that is of
    commit `off`; `(None, None)` where `ident` is not listed once (issue 2659)."""
    at = [i for i, d in enumerate(found) if isinstance(d, dict) and type(d.get("id")) is int and d["id"] == ident]
    if len(at) != 1 or type(ident) is not int or ident < 1:
        return None, None
    below = found[at[0] + 1:at[0] + 2]
    moved = [d["id"] for d in below if isinstance(d, dict) and type(d.get("id")) is int and d["id"] > 0
             and off is not None and d.get("sha") == off]
    return ident, (moved[0] if moved else None)


def statuses(transport, repo: str, ident: int):
    """Deployment `ident`'s statuses on their first page; None where GitHub answers other than a list, or fills it."""
    try:
        answer = transport.send(request("GET", "/repos/%s/deployments/%d/statuses" % (repo, ident)))
    except Unanswered:
        return None
    found = answer["body"]
    if answer["status"] != 200 or not isinstance(found, list) or len(found) >= LISTED \
            or not all(isinstance(status, dict) for status in found):
        return None
    return found


def page(transport, repo: str, environment: str, ident, off=None):
    """`{id: its statuses, or None}` of `ident`, just recorded to `environment`, and of the one of `off` it moved off,
    as the environment's newest list them (issue 2659). None where that page is unread or lists `ident` other than once."""
    try:
        answer = transport.send(request("GET", "/repos/%s/deployments?environment=%s&per_page=%d"
                                        % (repo, environment, PAGE)))
    except Unanswered:
        return None
    found = answer["body"]
    # A page longer than asked is not the newest PAGE GitHub lists, so no statuses are read from it.
    if answer["status"] != 200 or not isinstance(found, list) or len(found) > PAGE \
            or not all(isinstance(d, dict) for d in found):
        return None
    own, moved = pair(found, ident, off)
    if own is None:
        return None
    return {d: statuses(transport, repo, d) for d in (own, moved) if d is not None}
