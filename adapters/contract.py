"""The contract a person approved for the one issue that asks, and its digest at the head, as `facts/1`'s `acceptance`
holds it.

The approved commit is the newest review a person gave approving that stands, as the Kernel's `approval_stands` reads
it; with none, `approved` and `head` are null. The contract is `acceptance/<issue>.json` there, decoded as
`harness/contract.py` decodes it, and held to its schema and its item. A 404 is no approved contract; any
other failure is not whole.

The digest is the SHA-256 of each of `guards/judged.paths` beside its blob's sha. At the approved commit each must be a
file of that exact case; at the head an absent one is a change. `results` are `adapters/results.py`'s, at an
unchanged head.

Each commit is a trusted read: `?ref=` answers with a fork's commit.

Limits: a path with `*` or a trailing `/`, or more than `MOST`, is not whole; qa-lead writes literal paths.
"""
from __future__ import annotations

import base64
import hashlib
import json
import pathlib

from adapters import results as bound
from adapters import rules
from adapters.github import Unanswered, request
from guards import contracted, judged
from harness import contract as decoded
from kernel import gate
from tools.jsonschema_lite import validate

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schemas" / "acceptance.schema.json").read_text())
HOOKS = json.loads((ROOT / "schemas" / "hooks.schema.json").read_text())
MOST = 50           # the paths a digest covers; a contract that protects more is not read
ABSENT = "absent"   # a path GitHub answers 404 for at a commit


class _Short(Exception):
    """A read that cannot be whole: the contract defers."""


def _entry(transport, repo: str, path: str, sha: str):
    """`(blob sha, bytes or None)` for file `path` at commit `sha`, `ABSENT` where GitHub answers 404; `_Short` for any
    other answer, or anything but a file of that exact path. The bytes are decoded where GitHub inlines them."""
    if rules._unaskable(repo, sha):
        raise _Short()
    try:
        answer = transport.send(request("GET", "/repos/%s/contents/%s?ref=%s" % (repo, path, sha)))
    except Unanswered:
        raise _Short()
    if answer["status"] == 404:
        return ABSENT
    body = answer["body"]
    if answer["status"] != 200 or not isinstance(body, dict) or body.get("type") != "file" \
            or body.get("path") != path or not isinstance(body.get("sha"), str) or not body["sha"]:
        raise _Short()
    content, size = body.get("content"), body.get("size")
    if body.get("encoding") != "base64" or not isinstance(content, str) or type(size) is not int:
        return body["sha"], None
    try:
        data = base64.b64decode(content.replace("\n", ""), validate=True)
    except ValueError:
        raise _Short()
    return body["sha"], data if len(data) == size else None


def _digest(transport, repo: str, paths: list, sha: str, approved: bool, entries=None):
    """The digest of `paths` at commit `sha`, None where the head carries no contract, the first of them; `_Short`
    where any is not a file, or where one is absent from the `approved` commit. Each read is kept in `entries`."""
    pairs = []
    for path in paths:
        found = _entry(transport, repo, path, sha)
        if entries is not None:
            entries[path] = found
        if found == ABSENT and approved:
            raise _Short()
        if found == ABSENT and path == paths[0]:
            return None
        pairs.append([path, None if found == ABSENT else found[0]])
    canonical = json.dumps(pairs, separators=(",", ":"), ensure_ascii=True)
    return "sha256:" + hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _approving(reviews: list):
    """The newest review a person gave approving that no person dismissed, or None."""
    found = None
    for review in sorted(reviews, key=lambda rv: rv["submitted_at"] or ""):
        if gate.is_person(review["by"]) and (review["state"] == "approved" or (
                review["dismissed_from"] == "approved" and not gate.is_person(review["dismissed_by"]))):
            found = review
    return found


def _paths(held: dict, at: str):
    """The paths a digest covers, each once, or `_Short` where one names more than one file or there are too many."""
    paths, refusal = judged.paths(held, at)
    if refusal is not None or len(paths) > MOST or any("*" in path or path.endswith("/") for path in paths):
        raise _Short()
    return paths


def read(transport, repo: str, issue: int, reviews: list, head: str, ran=None, contracts=None) -> tuple:
    """`(acceptance, whole)` for `issue` of `repo`, which asks, given its pull request's `reviews`, trusted `head`,
    and `ran`: its check runs, whether read whole, and its content's id, or None to read no result."""
    try:
        return _read(transport, repo, issue, reviews, head, ran, contracts), True
    except _Short:
        return None, False


def _read(transport, repo, issue, reviews, head, ran, contracts=None) -> dict:
    review = _approving(reviews)
    at = contracted.FOLDER + str(issue) + contracted.SUFFIX
    found = _entry(transport, repo, at, review["commit"]) if review is not None else ABSENT
    if found == ABSENT:
        return {"approved": None, "head": None, "results": []}
    if found[1] is None:
        raise _Short()
    held = decoded._contract({"written": {at: (None, found[1])}}, issue)
    if held is None or validate(held, SCHEMA, schemas={"hooks": HOOKS}) \
            or held["item"] != {"repo": repo, "type": "issue", "number": issue}:
        raise _Short()
    ids = [criterion["id"] for criterion in held["criteria"]]
    if len(set(ids)) != len(ids):
        raise _Short()
    paths, entries = _paths(held, at), {}
    approved = _digest(transport, repo, paths, review["commit"], True)
    at_head = _digest(transport, repo, paths, head, False, entries)
    found, tested = [], any(c["check"]["kind"] == "test" for c in held["criteria"])
    if ran is not None and tested and at_head == approved:
        found, whole = bound.read(held, entries, ran[0], ran[2])
        if not (whole and ran[1] is True):
            raise _Short()
    # `contracts` keeps `(contract, its path)` decoded at the approved commit, the `judged` an implementing Run's push
    # is held to, outside `facts/1`: only once the read is whole, never before a part that may still fall short.
    if contracts is not None:
        contracts["approved"] = (held, at)
    return {"approved": {"digest": approved, "commit": review["commit"], "by": review["by"],
                         "criteria": [{"id": c["id"], "kind": c["check"]["kind"]} for c in held["criteria"]]},
            "head": at_head, "results": found}
