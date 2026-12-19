"""The facts of a pull request that its own reads give: what it is, who opened it and pushed it last, what it changes,
and whether each read was whole. Each function takes the transport and returns the part of `facts/1` it reads; the one
snapshot that puts the parts together, with reviews, threads and checks, is `adapters/facts.py` (#191, ruling 4). It
reads the pull request first and calls `same_head` last, so that every part is of the head the first read named.

Nothing here decides. A read that cannot be taken whole says so in its `complete` flag, and a fact that cannot be read
is null where `facts/1` allows it, or refused, never a guess (L-53, I-13). Text from GitHub reaches no part but the
title, which is handed beside the facts and never in them (decision 0039).
"""
from __future__ import annotations

import hashlib
import re
import urllib.parse

from adapters.github import DIFF, Answered, Unanswered, raw, request
from harness import task

COMPARED = 300      # the files a compare lists at most, as GitHub documents it, unverified; more is read short
# What GitHub says of a file. A rename and a copy carry the name the file had; no other status does.
STATUSES = {"added", "removed", "modified", "renamed", "copied", "changed", "unchanged"}
MOVED = {"renamed", "copied"}
SHA = re.compile(r"^[0-9a-f]{40}$")
HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")
# A file's index line, its two blob ids, each at most 64 characters, and the mode it kept, if any. GitHub gives the two
# ids of one compare 8 characters long at one read and 9 at the next (2026-11-19), so each is cut to the least
# GitHub gives, 7.
INDEX = re.compile(r"^(index [0-9a-f]{7})[0-9a-f]{0,57}(\.\.[0-9a-f]{7})[0-9a-f]{0,57}((?: [0-7]{6})?)$", re.MULTILINE)
# Where a file's part of a diff begins, and where its header ends at its first hunk. No line of a hunk begins with
# either: each begins ` `, `+`, `-` or `\`.
FILE = re.compile(r"^diff --git ", re.MULTILINE)
FIRST_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@", re.MULTILINE)
# All an empty file's part of a diff says: its header, whether it was added or deleted, and its index line, which names
# no blob, all zeros, and the empty blob's id, by SHA-1 or SHA-256, which git works out and no one can choose; git gives
# no other blob an abbreviation of that id while the empty blob is in the repo.
EMPTY_FILE = re.compile(r"diff --git [^\n]*\n(new|deleted) file mode [0-7]{6}\n"
                        r"index ([0-9a-f]{7,64})\.\.([0-9a-f]{7,64})\n\Z")
EMPTY = ("e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
         "473a0f4c3be8a93681a267e3b1e9a7dcda1185436fe141f7749120a303721813")
# A binary file's part of a diff, ending as git ends it: its index line, then the line that says the files differ. Its
# head's blob id, which GitHub abbreviates to 8 characters at one read and 9 at the next, is made whole from the
# compare's files, so its content is one at every read and no blob ground to share a prefix passes for it (issue 1016).
BINARY_FILE = re.compile(r"^index ([0-9a-f]{7,64})\.\.([0-9a-f]{7,64})((?: [0-7]{6})?)\nBinary files ([^\n]*) differ\n?\Z",
                         re.MULTILINE)
# A deleted file's mode line. Only a part that says it, and whose binary line names /dev/null after, is a deletion: a
# blob ground to as many leading zeros as GitHub abbreviates is all zeros too (the security read of issue 1016).
DELETED = re.compile(r"^deleted file mode [0-7]{6}$", re.MULTILINE)
BLOB = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
# The account type each class needs: the Factory's Apps and a dependency bot are Bots, the Maintainer a person.
KINDS = {"agent": "Bot", "maintainer": "User", "dependency": "Bot"}


def _ok(answer: dict, what: str):
    if answer["status"] != 200:
        raise Unanswered("%s answered %d" % (what, answer["status"]))
    return answer["body"]


def _ref(name: str) -> str:
    """A branch's name as a part of a path or a query: `#`, `%`, `&`, `+` and a space mean only themselves."""
    if not isinstance(name, str) or not name:
        raise Unanswered("a branch's name cannot be read")
    return urllib.parse.quote(name, safe="/")


def read(transport, repo: str, number: int) -> dict:
    """The pull request as GitHub's REST API gives it, read once; every part below is taken from this one read."""
    body = _ok(transport.send(request("GET", "/repos/%s/pulls/%d" % (repo, number))), "the pull request")
    if not isinstance(body, dict) or body.get("number") != number:
        raise Unanswered("the pull request's read is not pull request %d" % number)
    if not SHA.match(str((body.get("head") or {}).get("sha", ""))):
        raise Unanswered("the pull request's head commit cannot be read")
    return body


def same_head(transport, pull: dict) -> bool:
    """Whether the pull request is still at the head commit and on the base the first read named, read once more after
    every other part: a push, or a retarget that keeps the head, in between makes the parts of two pull requests, and
    the snapshot is then refused and read again."""
    return _same(read(transport, pull["base"]["repo"]["full_name"], pull["number"]), pull)


def _same(again: dict, pull: dict) -> bool:
    base, was = again.get("base") or {}, pull["base"]
    return (again["head"]["sha"] == pull["head"]["sha"] and base.get("ref") == was.get("ref")
            and (base.get("repo") or {}).get("id") == (was.get("repo") or {}).get("id"))


def unchanged(transport, pull: dict) -> bool:
    """`same_head`, and nothing else on the pull request changed while its parts were read: GitHub is taken to move
    its `updated_at` on a label, a review or a change of state, which no trial has asked yet. A move of the base does
    not move it: for a second or so after one, a read gives the merge state of before it, then none, then the answer
    against the new base, each under the same `updated_at` (trials/P-40.at-once.json). So a merge state the first read
    gave, true or false, is one the last read must give too (decision 0214). A first read that gave none is kept: its
    facts say so. So a snapshot is never of a pull request seen to change between its first read and its last; one
    that did is read again at the next pass."""
    again = read(transport, pull["base"]["repo"]["full_name"], pull["number"])
    if not (isinstance(pull.get("updated_at"), str) and isinstance(again.get("updated_at"), str)):
        # A time that cannot be read is no move: the read GitHub did not answer, not one that earns a pass's grace (#658).
        raise Unanswered("the pull request's updated_at cannot be read")
    first = pull.get("mergeable")
    if (first is True or first is False) and again.get("mergeable") is not first:
        return False
    return _same(again, pull) and again["updated_at"] == pull["updated_at"]


def _account(actor) -> tuple:
    if not isinstance(actor, dict) or not actor.get("login") or actor.get("type") not in ("User", "Bot"):
        return None, None, None
    if not isinstance(actor.get("id"), int) or isinstance(actor.get("id"), bool):
        return None, None, None
    return actor["login"], actor["id"], actor["type"]


def own(pull: dict, identities: dict) -> tuple:
    """`item`, `state`, `is_draft`, `author`, `class` and `mergeable`, and the title beside them.

    The class is worked out from the author and from where the head is, never from a name's spelling: a head in another
    repo is `outside`; an author is `agent`, `maintainer` or `dependency` only as the account the caller's `identities`
    names for it, by its id, which a rename keeps, and its account type, a Bot for an App and a User for the
    Maintainer; anyone else is `outside`, which asks for a person's admission and so fails closed (decisions 0005,
    0026)."""
    login, ident, kind = _account(pull.get("user"))
    head, base = pull.get("head") or {}, pull.get("base") or {}
    head_repo, base_repo = (head.get("repo") or {}), (base.get("repo") or {})
    if login is None or not base_repo.get("full_name") or not isinstance(base_repo.get("id"), int):
        raise Unanswered("the pull request's author or base cannot be read")
    if head_repo.get("id") != base_repo["id"]:
        klass = "outside"
    else:
        klass = next((name for name, need in KINDS.items()
                      if kind == need and (ident, kind) in identities.get(name, ())), "outside")
    state = "merged" if pull.get("merged_at") else pull.get("state")
    if state not in ("open", "closed", "merged") or not isinstance(pull.get("draft"), bool):
        raise Unanswered("the pull request's state cannot be read")
    mergeable = pull.get("mergeable") if pull.get("mergeable") in (True, False) else None
    part = {"item": {"repo": base_repo["full_name"], "type": "pull_request", "number": pull["number"]},
            "state": state, "is_draft": pull["draft"], "author": login, "class": klass, "mergeable": mergeable}
    return part, pull.get("title")


def base(transport, pull: dict) -> dict:
    """The base branch as the pass reads it: whether it is protected, and its head commit, which a review's content is
    compared against, never the pull request's `base.sha`, which moves only when the head is pushed (P-29)."""
    branch = pull["base"]
    path = "/repos/%s/branches/%s" % (branch["repo"]["full_name"], _ref(branch.get("ref")))
    body = _ok(transport.send(request("GET", path)), "the base branch")
    if not isinstance(body, dict) or not isinstance(body.get("protected"), bool):
        raise Unanswered("the base branch's protection cannot be read")
    head = (body.get("commit") or {}).get("sha") if isinstance(body.get("commit"), dict) else None
    if not SHA.match(str(head)):
        raise Unanswered("the base branch's head commit cannot be read")
    return {"protected": body["protected"], "head": head}


def targets_protected(transport, pull: dict) -> bool:
    """Whether the base branch is a protected one, from the branch itself as the pass reads it."""
    return base(transport, pull)["protected"]


def last_pusher(transport, pull: dict):
    """The account that pushed the head, as GitHub records the push: the newest entry of the head branch's activity,
    its actor when its `after` is the head commit, a person's push and an App's alike, and null otherwise, which the
    Kernel reads as unreadable; an older entry is never read (decision 0026). A head in another repo is null: no
    Factory App reads a fork's activity until a trial grounds it. Never a commit's author or committer."""
    return last_push(transport, pull)[0]


def last_push(transport, pull: dict) -> tuple:
    """`(last pusher, when)`: the newest activity entry's actor and time when its `after` is the head, else
    `(None, None)`: one read for both, so the time is the push's own."""
    head = pull["head"]
    if (head.get("repo") or {}).get("id") != pull["base"]["repo"].get("id"):
        return None, None
    path = "/repos/%s/activity?ref=refs/heads/%s&per_page=10" % (head["repo"]["full_name"], _ref(head.get("ref")))
    entries = _ok(transport.send(request("GET", path)), "the head branch's activity")
    if not isinstance(entries, list) or not entries or not isinstance(entries[0], dict):
        return None, None
    newest = entries[0]
    login, _, _ = _account(newest.get("actor"))
    if newest.get("after") != head.get("sha") or login is None:
        return None, None
    return login, _iso(newest.get("timestamp"))


def _iso(value):
    """An activity entry's timestamp, which GitHub gives with a Z, or None where it cannot be read."""
    return value if isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])T([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]Z", value) else None


def _counts(text: str):
    """Files, added and deleted lines, read from each hunk by its own header's counts, so that a line of content that
    begins `+++ ` or `--- ` is counted as the line it is. None where a hunk runs short or a line is neither."""
    files = added = deleted = 0
    old = new = 0
    for line in text.split("\n"):
        if old or new:
            if line.startswith("\\"):
                continue
            mark = line[:1]
            if mark == " ":
                old, new = old - 1, new - 1
            elif mark == "-":
                old, deleted = old - 1, deleted + 1
            elif mark == "+":
                new, added = new - 1, added + 1
            else:
                return None
            if old < 0 or new < 0:
                return None
            continue
        if line.startswith("diff --git "):
            files += 1
            continue
        hunk = HUNK.match(line)
        if hunk:
            old = int(hunk.group(1)) if hunk.group(1) is not None else 1
            new = int(hunk.group(2)) if hunk.group(2) is not None else 1
    if old or new:
        return None
    return files, added, deleted


def canonical(text: str, blobs=()) -> str:
    """A diff as GitHub sent it, but for each file's index line, in its header before its first hunk, whose blob ids are
    cut to their first 7 characters: the one form every reader hashes and hands on, `diff`, `change` and a review's
    content (`adapters/timeline.py`), so that the content id is the same at each read of one compare (decision 0064).

    Only a file whose hunks tell its content is cut, or an empty one, whose part says nothing else. Any other file's
    index line, a binary file's among them, is kept as GitHub sent it: it is all that tells that file's content, and
    git never gives two blobs one abbreviation, so cut it would let a blob made to share another's first 7 characters
    pass as the content approved. An id shorter than 7, or longer than 64, is left as it is.

    A binary file's part that ends as git ends it, its index line and then `Binary files ... differ`, is cut too where
    `blobs`, the compare's files each by the path it had, its path and its full blob id, holds exactly one id, of a
    row whose paths are the part's own header, word for word, that its head's id begins, the whole of GitHub's
    abbreviation: that id is
    written whole, and its base's cut to 7, as the result is the head's blob whatever the base held, and the base's is
    of the base branch's history, which no author writes. A deleted binary file, whose part says so by its mode line
    and by /dev/null, and whose head is no blob, all zeros, has both cut. Any other binary file keeps its index line as
    GitHub sent it (issue 1016)."""
    starts = [found.start() for found in FILE.finditer(text)]
    parts = [text[:starts[0]] if starts else text]
    for start, end in zip(starts, starts[1:] + [len(text)]):
        part = text[start:end]
        hunk = FIRST_HUNK.search(part)
        header, hunks = (part[:hunk.start()], part[hunk.start():]) if hunk else (part, "")
        if hunk or _empty(part):
            header = INDEX.sub(r"\1\2\3", header)
        else:
            header = _binary(header, blobs)
        parts.append(header + hunks)
    return "".join(parts)


def _binary(part: str, blobs) -> str:
    """A binary file's part, its head's blob id written whole from `blobs` and its base's cut to 7, as `canonical` says;
    or the part as it was."""
    found = BINARY_FILE.search(part)
    if not found:
        return part
    base, head, mode, files = found.groups()
    if set(head) == {"0"} and DELETED.search(part) and files.endswith(" and /dev/null"):
        whole = head[:7]
    else:
        first = part.split("\n", 1)[0]
        named = {blob for before, name, blob in blobs
                 if blob.startswith(head) and first == "diff --git a/%s b/%s" % (before, name)}
        if len(named) != 1:
            return part
        whole = named.pop()
    return part[:found.start()] + "index %s..%s%s" % (base[:7], whole, mode) + part[found.end(3):]


def blobs(transport, path: str, text: str, strict: bool = False) -> tuple:
    """Each file the compare at `path` lists, by the path it had, its path and its head's full blob id, read only
    where `text`, that compare's diff, holds a binary file's part: what `canonical` writes such a file's index line from (issue 1016). A compare
    whose files cannot be read gives none, or with `strict` raises, and a binary file's index line is then kept as GitHub sent it, a content
    that may move, never one taken for another."""
    starts = [found.start() for found in FILE.finditer(text)]
    if not any(BINARY_FILE.search(text[start:end]) for start, end in zip(starts, starts[1:] + [len(text)])):
        return ()
    try:
        answer = transport.send(request("GET", path))
    except Unanswered:
        if strict:
            raise
        return ()
    rows = answer["body"].get("files") if answer["status"] == 200 and isinstance(answer["body"], dict) else None
    if not isinstance(rows, list) or strict and not all(isinstance(row, dict) and isinstance(row.get("filename"), str)
                                                         for row in rows):
        if strict:
            raise Unanswered("the compare's files cannot be read")
        return ()
    return named((row["previous_filename"] if isinstance(row.get("previous_filename"), str) else row["filename"],
                  row["filename"], row.get("sha")) for row in rows if isinstance(row, dict)
                 and isinstance(row.get("filename"), str))


def named(rows) -> tuple:
    """Of `(path it had, path, sha)` rows, those whose sha is a blob's whole id and not all zeros: `blobs`' rows."""
    return tuple((before, name, sha) for before, name, sha in rows
                 if isinstance(sha, str) and BLOB.fullmatch(sha)
                 and set(sha) != {"0"})


def _empty(part: str) -> bool:
    """Whether a file's part of a diff is all an added or a deleted empty file's says, its index line naming no blob
    and the empty blob, in that order for an added file and the other for a deleted one, as GitHub abbreviated them."""
    found = EMPTY_FILE.match(part)
    if not found:
        return False
    none, blob = found.group(2, 3) if found.group(1) == "new" else found.group(3, 2)
    return set(none) == {"0"} and any(known.startswith(blob) for known in EMPTY)


def _compare(pull: dict, base_head: str) -> str:
    """The compare of the base branch's head with the pull request's head commit, as its first read gave it: the one
    read the diff and the files are taken from, so both are of that commit, whatever is pushed while the snapshot is
    read (issue 284's ruling)."""
    head = str(pull["head"].get("sha", ""))
    if not SHA.match(head):
        raise Unanswered("the pull request's head commit cannot be read")
    if not SHA.match(str(base_head)):
        raise Unanswered("the base branch's head commit cannot be read")
    return "/repos/%s/compare/%s...%s" % (pull["base"]["repo"]["full_name"], base_head, head)


def diff(transport, pull: dict, base_head: str, strict: bool = False, rows=None) -> dict:
    """`diff`, `content_id` and `complete.diff`, from the diff of the head commit against its merge base with the base
    branch's head, `GET /repos/{repo}/compare/{base_head}...{head}`, pinned to the head of the pull request's first read
    (issue 284). P-29 shows those bytes equal the pull request's own diff (`trials/P-29.base.json`), so the content id is
    the one `adapters/timeline.py` gives a review's commit.

    The diff is checked against the counts of the same pull request's read, its files, added and deleted lines: a
    difference is a short read, `complete.diff` false. The content id is the sha256 of the bytes GitHub sent, each
    index line's ids cut to 7 characters (`canonical`), and `characters` their length as a Task carries them, numbered
    and escaped as JSON, so the Kernel holds what no Task can carry whole (issue 327); bytes that are no UTF-8 have none, as no Task carries them. A 406
    `too_large` is GitHub's whole answer that it will not serve the diff: `truncated`, read whole, which holds the pull
    request as too large; its `content_id` is the head commit's, so no push is read as unchanged (decision 0002). P-29 grounds it for a pull request's diff; compare's is
    unverified. A 404, a head no longer there, refuses the snapshot; `strict` raises it as `Answered` and gives
    `uncut` (decision 2013). Any other 406 is refused. No read is built from `patch`."""
    files, added, deleted = pull.get("changed_files"), pull.get("additions"), pull.get("deletions")
    if not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in (files, added, deleted)):
        raise Unanswered("the pull request's counts cannot be read")
    path = _compare(pull, base_head)
    head = str(pull["head"]["sha"])
    answer = transport.send(request("GET", path, accept=DIFF))
    if strict and answer["status"] == 404:
        raise Answered(404, "the diff")
    size = {"files": files, "lines": added + deleted}
    if answer["status"] == 406:
        errors = (answer["body"] or {}).get("errors") if isinstance(answer["body"], dict) else None
        if not any(isinstance(e, dict) and e.get("code") == "too_large" for e in errors or ()):
            raise Unanswered("the diff answered 406, but not too_large")
        return {"diff": dict(size, truncated=True), "content_id": "sha256:" + hashlib.sha256(head.encode()).hexdigest(),
                "complete": True}
    text = _ok(answer, "the diff")
    if not isinstance(text, str):
        raise Unanswered("the diff is not text")
    # `rows`, where given, are `blobs`' rows of a compare the caller read; no compare is read for them (issue 2195).
    text = canonical(text, blobs(transport, path, text, strict) if rows is None else named(rows))
    whole = _counts(text) == (files, added, deleted)
    uncut = {"uncut": _uncut(text)} if strict else {}
    # Counted as harness/task.py counts the Task's diff, numbered (decision 0137) and escaped as JSON, so the Kernel's
    # bound and the Harness's are one (issue 327). Bytes that are no UTF-8 are no Task at all: their length is not
    # given, and the Kernel holds them.
    try:
        raw(text).decode("utf-8")
        counted = {"characters": task.carried(task.numbered(text))}
    except UnicodeDecodeError:
        counted = {}
    return {"diff": dict(size, truncated=False, **counted),
            "content_id": "sha256:" + hashlib.sha256(raw(text)).hexdigest(), "complete": whole, **uncut}


def _uncut(text: str) -> bool:
    """Whether a canonical diff keeps a binary file's head blob id abbreviated, but a deletion's, as `_binary` tells
    one: a file no row of `blobs` named. A strict `diff` gives it (decision 2013)."""
    starts = [found.start() for found in FILE.finditer(text)]
    for start, end in zip(starts, starts[1:] + [len(text)]):
        piece = text[start:end]
        found = BINARY_FILE.search(piece)
        if not found or len(found.group(2)) in (40, 64):
            continue
        if not (set(found.group(2)) == {"0"} and DELETED.search(piece) and found.group(4).endswith(" and /dev/null")):
            return True
    return False


def change(transport, pull: dict, base_head: str) -> bytes:
    """The bytes of the diff `diff` reads, by the same compare pinned to the head of the pull request's read, as GitHub
    sent them but for the index lines `diff` cuts, so that their sha256 is the content id; refused for a diff GitHub
    would not serve, or one that is not text. A Run is given these bytes, and only once they hash to the content its Decision admitted (`harness/task.py`)."""
    path = _compare(pull, base_head)
    answer = transport.send(request("GET", path, accept=DIFF))
    text = _ok(answer, "the diff")
    if not isinstance(text, str) or not text:
        raise Unanswered("the diff is not text")
    return raw(canonical(text, blobs(transport, path, text)))


def changed_paths(transport, pull: dict, base_head: str) -> dict:
    """`changed_paths` and `complete.changed_paths`: every file the head commit changes against its merge base, from the
    same compare as the diff, pinned to the head of the pull request's first read (issue 284), each by its path and,
    for a rename or a copy, the path it had before. Whole only when the list holds exactly as many files as the pull
    request's count, each once. A compare lists at most COMPARED files, as GitHub documents it (no trial records it), so
    a change of more is read short by its count alone, with nothing asked, and the Kernel defers it for the Maintainer:
    no answer GitHub gives for such a change can refuse the snapshot (issue 284's ruling; the pull request's own list
    gave 3,000, P-29)."""
    want = pull.get("changed_files")
    if not isinstance(want, int) or isinstance(want, bool) or want < 0:
        raise Unanswered("the pull request's count of files cannot be read")
    if want > COMPARED:
        return {"changed_paths": [], "complete": False}
    path = _compare(pull, base_head)
    compared = _ok(transport.send(request("GET", path)), "the compare")
    rows = compared.get("files") if isinstance(compared, dict) else None
    if not isinstance(rows, list):
        raise Unanswered("the compare's files are not a list")
    paths = []
    for row in rows:
        name = row.get("filename") if isinstance(row, dict) else None
        if not isinstance(name, str) or not name:
            return {"changed_paths": paths, "complete": False}
        status = row.get("status")
        moved = status in MOVED
        before = row.get("previous_filename") if moved else None
        # A status GitHub does not give, a move without its old name, or an old name on anything but a move, is a
        # row that cannot be read: the list is short, never read as an ordinary change.
        if status not in STATUSES or (moved and not (isinstance(before, str) and before)) \
                or (not moved and row.get("previous_filename") is not None):
            return {"changed_paths": paths, "complete": False}
        paths.append({"path": name, "previous": before})
    names = [p["path"] for p in paths]
    whole = len(paths) == want and len(set(names)) == len(names)
    return {"changed_paths": paths, "complete": whole}
