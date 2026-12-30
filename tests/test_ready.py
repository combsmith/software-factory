"""The mark ready's act (decision 2646): the port narrowed to one draft and the pushes that vouch for its head. Not
held yet: no trial has recorded the mutation by an App's token, so the answers here are the schema's."""
from __future__ import annotations

import json
import pathlib
import unittest
from unittest import mock

from adapters import applied, artifacts, github, ready as port_
from harness import shared
from tests import test_issue as ti

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "combsmith/software-factory"
DRAFT = {"repo": REPO, "type": "pull_request", "number": 11}
NODE = "PR_kwDOdraft11"
HEAD = ti.DRAFT_HEAD["sha"]
REF = ti.DRAFT_HEAD["ref"]
BASE = "b45e0f1d2c3a49586777a6b5c4d3e2f1a0b9c8d7"


def pulled(head=HEAD, ref=REF, state="open", merged=False, draft=True, number=11, node=NODE, home=REPO, status=200):
    """The draft as `GET /repos/{repo}/pulls/{n}` answers, in the fields the port reads."""
    return {"status": status, "headers": {}, "body": {
        "number": number, "node_id": node, "state": state, "merged": merged, "draft": draft,
        "head": {"sha": head, "ref": ref, "repo": {"full_name": home}}}}


def marked(node=NODE, is_draft=False, head=HEAD, errors=None, status=200):
    """GitHub's answer to the mutation, in the shape its schema gives."""
    body = {"data": {"markPullRequestReadyForReview": {"pullRequest": {"id": node, "isDraft": is_draft,
                                                                       "headRefOid": head}}}}
    if errors is not None:
        body = {"data": None, "errors": errors}
    return {"status": status, "headers": {}, "body": body}


class Answers:
    """Each request answered in turn; an answer of None is no answer at all."""

    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def send(self, req):
        self.sent.append(req)
        answer = self.answers.pop(0)
        if answer is None:
            raise github.Unanswered("no answer")
        return answer


def mutation(node=NODE) -> dict:
    return github.request("POST", "/graphql", body={"query": port_.READY, "variables": {"id": node}})


class Port(unittest.TestCase):
    def test_the_authors_token_reads_the_draft_and_marks_only_the_node_it_read(self):
        asked = Answers(pulled(), marked())
        narrowed = port_.Readying(asked, DRAFT)
        # Nothing is written before the draft's own read names its node.
        for node in (NODE, None):
            with self.assertRaises(github.Unanswered):
                narrowed.send(mutation(node))
        self.assertEqual(port_.pull(narrowed, DRAFT)["node"], NODE)
        for req in (mutation("PR_kwDOother"), github.request("GET", "/repos/%s/pulls/12" % REPO),
                    github.request("PATCH", "/repos/%s/pulls/11" % REPO, body={"draft": False}),
                    github.request("POST", "/graphql", body={"query": port_.READY + " ", "variables": {"id": NODE}}),
                    github.request("POST", "/graphql", body={"query": port_.READY, "variables": {"id": NODE, "x": 1}})):
            with self.assertRaises(github.Unanswered):
                narrowed.send(req)
        self.assertEqual(port_.mark(narrowed, NODE, HEAD), {"state": "applied", "key": NODE, "fault": None,
                                                             "reason": None})
        self.assertEqual(len(asked.sent), 2)
        # A read of another pull request's answer names no node it may write.
        for read in (pulled(number=12), pulled(node="MDExOlB1bGxSZXF1ZXN0")):
            narrowed = port_.Readying(Answers(read), DRAFT)
            port_.pull(narrowed, DRAFT)
            with self.assertRaises(github.Unanswered):
                narrowed.send(mutation(read["body"]["node_id"]))

    def test_the_draft_is_read_whole_from_this_repo_or_is_the_environments(self):
        self.assertEqual(port_.pull(Answers(pulled()), DRAFT), {
            "node": NODE, "head": HEAD, "ref": REF, "open": True, "draft": True, "fault": None, "reason": None})
        self.assertEqual([port_.pull(Answers(pulled(draft=False, state="closed")), DRAFT)[k] for k in ("open", "draft")],
                         [False, False])
        self.assertEqual(port_.pull(Answers(pulled(merged=True)), DRAFT)["open"], False)
        for answer, reason in ((None, "github_unavailable"), (pulled(status=502), "github_unavailable"),
                               (pulled(status=403), "token_refused"), (pulled(status=404), "pull_unreadable"),
                               (pulled(number=12), "pull_unreadable"), (pulled(node="MDExOlB1"), "pull_unreadable"),
                               (pulled(head=HEAD.upper()), "pull_unreadable"), (pulled(ref="main"), "pull_unreadable"),
                               (pulled(home="someone/fork"), "pull_unreadable"), (pulled(state="draft"), "pull_unreadable"),
                               (pulled(merged=None), "pull_unreadable"), (pulled(draft=1), "pull_unreadable")):
            got = port_.pull(Answers(answer), DRAFT)
            self.assertEqual((got["fault"], got["reason"], got["node"], got["draft"]),
                             ("environment", reason, None, None), answer)

    def test_a_mark_ready_is_applied_only_as_github_reads_it_back_at_the_head(self):
        def sent(answer):
            return port_.mark(Answers(answer), NODE, HEAD)
        self.assertEqual(sent(marked())["state"], "applied")
        moved = sent(marked(head=BASE))
        self.assertEqual((moved["state"], moved["fault"], moved["reason"], moved["key"]),
                         ("failed", "superseded", "head_moved", NODE))
        for answer, why in ((marked(is_draft=True), ("failed", "environment", "not_read_back")),
                            (marked(head="5c1e2d3"), ("failed", "environment", "not_read_back")),
                            (marked(status=429), ("failed", "environment", "github_unavailable")),
                            (marked(status=404), ("failed", "environment", "not_read_back")),
                            ({"status": 200, "headers": {}, "body": "ok"}, ("failed", "environment", "not_read_back")),
                            (marked(node="PR_kwDOother"), ("failed", "environment", "not_read_back")),
                            ({"status": 200, "headers": {}, "body": {"data": {}}}, ("failed", "environment", "not_read_back")),
                            (marked(errors=[{"type": "UNPROCESSABLE"}]), ("failed", "item", "ready_refused")),
                            (marked(errors=[{"type": "RATE_LIMITED"}]), ("failed", "environment", "github_unavailable")),
                            (marked(errors=[{"type": "FORBIDDEN"}]), ("refused", "environment", "token_refused")),
                            (marked(status=401), ("refused", "environment", "token_refused")),
                            (marked(status=500), ("failed", "environment", "github_unavailable")),
                            (None, ("failed", "environment", "github_unavailable"))):
            got = sent(answer)
            self.assertEqual((got["state"], got["fault"], got["reason"], got["key"]), why + (None,), answer)


def run(name, intent="open-pull-request", status="completed", number=7, who="dev-lead", kind="issue"):
    return {"run": name, "role": who, "intent": intent, "status": status, "conclusion": "success",
            "item": {"repo": REPO, "type": kind, "number": number}}


def listed(*runs, **over):
    return dict({"complete": True, "unidentified": [], "runs": list(runs),
                 "github_ids": {r["run"]: [900 + i] for i, r in enumerate(runs)}}, **over)


def pushes(name, *keys, branch=REF, state="applied"):
    return {"schema": "applied/1", "run": name, "release": "factory/v1.0.0", "findings": [], "rulings": [],
            "effects": [{"id": "e%d" % i, "type": "push_commits", "state": state, "key": key, "reason": None,
                         "branch": branch} for i, key in enumerate(keys, 1)]}


class Pushed(unittest.TestCase):
    def read(self, runs, kept, asked=None):
        def answer(transport, repo, github_id, name, required=False):
            (asked if asked is not None else []).append((name, required))
            found = kept.get(name, (None, True))
            if found == "unanswered":
                raise github.Unanswered("no answer")
            return found
        with mock.patch.object(applied.artifacts, "applied", answer):
            return applied.pushed(object(), REPO, runs, "dev-lead", 7, REF)

    def test_the_opener_and_the_implementing_rounds_vouch_for_the_drafts_head(self):
        opener, round_ = run("r_OPEN1"), run("r_IMPL1", intent="implement")
        other = "e" * 40
        opened = dict(pushes("r_OPEN1", BASE), effects=pushes("r_OPEN1", BASE)["effects"] + [
            {"id": "e9", "type": "open_pull_request", "state": "applied", "key": "11", "reason": None}])
        kept = {"r_OPEN1": (opened, True), "r_IMPL1": (pushes("r_IMPL1", HEAD), True)}
        asked = []
        self.assertEqual(self.read(listed(opener, dict(round_, conclusion="failure")), kept, asked), ({BASE, HEAD}, True))
        # A record a Run that succeeded never uploaded was deleted; one that failed may have uploaded none.
        self.assertEqual(asked, [("r_OPEN1", True), ("r_IMPL1", False)])
        self.assertEqual(self.read(listed(opener, dict(round_, conclusion="failure")), {"r_OPEN1": (opened, True)}),
                         ({BASE}, True))
        # Another branch's push, another Role's, issue's, Intent's or item kind's Run vouches for none.
        self.assertEqual(self.read(listed(round_), {"r_IMPL1": (pushes("r_IMPL1", HEAD, branch=REF + "0"), True)}),
                         (set(), True))
        self.assertEqual(self.read(listed(round_), {"r_IMPL1": (pushes("r_IMPL1", None, state="failed"), True)}),
                         (set(), True))
        for stranger in (run("r_X1", who="pr-review"), run("r_X1", number=8), run("r_X1", intent="review-change"),
                         run("r_X1", kind="pull_request"), dict(run("r_X1"), item={"repo": "octo/other",
                                                                                  "type": "issue", "number": 7})):
            self.assertEqual(self.read(listed(stranger), {"r_X1": (pushes("r_X1", HEAD), True)}), (set(), True))
        self.assertEqual(self.read(listed(round_), {"r_IMPL1": (artifacts.EXPIRED, True)}), (set(), True))
        self.assertEqual(self.read(listed(round_), {"r_IMPL1": (pushes("r_IMPL1", other, state="already_applied"),
                                                               True)}), ({other}, True))
        # Anything else is not whole, never none.
        for runs, kept in ((listed(round_, unidentified=[{"run": "1"}]), {}), (listed(round_, complete=False), {}),
                           (listed(run("r_IMPL1", intent="implement", status="in_progress")), {}),
                           (listed(round_, github_ids={"r_IMPL1": [1, 2]}), {}), (listed(round_, github_ids={}), {}),
                           (listed(round_), {"r_IMPL1": "unanswered"}), (listed(round_), {"r_IMPL1": (None, False)}),
                           (listed(round_), {"r_IMPL1": (pushes("r_IMPL1", "5c1e2d3"), True)}),
                           (listed(round_), {"r_IMPL1": (pushes("r_IMPL1", HEAD, branch="main"), True)}), (None, {})):
            self.assertEqual(self.read(runs, kept), (set(), False), (runs, kept))
        with mock.patch.object(applied.artifacts, "applied", lambda *a, **k: (pushes("r_IMPL1", HEAD), True)):
            self.assertEqual(applied.pushed(object(), REPO, listed(round_), None, 7, REF), (set(), False))


class Records(unittest.TestCase):
    def test_a_mark_ready_is_an_effect_the_job_records_and_no_result_may_ask_for(self):
        done = json.loads((ROOT / "examples" / "applied.mark-ready.json").read_text())
        self.assertEqual((shared.errors(done, "applied"), [e["type"] for e in done["effects"]]), ([], ["mark_ready"]))
        self.assertNotIn("mark_ready", shared.SCHEMAS["effect"]["$defs"]["type"]["enum"])


if __name__ == "__main__":
    unittest.main()
