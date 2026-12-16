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
    """What the port answers to a create a trial recorded, and whether the replay was asked it. The commit message is
    the port's own, and the path is the trial's without the folder the trial kept its files under."""
    exchange = recorded(name, at)
    method, called = exchange["request"]["call"].split()[:2]
    sent, answer = exchange["request"]["body"], exchange["response"]["body"]
    under, path = called.split("/contents/")[1].split("/", 1)
    assert (method, called, under, sorted(sent)) == ("PUT", "/repos/%s/contents/%s/%s" % (REPO, under, path),
                                                     name.replace("-", "").lower(), ["branch", "content", "message"])
    if "content" in answer:
        assert answer["content"]["path"] == "%s/%s" % (under, path)
        answer["content"]["path"] = path
    exchange["request"].update(call="PUT /repos/%s/contents/%s" % (REPO, path), body=dict(sent, message="view: " + path))
    replay = github.Replay([exchange])
    return view.create(replay, REPO, sent["branch"], path, base64.b64decode(sent["content"]).decode()), replay._left == []


class Hub:
    """A transport that answers every request the same, or raises, and keeps each it was sent."""

    def __init__(self, status=201, body=None, path=PATH, headers=None, raises=None):
        self.sent, self.status, self.headers, self.raises = [], status, headers, raises
        self.body = {"content": {"path": path}} if body is None and status == 201 else body

    def send(self, req: dict) -> dict:
        self.sent.append(req)
        if self.raises is not None:
            raise self.raises
        return {"status": self.status, "headers": self.headers, "body": self.body}


class Other(str):
    """Text that passes for one path and writes itself as another."""

    def __str__(self):
        return "README.md"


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
        # The branch sent is the one asked, never the default.
        hub = Hub()
        self.assertEqual(create(hub, branch="view-1/days"), ("created", None))
        self.assertEqual(hub.sent[0]["body"]["branch"], "view-1/days")
        # An empty day is an empty file (P-101), and text that is not ASCII is sent as UTF-8.
        for text in ("", "é\n", "???"):
            hub = Hub()
            self.assertEqual(create(hub, content=text), ("created", None))
            self.assertEqual(base64.b64decode(hub.sent[0]["body"]["content"], validate=True), text.encode("utf-8"))
        self.assertEqual(hub.sent[0]["body"]["content"], "Pz8/")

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
                             (503, "github_unavailable"), (599, "github_unavailable"),
                             (400, "unexpected"), (422, "unexpected"), (204, "unexpected"), (202, "unexpected"),
                             (499, "unexpected"), (0, "unexpected"), ("201", "unexpected"), (True, "unexpected"),
                             (201.0, "unexpected"), (600, "unexpected"), (None, "unexpected")):
            with self.subTest(status=status):
                hub = Hub(status, {"content": {"path": PATH}, "message": "x"})
                self.assertEqual(create(hub), ("failed", code))
                self.assertEqual(len(hub.sent), 1, "asked once, never again")
        # An answer that is no object, or holds no status or no body, is a failure and never raises.
        for answer in (None, [], "created", {}, {"status": 201}, {"body": {"content": {"path": PATH}}}):
            hub = Hub()
            hub.send = lambda req, answer=answer: answer
            self.assertEqual(create(hub), ("failed", "unexpected"), answer)
        # No answer is GitHub unavailable; a redirect the transport refused is not, since waiting does not end it.
        for raised, code in ((github.Unanswered("no answer"), "github_unavailable"), (github.RedirectRefused(301), "unexpected")):
            hub = Hub(raises=raised)
            self.assertEqual((create(hub), len(hub.sent)), (("failed", code), 1))

    def test_a_rate_limits_403_is_github_unavailable_and_no_other_403_is(self):
        # Decision 1138: no request left, or a time to wait, whatever the header's case.
        for headers in ({"x-ratelimit-remaining": "0"}, {"X-RateLimit-Remaining": 0}, {"retry-after": "60"},
                        {"Retry-After": "60", "x-ratelimit-remaining": "12"}):
            with self.subTest(headers=headers):
                self.assertEqual(create(Hub(403, {}, headers=headers)), ("failed", "github_unavailable"))
        for headers in ({"x-ratelimit-remaining": "12"}, {"x-ratelimit-remaining": "00"}, {"x-ratelimit-limit": "0"}, {},
                        None, ["retry-after"], "retry-after"):
            with self.subTest(headers=headers):
                self.assertEqual(create(Hub(403, {}, headers=headers)), ("failed", "token_refused"))
        # A 403 whose answer holds no headers at all is a token refused, and never raises.
        hub = Hub()
        hub.send = lambda req: hub.sent.append(req) or {"status": 403, "body": {}}
        self.assertEqual((create(hub), len(hub.sent)), (("failed", "token_refused"), 1))
        # Under another status the same headers change nothing.
        for status, code in ((401, "token_refused"), (404, "token_refused"), (409, "conflict"), (400, "unexpected")):
            self.assertEqual(create(Hub(status, {}, headers={"retry-after": "60", "x-ratelimit-remaining": "0"})),
                             ("failed", code))

    def test_nothing_is_sent_for_what_is_not_in_its_form(self):
        day = "2026-12-04.jsonl"
        for over in ({"repo": "combsmith"}, {"repo": "combsmith/a/b"}, {"repo": "combsmith/.."}, {"repo": "combsmith/."},
                     {"repo": "combsmith/.github"}, {"repo": "comb smith/a"}, {"repo": None}, {"repo": "combsmith/a?x"},
                     {"branch": ""}, {"branch": "a//b"}, {"branch": "a/"}, {"branch": "/a"}, {"branch": "a/.b"},
                     {"branch": "a/b/c/d/e"}, {"branch": "-a"}, {"branch": ".a"}, {"branch": "a b"},
                     {"branch": "a" * 101}, {"branch": None}, {"branch": "main\n"},
                     {"path": ""}, {"path": "/" + PATH}, {"path": PATH + "/"}, {"path": "view//" + day},
                     {"path": "view/../" + day}, {"path": "../" + PATH}, {"path": "./" + PATH}, {"path": "view/./" + day},
                     {"path": ".github/workflows/x.yml"}, {"path": "view/outcomes/.hidden"}, {"path": PATH + "?ref=main"},
                     {"path": PATH + "#y"}, {"path": "view/outcomes/2026-12-04 .jsonl"}, {"path": "view/%2e%2e/" + day},
                     {"path": "view\\outcomes\\" + day}, {"path": PATH + "\n"}, {"path": None}, {"path": PATH.encode()},
                     # Only the two dated folders, and a date for a name: no file of the repo's own.
                     {"path": "README.md"}, {"path": "CODEOWNERS"}, {"path": "docs/CODEOWNERS"}, {"path": "view/" + day},
                     {"path": "view/other/" + day}, {"path": "view/outcomes/x/" + day}, {"path": "x/" + PATH},
                     {"path": "View/outcomes/" + day}, {"path": "view/outcomes/x.jsonl"}, {"path": "view/later/CODEOWNERS"},
                     {"path": "view/outcomes/2026-12-04.json"}, {"path": "view/outcomes/2026-12-04.yml"},
                     {"path": "view/outcomes/1999-12-04.jsonl"}, {"path": "view/outcomes/2026-12-4.jsonl"},
                     {"path": PATH + "x"}, {"path": "view/outcomes/2026-12-04xjsonl"},
                     # A day a calendar holds, and a repo's two names within GitHub's lengths.
                     {"path": "view/outcomes/2026-02-29.jsonl"}, {"path": "view/later/2026-13-01.jsonl"},
                     {"path": "view/outcomes/2026-00-10.jsonl"}, {"path": "view/outcomes/2026-04-31.jsonl"},
                     {"repo": "a" * 40 + "/r"}, {"repo": "a/" + "r" * 101}, {"repo": "-a/r"}, {"repo": "a-/r"},
                     # Text alone, and no subclass of it, which may write itself as another path.
                     {"path": Other(PATH)}, {"repo": Other(REPO)}, {"branch": Other("main")}, {"content": Other(TEXT)},
                     {"content": None}, {"content": TEXT.encode()}, {"content": ["x"]}, {"content": "\ud800"}, {"content": "\udcff"},
                     {"content": "a" * (view.LARGEST + 1)}, {"content": "é" * (view.LARGEST // 2 + 1)}):
            with self.subTest(over=over):
                hub = Hub()
                self.assertEqual(create(hub, **over), ("failed", "not_sent"))
                self.assertEqual(hub.sent, [])
        self.assertEqual(view.create(None, REPO, "main", PATH, TEXT), ("failed", "not_sent"))
        # What is in its form is sent: the other folder, a branch at its bounds, LARGEST bytes.
        self.assertEqual(view.LARGEST, 1048576)
        for over in ({"path": "view/later/2026-12-04.jsonl"}, {"branch": "a" * 100}, {"branch": "a/b/c/d"},
                     {"path": "view/outcomes/2028-02-29.jsonl"}, {"repo": "a" * 39 + "/r"}, {"repo": "a/" + "r" * 100},
                     {"content": "a" * view.LARGEST}, {"content": "é" * (view.LARGEST // 2)},
                     {"repo": "combsmith/control-room"}, {"repo": "a-b/r"},
                     {"repo": "ab/r"}):
            with self.subTest(over=over):
                hub = Hub(path=over.get("path", PATH))
                self.assertEqual(create(hub, **over), ("created", None))
                self.assertEqual(len(hub.sent), 1)
                self.assertEqual((hub.sent[0]["method"], hub.sent[0]["path"]), ("PUT", "/repos/%s/contents/%s" % (
                    over.get("repo", REPO), over.get("path", PATH))))
                self.assertEqual(hub.sent[0]["body"]["branch"], over.get("branch", "main"))


if __name__ == "__main__":
    unittest.main()
