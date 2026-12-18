"""An opening Run's draft after its push (issue 838; the Solution Architect's ruling of 2026-12-10). It decides
nothing itself; only `apply`'s dispatch calls it, which `tests/test_harness.py` pins.

`text(opening, issue)`: `(None, (title, body))`, the draft `apply` writes, or `(code, None)` by `harness/draft.py`,
which asks `guards/opening.py`, then by `adapters/opening.py`'s bounds; asked before any token is minted.

`open_draft(reader, sender, told)`: `harness/apply.py`'s `opened` entry. Each check runs once all before it passed: the
repo is the Factory's own (0004); no changed file is listed at the default head or the work's commit; the workflows at
both start no secret from a work branch (0239); the grant stands at both (`push_loop.granted`). The default head is
read again, then the draft written by the Role's narrowed token; one not read back is closed.

Limits: a file renamed or removed by the base since the work's parent is not read here.
"""
from __future__ import annotations

import json
import pathlib

from adapters import applied, base, effects, issues, rules
from adapters import opening as port
from guards import judged, workflows
from harness import apply, draft, push_loop

TOLD = ("effect", "issue", "repo", "branch", "commit", "paths", "previous", "judged", "title", "body", "login")
ROOT = pathlib.Path(__file__).resolve().parent.parent
TOLD_WRONGLY = base.OPENING_TOLD_WRONGLY
BASE_UNREAD = base.OPENING_BASE_UNREAD     # the default branch's head could not be read
BASE_MOVED = base.OPENING_BASE_MOVED       # or it moved between the checks and the write
BASE_ELSEWHERE = base.OPENING_BASE_ELSEWHERE  # the default branch is not the configured one
CLOSED = "opening_closed"               # a draft not read back as the push's was closed
NOT_CLOSED = "opening_not_closed"       # and its close was not read back
PUSHES_UNREAD = base.OPENING_PUSHES_UNREAD  # the earlier opening Runs' pushes could not be read whole
NOT_PUSHED = base.OPENING_NOT_PUSHED       # or none of them recorded pushing the work's commit to its branch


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


def _wrong(told) -> bool:
    """Whether `told` is not an opening's: its keys, its Effect's id, an issue its work branch names, the work's
    commit, and the paths its push changed."""
    if type(told) is not dict or set(told) != set(TOLD):
        return True
    shaped = apply.WORK_BRANCH.fullmatch(told["branch"]) if isinstance(told["branch"], str) else None
    paths, commit = told["paths"], told["commit"]
    return type(told["effect"]) is not str or not told["effect"] or type(told["issue"]) is not int or not shaped \
        or shaped.group(1) != str(told["issue"]) or type(commit) is not str or not port.SHA.fullmatch(commit) \
        or type(paths) is not list or not paths


def _checked(reader, told, home) -> tuple:
    """`(default, None)`, the default branch's head, once every check passed, or `(None, code)` of the first that did
    not; the contract's paths are on the list as the push's are (decision 0025)."""
    repo = told["repo"]
    why = judged.consumer(repo, home["repo"])
    if why is not None:
        return None, why
    named = issues.default_branch(reader, repo)
    if named is None:
        return None, BASE_UNREAD
    # The draft opens on the configured branch, so the checks must read that branch's head.
    if named[0] != home["branch"]:
        return None, BASE_ELSEWHERE
    default = named[1]
    heads, lists = tuple(dict.fromkeys((default, told["commit"]))), []
    for sha in heads:
        said, why = rules.listed_at(reader, repo, sha)
        if why is not None:
            return None, why
        lists.append(said)
    patterns = lists[0] + lists[-1]
    if told["judged"] is not None:
        said, why = judged.paths(*told["judged"]) if type(told["judged"]) is tuple and len(told["judged"]) == 2 \
            else (None, judged.UNREADABLE)
        if why is not None:
            return None, why
        patterns += said
    why = apply.push_refusal(told["paths"], told["previous"], sorted(set(patterns)))
    if why is not None:
        return None, why
    for sha in heads:
        files, why = rules.workflows_at(reader, repo, sha)
        why = why or workflows.refusal_at(files, lists[0], home["branch"], home["repo"])
        if why is not None:
            return None, why
    why = push_loop.granted(reader, repo, home["branch"], told["branch"], heads)
    if why is not None:
        return None, why
    return default, None


def open_draft(reader, sender, told) -> dict:
    """The `opened` entry of the draft opened from `told["branch"]`, or of why none was: see the module's text."""
    if _wrong(told):
        return apply.opened(None, None, None, {"state": "refused", "reason": TOLD_WRONGLY})
    home, repo, branch = _home(), told["repo"], told["branch"]
    why = port.refusal(told["title"], told["body"])
    default, why = (None, why) if why is not None else _checked(reader, told, home)
    again = issues.default_branch(reader, repo) if why is None else (home["branch"], default)
    if again != (home["branch"], default):
        why = BASE_UNREAD if again is None else BASE_MOVED
    if why is not None:
        return apply.opened(told["effect"], told["issue"], branch, {"state": "refused", "reason": why})
    back = port.write(effects.Allowed(sender, *port.allowed(repo, branch, home["branch"], told["title"], told["body"])),
                      repo, branch, home["branch"], told["commit"], told["title"], told["body"], told["login"])
    if back.get("state") == "sent" and back.get("number") is not None:
        shut = port.close(effects.Allowed(sender, *port.closing(repo, branch, back["number"])), repo, branch,
                          back["number"], told["login"])
        back = {"state": "failed", "reason": CLOSED if shut["state"] in ("closed", "already_closed") else NOT_CLOSED}
    return apply.opened(told["effect"], told["issue"], branch, back)


def recovered(reader, told, runs, role) -> tuple:
    """`(told, None)` for an opening that pushes nothing (decisions 0238, 0239): `told` with the paths its commit
    changed, where an earlier opening Run (not this one) pushed it to the branch, one commit beyond the
    default head; else `(None, code)`."""
    # It only reads, so the dispatch asks it before any token is minted; `open_draft` then reads the lists at both heads.
    keys = set(TOLD) - {"paths", "previous"}
    if type(told) is not dict or set(told) != keys or _wrong(dict(told, paths=["-"], previous=[])):
        return None, TOLD_WRONGLY
    repo, commit = told["repo"], told["commit"]
    why = judged.consumer(repo, _home()["repo"])
    if why is not None:
        return None, why
    shas, whole = applied.landed(reader, repo, runs, role, told["issue"], told["branch"])
    if not whole:
        return None, PUSHES_UNREAD
    if commit not in shas:
        return None, NOT_PUSHED
    why = base.stands_at(reader, repo, told["branch"], commit)
    if why is not None:
        return None, why
    default = issues.default_head(reader, repo)
    if default is None:
        return None, BASE_UNREAD
    changed, why = base.beyond(reader, repo, default, commit)
    return (None, why) if why is not None else (dict(told, paths=changed[0], previous=changed[1]), None)
