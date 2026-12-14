"""Each case's head, kept beside the case in the held-out home (issue 611). Run by the Maintainer in his checkout of
the home, never in a session.

    GH_TOKEN="$(gh auth token)" python3 -m tools.heads_into_home <the home's checkout> <role folder>

For each case `<role folder>/<id>.json` it reads the case's `head`, by GETs alone: the commit's tarball with no
credential (decision 0138), so a public repo's alone, then its whole tree (decision 0142) with the token. It holds the
tarball to the tree as the bytes written say it, then writes `<id>.tar.gz` and `<id>.tree.json` beside the case. No
case is written. A case whose head is not kept has neither file beside it after.

It prints counts and hashes, never a byte of a case: the heads kept and, by a code, those not, then each kept
head's case id with its two sha256. It exits 0 only when every head was kept."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import sys
import tempfile

LISTED = 8 * 1024 * 1024        # bytes a tree's file may be: GitHub cuts a tree short past 7 MB
USAGE = "usage: GH_TOKEN=... python3 -m tools.heads_into_home <the home's checkout> <role folder>\n"


class Stored:
    """A transport that answers 200 with the body it holds: a tree as the home will keep it, for `head.tree` to read."""

    def __init__(self, body):
        self._body = body

    def send(self, req: dict) -> dict:
        return {"status": 200, "headers": {}, "body": self._body}


def put(at: int, files: dict) -> None:
    """Write each of `files`, `{name: bytes}`, in the folder `at` holds: whole into a new file, then moved over its
    name, so a link there is replaced, never written through. A failure may leave some moved."""
    staged = {}
    try:
        for name, data in files.items():
            staged[name] = ".heads-into-home-" + name
            with contextlib.suppress(FileNotFoundError):
                os.unlink(staged[name], dir_fd=at)
            fd = os.open(staged[name], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=at)
            with os.fdopen(fd, "wb") as out:
                out.write(data)
        for name in list(staged):
            os.replace(staged[name], name, src_dir_fd=at, dst_dir_fd=at)
            del staged[name]
    finally:
        for temporary in staged.values():
            with contextlib.suppress(OSError):
                os.unlink(temporary, dir_fd=at)


def clear(at: int, ident: str) -> None:
    """Remove what the folder `at` holds beside the case `ident`: a head an earlier run kept is not this case's now."""
    for name in ("%s.tar.gz" % ident, "%s.tree.json" % ident):
        with contextlib.suppress(OSError):
            os.unlink(name, dir_fd=at)


def read(at: int, name: str, largest: int):
    """The bytes of the case `name` in the folder `at` holds, or None for a link, for what is not read as a file, or
    for more than `largest` bytes."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=at)
    except OSError:
        return None
    try:
        data = b""
        while len(data) <= largest:
            more = os.read(fd, largest + 1 - len(data))
            if not more:
                return data
            data += more
        return None
    except OSError:
        return None
    finally:
        os.close(fd)


def kept(data, transport, heads, ident: str):
    """`({name: bytes}, None)`, the tarball and tree to write beside the case `ident`; or `(None, code)`: `not_a_case`
    for bytes that are no such case, `head_unreadable` for a head not read, not its tree's, or past a bound."""
    from adapters import github
    from harness import head
    try:
        case = json.loads(data)
        repo, sha = case["facts"]["item"]["repo"], case["head"]
    except (ValueError, TypeError, KeyError, RecursionError):
        return None, "not_a_case"
    if case.get("id") != ident or not isinstance(sha, str) or not github.TREE.fullmatch(head.tree_path(repo, sha)):
        return None, "not_a_case"
    try:
        # With no credential first: the token then reads a public commit's tree alone, so no case can name a private
        # repo for it to copy into the home.
        tar = head.fetch(heads, repo, sha)
        answer = transport.send(github.request("GET", head.tree_path(repo, sha)))
        if answer.get("status") != 200:
            raise head.Refused("the commit's tree was not answered")
        # The tree is held as the bytes written say it, so what the eval job reads from the home is what was checked.
        listed = (json.dumps(answer.get("body"), separators=(",", ":")) + "\n").encode("utf-8")
        if len(tar) > github.TARRED or len(listed) > LISTED:
            raise head.Refused("the head is past what the eval job reads")
        tree = head.tree(Stored(json.loads(listed)), repo, sha)
        with tempfile.TemporaryDirectory() as scratch:
            into = os.path.join(os.path.realpath(scratch), ident)
            head.unpack(tar, sha, into)
            head.held(into, tree)
    except (head.Refused, github.Unanswered, OSError):
        return None, "head_unreadable"
    return {"%s.tar.gz" % ident: tar, "%s.tree.json" % ident: listed}, None


def main(argv: list, env=None, transport=None, heads=None, out=None) -> int:
    from adapters import github, heldout
    from harness import head
    env, out = os.environ if env is None else env, sys.stdout if out is None else out
    # The role folder is held open, through no link, and read and written through that descriptor alone.
    at = None
    if len(argv) == 2 and heldout.PART.fullmatch(argv[1]):
        with contextlib.suppress(OSError):
            at = os.open(os.path.join(argv[0], argv[1]), head.FOLDER)  # NOSONAR: his own command opens what he names
    if at is None:
        out.write(USAGE)
        return 2
    try:
        if transport is None:
            from harness.eval.fetch import ReadOnly
            try:
                transport, heads = ReadOnly(github.Live(env.get("GH_TOKEN"))), github.Live.anonymous()
            except github.Unanswered:
                out.write("no token: give one, of one word, as GH_TOKEN\n")
                return 2
        said, lines = {"kept": 0}, []
        for name in sorted(n for n in os.listdir(at) if n.endswith(".json") and not n.endswith(".tree.json")):
            ident = name[:-len(".json")]
            if not heldout.PART.fullmatch(ident):
                said["not_a_case"] = said.get("not_a_case", 0) + 1
                continue
            try:
                data = read(at, name, heldout.LARGEST)
                files, code = kept(data, transport, heads, ident) if data is not None else (None, "not_a_case")
                if files is not None:
                    put(at, files)
            except Exception:       # by its code alone: no message, which could quote a case
                files, code = None, "not_written"
            said[code or "kept"] = said.get(code or "kept", 0) + 1
            if files is None:
                clear(at, ident)
                continue
            lines.append({"id": ident, "head_sha256": hashlib.sha256(files["%s.tar.gz" % ident]).hexdigest(),
                          "tree_sha256": hashlib.sha256(files["%s.tree.json" % ident]).hexdigest()})
    finally:
        os.close(at)
    out.write("kept %d of %d heads%s\n" % (said["kept"], sum(said.values()), "".join(
        "; %s %d" % (code, n) for code, n in sorted(said.items()) if code != "kept")))
    for line in lines:
        out.write(json.dumps(line) + "\n")
    # A folder with no case is not a success: it is likely the wrong folder.
    return 0 if said["kept"] and said["kept"] == sum(said.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
