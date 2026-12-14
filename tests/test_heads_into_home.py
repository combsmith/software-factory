"""The Maintainer's tool that keeps each case's head beside it in the held-out home (issue 611, tools/heads_into_home.py).
Every case here is a stand-in written by the test: no test reads the home."""
from __future__ import annotations

import hashlib
import io
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

from adapters import github
from harness import head
from tests import support
from tools import heads_into_home as tool

REPO = "combsmith/software-factory"
ONE, TWO, FIVE = "1" * 40, "2" * 40, "5" * 40
README = b"# a repo\n"


def listed(sha: str) -> dict:
    """The tree GitHub answers for the commit `support.tarball(sha)` is of: its one file, by its git blob hash."""
    blob = hashlib.sha1(b"blob %d\0" % len(README) + README).hexdigest()
    return {"sha": sha, "truncated": False,
            "tree": [{"path": "README.md", "mode": "100644", "type": "blob", "sha": blob, "size": len(README)}]}


def case(ident: str, sha: str = ONE, repo=REPO) -> bytes:
    return (json.dumps({"id": ident, "facts": {"item": {"repo": repo}}, "diff": "a diff no line prints", "head": sha},
                       indent=2) + "\n").encode()


class GitHub:
    """The repo the cases are of: each commit's tarball as codeload serves one, and its tree as the API answers. Commit
    2..2's tree lists a file its tarball lacks, and 5..5's is answered 404."""

    def __init__(self):
        self.asked = []

    def send(self, req: dict) -> dict:
        self.asked.append((req["method"], req["path"]))
        tarred, tree = github.TARBALL.fullmatch(req["path"]), github.TREE.fullmatch(req["path"])
        if tarred:
            return {"status": 200, "headers": {},
                    "body": support.tarball(tarred.group(3)).decode("utf-8", errors="surrogateescape")}
        body = listed(tree.group(3))
        if tree.group(3) == TWO:
            body["tree"].append(dict(body["tree"][0], path="MISSING.md"))
        return {"status": 404 if tree.group(3) == FIVE else 200, "headers": {}, "body": body}


class HeadsIntoHome(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.temp = pathlib.Path(os.path.realpath(scratch.name))
        self.role = self.temp / "home" / "pr-review"
        self.role.mkdir(parents=True)

    def run_tool(self, transport=None, argv=None, env=None):
        out = io.StringIO()
        code = tool.main([str(self.temp / "home"), "pr-review"] if argv is None else argv, {} if env is None else env,
                         GitHub() if transport is None and env is None else transport, out)
        return code, out.getvalue()

    def names(self) -> list:
        return sorted(p.name for p in self.role.iterdir())

    def test_each_cases_head_is_kept_beside_it_and_counts_and_hashes_alone_are_printed(self):
        written = {"poc-one": case("poc-one"), "poc-two": case("poc-two", TWO), "poc-three": b"no case\n",
                   "poc-four": case("poc-other"), "poc-five": case("poc-five", FIVE), "poc-seven": case("poc-seven", int(ONE)),
                   "poc-eight": case("poc-eight", repo=["a/b"]), "poc-nine": case("poc-nine", "a" * 39),
                   "Poc.ten": case("Poc.ten")}
        for ident, data in written.items():
            (self.role / ("%s.json" % ident)).write_bytes(data)
        (self.role / "poc-old.tree.json").write_bytes(b"{}\n")      # a tree an earlier run wrote is no case
        (self.role / "notes.txt").write_bytes(b"no case either\n")
        hub = GitHub()
        code, said = self.run_tool(hub)
        tar, tree = support.tarball(ONE), (json.dumps(listed(ONE), separators=(",", ":")) + "\n").encode()
        self.assertEqual(code, 1)
        self.assertEqual(said, "kept 1 of 9 heads; head_unreadable 2; not_a_case 6\n%s\n" % json.dumps(
            {"id": "poc-one", "head_sha256": hashlib.sha256(tar).hexdigest(), "tree_sha256": hashlib.sha256(tree).hexdigest()}))
        for word in ("a diff", REPO, ONE):
            self.assertNotIn(word, said)
        self.assertEqual((self.role / "poc-one.tar.gz").read_bytes(), tar)
        self.assertEqual((self.role / "poc-one.tree.json").read_bytes(), tree)
        # No case is written, no head is kept for a case not held, and nothing is left half written.
        for ident, data in written.items():
            self.assertEqual((self.role / ("%s.json" % ident)).read_bytes(), data, ident)
        self.assertEqual(self.names(), sorted(["%s.json" % i for i in written] + [
            "poc-one.tar.gz", "poc-one.tree.json", "poc-old.tree.json", "notes.txt"]))
        # GETs alone, of each held case's tarball and then its tree; a case that is none is asked nothing.
        self.assertEqual(hub.asked, [("GET", path) for sha in (FIVE, ONE, TWO)
                                     for path in (head.path_of(REPO, sha), head.tree_path(REPO, sha))])
        # Run again on the cases it can keep, it writes the same bytes, and exits 0.
        for ident in written:
            if ident != "poc-one":
                (self.role / ("%s.json" % ident)).unlink()
        code, again = self.run_tool()
        self.assertEqual((code, again), (0, said.replace("kept 1 of 9 heads; head_unreadable 2; not_a_case 6", "kept 1 of 1 heads")))
        self.assertEqual((self.role / "poc-one.tar.gz").read_bytes(), tar)

    def test_a_head_past_what_the_eval_job_reads_or_not_its_stored_tree_is_not_kept(self):
        (self.role / "poc-one.json").write_bytes(case("poc-one"))
        tree = (json.dumps(listed(ONE), separators=(",", ":")) + "\n").encode()
        for name, bound in (("LISTED", len(tree) - 1), ("LISTED", len(tree))):
            with mock.patch.object(tool, name, bound):
                self.assertEqual(self.run_tool()[0], 1 if bound < len(tree) else 0, bound)
            self.assertEqual(self.names(), ["poc-one.json"] + (["poc-one.tar.gz", "poc-one.tree.json"] if bound == len(tree) else []))
        (self.role / "poc-one.tar.gz").unlink()
        (self.role / "poc-one.tree.json").unlink()
        tar = support.tarball(ONE)
        for bound in (len(tar) - 1, len(tar)):
            with mock.patch.object(github, "TARRED", bound):
                self.assertEqual(self.run_tool(), (1, "kept 0 of 1 heads; head_unreadable 1\n") if bound < len(tar)
                                 else (0, mock.ANY), bound)
        (self.role / "poc-one.tar.gz").unlink()
        (self.role / "poc-one.tree.json").unlink()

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
        self.assertEqual(self.run_tool(Lossy()), (1, "kept 0 of 1 heads; head_unreadable 1\n"))
        self.assertEqual(self.names(), ["poc-one.json"])

    def test_a_link_is_not_read_as_a_case_and_is_replaced_not_written_through(self):
        outside = self.temp / "outside"
        outside.write_bytes(b"kept\n")
        (self.temp / "linked.json").write_bytes(case("poc-six"))
        os.symlink(str(self.temp / "linked.json"), str(self.role / "poc-six.json"))
        (self.role / "poc-one.json").write_bytes(case("poc-one"))
        os.symlink(str(outside), str(self.role / "poc-one.tar.gz"))
        code, said = self.run_tool()
        self.assertEqual((code, said.split("\n")[0], said.count("\n")), (1, "kept 1 of 2 heads; not_a_case 1", 2))
        self.assertFalse((self.role / "poc-one.tar.gz").is_symlink())
        self.assertEqual((self.role / "poc-one.tar.gz").read_bytes(), support.tarball(ONE))
        self.assertEqual(outside.read_bytes(), b"kept\n")
        self.assertFalse((self.role / "poc-six.tar.gz").exists())

    def test_a_head_that_cannot_be_written_is_said_by_its_code_alone_and_leaves_nothing_staged(self):
        (self.role / "poc-one.json").write_bytes(case("poc-one"))
        # A folder where the tree goes fails the case before its tarball is written.
        (self.role / "poc-one.tree.json").mkdir()
        self.assertEqual(self.run_tool(), (1, "kept 0 of 1 heads; not_written 1\n"))
        self.assertEqual(self.names(), ["poc-one.json", "poc-one.tree.json"])
        (self.role / "poc-one.tree.json").rmdir()
        # A move that fails leaves no staged file behind, and its message, which could name a path, is not printed.
        with mock.patch.object(tool.os, "replace", mock.Mock(side_effect=OSError("a path"))):
            self.assertEqual(self.run_tool(), (1, "kept 0 of 1 heads; not_written 1\n"))
        self.assertEqual(self.names(), ["poc-one.json"])

    def test_the_tool_runs_only_on_a_role_folder_of_the_home_with_a_token_of_one_word(self):
        (self.temp / "elsewhere").mkdir()
        os.symlink(str(self.temp / "elsewhere"), str(self.temp / "home" / "linked"))
        (self.temp / "home" / "a-file").write_bytes(b"")
        for argv in ([], [str(self.temp / "home")], [str(self.temp / "home"), "pr-review", "more"],
                     [str(self.temp / "home"), "missing"], [str(self.temp / "home"), "linked"],
                     [str(self.temp / "home"), "a-file"], [str(self.temp), "home/pr-review"]):
            self.assertEqual(self.run_tool(GitHub(), argv), (2, tool.USAGE), argv)
        for env in ({"OTHER": "x"}, {"GH_TOKEN": ""}, {"GH_TOKEN": "two words"}):
            self.assertEqual(self.run_tool(env=env), (2, "no token: give one, of one word, as GH_TOKEN\n"), env)
        # With a token, what it sends goes through a transport that refuses all but a GET.
        (self.role / "poc-one.json").write_bytes(case("poc-one"))
        made = []

        class Live(GitHub):
            def __init__(self, token):
                super().__init__()
                made.append((token, self))
        with mock.patch.object(github, "Live", Live):
            self.assertEqual(self.run_tool(env={"GH_TOKEN": "a-word"})[0], 0)
            real = github.request
            with mock.patch.object(github, "request", lambda method, path, **more: dict(real(method, path, **more), method="DELETE")):
                self.assertEqual(self.run_tool(env={"GH_TOKEN": "a-word"}), (1, "kept 0 of 1 heads; head_unreadable 1\n"))
        self.assertEqual([token for token, _ in made], ["a-word", "a-word"])
        self.assertEqual((len(made[0][1].asked), made[1][1].asked), (2, []))


if __name__ == "__main__":
    unittest.main()
