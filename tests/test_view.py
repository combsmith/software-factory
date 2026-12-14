"""The view's port (decision 1687, issue 1686): a dated file created once, held to what trials P-87 and P-101 recorded."""
from __future__ import annotations

import base64
import copy
import json
import pathlib
import unittest

from adapters import github, view

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = json.loads((ROOT / "trials" / "P-87.json").read_text())["repo"]      # where the trials ran
PATH = "view/outcomes/2026-12-04.jsonl"
TEXT = '{"schema":"finding-outcome/1"}\n'


def recorded(name: str, at: int) -> dict:
    """One exchange of a trial's fixture."""
    return copy.deepcopy(json.loads((ROOT / "trials" / ("%s.json" % name)).read_text())["exchanges"][at])


def replayed(name: str, at: int) -> tuple:
    """What the port answers to a create a trial recorded, and whether the replay was asked it: the trial's repo, branch,
    path and content, and GitHub's answer. The commit message alone is the port's own."""
    exchange = recorded(name, at)
    method, called = exchange["request"]["call"].split()[:2]
    sent = exchange["request"]["body"]
    path = called.split("/contents/")[1]
    assert (method, called, sorted(sent)) == ("PUT", "/repos/%s/contents/%s" % (REPO, path), ["branch", "content", "message"])
    exchange["request"]["body"] = dict(sent, message="view: " + path)
    replay = github.Replay([exchange])
    return view.create(replay, REPO, sent["branch"], path, base64.b64decode(sent["content"]).decode()), replay._left == []


class Hub:
    """A transport that answers every request the same, and keeps each it was sent."""

    def __init__(self, status=201, body=None, path=PATH):
        self.sent, self.status = [], status
        self.body = {"content": {"path": path}} if body is None and status == 201 else body

    def send(self, req: dict) -> dict:
        self.sent.append(req)
        if self.status is None:
            raise github.Unanswered("no answer")
        return {"status": self.status, "headers": {}, "body": self.body}


def create(hub, repo=REPO, branch="main", path=PATH, content=TEXT):
    return view.create(hub, repo, branch, path, content)


class Create(unittest.TestCase):
    def test_a_file_is_created_where_none_was_as_the_trials_recorded(self):
        for name, at, size in (("P-87", 1, 26), ("P-87", 7, 0), ("P-101", 1, 0)):
            with self.subTest(trial=name, at=at):
                self.assertEqual(recorded(name, at)["response"]["body"]["content"]["size"], size)
                self.assertEqual(replayed(name, at), (("created", None), True))

    def test_a_second_create_is_already_there_by_the_message_the_trials_recorded(self):
        for name, at in (("P-87", 2), ("P-87", 3), ("P-101", 2), ("P-101", 3)):
            with self.subTest(trial=name, at=at):
                answer = recorded(name, at)["response"]
                self.assertEqual((answer["status"], answer["body"]["message"]), (422, view.ALREADY))
                self.assertEqual(replayed(name, at), (("already_there", None), True))
        # The other 422 P-87 recorded, for content not base64, is not that message; the port sends base64 alone.
        other = recorded("P-87", 6)["response"]
        self.assertEqual(other["status"], 422)
        self.assertEqual(create(Hub(422, other["body"])), ("failed", "unexpected"))
        # Only the message whole: one that holds it, one in another case, and a body with no message are failures.
        for body in ({"message": view.ALREADY + " "}, {"message": "x " + view.ALREADY}, {"message": view.ALREADY.lower()},
                     {"message": None}, {"errors": [view.ALREADY]}, {}, None, [], view.ALREADY, [{"message": view.ALREADY}]):
            with self.subTest(body=body):
                self.assertEqual(create(Hub(422, body)), ("failed", "unexpected"))
        # And only with 422: the same words under another status are that status's.
        for status, code in ((409, "conflict"), (400, "unexpected"), (200, "unexpected"), (403, "token_refused")):
            self.assertEqual(create(Hub(status, {"message": view.ALREADY})), ("failed", code))

    def test_a_create_names_its_branch_path_and_content_and_no_blob(self):
        hub = Hub()
        self.assertEqual(create(hub), ("created", None))
        self.assertEqual(hub.sent, [github.request("PUT", "/repos/%s/contents/%s" % (REPO, PATH), body={
            "message": "view: " + PATH, "content": base64.b64encode(TEXT.encode()).decode(), "branch": "main"})])
        self.assertNotIn("sha", hub.sent[0]["body"])
        # An empty day is an empty file (P-101), and text that is not ASCII is sent as UTF-8.
        for text in ("", "é\n"):
            hub = Hub()
            self.assertEqual(create(hub, content=text), ("created", None))
            self.assertEqual(base64.b64decode(hub.sent[0]["body"]["content"], validate=True), text.encode("utf-8"))

    def test_a_201_counts_only_at_the_path_asked(self):
        self.assertEqual(create(Hub(201, {"content": {"path": PATH}, "commit": {}})), ("created", None))
        for body in ({"content": {"path": "view/later/2026-12-04.jsonl"}}, {"content": {"path": PATH + "x"}},
                     {"content": {"path": None}}, {"content": {}}, {"content": None}, {"content": [PATH]},
                     {"path": PATH}, {}, [], "created", {"content": PATH}):
            with self.subTest(body=body):
                self.assertEqual(create(Hub(201, body)), ("failed", "unexpected"))
        # A 200 is an update's answer, which a create that names no blob is never given: not a file created.
        self.assertEqual(create(Hub(200, {"content": {"path": PATH}})), ("failed", "unexpected"))

    def test_any_other_answer_is_a_failure_with_its_code(self):
        for status, code in ((401, "token_refused"), (403, "token_refused"), (404, "token_refused"), (409, "conflict"),
                             (429, "github_unavailable"), (500, "github_unavailable"), (502, "github_unavailable"),
                             (503, "github_unavailable"), (599, "github_unavailable"), (None, "github_unavailable"),
                             (400, "unexpected"), (422, "unexpected"), (204, "unexpected"), (202, "unexpected"),
                             (499, "unexpected"), (0, "unexpected"), ("201", "unexpected"), (True, "unexpected"),
                             (201.0, "unexpected")):
            with self.subTest(status=status):
                hub = Hub(status, {"content": {"path": PATH}, "message": "x"})
                self.assertEqual(create(hub), ("failed", code))
                self.assertEqual(len(hub.sent), 1, "asked once, never again")

    def test_nothing_is_sent_for_what_is_not_in_its_form(self):
        deep = "/".join("abcdefghi")
        for over in ({"repo": "combsmith"}, {"repo": "combsmith/a/b"}, {"repo": "combsmith/.."}, {"repo": "combsmith/."},
                     {"repo": "combsmith/.github"}, {"repo": "comb smith/a"}, {"repo": None}, {"repo": "combsmith/a?x"},
                     {"branch": ""}, {"branch": "a//b"}, {"branch": "a/"}, {"branch": "/a"}, {"branch": "a/.b"}, {"branch": "a/b/c/d/e"}, {"branch": "-a"}, {"branch": ".a"}, {"branch": "a b"},
                     {"branch": "a" * 101}, {"branch": None}, {"branch": "main\n"},
                     {"path": ""}, {"path": "/" + PATH}, {"path": PATH + "/"}, {"path": "view//x.jsonl"},
                     {"path": "view/../x.jsonl"}, {"path": "../x.jsonl"}, {"path": "./x.jsonl"}, {"path": "view/./x"},
                     {"path": ".github/workflows/x.yml"}, {"path": "view/.hidden"}, {"path": "view/x.jsonl?ref=main"},
                     {"path": "view/x#y"}, {"path": "view/x y"}, {"path": "view/%2e%2e/x"}, {"path": "view\\x"},
                     {"path": PATH + "\n"}, {"path": deep}, {"path": "a" * 101}, {"path": None}, {"path": PATH.encode()},
                     {"content": None}, {"content": TEXT.encode()}, {"content": ["x"]}, {"content": "\ud800"},
                     {"content": "a" * (view.LARGEST + 1)}, {"content": "é" * (view.LARGEST // 2 + 1)}):
            with self.subTest(over=over):
                hub = Hub()
                self.assertEqual(create(hub, **over), ("failed", "not_sent"))
                self.assertEqual(hub.sent, [])
        self.assertEqual(view.create(None, REPO, "main", PATH, TEXT), ("failed", "not_sent"))
        # The bounds themselves are sent: eight names, a name and a branch of a hundred characters, LARGEST bytes.
        for over in ({"path": deep[:15]}, {"path": "a" * 100}, {"branch": "a" * 100}, {"branch": "a/b/c/d"}, {"content": "a" * view.LARGEST},
                     {"content": "é" * (view.LARGEST // 2)}, {"repo": "combsmith/control-room"}):
            with self.subTest(over=over):
                hub = Hub(path=over.get("path", PATH))
                self.assertEqual(create(hub, **over), ("created", None))
                self.assertEqual(len(hub.sent), 1)


if __name__ == "__main__":
    unittest.main()
