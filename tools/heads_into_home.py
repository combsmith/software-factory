"""Each case's head, kept beside the case in the held-out home (issue 611). Run at the Maintainer's terminal, in his
checkout of the home, never in a session: a session never sees a case.

    GH_TOKEN="$(gh auth token)" python3 -m tools.heads_into_home <the home's checkout> <role folder>

For each case `<role folder>/<id>.json` it reads the case's `head`, by GETs alone: the commit's tarball (decision 0138)
and its whole tree (decision 0142). It holds the tarball to the tree as the bytes it will write say it, then writes
`<id>.tar.gz` and `<id>.tree.json` beside the case. A case is never written, so its manifest still names its bytes.

It prints counts and hashes alone, never a byte of a case: the heads kept and, by a code, those not, then each kept
head's case id with its tarball's and its tree's sha256. It exits 0 only when every head was kept."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import pathlib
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


def put(folder: pathlib.Path, files: dict) -> None:
    """Write each of `files`, `{name: bytes}`, in `folder`: whole into a new file, then moved over its name, so a link
    there is replaced, never written through. A name that is a folder refuses them all."""
    for name in files:
        target = str(folder / name)
        if os.path.lexists(target) and not (os.path.islink(target) or os.path.isfile(target)):
            raise OSError("not a file")
    staged = {}
    try:
        for name, data in files.items():
            fd, staged[name] = tempfile.mkstemp(dir=str(folder), prefix=".heads-into-home-")
            with os.fdopen(fd, "wb") as out:
                out.write(data)
        for name in list(staged):
            os.replace(staged[name], str(folder / name))
            del staged[name]
    finally:
        for temporary in staged.values():
            with contextlib.suppress(OSError):
                os.unlink(temporary)


def read(path: pathlib.Path):
    """The bytes of the case at `path`, or None for one that is a link or cannot be read as a file."""
    try:
        fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        with os.fdopen(fd, "rb") as f:
            return f.read()
    except OSError:
        return None


def kept(data, transport, ident: str):
    """`({name: bytes}, None)`, the tarball and tree to write beside the case `ident`; or `(None, code)`: `not_a_case`
    for bytes that are no such case, `head_unreadable` for a head not read, not its tree's, or past a bound."""
    from adapters import github
    from harness import head
    try:
        case = json.loads(data)
        repo, sha = case["facts"]["item"]["repo"], case["head"]
    except (ValueError, TypeError, KeyError, RecursionError):
        return None, "not_a_case"
    if case.get("id") != ident or not isinstance(sha, str) or not isinstance(repo, str) \
            or not github.TREE.fullmatch(head.tree_path(repo, sha)):
        return None, "not_a_case"
    try:
        tar = head.fetch(transport, repo, sha)
        answer = transport.send(github.request("GET", head.tree_path(repo, sha)))
        if answer.get("status") != 200:
            raise head.Refused("the commit's tree was not answered")
        # The tree is held as the bytes written say it, so what the eval job reads from the home is what was checked.
        listed = (json.dumps(answer.get("body"), separators=(",", ":")) + "\n").encode("utf-8")
        tree = head.tree(Stored(json.loads(listed)), repo, sha)
        with tempfile.TemporaryDirectory() as scratch:
            into = os.path.join(os.path.realpath(scratch), ident)
            head.unpack(tar, sha, into)
            head.held(into, tree)
    except (head.Refused, github.Unanswered, OSError):
        return None, "head_unreadable"
    if len(tar) > github.TARRED or len(listed) > LISTED:
        return None, "head_unreadable"
    return {"%s.tar.gz" % ident: tar, "%s.tree.json" % ident: listed}, None


def main(argv: list, env=None, transport=None, out=None) -> int:
    from adapters import github, heldout
    env, out = os.environ if env is None else env, sys.stdout if out is None else out
    if len(argv) != 2 or not heldout.PART.fullmatch(argv[1]) or not (pathlib.Path(argv[0]) / argv[1]).is_dir() \
            or (pathlib.Path(argv[0]) / argv[1]).is_symlink():
        out.write(USAGE)
        return 2
    folder = pathlib.Path(argv[0]) / argv[1]
    if transport is None:
        from harness.eval.fetch import ReadOnly
        try:
            transport = ReadOnly(github.Live(env.get("GH_TOKEN")))
        except github.Unanswered:
            out.write("no token: give one, of one word, as GH_TOKEN\n")
            return 2
    said, lines = {"kept": 0}, []
    for path in sorted(p for p in folder.iterdir() if p.name.endswith(".json") and not p.name.endswith(".tree.json")):
        ident = path.name[:-len(".json")]
        data = read(path) if heldout.PART.fullmatch(ident) else None
        try:
            files, code = kept(data, transport, ident) if data is not None else (None, "not_a_case")
            if files is not None:
                put(folder, files)
        except Exception:       # by its code alone: no message, which could quote a case
            files, code = None, "not_written"
        said[code or "kept"] = said.get(code or "kept", 0) + 1
        if files is not None:
            lines.append({"id": ident, "head_sha256": hashlib.sha256(files["%s.tar.gz" % ident]).hexdigest(),
                          "tree_sha256": hashlib.sha256(files["%s.tree.json" % ident]).hexdigest()})
    out.write("kept %d of %d heads%s\n" % (said["kept"], sum(said.values()), "".join(
        "; %s %d" % (code, n) for code, n in sorted(said.items()) if code != "kept")))
    for line in lines:
        out.write(json.dumps(line) + "\n")
    return 0 if said["kept"] == sum(said.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
