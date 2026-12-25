"""The held-out home's cases, read for the eval job alone (design §3.13 and §4.9, issue 309): each case a manifest names,
`GET /repos/{owner}/{repo}/contents/{role}/{id}.json`, through the one transport, with the Maintainer's read-only token for the
home and nothing else (decision 0053). A case is handed back as the bytes its manifest hashed, or not at all, with a code that says why
and the status GitHub refused it with (issue 1486). A case's kept head and tree are read raw against its pins (issue
611).

The home's owner and name are the job's environment's, never this repo's, and no refusal, code or message here names
them, a case's path or a byte of a case: what the job prints is counts and codes. A case is read from GitHub's JSON
answer for a file, base64 decoded, so that its bytes are exactly the file's and its sha256 the manifest's to compare."""
from __future__ import annotations

import base64
import hashlib
import re

from adapters.github import TARRED, RedirectRefused, Unanswered, raw, request

LARGEST = 1024 * 1024       # bytes a case may be: a facts snapshot and a diff; GitHub inlines a file's content to 1 MiB
OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")
NAME = re.compile(r"[A-Za-z0-9_.-]{1,100}")
PART = re.compile(r"[a-z0-9][a-z0-9-]*")      # a Role or a case id, as eval-set/1 holds them: no dot, no slash
SHA256 = re.compile(r"[0-9a-f]{64}")
LISTED = 8 * 1024 * 1024        # bytes a kept tree may be, as tools/heads_into_home.py writes it
RAW = "application/vnd.github.raw"      # the file's bytes whole in one answer, past 1 MiB too (P-62)
KEPT = {"head": (".tar.gz", TARRED), "tree": (".tree.json", LISTED)}    # what is kept beside a case, and its bound


def home(owner, name) -> bool:
    """Whether the coordinates the job was given can name a repo on GitHub, and no path that climbs out of one."""
    return (isinstance(owner, str) and OWNER.fullmatch(owner) is not None and isinstance(name, str)
            and NAME.fullmatch(name) is not None and name not in (".", ".."))


def held(status):
    """`status` if it is an HTTP status, an int from 100 to 599, else None: nothing of an answer but its number."""
    return status if type(status) is int and 100 <= status <= 599 else None


def case(transport, owner: str, name: str, role: str, entry) -> tuple:
    """`(bytes, None, None)` for a case read whole and hashing to its sha256; else `(None, code, status)`: `not_this_set`,
    `not_found`, `too_large`, `hash_differs` or `unanswered`, and the `held` status GitHub answered other than 200, a
    refused redirect's too, or None."""
    if not (isinstance(entry, dict) and isinstance(entry.get("id"), str) and PART.fullmatch(entry["id"])
            and isinstance(entry.get("sha256"), str) and SHA256.fullmatch(entry["sha256"])
            and isinstance(role, str) and PART.fullmatch(role)):
        return None, "not_this_set", None
    if not home(owner, name):
        return None, "unanswered", None
    path = "%s/%s.json" % (role, entry["id"])
    try:
        answer = transport.send(request("GET", "/repos/%s/%s/contents/%s" % (owner, name, path)))
    except RedirectRefused as refused:
        return None, "unanswered", held(refused.status)
    except Unanswered:
        return None, "unanswered", None
    status = held(answer["status"])
    if status == 404:
        return None, "not_found", 404
    if status != 200:
        return None, "unanswered", status
    body = answer["body"]
    if not isinstance(body, dict):
        return None, "unanswered", None
    size = body.get("size")
    if body.get("type") != "file" or body.get("path") != path or type(size) is not int or size < 0:
        return None, "not_found", None
    if size > LARGEST:
        return None, "too_large", None
    content = body.get("content")
    if body.get("encoding") != "base64" or not isinstance(content, str):
        return None, "unanswered", None
    try:
        data = base64.b64decode(content.replace("\n", ""), validate=True)
    except ValueError:      # binascii.Error, what bad base64 raises, is one
        return None, "unanswered", None
    if len(data) != size:
        return None, "unanswered", None
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        return None, "hash_differs", None
    return data, None, None



def beside(transport, owner: str, name: str, role: str, ident: str, kind: str, sha256) -> tuple:
    """`(bytes, None, None)` for the `head` or `tree` beside the case `ident`, hashing to its pin `sha256`; else
    `(None, code, status)` as `case` gives. The pin stands for a raw answer's missing size, path and type."""
    if not (isinstance(kind, str) and kind in KEPT and isinstance(ident, str) and PART.fullmatch(ident) and isinstance(role, str)
            and PART.fullmatch(role) and isinstance(sha256, str) and SHA256.fullmatch(sha256)):
        return None, "not_this_set", None
    if not home(owner, name):       # nothing is asked of another home
        return None, "unanswered", None
    suffix, most = KEPT[kind]
    path = "/repos/%s/%s/contents/%s/%s%s" % (owner, name, role, ident, suffix)
    try:
        answer = transport.send(request("GET", path, RAW))
    except RedirectRefused as moved:
        return None, "unanswered", held(moved.status)
    except Unanswered:
        return None, "unanswered", None
    got = held(answer["status"])
    if got == 404:
        return None, "not_found", got
    if got != 200:
        return None, "unanswered", got
    if not isinstance(answer["body"], str):       # typed as JSON and parsed: the file's bytes are gone
        return None, "unanswered", None
    data = raw(answer["body"])
    if len(data) > most:
        return None, "too_large", None
    if hashlib.sha256(data).hexdigest() != sha256:
        return None, "hash_differs", None
    return data, None, None
