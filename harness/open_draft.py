"""An opening Run's draft after its push (issue 838; the Solution Architect's ruling of 2026-12-10). It decides
nothing itself; nothing calls it until `apply`'s dispatch does, which `tests/test_harness.py` pins.

`text(opening, issue)`: `(None, (title, body))`, the draft `apply` writes, or `(code, None)` by `harness/draft.py`,
which asks `guards/opening.py`, then by `adapters/opening.py`'s bounds; asked before any token is minted.

`open_draft(reader, sender, told)`: `harness/apply.py`'s `opened` entry. Each check runs once all before it passed: the
repo is the Factory's own (decision 0004); no file the work changes is on the list at the default branch's head or
the work's commit; the workflows at both hold no command beside a secret a work branch can start (decision 0239).
Then the draft is written through the Role's token narrowed to it, and one not read back is closed.

Limits: a file renamed or removed by the base since the work's parent is not read here.
"""
from __future__ import annotations

import json
import pathlib

from adapters import effects, issues, rules
from adapters import opening as port
from guards import judged, workflows
from harness import apply, draft

TOLD = ("effect", "issue", "repo", "branch", "commit", "paths", "previous", "title", "body", "login")
ROOT = pathlib.Path(__file__).resolve().parent.parent
TOLD_WRONGLY = "opening_told_wrongly"
BASE_UNREAD = "opening_base_unread"     # the default branch's head could not be read
CLOSED = "opening_closed"               # a draft not read back as the push's was closed
NOT_CLOSED = "opening_not_closed"       # and its close was not read back


def _home() -> dict:
    """The Factory's own repo and its default branch, as `config/controller.json` names them."""
    return json.loads((ROOT / "config" / "controller.json").read_text())["home"]


def text(opening, issue) -> tuple:
    """`(None, (title, body))` that `apply` may write for issue `issue`, or `(code, None)`; asked before any token."""
    why, made = draft.draft(opening, issue)
    if why is not None:
        return why, None
    why = port.refusal(*made)
    return (why, None) if why is not None else (None, made)


def _checked(reader, told, home) -> str:
    """None once every check passed, or the first code why not."""
    repo = told["repo"]
    why = judged.consumer(repo, home["repo"])
    if why is not None:
        return why
    default = issues.default_head(reader, repo)
    if default is None:
        return BASE_UNREAD
    heads, lists = tuple(dict.fromkeys((default, told["commit"]))), []
    for sha in heads:
        said, why = rules.listed_at(reader, repo, sha)
        if why is not None:
            return why
        lists.append(said)
    why = apply.push_refusal(told["paths"], told["previous"], sorted(set(lists[0] + lists[-1])))
    if why is not None:
        return why
    for sha in heads:
        files, why = rules.workflows_at(reader, repo, sha)
        why = why or workflows.refusal_at(files, lists[0], home["branch"], home["repo"])
        if why is not None:
            return why
    return None


def open_draft(reader, sender, told) -> dict:
    """The `opened` entry of the draft opened from `told["branch"]`, or of why none was: see the module's text."""
    if type(told) is not dict or set(told) != set(TOLD):
        return apply.opened(None, None, None, {"state": "refused", "reason": TOLD_WRONGLY})
    home, repo, branch = _home(), told["repo"], told["branch"]
    why = _checked(reader, told, home)
    if why is not None:
        return apply.opened(told["effect"], told["issue"], branch, {"state": "refused", "reason": why})
    back = port.write(effects.Allowed(sender, *port.allowed(repo, branch, home["branch"], told["title"], told["body"])),
                      repo, branch, home["branch"], told["commit"], told["title"], told["body"], told["login"])
    if back.get("state") == "sent" and back.get("number") is not None:
        shut = port.close(effects.Allowed(sender, *port.closing(repo, branch, back["number"])), repo, branch,
                          back["number"], told["login"])
        back = {"state": "failed", "reason": CLOSED if shut["state"] in ("closed", "already_closed") else NOT_CLOSED}
    return apply.opened(told["effect"], told["issue"], branch, back)
