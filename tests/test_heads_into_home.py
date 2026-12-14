"""The Maintainer's tool that keeps each case's head beside it in the held-out home (issue 611, tools/heads_into_home.py).
Every case here is a stand-in written by the test: no test reads the home."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

from adapters import github
from harness import eval as job
from harness import head
from tests import support
from tools import heads_into_home as tool

# Loaded here, so that nothing its import says is read as the tool's own word; and the eval job keeps its `fetch`,
# which the module's import would rename.
FETCH = job.fetch
import harness.eval.fetch  # noqa: E402
job.fetch = FETCH

REPO = "combsmith/software-factory"
ONE, TWO, THREE, FOUR, FIVE = ("%d" % n * 40 for n in (1, 2, 3, 4, 5))
README = b"# a repo\n"


def listed(sha: str) -> dict:
    """The tree GitHub answers for the commit `support.tarball(sha)` is of: its one file, by its git blob hash."""
    blob = hashlib.sha1(b"blob %d\0" % len(README) + README).hexdigest()
    return {"sha": "e" * 40, "truncated": False,
            "tree": [{"path": "README.md", "mode": "100644", "type": "blob", "sha": blob, "size": len(README)}]}


def stored(sha: str) -> bytes:
    return (json.dumps(listed(sha), separators=(",", ":")) + "\n").encode()


def case(ident: str, sha=ONE, repo=REPO) -> bytes:
    return (json.dumps({"id": ident, "facts": {"item": {"repo": repo}}, "diff": "a diff no line prints", "head": sha},
                       indent=2) + "\n").encode()


class GitHub:
    """The cases' repo, asked with the token or with none. Commit 2..2's tree lists a file its tarball lacks; 4..4's
    tarball is answered 404, as a private repo's is with no credential; 5..5's tree is answered 404."""

    def __init__(self, asked=None, by="token"):
        self.asked, self.by = [] if asked is None else asked, by

    def send(self, req: dict) -> dict:
        self.asked.append((self.by, req["method"], req["path"]))
        tarred, tree = github.TARBALL.fullmatch(req["path"]), github.TREE.fullmatch(req["path"])
        if tarred:
            return {"status": 404 if tarred.group(3) == FOUR else 200, "headers": {},
                    "body": support.tarball(tarred.group(3)).decode("utf-8", errors="surrogateescape")}
        body = listed(tree.group(3))
        if tree.group(3) == TWO:
            body["tree"].append(dict(body["tree"][0], path="MISSING.md"))
        return {"status": 404 if tree.group(3) == FIVE else 200, "headers": {}, "body": body}


def asks(*shas) -> list:
    """What is asked for each head read whole: its tarball with no credential, then its tree with the token."""
    return [ask for sha in shas for ask in (("none", "GET", head.path_of(REPO, sha)), ("token", "GET", head.tree_path(REPO, sha)))]


class HeadsIntoHome(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.temp = pathlib.Path(os.path.realpath(scratch.name))
        self.role = self.temp / "home" / "pr-review"
        self.role.mkdir(parents=True)
        self.asked = []

    def run_tool(self, hub=GitHub, argv=None, env=None):
        """The tool's exit and what it said, with stand-ins for GitHub, or with `env` and none."""
        out, loose = io.StringIO(), io.StringIO()
        self.asked = []
        with contextlib.redirect_stdout(loose), contextlib.redirect_stderr(loose):
            code = tool.main([str(self.temp / "home"), "pr-review"] if argv is None else argv, {} if env is None else env,
                             None if env is not None else hub(self.asked), None if env is not None else hub(self.asked, "none"), out)
        self.assertEqual(loose.getvalue(), "")
        return code, out.getvalue()

    def names(self) -> list:
        return sorted(p.name for p in self.role.iterdir())

    def test_each_cases_head_is_kept_beside_it_and_counts_and_hashes_alone_are_printed(self):
        written = {"poc-one": case("poc-one"), "poc-two": case("poc-two", TWO), "poc-three": case("poc-three", THREE),
                   "poc-four": case("poc-four", FOUR), "poc-five": case("poc-five", FIVE), "poc-six": b"no case\n",
                   "poc-seven": case("poc-seven", int(ONE)), "poc-eight": case("poc-eight", repo=["a/b"]),
                   "poc-nine": case("poc-nine", "a" * 39), "poc-ten": case("poc-other"), "Poc.eleven": case("Poc.eleven")}
        for ident, data in written.items():
            (self.role / ("%s.json" % ident)).write_bytes(data)
        (self.role / "poc-old.tree.json").write_bytes(b"{}\n")      # a tree with no case beside it is no case
        (self.role / "notes.txt").write_bytes(b"no case either\n")
        # A head an earlier run kept, for a case whose head is not kept now, is removed: it is not this case's.
        (self.role / "poc-two.tar.gz").write_bytes(b"another head's\n")
        (self.role / "poc-ten.tree.json").write_bytes(b"{}\n")
        code, said = self.run_tool()
        self.assertEqual(code, 1)
        self.assertEqual(said, "kept 2 of 11 heads; head_unreadable 3; not_a_case 6\n" + "".join(json.dumps(
            {"id": ident, "head_sha256": hashlib.sha256(support.tarball(sha)).hexdigest(),
             "tree_sha256": hashlib.sha256(stored(sha)).hexdigest()}) + "\n" for ident, sha in (("poc-one", ONE), ("poc-three", THREE))))
        for word in ("a diff", REPO, ONE, THREE):
            self.assertNotIn(word, said)
        for ident, sha in (("poc-one", ONE), ("poc-three", THREE)):
            self.assertEqual((self.role / ("%s.tar.gz" % ident)).read_bytes(), support.tarball(sha))
            self.assertEqual((self.role / ("%s.tree.json" % ident)).read_bytes(), stored(sha))
        self.assertNotEqual(support.tarball(ONE), support.tarball(THREE))
        # No case is written, and nothing is beside a case but the head this run kept.
        for ident, data in written.items():
            self.assertEqual((self.role / ("%s.json" % ident)).read_bytes(), data, ident)
        self.assertEqual(self.names(), sorted(["%s.json" % i for i in written] + [
            "poc-one.tar.gz", "poc-one.tree.json", "poc-three.tar.gz", "poc-three.tree.json", "poc-old.tree.json", "notes.txt"]))
        # GETs alone. A tarball not answered with no credential has no tree asked with the token; a case that is none
        # is asked nothing.
        self.assertEqual(self.asked, asks(FIVE) + [("none", "GET", head.path_of(REPO, FOUR))] + asks(ONE, THREE, TWO))
        # Run again on the cases it can keep, it writes the same bytes, and exits 0.
        for ident in written:
            if ident not in ("poc-one", "poc-three"):
                (self.role / ("%s.json" % ident)).unlink()
        self.assertEqual(self.run_tool(), (0, said.replace("kept 2 of 11 heads; head_unreadable 3; not_a_case 6", "kept 2 of 2 heads")))
        self.assertEqual((self.role / "poc-one.tar.gz").read_bytes(), support.tarball(ONE))
        # Each is its owner's alone to read: the home is private.
        self.assertEqual({(self.role / n).stat().st_mode & 0o777 for n in ("poc-one.tar.gz", "poc-one.tree.json")}, {0o600})
        # A folder with no case to keep a head for is not a success.
        for ident in ("poc-one", "poc-three"):
            (self.role / ("%s.json" % ident)).unlink()
        self.assertEqual(self.run_tool(), (1, "kept 0 of 0 heads\n"))

    def test_a_head_past_what_the_eval_job_reads_or_not_its_stored_tree_is_not_kept(self):
        (self.role / "poc-one.json").write_bytes(case("poc-one"))
        refused, pair = (1, "kept 0 of 1 heads; head_unreadable 1\n"), ["poc-one.tar.gz", "poc-one.tree.json"]
        for held, name, size in ((tool, "LISTED", len(stored(ONE))), (github, "TARRED", len(support.tarball(ONE)))):
            for bound in (size - 1, size):
                with mock.patch.object(held, name, bound):
                    self.assertEqual(self.run_tool(), refused if bound < size else (0, mock.ANY), (name, bound))
                self.assertEqual(self.names(), ["poc-one.json"] + (pair if bound == size else []), (name, bound))
        # One past a bound is refused before it is unpacked.
        with mock.patch.object(tool, "LISTED", 1), mock.patch.object(head, "unpack", mock.Mock(side_effect=AssertionError)):
            self.assertEqual(self.run_tool(), refused)

        # The tree held is the one the bytes to be written say: an answer that reads whole, and is written as cut
        # short, is refused.
        class Whole(dict):
            def get(self, key, default=None):
                return False if key == "truncated" else super().get(key, default)

        class Lossy(GitHub):
            def send(self, req):
                answer = super().send(req)
                if github.TREE.fullmatch(req["path"]):
                    answer["body"] = Whole(answer["body"], truncated=True)
                return answer
        self.assertEqual(self.run_tool(Lossy), refused)
        self.assertEqual(self.names(), ["poc-one.json"])

    def test_a_case_that_is_a_link_a_pipe_or_too_large_is_not_read_and_a_link_is_not_written_through(self):
        outside = self.temp / "outside"
        outside.write_bytes(b"kept\n")
        (self.temp / "linked.json").write_bytes(case("poc-six"))
        os.symlink(str(self.temp / "linked.json"), str(self.role / "poc-six.json"))
        os.mkfifo(str(self.role / "poc-pipe.json"))
        (self.role / "poc-folder.json").mkdir()
        (self.role / "poc-one.json").write_bytes(case("poc-one"))
        os.symlink(str(outside), str(self.role / "poc-one.tar.gz"))
        os.symlink(str(self.temp / "nowhere"), str(self.role / "poc-one.tree.json"))
        code, said = self.run_tool()
        self.assertEqual((code, said.split("\n")[0], said.count("\n")), (1, "kept 1 of 4 heads; not_a_case 3", 2))
        self.assertEqual(self.asked, asks(ONE))
        for name, data in (("poc-one.tar.gz", support.tarball(ONE)), ("poc-one.tree.json", stored(ONE))):
            self.assertFalse((self.role / name).is_symlink())
            self.assertEqual((self.role / name).read_bytes(), data)
        self.assertEqual(outside.read_bytes(), b"kept\n")
        self.assertFalse((self.temp / "nowhere").exists())
        # A case of the most bytes the eval job reads as one is read, and one byte more is not.
        from adapters import heldout
        for largest in (len(case("poc-one")), len(case("poc-one")) - 1):
            with mock.patch.object(heldout, "LARGEST", largest):
                self.assertEqual(self.run_tool()[1].split("\n")[0], "kept %d of 4 heads; not_a_case %d" % (
                    (1, 3) if largest == len(case("poc-one")) else (0, 4)))

    def test_a_head_that_cannot_be_written_whole_is_said_by_its_code_alone_and_is_not_left_in_part(self):
        (self.role / "poc-one.json").write_bytes(case("poc-one"))
        unwritten = (1, "kept 0 of 1 heads; not_written 1\n")
        # A folder where the tree goes: the tarball moved before it is removed again, and nothing staged is left.
        (self.role / "poc-one.tree.json").mkdir()
        self.assertEqual(self.run_tool(), unwritten)
        self.assertEqual(self.names(), ["poc-one.json", "poc-one.tree.json"])
        (self.role / "poc-one.tree.json").rmdir()
        # A second move that fails, over a head an earlier run kept, leaves neither the new tarball nor the old tree;
        # its message, which could name a path, is not printed.
        self.assertEqual(self.run_tool()[0], 0)
        real, moved = os.replace, []

        def second_fails(src, dst, **at):
            moved.append(dst)
            if len(moved) == 2:
                raise OSError("a path")
            return real(src, dst, **at)
        with mock.patch.object(tool.os, "replace", second_fails):
            self.assertEqual(self.run_tool(), unwritten)
        self.assertEqual((moved, self.names()), (["poc-one.tar.gz", "poc-one.tree.json"], ["poc-one.json"]))
        # A file a stopped run left staged is in no later run's way.
        (self.role / ".heads-into-home-poc-one.tar.gz").write_bytes(b"left\n")
        self.assertEqual(self.run_tool()[0], 0)
        self.assertEqual(self.names(), ["poc-one.json", "poc-one.tar.gz", "poc-one.tree.json"])

    def test_the_tool_runs_only_on_a_role_folder_of_the_home_with_a_token_of_one_word(self):
        home = str(self.temp / "home")
        (self.temp / "elsewhere").mkdir()
        os.symlink(str(self.temp / "elsewhere"), str(self.temp / "home" / "linked"))
        (self.temp / "home" / "a-file").write_bytes(b"")
        for argv in ([], [home], [home, "pr-review", "more"], [home, "missing"], [home, "linked"], [home, "a-file"],
                     [home, "."], [home, ".."], [str(self.temp), "home/pr-review"]):
            self.assertEqual(self.run_tool(argv=argv), (2, tool.USAGE), argv)
        for env in ({"OTHER": "x"}, {"GH_TOKEN": ""}, {"GH_TOKEN": "two words"}, {"GH_TOKEN": "a-word\r\n"}):
            self.assertEqual(self.run_tool(env=env), (2, "no token: give one, of one word, as GH_TOKEN\n"), env)
        # With a token, the tree is asked through a transport that refuses all but a GET, and the tarball with none.
        (self.role / "poc-one.json").write_bytes(case("poc-one"))
        asked, tokens = [], []

        class Live(GitHub):
            def __init__(self, token, by="token"):
                super().__init__(asked, by)
                tokens.append(token)

            @classmethod
            def anonymous(cls):
                return cls(None, "none")
        with mock.patch.object(github, "Live", Live):
            self.assertEqual(self.run_tool(env={"GH_TOKEN": "a-word"})[0], 0)
            self.assertEqual((asked, tokens), (asks(ONE), ["a-word", None]))
            real = github.request
            with mock.patch.object(github, "request", lambda method, path, **more: dict(real(method, path, **more), method="DELETE")):
                self.assertEqual(self.run_tool(env={"GH_TOKEN": "a-word"}), (1, "kept 0 of 1 heads; head_unreadable 1\n"))
        self.assertEqual(asked, asks(ONE) + [("none", "DELETE", head.path_of(REPO, ONE))])


if __name__ == "__main__":
    unittest.main()
