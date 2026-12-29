"""The push loop's own pieces, each a tested function that `harness/push.py` composes (issue 838; the
Solution Architect's ruling 2 of 2026-11-28). They decide nothing: what may leave, and what an answer must say, is
`guards/push.py`'s; each request is built by `adapters/push.py` and sent by its `send`.

- `step(state, sender, repo, branch, req)`: one request of a push. It is asked of the guard's `permits` unchanged, sent
  unchanged by the push's own sender, `adapters/push.py`'s `transport`, and its answer given to `seen`. A tree's answer
  goes through the port's `listed` first, at the tree its path names: no answer there is the port's
  `push_tree_unfetched`. `(state, None)`, or `(None, code)`: `NOT_PERMITTED`, sending nothing, for a request that may
  not leave, one whose keys are not those `request` gives, or a repo and branch not the push's own; otherwise the
  guard's or the port's code, `UNANSWERED` among them for what `send` will not send.
- `land(state, sender, repo, branch, write)`: the branch's write, made or moved, then the branch read once more, by
  `step` both. The read says whether the push landed at the commit it made; after a 422 it says whose the refusal was,
  moved or a person's (decision 1253). A write the guard refuses reads nothing.
- `first(checks)`: the first code of the checks a push passes before its first write, asked in `ORDER` and each only
  once every one before it passed; None where all pass. `checks` is `(name, check)` pairs, read once into a tuple, each
  `check` a plain function taking nothing and giving a code or None. Pairs in another order, one missing or one more,
  or a check that is no plain function or cannot be called with nothing, give `NOT_PERMITTED` and ask none: a
  skipped check is the Factory's fault. A check that gives anything but None or a code, lowercase words joined by `_`,
  gives `NOT_PERMITTED` too, so no sentence is a reason.
- `granted(reader, repo, base, work, heads)`: decision 0239's grant of `own()`'s Apps, asked before a push or opening.

Its limits: what each check reads, and which push it refuses, is the check's own, and so is a check that changes another
while it runs; this holds only their order and that none is skipped. Which request comes next, the reads and writes of a
push in turn, is `harness/push.py`'s, held by the guard's `permits`.
"""
from __future__ import annotations

import json
import pathlib
import re

from adapters import push as port, rules as workflow_files, settings
from guards import grant, push as guard

# The checks before a push's first write, in order: the repo is the Factory's (0004); paths are held to the base's
# list at both commits (0188, 0242), qa-lead's to its contract (2437, 2442); the commit is on the default branch
# (0242); the workflows start no secret from a work branch (0239, 1378); nothing unseen reports (0239).
ORDER = ("consumer", "listed", "contracted", "kept", "base", "workflows", "grant")
ROOT = pathlib.Path(__file__).resolve().parent.parent
# GitHub Actions' App: a required check pinned to it is a workflow's, as `config/rulesets.json` pins this repo's.
ACTIONS = 15368
DEPLOYMENTS = "required_deployments"  # a classic rule's, which `guards/grant.py` names no inert type
TREES = "/git/trees/"
GET = "GET"
CODE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
FUNCTION = type(lambda: None)
# A function's code flags that make a call give a generator or a coroutine, never a code: CO_GENERATOR, CO_COROUTINE
# and CO_ASYNC_GENERATOR. CO_ITERABLE_COROUTINE is set only beside CO_GENERATOR, and alone suspends nothing.
SUSPENDS = 0x20 | 0x80 | 0x200


def _request(req) -> bool:
    """Whether `req` is a request in the shape `adapters/github.py`'s `request` gives: each of its keys, no other, and a
    method and a path that are text. Each key is held to `str` first, so no key's own equality runs."""
    return type(req) is dict and all(type(key) is str for key in req) and set(req) == port.REQUEST \
        and type(req.get("method")) is str and type(req.get("path")) is str


def _bare(check) -> bool:
    """Whether `check` is a plain function, a `def` or a lambda, that can be called with nothing and gives its answer:
    each parameter it names, positional or keyword, has a default, and it is no generator and no coroutine. It is read from the code that runs, never from a signature the
    function tells of itself, which may be anything, nor from a function it names as wrapped."""
    if type(check) is not FUNCTION:
        return False
    code, defaults, keywords = check.__code__, check.__defaults__, check.__kwdefaults__
    # Each is held to its exact type, by identity, before it is asked anything, and a keyword default's every name to
    # `str`: a subclass's own length, truth or equality, or its class's, is code of its own.
    if not (defaults is None or type(defaults) is tuple) \
            or not (keywords is None or type(keywords) is dict and all(type(key) is str for key in keywords)):
        return False
    named = code.co_varnames[code.co_argcount:code.co_argcount + code.co_kwonlyargcount]
    return not code.co_flags & SUSPENDS and len(defaults or ()) >= code.co_argcount and all(name in (keywords or {}) for name in named)


def step(state, sender, repo, branch, req) -> tuple:
    """`(state, None)` after one request of a push, asked of `permits`, sent and seen; or `(None, code)`."""
    if not _request(req) or not guard.permits(state, req["method"], req["path"], req["body"]) \
            or [repo, branch] != [state["push"]["repo"], state["push"]["branch"]]:
        return None, guard.NOT_PERMITTED
    trees = "/repos/" + repo + TREES
    answer = port.send(sender, repo, branch, req)
    if req["method"] == GET and req["path"].startswith(trees):
        answer, why = port.listed(answer, req["path"][len(trees):len(trees) + len(guard.SHA)])
        if why is not None:
            return None, why
    return guard.seen(state, req["method"], req["path"], req["body"], answer)


def land(state, sender, repo, branch, write) -> tuple:
    """`(state, None)` once the branch's write and the branch read after it are seen, or `(None, code)`."""
    state, why = step(state, sender, repo, branch, write)
    if why is not None:
        return None, why
    return step(state, sender, repo, branch, port.read_branch(repo, branch))


def first(checks):
    """The first code among `checks`, asked in `ORDER`, each once all before it passed; or None where every one passes."""
    checks = tuple(checks) if type(checks) is list or type(checks) is tuple else ()
    if [type(pair) is tuple and len(pair) == 2 and type(pair[0]) is str and pair[0] for pair in checks] != list(ORDER) \
            or not all(_bare(check) for _, check in checks):
        return guard.NOT_PERMITTED
    for _, check in checks:
        why = check()
        if why is not None:
            return why if type(why) is str and CODE.fullmatch(why) else guard.NOT_PERMITTED
    return None


def own() -> tuple:
    """Actions, then each App `config/apps.json` names, read at each call: the Apps whose reports are the Factory's.
    Empty where not read whole, which the guard refuses."""
    try:
        apps = json.loads((ROOT / "config" / "apps.json").read_text())["apps"]
        if not all(type(app["app_id"]) is int and app["app_id"] >= 1 for app in apps.values()):
            return ()       # an id that is no whole number from 1 names no App (issue 2164)
        return tuple(dict.fromkeys((ACTIONS,) + tuple(app["app_id"] for app in apps.values())))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ()


def granted(reader, repo, base, work, heads):
    """None, or the first code, a failed read's first: default setup, the rulesets, each branch's rules and classic
    checks, by `guards/grant.py`, then `heads`' reports and runs. A branch unnamed, `work` as `base`, or `heads` no
    tuple or empty, is `UNREADABLE`."""
    if not (type(base) is str and base and type(work) is str and work and type(heads) is tuple and heads):
        return grant.UNREADABLE
    if work == base:
        return grant.UNREADABLE
    scan, why = settings.scan_setup(reader, repo)
    if why is not None:
        return why
    if scan == grant.CONFIGURED:
        return grant.SCAN
    # Read once for the repo, before any branch's rules are judged (decision 2455).
    listed, why = settings.rulesets(reader, repo)
    why = why or grant.evaluated(listed)
    if why is not None:
        return why
    for branch in (base, work):
        rules, why = settings.branch_rules(reader, repo, branch)
        why = why or grant.refusal(rules, scan, ACTIONS)
        if why is None:
            # Each classic pattern that may match a branch brings its required deployments, and a work branch not made
            # yet its checks; a missing base is unread. The base's REST read comes first (records 2231, 2255).
            checks, why = settings.protected_checks(reader, repo, branch)
            missing = why == settings.BRANCH_MISSING and branch == work
            why = None if missing else settings.PROTECTION_UNREADABLE if why == settings.BRANCH_MISSING else why
            found, why = (None, why) if why is not None else settings.pattern_checks(reader, repo, branch)
            if why is None:
                checks = found[0] if missing else checks
                rules += ((grant.REQUIRED, checks, (), ()),) + ((DEPLOYMENTS, (), (), ()),) * found[1]
                why = grant.refusal(rules, scan, ACTIONS)
        if why is not None:
            return why
    apps = own()
    for sha in heads:
        suites, why = settings.check_suites(reader, repo, sha)
        statuses, why = (None, why) if why is not None else settings.status_count(reader, repo, sha)
        deployers, why = (None, why) if why is not None else settings.deployers(reader, repo, sha)
        why = why or grant.reported(suites, statuses, deployers, apps) or _ran(reader, repo, sha, suites, base)
        if why is not None:
            return why
    return None


def _ran(reader, repo, sha, suites, base):
    """None, or `grant.ran`'s code for `sha`'s Actions runs against the workflows read at `sha`, its `suites`, the
    `base` the grant is asked of and the `repo` whose runs were read."""
    runs, why = settings.workflow_runs(reader, repo, sha)
    files, why = (None, why) if why is not None else workflow_files.workflows_at(reader, repo, sha)
    if why is not None:
        return why
    # By path, not the text that ran: another repo's required workflow giving a path seen here passes, held by an
    # active `workflows` rule's refusal; a merge ref runs the base's files only where its list holds `.github/workflows/`.
    return grant.ran(runs, tuple(files), suites, ACTIONS, base, repo)
