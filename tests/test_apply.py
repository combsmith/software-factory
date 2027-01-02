"""The `apply` job and the identity port (issue 194, PR 2), against a fake GitHub that answers as the trials recorded it.

Nothing here reaches the network. The JWT is signed by the system's `openssl` with a throwaway key made for the test and
handed to it through a pipe, as the job hands the App's key.
"""
from __future__ import annotations

import ast
import base64
import copy
import hashlib
import json
import os
import pathlib
import re
import subprocess
import tempfile
import unittest
import unittest.mock

from adapters import effects, github, identity
from adapters.facts import Moved
from controller import configuration, pass_
from harness import apply, apply_step, bundle, draft, engine, run, shared
from harness import task as task_
from kernel import issue as issue_kernel
from tests import support
from tests import test_issue as issues
from tools import pr_title, walk

ROOT = pathlib.Path(__file__).resolve().parent.parent
APPS = json.loads((ROOT / "config" / "apps.json").read_text())
REPO = "combsmith/software-factory"
SECRET = "a-stand-in-for-an-installation-token"


def throwaway_key() -> bytes:
    """A key made for this test alone, on `openssl`'s output and never a file."""
    return subprocess.run(["openssl", "genrsa", "2048"], capture_output=True, check=True).stdout


class GitHub:
    """A fake GitHub: answers each request it holds once, in order, and records every request it was sent."""

    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def send(self, req: dict) -> dict:
        self.sent.append(req)
        if not self.answers:
            raise github.Unanswered("nothing left")
        want, answer = self.answers.pop(0)
        if want != (req["method"], req["path"]):
            raise github.Unanswered("asked %s %s" % (req["method"], req["path"]))
        return answer


def installation(app_id=5364144, status=200) -> tuple:
    return ("GET", "/repos/%s/installation" % REPO), {"status": status, "headers": {}, "body": {"id": 172571064,
                                                                                               "app_id": app_id}}


def minted(status=201, **over) -> tuple:
    body = {"token": SECRET, "expires_at": "2026-10-22T13:00:00Z",
            "permissions": {"pull_requests": "write", "metadata": "read"}, "repository_selection": "selected",
            "repositories": [{"full_name": REPO, "name": "software-factory"}]}
    body.update(over)
    return ("POST", "/app/installations/172571064/access_tokens"), {"status": status, "headers": {}, "body": body}


def claims(jwt: str) -> tuple:
    head, body, _ = jwt.split(".")
    pad = lambda s: s + "=" * (-len(s) % 4)
    return (json.loads(base64.urlsafe_b64decode(pad(head))), json.loads(base64.urlsafe_b64decode(pad(body))))


class Identity(unittest.TestCase):
    def test_the_jwt_is_signed_by_openssl_through_a_pipe_and_never_a_file(self):  # ruling 6
        key = throwaway_key()
        token = identity.jwt(5364144, key, 1_700_000_000)
        head, body = claims(token)
        self.assertEqual(head, {"alg": "RS256", "typ": "JWT"})
        self.assertEqual(body, {"iat": 1_700_000_000 - 60, "exp": 1_700_000_000 + 540, "iss": 5364144})
        # The signature is the key's, over the header and the claims as sent.
        public = subprocess.run(["openssl", "rsa", "-pubout"], input=key, capture_output=True, check=True).stdout
        signed_part, signature = token.rsplit(".", 1)
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "pub.pem").write_bytes(public)
            (pathlib.Path(d) / "sig").write_bytes(base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4)))
            ok = subprocess.run(["openssl", "dgst", "-sha256", "-verify", "pub.pem", "-signature", "sig"], cwd=d,
                                input=signed_part.encode(), capture_output=True)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        # openssl is given the key's descriptor, its own environment and the message, and no path of a file.
        seen = []

        def run(args, **kw):
            seen.append((args, kw))
            return subprocess.CompletedProcess(args, 0, b"signature", b"")
        self.assertEqual(identity.signed(b"m", key, run=run), b"signature")
        args, kw = seen[0]
        self.assertEqual(args[:4] + args[5:], ["openssl", "dgst", "-sha256", "-sign", "-binary"])
        self.assertRegex(args[4], r"^/dev/fd/[0-9]+$")
        self.assertEqual((kw["pass_fds"], kw["input"], kw["env"]), ((int(args[4].split("/")[-1]),), b"m",
                                                                    {"PATH": "/usr/bin:/bin"}))
        # What cannot be a key, or cannot sign, is refused by a code that names no key.
        for bad in (b"", "a string", b"x" * (identity.KEY_MOST + 1)):
            with self.assertRaisesRegex(identity.Refused, "^key_unreadable$"):
                identity.signed(b"m", bad)
        with self.assertRaisesRegex(identity.Refused, "^key_cannot_sign$"):
            identity.signed(b"m", b"no key, in no format openssl reads\n")
        for code, out in ((0, b""), (1, b"half a signature")):
            with self.assertRaisesRegex(identity.Refused, "^key_cannot_sign$"):
                identity.signed(b"m", key, run=lambda a, **k: subprocess.CompletedProcess(a, code, out, b""))
        for app_id, now in ((0, 1), (True, 1), ("5364144", 1), (5364144, 1.5)):
            with self.assertRaises(identity.Refused):
                identity.jwt(app_id, key, now, sign=lambda m, k: b"s")

    def test_a_token_is_narrowed_to_the_permissions_its_effects_need(self):  # ruling 6
        review = APPS["apps"]["pr-review"]
        self.assertEqual(identity.permissions(review, APPS["needs"], ["submit_review", "comment", "submit_review"]),
                         {"pull_requests": "write"})
        self.assertEqual(identity.permissions(review, APPS["needs"], []), {})
        # An Effect whose need waits or is not in the table, or that the App was not granted, is never minted for: the
        # queue's acts take contents: write, which the queue App holds and the reviewer's App does not (issue 381).
        needs = dict(APPS["needs"], **{"effect:create_check_run": {"waits_on": "the grant"}})
        for effects, table, code in ((["assign"], APPS["needs"], "effect_not_grantable"),
                                     (["create_check_run"], needs, "effect_not_grantable"),
                                     (["enqueue_merge"], APPS["needs"], "effect_not_granted")):
            with self.assertRaisesRegex(identity.Refused, "^%s$" % code):
                identity.permissions(review, table, effects)
        for app in (APPS["apps"]["reader"], APPS["apps"]["controller"],
                    dict(review, permissions=dict(review["permissions"],
                                                  pull_requests={"level": "read", "needs": ["effect:submit_review"]})),
                    dict(review, permissions=dict(review["permissions"],
                                                  pull_requests={"level": "write", "needs": ["effect:comment"]}))):
            with self.assertRaisesRegex(identity.Refused, "^effect_not_granted$"):
                identity.permissions(app, APPS["needs"], ["submit_review"])
        # A read need and a write need on one permission ask for it once, at write.
        both = dict(APPS["needs"], **{"effect:comment": {"permission": "pull_requests", "level": "read"}})
        self.assertEqual(identity.permissions(review, both, ["comment", "submit_review"]), {"pull_requests": "write"})
        self.assertEqual(identity.permissions(review, both, ["comment"]), {"pull_requests": "read"})
        # A grant of no level, or an App with no grants, is no grant (Muse's read).
        for app in (dict(review, permissions=dict(review["permissions"], pull_requests={"needs": ["effect:submit_review"]})),
                    {k: v for k, v in review.items() if k != "permissions"}):
            with self.assertRaisesRegex(identity.Refused, "^effect_not_granted$"):
                identity.permissions(app, APPS["needs"], ["submit_review"])
        for level in ("admin", None):
            odd = dict(APPS["needs"], **{"effect:submit_review": {"permission": "pull_requests", "level": level}})
            with self.assertRaisesRegex(identity.Refused, "^effect_not_grantable$"):
                identity.permissions(review, odd, ["submit_review"])
        first = dict(APPS["needs"], **{"effect:submit_review": {"permission": "pull_requests", "level": "read"}})
        self.assertEqual(identity.permissions(review, first, ["comment", "submit_review"]), {"pull_requests": "write"})

    def test_a_token_is_minted_for_the_one_repo_and_held_to_what_was_asked(self):  # ruling 6
        review = APPS["apps"]["pr-review"]
        hub = GitHub(installation(), minted())
        token = identity.mint(hub, review, REPO, {"pull_requests": "write"})
        self.assertEqual(token.reveal(), SECRET)
        self.assertEqual(hub.sent[1]["body"], {"repositories": ["software-factory"],
                                               "permissions": {"pull_requests": "write"}})
        # The token never says what it is.
        self.assertNotIn(SECRET, repr(token) + str(token) + json.dumps(token.permissions))
        for answers in ((installation(app_id=1), minted()), (installation(status=404), minted()),
                        (installation(), minted(status=422)), (installation(), minted(repository_selection="all")),
                        (installation(), minted(permissions={"pull_requests": "write", "metadata": "read",
                                                             "contents": "read"})),
                        (installation(), minted(repositories=[{"full_name": "combsmith/other"}])),
                        (installation(), minted(repositories=[])), (installation(), minted(token="two words")),
                        (installation(), minted(token=None))):
            with self.assertRaises(identity.Refused) as caught:
                identity.mint(GitHub(*answers), review, REPO, {"pull_requests": "write"})
            self.assertNotIn(SECRET, str(caught.exception))
        # No answer, or an id that is no number, is refused; a token made other than asked is revoked first.
        for answers, code in (((), "installation_unreadable"), ((installation(),), "token_refused")):
            with self.assertRaisesRegex(identity.Refused, "^%s$" % code):
                identity.mint(GitHub(*answers), review, REPO, {"pull_requests": "write"})
        odd = installation()
        odd[1]["body"]["id"] = "172571064"
        with self.assertRaisesRegex(identity.Refused, "^installation_unreadable$"):
            identity.mint(GitHub(odd), review, REPO, {"pull_requests": "write"})
        revoked = GitHub((("DELETE", "/installation/token"), {"status": 204, "headers": {}, "body": None}))
        for wide in (minted(repository_selection="all"), minted(repositories=None)):
            with self.assertRaisesRegex(identity.Refused, "^token_not_as_asked$"):
                identity.mint(GitHub(installation(), wide), review, REPO, {"pull_requests": "write"},
                              as_token=lambda value: revoked)
        self.assertEqual([r["method"] for r in revoked.sent], ["DELETE", "DELETE"])
        for repo, wanted in (("combsmith", {"pull_requests": "write"}), ("a/b/c", {"pull_requests": "write"}),
                             (REPO, {})):
            with self.assertRaisesRegex(identity.Refused, "^token_unreadable$"):
                identity.mint(GitHub(), review, repo, wanted)

    def test_a_token_is_revoked_only_when_github_says_so(self):  # ruling 6
        gone = ("DELETE", "/installation/token")
        self.assertTrue(identity.revoke(GitHub((gone, {"status": 204, "headers": {}, "body": None}))))
        self.assertFalse(identity.revoke(GitHub((gone, {"status": 404, "headers": {}, "body": None}))))
        self.assertFalse(identity.revoke(GitHub()))


RUN = "r_01JA7Q"
RELEASE = "factory/v0.3.1"
HEAD = "9f1c2d3e4b5a69788796a5b4c3d2e1f0a9b8c7d6"
NOW = "2026-10-11T13:00:00Z"
ROLE = json.loads((ROOT / "examples" / "role.owner.json").read_text())
RUBRIC = json.loads((ROOT / "config" / "rubric-pr-review.json").read_text())
AUTHORITY = json.loads((ROOT / "config" / "authority.json").read_text())
RESULT = json.loads((ROOT / "examples" / "result.json").read_text())
ADVISORY = json.loads((ROOT / "config" / "harness.json").read_text())["advisory"]


def part(name: str, *hunks, before=None) -> str:
    """One file's part of a diff as git writes it, `name` as it follows `+++ `, each hunk `(first, rows)` on the head's
    side, its rows as git writes them."""
    head = ["diff --git a/x b/x\n", "--- %s\n" % (before or "a/x"), "+++ %s\n" % name]
    for first, rows in hunks:
        old = sum(r[:1] in " -" for r in rows)
        new = sum(r[:1] in " +" for r in rows)
        head.append("@@ -%d,%d +%d,%d @@\n" % (first, old, first, new))
        head += [r + "\n" for r in rows]
    return "".join(head)


def diff(*parts) -> dict:
    """The Task's diff, numbered as the model is given it (decision 0137)."""
    return {"id": "diff:aaaa", "trust": "outside", "source": "a-person",
            "body": "".join(task_.numbered(p) for p in parts)}


# The example Result's Findings on lines of the change: kernel/decide.py's 86 to 96, tests/test_decide.py's 405 to 415.
PARTS = (part("b/kernel/decide.py", (86, [" a"] * 4 + ["-b", "+c"] + [" d"] * 6)),
         part("b/tests/test_decide.py", (405, ["+e"] * 11)))
DIFF = diff(*PARTS)
# The same diff's bytes as the item is read again, and their content id, for the Job, which builds the Task's diff again.
RAW = "".join(PARTS).encode()
RAW_ID = "sha256:" + hashlib.sha256(RAW).hexdigest()


def the_task(**over) -> dict:
    """The Task of Run RUN: the review Intent on the content the Kernel admits on support's facts, with a diff that
    holds the example Result's Findings' lines."""
    t = {"schema": "task/1", "run": RUN, "release": RELEASE, "role": "pr-review", "intent": "review-change",
         "item": dict(support.ITEM), "content_id": "sha256:aaaa", "findings": [], "texts": [DIFF],
         "limits": {"turns": 8, "repair_turns": 1, "seconds": 600, "cost_ceiling_usd": 2.0, "effort": "medium"}, "tier": "standard",
         "permitted_effects": ["submit_review", "create_check_run"], "result_schema": "result/1", "omitted": []}
    t.update(over)
    return t


def result(**over) -> dict:
    r = json.loads(json.dumps(RESULT))
    r.update(run=RUN, release=RELEASE)
    r.update(over)
    return r


def showing(*findings) -> list:
    """`result/1`'s `shown` as the Harness fills it for a Task that showed these Findings."""
    return [{"finding": f, "text": "sha256:" + hashlib.sha256(f.encode()).hexdigest()} for f in findings]


# The advisory reviewer's thread the example Result's first Finding adopts.
ADOPTED = support.thread("PRRT_kw1", name="coderabbit", can_write=False, severity=None, category=None)


def the_facts(**over) -> dict:
    """support's facts of a change that holds the files the example Result's Findings name, with the advisory
    reviewer's thread its first Finding adopts among the threads."""
    over.setdefault("changed_paths", [support.changed(f["location"]["path"]) for f in RESULT["findings"]])
    over["threads"] = [ADOPTED] + over.get("threads", [])
    return support.facts(**over)


def runs(status="in_progress") -> list:
    """The run records read again: this Run's own, still in progress, which the Kernel is asked without."""
    return [support.run(name=RUN, status=status, at="2026-10-11T12:58:00Z")]


def covering(facts: dict) -> dict:
    """A Task's diff whose hunks hold lines 1 to 500 of each file the facts say the change holds."""
    return diff(*(part("b/" + c["path"], (1, ["+x"] * 500)) for c in facts.get("changed_paths") or ()))


# An issue's Run's comment, after its push and its opening.
LATER = {"id": "e3", "on": "item", "body": "Opened the draft."}


def refused(task=None, res=None, facts=None, records=None, context=None, rubric=RUBRIC, role=ROLE, github_run=4242,
            kernel=support.CONFIG):
    facts = facts or the_facts()
    return apply.refusal(task or the_task(texts=[covering(facts)]), res or result(), facts,
                         runs() if records is None else records,
                         support.context(active_runs=1) if context is None else context, kernel, NOW, role,
                         rubric, AUTHORITY, ADVISORY, github_run, lines=True)


def read_back(task, res, **over) -> list:
    """What the effects port reads back for each Effect asked: the review and its comments' threads, the check run
    and its annotations."""
    out = []
    for effect_id, kind, req in apply.requests(task, res, HEAD, ROLE):
        if kind == "submit_review":
            back = {"state": "applied", "key": "PRR_kwDOA7",
                    "surfaces": {c["finding"]: "PRRT_kw%d" % i for i, c in enumerate(req["comments"], 7)}}
        elif kind == "create_check_run":
            back = {"state": "applied", "key": "CR_kwDOA7",
                    "surfaces": {a["finding"]: "CR_kwDOA7:%s" % a["finding"] for a in req["annotations"]}}
        else:
            back = {"state": "applied", "key": "K_%s" % effect_id, "surfaces": {}}
        back.update(over.get(effect_id, {}))
        out.append((effect_id, kind, back))
    return out


class Apply(unittest.TestCase):
    def test_a_result_on_the_item_as_admitted_is_written_and_recorded_from_what_was_read_back(self):  # rulings 5, 7
        task, res = the_task(), result()
        self.assertIsNone(refused())
        asked = apply.requests(task, res, HEAD, ROLE)
        self.assertEqual([(e, k) for e, k, _ in asked], [("e1", "submit_review"), ("e2", "create_check_run")])
        review, check = asked[0][2], asked[1][2]
        # A review is a comment on the commit the Decision admitted, so a Role's review never approves.
        self.assertEqual((review["commit"], review["event"], review["body"]), (HEAD, "COMMENT", ""))
        self.assertEqual(review["comments"], [{"path": "kernel/decide.py", "start_line": 88, "end_line": 94,
                                               "finding": "n1", "body": res["effects"]["submit_review"][0]["comments"][0]["body"]}])
        # A review with no comment and no body is sent apply's fixed line, never an empty body GitHub refuses (#1716).
        bare = copy.deepcopy(res)
        bare["effects"]["submit_review"][0]["comments"] = []
        for blank in (None, "", "  \n"):
            bare["effects"]["submit_review"][0]["body"] = blank
            self.assertEqual(apply.requests(task, bare, HEAD, ROLE)[0][2]["body"],
                             "This review raises no new finding that gates.")
        bare["effects"]["submit_review"][0]["body"] = "One line."
        self.assertEqual(apply.requests(task, bare, HEAD, ROLE)[0][2]["body"], "One line.")
        said = copy.deepcopy(res)
        said["effects"]["submit_review"][0]["body"] = "One line."
        self.assertEqual(apply.requests(task, said, HEAD, ROLE)[0][2]["body"], "One line.")
        # A check run's name, conclusion and key are apply's, from the Task's Role and Run.
        self.assertEqual((check["commit"], check["name"], check["conclusion"], check["external_id"]),
                         (HEAD, "factory / pr-review", "success", "%s:e2" % RUN))
        record = apply.applied(task, res, read_back(task, res), ROLE)
        self.assertEqual(shared.errors(record, "applied"), [])
        self.assertEqual([(e["id"], e["state"], e["key"], e["reason"]) for e in record["effects"]],
                         [("e1", "applied", "PRR_kwDOA7", None), ("e2", "applied", "CR_kwDOA7", None)])
        # Each Finding is written whole from where it was read back, its id from the source and the surface.
        n1, n2 = record["findings"]
        self.assertEqual((n1["surface"], n1["id"], n1["source"], n1["content_id"], n1["adopted_from"]),
                         ({"type": "thread", "key": "PRRT_kw7"}, apply.finding_id("pr-review", n1["surface"]),
                          {"lens": "pr-review", "kind": "role", "actor": "combsmith-sf-pr-review[bot]"}, "sha256:aaaa",
                          res["findings"][0]["adopted_from"]))
        self.assertEqual((n2["surface"], n2["category"], n2["severity"]),
                         ({"type": "annotation", "key": "CR_kwDOA7:n2"}, "delivery", "minor"))
        self.assertNotEqual(n1["id"], apply.finding_id("pr-review", {"type": "thread", "key": "PRRT_kw8"}))
        self.assertEqual(apply.outcome(task, record), {"schema": "outcome/1", "run": RUN, "release": RELEASE,
                                                       "outcome": None, "reason": None})
        # Recovered by its key, an Effect already written is recorded so.
        again = apply.applied(task, res, read_back(task, res, e1={"state": "already_applied"}), ROLE)
        self.assertEqual(again["effects"][0]["state"], "already_applied")

    def test_a_change_under_the_run_writes_nothing_and_is_superseded(self):  # ruling 5, I-21, I-38
        hold = support.labelled("factory:hold")
        other = support.run(name="r_01JA7Z", status="in_progress", at="2026-10-11T12:59:00Z")
        for over, code in (({"facts": the_facts(state="closed")}, "item_closed"),
                           ({"facts": the_facts(state="merged")}, "item_closed"),
                           ({"facts": the_facts(content_id="sha256:bbbb")}, "content_moved"),
                           ({"context": support.context(paused=True, active_runs=1)}, "paused"),
                           ({"context": support.context(paused=None, active_runs=1)}, "pause_unreadable"),
                           ({"facts": the_facts(label_events=[hold])}, "item_held"),
                           ({"records": runs() + [other]}, "not_admitted"),
                           ({"task": the_task(intent="adjudicate-findings")}, "not_admitted"),
                           ({"task": the_task(role="dev-lead")}, "not_admitted")):
            self.assertEqual(refused(**over)[:2], ("superseded", code), code)
        # A Run listed before its name defers, but this one's own, by its GITHUB_RUN_ID (decision 0036).
        listed = lambda *ids: support.context(active_runs=1, unidentified_runs=[
            {"run": i, "created_at": "2026-10-11T12:58:00Z", "status": "in_progress"} for i in ids])
        self.assertIsNone(refused(context=listed("4242")))
        self.assertEqual(refused(context=listed("4242", "4243"))[:2], ("superseded", "not_admitted"))
        self.assertEqual(refused(context=listed("4242"), github_run=4243)[:2], ("superseded", "not_admitted"))
        # The records port gives the id as digits, and the job may be given its own as a number: the same id either way.
        self.assertIsNone(refused(context=listed("4242"), github_run=4242))
        self.assertEqual(refused(context=listed("4242"), github_run=None)[:2], ("superseded", "not_admitted"))
        # A count of active Runs that cannot be this Run's is left as read, and the Kernel defers on it (Argon's read).
        for count in (True, -1, None):
            self.assertEqual(refused(context=support.context(active_runs=count))[:2], ("superseded", "not_admitted"), count)
        self.assertIsNone(refused(context=support.context(active_runs=0)))
        # This Run, in progress, is left out of the Runs and of those counted active, or the Kernel admits nothing.
        self.assertIsNone(refused(context=support.context(active_runs=1)))
        full = support.context(active_runs=support.CONFIG["limits"]["org_max_active_runs"])
        self.assertIsNone(refused(context=full))
        self.assertEqual(refused(context=full, records=runs("completed"))[:2], ("superseded", "not_admitted"))

    def test_an_issues_run_is_asked_of_the_issue_kernel_again_before_it_writes(self):  # issue 838, decision 0226
        d = "d" * 40

        def asked(given, task=None, facts=None, res=None, permitted=("comment",)):
            task = dict(given["task"] if task is None else task, permitted_effects=list(permitted))
            return apply.refusal(task, res or Opening.answer(comment=[LATER]), facts or given["facts"], given["records"],
                                 support.context(active_runs=1), given["kernel"], NOW, ROLE, None, AUTHORITY, ADVISORY,
                                 4242, lines=False)
        given = Opening.issued()
        issued = Opening.read
        # Still admitted, it goes on, so with the default branch moved.
        self.assertIsNone(asked(given))
        self.assertIsNone(asked(given, facts=issued(base_head="c" * 40)))
        # A change under it is refused.
        ready = issues.READIED_BY_A_PERSON
        for facts, code in ((issued(branch_head=d, branch_pushed=True), "not_admitted"),
                            (issued(content_id="sha256:bbbb"), "content_moved"),
                            (issued(label_events=ready + [issues.unlabelled(issues.READY, minute=3)]), "not_admitted"),
                            (issued(label_events=ready + [issues.labelled(issues.HOLD, minute=3)]), "item_held")):
            self.assertEqual(asked(given, facts=facts)[:2], ("superseded", code), code)
        # The base stands on both admissions or on neither.
        bare = {k: v for k, v in given["task"].items() if k != "base_head"}
        self.assertEqual(asked(given, task=bare)[:2], ("superseded", "not_admitted"))
        # The issue Kernel's own code is carried beside not_admitted.
        self.assertEqual(asked(given, facts=issued(base_head=None)), ("superseded", "not_admitted", "base_unreadable"))
        # Facts of another item, or an item of neither type, are asked of no Kernel.
        other = dict(Opening.ISSUE, number=839)
        self.assertEqual(asked(given, facts=issued(item=other)), ("superseded", "not_admitted"))
        odd = dict(Opening.ISSUE, type="discussion")
        self.assertEqual(asked(given, task=dict(given["task"], item=odd), facts=issued(item=odd)),
                         ("superseded", "not_admitted"))
        # So on a pull request's facts.
        for item in (dict(ITEM, number=ITEM["number"] + 1), dict(ITEM, type="discussion")):
            facts = the_facts(item=item)
            task = the_task(texts=[covering(facts)], **({"item": item} if item["type"] != ITEM["type"] else {}))
            self.assertEqual(refused(task=task, facts=facts), ("superseded", "not_admitted"), item)
        # An implementing Run goes on; one whose Task lost its pull request does not.
        drafted = Opening.implementing(d)
        self.assertEqual((drafted["task"]["pull_request"], drafted["task"]["branch_head"]), (11, d))
        self.assertIsNone(asked(drafted))
        unlinked = {k: v for k, v in drafted["task"].items() if k != "pull_request"}
        self.assertEqual(asked(drafted, task=unlinked)[:2], ("superseded", "not_admitted"))
        # The Task carries the admission's base and pull request from the pass record.
        role = dict(ROLE, name="dev-lead", intents=[
            dict(ROLE["intents"][0], name="open-pull-request", permitted_effects=["push_commits", "open_pull_request"]),
            dict(ROLE["intents"][0], name="implement", permitted_effects=["push_commits"])])
        for example in ("issue-decision.the-first-opening-run.json", "issue-decision.an-implementing-run.json"):
            record = json.loads((ROOT / "examples" / "pass.json").read_text())
            admit = json.loads((ROOT / "examples" / example).read_text())
            record["issues"][0].update(run="r_01JA7W", decision=admit)
            task = apply.admitted(record, "r_01JA7W", role, [])
            carried = ("pull_request", "branch_head", "base_head")
            self.assertEqual({k: task[k] for k in carried if k in task},
                             {k: admit["admit"][k] for k in carried if k in admit["admit"]}, example)
            self.assertTrue({"pull_request", "base_head"} & set(task), example)
        # An issue has no threads and holds no change, even where its facts list them.
        listing = dict(given["facts"], threads=[support.thread("PRRT_kw7")],
                       changed_paths=[support.changed(f["location"]["path"]) for f in RESULT["findings"]])
        for facts in (given["facts"], listing):
            self.assertEqual(asked(given, facts=facts, res=Opening.answer(comment=[dict(LATER, on="PRRT_kw7")])),
                             ("item", "thread_not_on_item"))
            self.assertEqual(asked(given, facts=facts, res=result(), permitted=("submit_review", "create_check_run")),
                             ("item", "finding_not_on_change"))

    def test_an_issues_run_is_asked_again_with_the_kernel_the_pass_asked(self):  # issue 838, decision 0218
        # With the App names as written, not as the pass gives them, the Controller's label does not count.
        written = issues.config(intents=issues.intents(investigate={"role": ROLE["name"], "app": "an-analyst"}),
                                label_apps={k: v[:-5] for k, v in issues.SERVED["label_apps"].items()})
        config = dict(configuration.load(ROOT, RELEASE, "pr-review"), kernel=written)
        told = apply_step.asked_of(config, Opening.ISSUE)
        self.assertEqual(told, dict(pass_.issue_config(written), lifecycle=config["lifecycles"]["issue"]))
        given = Opening.issued(issues.INVESTIGATE, kernel=told, label_events=[issues.labelled(issues.TRIAGE, issues.CONTROLLER)])
        for kernel, why in ((told, None), (dict(written, lifecycle=told["lifecycle"]), "label_not_counted")):
            got = apply.refusal(dict(given["task"], permitted_effects=["comment"]), Opening.answer(comment=[LATER]),
                                given["facts"], given["records"], support.context(active_runs=1), kernel, NOW, ROLE,
                                None, AUTHORITY, ADVISORY, 4242, lines=False)
            self.assertEqual(got and got[-1], why)

    def test_a_run_the_kernel_no_longer_admits_is_refused_with_the_reason_it_gave(self):  # issue 2316
        other = support.run(name="r_01JA7Z", status="in_progress", at="2026-10-11T12:59:00Z")
        full = support.context(active_runs=support.CONFIG["limits"]["org_max_active_runs"])
        for over, code in (({"records": runs() + [other]}, "awaiting_review"),
                           ({"context": support.context(active_runs=True)}, "capacity_unreadable"),
                           ({"context": full, "records": runs("completed")}, "concurrency")):
            self.assertEqual(refused(**over), ("superseded", "not_admitted", code), code)
        # A reason that is no code is left out: no text reaches the record.
        for said in ("Mergeable Unreadable", "mergeable unreadable", "", None):
            with unittest.mock.patch.object(apply, "decide", lambda *a: {"outcome": "defer", "reason": said}):
                self.assertEqual(refused(), ("superseded", "not_admitted"), said)
        # Every other change under the Run is its code alone.
        self.assertEqual(refused(facts=the_facts(state="closed")), ("superseded", "item_closed"))

    def test_a_result_not_the_runs_or_not_completed_writes_nothing(self):  # ruling 5
        for over, want in (({"run": "r_01JA7Z"}, ("item", "result_not_the_runs")),
                           ({"release": "factory/v0.3.2"}, ("item", "result_not_the_runs")),
                           ({"status": "failed", "reason": "result_invalid"}, ("item", "result_invalid")),
                           ({"status": "failed", "reason": "task_too_large"}, ("item", "task_too_large")),
                           # An attempt on its item: it can't be told from a model that gave none (decision 0121).
                           ({"status": "failed", "reason": "no_answer"}, ("item", "no_answer")),
                           # So is one another model answered: an item's text can call a fallback (decision 0147).
                           ({"status": "failed", "reason": "engine_model"}, ("item", "engine_model")),
                           # So is a Run never asked because a Finding it lists could not be shown: an edited comment
                           # is the thread's own state, which anyone who can write may make (issue 856).
                           ({"status": "failed", "reason": "findings_not_shown"}, ("item", "findings_not_shown")),
                           # So is an opening never asked because the item's texts left its issue no room (issue 2434).
                           ({"status": "failed", "reason": "issue_not_whole"}, ("item", "issue_not_whole")),
                           ({"status": "failed", "reason": "engine_failed"}, ("environment", "engine_failed")),
                           # The provider's own limit is capacity, which defers every model Run (issue 2561).
                           ({"status": "failed", "reason": "engine_rate_limited"}, ("capacity", "engine_rate_limited")),
                           # A timeout cannot tell a slow provider from a slow item (issue 433, until issue 314).
                           ({"status": "failed", "reason": "engine_timeout"}, ("environment", "engine_timeout")),
                           ({"status": "failed", "reason": "credential_missing"}, ("environment", "credential_missing")),
                           ({"status": "incomplete", "reason": "change_not_reviewed_whole"},
                            ("item", "change_not_reviewed_whole")),
                           ({"status": "refused", "reason": None}, ("item", "refused"))):
            self.assertEqual(refused(res=result(**over)), want, over)

    def test_a_reason_is_one_of_the_engines_codes_and_one_its_status_may_give(self):  # issue 567
        model = [(s, r) for s, rs in engine.MODEL_REASONS.items() for r in rs]
        self.assertEqual(model, [("incomplete", "change_not_reviewed_whole"), ("refused", "task_not_a_review"),
                                 ("refused", "issue_asks_nothing"), ("refused", "round_changes_nothing")])
        for status, reason in model:
            self.assertEqual(refused(res=result(status=status, reason=reason)), ("item", reason), reason)
            self.assertEqual(refused(res=result(status=status, reason=None)), ("item", status), status)
            # The model's code on a failed Result, or the Harness's on the model's status, is no reason it gives.
            self.assertEqual(refused(res=result(status="failed", reason=reason)), ("item", "reason_not_the_status"))
            for code in engine.HARNESS_REASONS:
                self.assertEqual(refused(res=result(status=status, reason=code)), ("item", "reason_not_the_status"),
                                 code)
        other = [r for s, r in model if s != "incomplete"]
        self.assertEqual(refused(res=result(status="incomplete", reason=other[0])), ("item", "reason_not_the_status"))
        for code in engine.HARNESS_REASONS:
            self.assertNotEqual(refused(res=result(status="failed", reason=code))[1], "reason_not_the_status", code)
            self.assertEqual(refused(res=result(status="superseded", reason=code)), ("item", "reason_not_the_status"))
        # A completed Result gives no reason, of anyone's: its Effects are not written.
        for code in [r for _, r in model] + list(engine.HARNESS_REASONS):
            self.assertEqual(refused(res=result(reason=code)), ("item", "reason_not_the_status"), code)
        # result/1 holds a reason to these codes alone, or none, and the CLI is handed the model's alone.
        schema = shared.SCHEMAS["result"]["properties"]["reason"]
        self.assertEqual(schema["enum"], [None] + [r for _, r in model] + list(engine.HARNESS_REASONS))
        for code in ("turns_spent", "no_rule_added", "", "Result_invalid", "result invalid"):
            self.assertNotEqual(shared.errors(result(status="incomplete", reason=code), "result"), [], code)
        for code in schema["enum"]:
            self.assertEqual(shared.errors(result(status="failed", reason=code), "result"), [], code)
        handed = engine.handed(the_task())["properties"]["reason"]
        # A review is handed the review's refusal alone, never the author's (issue 2434).
        self.assertEqual(handed, {"type": ["string", "null"],
                                  "enum": [None] + [r for s, r in model if r == "task_not_a_review" or s != "refused"]})

    def test_a_findings_lines_are_held_last_and_left_out_only_when_asked(self):  # issue 573
        # A Finding's lines are the last check, the one that needs the diff: a Result another check refuses is refused
        # for that, though its lines are off every hunk too; and refusal asked to leave the lines out leaves them out.
        off = result()
        off["findings"][0]["location"].update(start_line=1, end_line=2)
        self.assertEqual(refused(task=the_task(), res=off), ("item", "finding_not_in_hunk"))
        n1 = off["findings"][0]
        stranger = dict(off, findings=[dict(n1, adopted_from=dict(n1["adopted_from"], lens="muse"))] + off["findings"][1:])
        self.assertEqual(refused(task=the_task(), res=stranger), ("item", "adopted_lens_not_advisory"))
        # After the Dispositions too: a Result with a Disposition on no Finding of the Task is refused for that.
        astray = dict(off, dispositions=[{"finding": "f_1234567890abcdef", "decision": {"result": "accepted"}}])
        self.assertEqual(refused(task=the_task(), res=astray), ("item", "disposition_of_no_finding"))
        facts = the_facts()
        self.assertIsNone(apply.refusal(the_task(), off, facts, runs(),
                                        support.context(active_runs=1), support.CONFIG, NOW, ROLE, RUBRIC, AUTHORITY,
                                        ADVISORY, 4242, lines=False))
        # By default the lines are held too, so a caller that forgets to say fails closed.
        self.assertEqual(apply.refusal(the_task(), off, facts, runs(), support.context(active_runs=1), support.CONFIG,
                                       NOW, ROLE, RUBRIC, AUTHORITY, ADVISORY, 4242), ("item", "finding_not_in_hunk"))
        self.assertEqual(apply.off_hunks(the_task(), off), "finding_not_in_hunk")
        # A Task that carries no diff, as apply.admitted gives one, holds no line; asked to hold the lines of one,
        # refusal refuses it as the Factory's slip, whatever the Result posts, and the Role is never charged for it.
        bare = {k: v for k, v in the_task().items() if k != "texts"}
        self.assertEqual(apply.off_hunks(bare, result()), "finding_not_in_hunk")
        self.assertIsNone(apply.off_hunks(bare, result(findings=[], effects={})))
        for res in (result(), off, result(findings=[], effects={}, coverage=[])):
            self.assertEqual(apply.refusal(bare, res, facts, runs(), support.context(active_runs=1), support.CONFIG, NOW,
                                           ROLE, None, AUTHORITY, ADVISORY, 4242), ("environment", "diff_not_given"))
        # Left out, the lines need no diff, and what the other checks let through is let through.
        self.assertIsNone(apply.refusal(bare, result(), facts, runs(), support.context(active_runs=1), support.CONFIG,
                                        NOW, ROLE, RUBRIC, AUTHORITY, ADVISORY, 4242, lines=False))
        # The other checks come first: a Result refused for itself is refused for that, diff or none.
        astray = result(dispositions=[{"finding": "f_1234567890abcdef", "decision": {"result": "accepted"}}])
        for res, want in ((result(run="r_01JA7Z"), "result_not_the_runs"),
                          (result(reason="change_not_reviewed_whole"), "reason_not_the_status"),
                          (result(status="incomplete", reason="change_not_reviewed_whole"), "change_not_reviewed_whole"),
                          (result(coverage=result()["coverage"][1:]), "uncovered"),
                          (result(findings=[dict(n1, adopted_from=dict(n1["adopted_from"], lens="muse"))]
                                  + result()["findings"][1:]), "adopted_lens_not_advisory"),
                          (astray, "disposition_of_no_finding")):
            self.assertEqual(apply.refusal(bare, res, facts, runs(), support.context(active_runs=1), support.CONFIG,
                                           NOW, ROLE, RUBRIC, AUTHORITY, ADVISORY, 4242), ("item", want), want)
        self.assertEqual(shared.errors(json.loads((ROOT / "examples" / "outcome.diff-not-given.json").read_text()),
                                       "outcome"), [])
        self.assertIsNone(apply.off_hunks(the_task(), result()))

    def test_a_findings_lines_are_on_one_hunk_of_its_file_on_the_heads_side(self):  # issue 567
        decide = lambda *hunks, name="b/kernel/decide.py", before=None: part(name, *hunks, before=before)
        tests = part("b/tests/test_decide.py", (405, ["+e"] * 11))

        def placed(start, end=None, path="kernel/decide.py", *parts, texts=None):
            res = result()
            where = res["findings"][0]["location"]
            where.update(path=path, start_line=start)
            where.pop("end_line")
            if end is not None:
                where["end_line"] = end
            task = the_task(texts=[diff(*parts)] if texts is None else texts)
            # On a path the change holds (decision 0145), so that only its lines are judged here.
            return refused(task=task, res=res, facts=the_facts(changed_paths=[
                support.changed(path), support.changed("tests/test_decide.py")]))
        whole = decide((86, [" a"] * 4 + ["-b", "+c"] + [" d"] * 6))
        # Lines 86 to 96 of the head's file: a removed line is none of them.
        for start, end in ((86, 96), (86, None), (96, None), (88, 94)):
            self.assertIsNone(placed(start, end, "kernel/decide.py", whole, tests), (start, end))
        for start, end in ((85, 96), (86, 97), (85, None), (97, None), (1, 1000)):
            self.assertEqual(placed(start, end, "kernel/decide.py", whole, tests), ("item", "finding_not_in_hunk"),
                             (start, end))
        # Two hunks: a Finding is on one of them, never across the lines between.
        two = decide((86, [" a"] * 5), (95, ["+b"] * 2))
        for start, end in ((86, 90), (95, 96), (90, None)):
            self.assertIsNone(placed(start, end, "kernel/decide.py", two, tests), (start, end))
        for start, end in ((88, 95), (91, None), (94, None), (97, None)):
            self.assertEqual(placed(start, end, "kernel/decide.py", two, tests), ("item", "finding_not_in_hunk"),
                             (start, end))
        # A hunk that only removes holds no line of the head's file, and a deleted file none.
        self.assertEqual(placed(86, None, "kernel/decide.py", decide((86, ["-a"] * 3)), tests),
                         ("item", "finding_not_in_hunk"))
        self.assertEqual(placed(1, None, "kernel/decide.py", decide((1, ["-a"] * 3), name="/dev/null",
                                                                  before="a/kernel/decide.py"), tests),
                         ("item", "finding_not_in_hunk"))
        # A file the Task's diff does not hold has no line of the change, and a Task with no diff has none.
        self.assertEqual(placed(88, 94, "kernel/decide.py", tests), ("item", "finding_not_in_hunk"))
        self.assertEqual(placed(88, 94, texts=[]), ("item", "finding_not_in_hunk"))
        # The annotation is held as the review comment is.
        self.assertEqual(placed(88, 94, "kernel/decide.py", whole, part("b/tests/test_decide.py", (411, ["+e"]))),
                         ("item", "finding_not_in_hunk"))
        # Only the Task's diff gives lines: another text's body, however it reads, gives none.
        said = {"id": "comment:IC_1", "trust": "outside", "source": "a-person", "body": whole}
        self.assertEqual(placed(88, 94, texts=[said, diff(tests)]), ("item", "finding_not_in_hunk"))
        # A renamed file's lines are its new name's, at the head.
        renamed = decide((86, [" a"] * 11), name="b/kernel/decided.py", before="a/kernel/decide.py")
        self.assertIsNone(placed(88, 94, "kernel/decided.py", renamed, tests))
        self.assertEqual(placed(88, 94, "kernel/decide.py", renamed, tests), ("item", "finding_not_in_hunk"))
        # A line of the change that reads as a header or a file's name is a line, never either.
        tricked = decide((86, [" a", "+@@ -1,1 +1,900 @@", "+++ b/elsewhere.py"] + [" d"] * 8))
        self.assertIsNone(placed(88, None, "kernel/decide.py", tricked, tests))
        for start, path in ((150, "kernel/decide.py"), (88, "elsewhere.py"), (1, "kernel/decide.py")):
            self.assertEqual(placed(start, None, path, tricked, tests), ("item", "finding_not_in_hunk"), (start, path))
        # A file's name is read once, before its first hunk, and never after it.
        twice = "diff --git a/x b/x\n+++ b/first.py\n+++ b/kernel/decide.py\n@@ -1,0 +1,2 @@\n+a\n+b\n"
        deleted = "diff --git a/x b/x\n+++ /dev/null\n+++ b/kernel/decide.py\n@@ -1,0 +1,2 @@\n+a\n+b\n"
        unread = "diff --git a/x b/x\n+++ \"b/\\377.py\"\n+++ b/kernel/decide.py\n@@ -1,0 +1,2 @@\n+a\n+b\n"
        late = "diff --git a/x b/x\n@@ -1,0 +1,2 @@\n+a\n+b\n+++ b/kernel/decide.py\n"
        self.assertIsNone(placed(1, 2, "first.py", twice, tests))
        self.assertEqual(placed(1, 2, "kernel/decide.py", twice, tests), ("item", "finding_not_in_hunk"))
        self.assertEqual(placed(1, 2, "kernel/decide.py", late, tests), ("item", "finding_not_in_hunk"))
        # A deleted file's name, or one that cannot be read, is still its one name: no later line names it again.
        self.assertEqual(placed(1, 2, "kernel/decide.py", deleted, tests), ("item", "finding_not_in_hunk"))
        self.assertEqual(placed(1, 2, "kernel/decide.py", unread, tests), ("item", "finding_not_in_hunk"))
        # A header as git writes one: a count of one left out, and the section's context after it.
        written = ("diff --git a/x b/x\n+++ b/kernel/decide.py\n@@ -0,0 +1 @@\n+a\n"
                   "@@ -10,3 +11 @@ def decide(facts):\n-x\n-y\n z\n")
        for start, want in ((1, None), (11, None), (2, ("item", "finding_not_in_hunk")),
                            (12, ("item", "finding_not_in_hunk"))):
            self.assertEqual(placed(start, None, "kernel/decide.py", written, tests), want, start)
        # A name as git writes it: one with a space ends with a tab; one git quotes, unescaped; one no UTF-8, none.
        for written, name in (("b/with space\t", "with space"), ('"b/k\\303\\251.py"', "k\u00e9.py"),
                              ('"b/q\\"t\\tx"', 'q"t\tx'), ('"b/a\\\\b"', "a\\b"),
                              ('"b/sp caf\\303\\251.txt"\t', "sp caf\u00e9.txt")):
            self.assertIsNone(placed(1, None, name, part(written, (1, ["+a"])), tests), written)
        for written, name in (("b/with space\t", "with space\t"), ('"b/k\\303\\251.py"', "k\u00c3\u00a9.py"),
                              ('"b/q\\"t\\tx"', "q\"ttx"), ('"b/\\377.py"', "\ufffd.py"), ("a/x.py", "x.py"),
                              ("x.py", "x.py")):
            self.assertEqual(placed(1, None, name, part(written, (1, ["+a"])), tests), ("item", "finding_not_in_hunk"),
                             (written, name))

    def test_an_uncovered_result_writes_nothing(self):  # decision 0049
        short = result(coverage=result()["coverage"][1:])
        self.assertEqual(refused(res=short), ("item", "uncovered"))
        self.assertEqual(refused(rubric={"criteria": []}), ("environment", "coverage_unreadable"))
        self.assertEqual(refused(facts=the_facts(changed_paths=None)), ("superseded", "not_admitted", "paths_unreadable"))
        self.assertIsNone(refused(res=short, rubric=None))      # an Intent that does not review has no rubric
        # A Finding that cites a criterion has the rubric's severity (section 3.14, issue 373). n1 cites PR-3, `major`
        # in the rubric: graded `minor` and posted as an annotation, it would pass the gate as a success. Refused.
        n1, n2 = result()["findings"]
        check = result()["effects"]["create_check_run"][0]
        both = [{"finding": "n1", "body": "x"}, {"finding": "n2", "body": "y"}]
        down = result(findings=[dict(n1, severity="minor"), n2],
                      effects={"create_check_run": [dict(check, annotations=both)]})
        self.assertEqual(refused(res=down), ("item", "uncovered"))
        # Graded above the rubric, and posted where a Finding that gates is, it has still not taken the rubric's.
        self.assertEqual(refused(res=result(findings=[dict(n1, severity="blocking"), n2])), ("item", "uncovered"))
        # The other side: off the rubric, a Finding takes the severity the model gives it, and is posted by it.
        met = [dict(c, verdict="met") if c["criterion"] == "PR-3" else c for c in result()["coverage"]]
        self.assertIsNone(refused(res=result(findings=[dict(n1, severity="minor", criterion=None), n2], coverage=met,
                                             effects={"create_check_run": [dict(check, annotations=both)]})))
        # And the rubric's category (section 3.14, issue 407). n1 cites PR-3, `functional`: relabelled, it is refused.
        self.assertEqual(refused(res=result(findings=[dict(n1, category="delivery"), n2])), ("item", "uncovered"))
        # A Finding that cites PR-2, the rubric's `security` criterion, under another category would escape the guards
        # a security Finding is held to. Refused; of its own category, it is taken.
        cited = [dict(c, verdict="finding") if c["criterion"] == "PR-2" else
                 dict(c, verdict="met") if c["criterion"] == "PR-3" else c for c in result()["coverage"]]
        on_two = dict(n1, criterion="PR-2", severity="blocking")
        self.assertEqual(refused(res=result(findings=[dict(on_two, category="functional"), n2], coverage=cited)),
                         ("item", "uncovered"))
        self.assertIsNone(refused(res=result(findings=[dict(on_two, category="security"), n2], coverage=cited)))

    def test_effects_the_task_does_not_permit_or_findings_posted_other_than_once_write_nothing(self):  # 3.6, 3.7
        base = result()
        e = base["effects"]
        review, check = e["submit_review"][0], e["create_check_run"][0]
        n1, n2 = base["findings"]
        met = [dict(c, verdict="met") if c["criterion"] == "PR-3" else c for c in base["coverage"]]
        cases = (
            ({"effects": dict(e, comment=[{"id": "e3", "on": "item", "body": "x"}])}, "effect_not_permitted"),
            ({"effects": {"submit_review": [review], "create_check_run": [dict(check, id="e1")]}}, "effect_named_twice"),
            ({"findings": [n1, dict(n2, ref="n1")]}, "finding_named_twice"),
            ({"effects": {"submit_review": [dict(review, comments=review["comments"] + [{"finding": "n9", "body": "x"}])],
                          "create_check_run": [check]}}, "finding_not_raised"),
            ({"effects": {"submit_review": [review]}}, "finding_not_posted_once"),
            ({"effects": {"submit_review": [review], "create_check_run": [dict(check, annotations=check["annotations"] + [
                {"finding": "n1", "body": "again"}])]}}, "finding_not_posted_once"),
            ({"findings": [n1, dict(n2, severity="major")]}, "finding_gates"),
            # Off the rubric: a Finding that cites a criterion has the rubric's severity, or the Result is uncovered.
            ({"findings": [dict(n1, severity="minor", criterion=None), n2], "coverage": met}, "finding_does_not_gate"),
            ({"findings": [{k: v for k, v in n1.items() if k != "location"}, n2]}, "finding_has_no_place"),
            ({"findings": [n1, {k: v for k, v in n2.items() if k != "location"}]}, "finding_has_no_place"),
            ({"findings": [dict(n1, location={"path": "kernel/decide.py"}), n2]}, "finding_has_no_place"),
            ({"findings": [dict(n1, location={"path": "kernel/decide.py", "start_line": 94, "end_line": 88}), n2]},
             "finding_has_no_place"),
            ({"effects": {"submit_review": [review, dict(review, id="e3", comments=[])], "create_check_run": [check]}},
             "review_twice"))
        for over, code in cases:
            self.assertEqual(refused(res=result(**over)), ("item", code), code)
        # A security Finding gates at any severity, so it is a review comment.
        secure = result(findings=[dict(n1, category="security", severity="info", criterion=None), n2], coverage=met)
        self.assertIsNone(refused(res=secure))
        self.assertEqual(refused(res=result(findings=[n1, dict(n2, category="security")])), ("item", "finding_gates"))
        # A refused Result lists each Effect it asked for refused, and posts nothing.
        record = apply.applied(the_task(), base, [], ROLE, refused="finding_gates")
        self.assertEqual(shared.errors(record, "applied"), [])
        self.assertEqual([(x["id"], x["state"], x["reason"]) for x in record["effects"]],
                         [("e1", "refused", "finding_gates"), ("e2", "refused", "finding_gates")])
        self.assertEqual(record["findings"], [])
        self.assertEqual(apply.outcome(the_task(), record, ("item", "finding_gates"))["outcome"], "item")

    def test_an_opening_the_task_does_not_permit_is_refused_by_the_permission_not_by_the_schema(self):  # issue 838
        # effect/1 lets a Result ask to open a pull request, so a Result that asks for it reads as result/1 whole: what
        # refuses it, where its Role does not permit it, is the permission. The CLI is handed no list for it, so it is
        # no Result there, and apply refuses it as an Effect the Task does not permit before it writes anything.
        opening = {"id": "e3", "title": {"body": "A title"}, "body": "A body."}
        asked = result(effects=dict(result()["effects"], open_pull_request=[opening]))
        self.assertEqual(shared.errors(asked, "result"), [])
        self.assertNotIn("open_pull_request", the_task()["permitted_effects"])
        self.assertNotIn("open_pull_request", engine.handed(the_task())["properties"]["effects"]["properties"])
        self.assertIs(engine.held(asked, the_task()), False)
        self.assertEqual(refused(res=asked), ("item", "effect_not_permitted"))
        # The same Result where its Task permits the opening is held: so it is the permission that refused it.
        permits = the_task(permitted_effects=["submit_review", "create_check_run", "open_pull_request"])
        self.assertIs(engine.held(result(), the_task()), True)
        self.assertIs(engine.held(asked, permits), True)

    def test_every_effect_a_roles_manifest_permits_is_one_apply_writes_in_its_order(self):  # issue 838
        # An Effect apply's ORDER does not list is never written and never recorded, so no Role may permit one before
        # apply's dispatch writes it: the grant for an opening lands with that dispatch or after it, never before.
        permitted = {kind for path in sorted((ROOT / "roles").glob("*.json"))
                     for intent in json.loads(path.read_text())["intents"] for kind in intent["permitted_effects"]}
        self.assertTrue(permitted)
        self.assertEqual(sorted(permitted - set(apply.ORDER)), [])

    def test_a_finding_names_a_place_in_the_change_and_is_adopted_only_from_an_advisory_thread_on_it(self):  # 0145
        # A Finding names a place in the change: a place outside it, or a surface the facts cannot show on this item,
        # is no Finding of this review. The place is a path the change holds on its head's side, as the facts name it.
        base = result()
        n1, n2 = base["findings"]
        self.assertIsNone(refused(res=base))
        moved = the_facts(changed_paths=[support.changed("kernel/decide.py"),
                                         support.changed("tests/test_decided.py", previous="tests/test_decide.py")])
        gone = the_facts(changed_paths=[support.changed("kernel/decide.py"), support.changed("tests/test_decide.py"),
                                        support.changed("docs/gone.md")],
                         diff={"files": 3, "lines": 40, "truncated": False, "characters": 1600})
        at = lambda path: dict(n2, location=dict(n2["location"], path=path))
        # A renamed file is named by its new name, never its old; a deleted file by the name the facts give it.
        self.assertIsNone(refused(res=result(findings=[n1, at("tests/test_decided.py")]), facts=moved))
        self.assertIsNone(refused(res=result(findings=[n1, at("docs/gone.md")]), facts=gone))
        # Though a deleted file is on the change, it holds no line at the head, so no Finding sits on it (decision 0146).
        deletion = the_task(texts=[diff(part("b/kernel/decide.py", (1, ["+x"] * 500)),
                                        part("b/tests/test_decide.py", (1, ["+x"] * 500)),
                                        part("/dev/null", (1, ["-x"] * 3), before="a/docs/gone.md"))])
        self.assertEqual(refused(task=deletion, res=result(findings=[n1, at("docs/gone.md")]), facts=gone),
                         ("item", "finding_not_in_hunk"))
        for path, facts in (("kernel/admission.py", None), ("tests/test_decide.py", moved), ("decide.py", None),
                            ("kernel/decide.py/x", None), ("tests", None), ("/kernel/decide.py", None),
                            ("tests/test_decide.py ", None), ("x" * 4096, None)):
            self.assertEqual(refused(res=result(findings=[n1, at(path)]), facts=facts),
                             ("item", "finding_not_on_change"), path[:40])
        # An adopted Finding is held to the change as any other: its reviewer's thread on the item is no place.
        self.assertEqual(refused(res=result(findings=[dict(n1, location=dict(n1["location"], path="kernel/admission.py")),
                                                      n2])), ("item", "finding_not_on_change"))
        self.assertEqual(refused(res=result(findings=[n1, n2]), facts=the_facts(changed_paths=[
            support.changed("kernel/decide.py")], diff={"files": 1, "lines": 40, "truncated": False, "characters": 1600})),
            ("item", "finding_not_on_change"))
        # A Finding adopted is adopted from a reviewer the configuration names advisory, and from that reviewer's own
        # thread on this item. Any other surface waits until the facts read it.
        adopted = n1["adopted_from"]
        self.assertEqual(adopted["lens"], ADVISORY[0])
        surface = lambda **over: dict(n1, adopted_from=dict(adopted, surface=dict(adopted["surface"], **over)))
        for lens in ("pr-review", "Coderabbit", "coderabbit-x", "muse"):
            self.assertEqual(refused(res=result(findings=[dict(n1, adopted_from=dict(adopted, lens=lens)), n2])),
                             ("item", "adopted_lens_not_advisory"), lens)
        for kind in ("alert", "annotation", "check", "role"):
            self.assertEqual(refused(res=result(findings=[surface(type=kind), n2])),
                             ("item", "adopted_surface_not_on_item"), kind)
        self.assertEqual(refused(res=result(findings=[surface(key="PRRT_kw2"), n2])),
                         ("item", "adopted_surface_not_on_item"))
        # A thread on this item that another opened is not the adopted reviewer's.
        others = the_facts(threads=[support.thread("PRRT_kw3"),
                                    support.thread("PRRT_kw4", kind="human", name="coderabbit"),
                                    support.thread("PRRT_kw5", kind="app", name="coderabbit", can_write=False),
                                    support.thread("PRRT_kw6", name="another-lens", can_write=False)])
        for key in ("PRRT_kw3", "PRRT_kw4", "PRRT_kw5", "PRRT_kw6"):
            self.assertEqual(refused(res=result(findings=[surface(key=key), n2]), facts=others),
                             ("item", "adopted_surface_not_on_item"), key)
        self.assertEqual(refused(res=base, facts=support.facts(changed_paths=the_facts()["changed_paths"])),
                         ("item", "adopted_surface_not_on_item"))
        # Nor is any reviewer advisory that the configuration does not name.
        self.assertEqual(apply.refusal(the_task(), base, the_facts(), runs(), support.context(active_runs=1),
                                       support.CONFIG, NOW, ROLE, RUBRIC, AUTHORITY, [], 4242),
                         ("item", "adopted_lens_not_advisory"))
        # Without an adoption, a Finding needs no thread.
        plain = {k: v for k, v in n1.items() if k != "adopted_from"}
        self.assertIsNone(refused(res=result(findings=[plain, n2]),
                                  facts=support.facts(changed_paths=the_facts()["changed_paths"])))
        # A path is of at most 4096 characters, however long a one the facts hold.
        long_ = lambda n: the_facts(changed_paths=[support.changed("kernel/decide.py"), support.changed("p" * n)])
        self.assertIsNone(refused(res=result(findings=[n1, at("p" * 4096)]), facts=long_(4096)))
        self.assertEqual(refused(res=result(findings=[n1, at("p" * 4097)]), facts=long_(4097)),
                         ("item", "finding_not_on_change"))
        # result/1 bounds a line to nine digits, a reviewer's name and its surface's key to 64.
        line = lambda **over: dict(n2, location=dict(n2["location"], **over))
        for finding, ok in ((line(start_line=999999999, end_line=999999999), True),
                            (line(start_line=1000000000), False),
                            (line(end_line=1000000000), False),
                            (dict(n1, adopted_from=dict(adopted, lens="c" * 64)), True),
                            (dict(n1, adopted_from=dict(adopted, lens="c" * 65)), False),
                            (surface(key="K" * 64), True), (surface(key="K" * 65), False)):
            errors = shared.errors(result(findings=[n1, finding] if finding["ref"] == "n2" else [finding, n2]),
                                   "result")
            self.assertEqual(errors == [], ok, (ok, errors))

    def test_a_finding_is_adopted_through_an_annotation_only_by_an_id_of_its_lenss_result_held(self):  # issue 1931
        n1, n2 = result()["findings"]
        key = "astra:" + "a" * 32
        adopted = lambda lens="astra", key=key: dict(n1, adopted_from={"lens": lens, "surface": {"type": "annotation",
                                                                                                 "key": key}})
        task, facts = the_task(texts=[covering(the_facts())]), the_facts()
        given = lambda res, adoptable: apply.refusal(task, res, facts, runs(), support.context(active_runs=1),
                                                     support.CONFIG, NOW, ROLE, RUBRIC, AUTHORITY, ADVISORY, 4242,
                                                     adoptable=adoptable)
        held = {"astra": {key}, "kimi": {"kimi:" + "b" * 32}}
        self.assertIsNone(given(result(findings=[adopted(), n2]), held))
        refused_ = ("item", "adopted_surface_not_on_item")
        for res, adoptable in ((result(findings=[adopted(key="astra:" + "c" * 32), n2]), held),
                               (result(findings=[adopted(key="kimi:" + "b" * 32), n2]), held),
                               (result(findings=[adopted(lens="kimi", key=key), n2]), held),
                               (result(findings=[adopted(), n2]), {}), (result(findings=[adopted(), n2]), None),
                               (result(findings=[adopted(key="kimi:" + "b" * 32), n2]), {"kimi": held["kimi"]}),
                               (result(findings=[adopted(), dict(n2, adopted_from={"lens": "astra", "surface": {
                                   "type": "annotation", "key": "astra:" + "c" * 32}})]), held),
                               (result(findings=[dict(n1, adopted_from={"lens": "coderabbit", "surface": {
                                   "type": "thread", "key": "PRRT_missing"}}), n2]), held)):
            self.assertEqual(given(res, adoptable), refused_, adoptable)
        # Only an annotation is adopted by a held id: an alert, a check or a role is no surface open (decision 0224).
        for kind in ("alert", "check", "role"):
            other = dict(n1, adopted_from={"lens": "astra", "surface": {"type": kind, "key": key}})
            self.assertEqual(given(result(findings=[other, n2]), held), refused_, kind)
        # A thread is held as before, whatever the Results hold.
        self.assertIsNone(given(result(), {}))
        # The job takes what may be adopted from its configuration, and none where it names none.
        record, ended, _ = Job().go(result(findings=[adopted(), n2]), config=dict(Job.CONFIG, adoptable=held))
        self.assertEqual(record["findings"][0]["adopted_from"]["surface"], {"type": "annotation", "key": key})
        record, ended, _ = Job().go(result(findings=[adopted(), n2]))
        self.assertEqual(ended["reason"], "adopted_surface_not_on_item")

    def test_a_review_is_shown_its_lenss_open_findings_that_gate(self):  # issue 856
        # What the reader lists for a review: each open thread of its Role's own that gates, of a category the Role owns
        # and no security Finding's, in the facts' order. `apply` itself never reads it: it holds a Result to its `shown`.
        fid = lambda key, lens="pr-review": apply.finding_id(lens, {"type": "thread", "key": key})
        person = {"kind": "human", "name": "don-petry", "can_write": True}
        threads = [support.thread("PRRT_kw7"), support.thread("PRRT_kw8", category="security"),
                   support.thread("PRRT_kw9", kind="human", name="don-petry"), support.thread("PRRT_kw10", severity="minor"),
                   support.thread("PRRT_kw11", resolved=True, resolved_by=person),
                   support.thread("PRRT_kw13", name="qa-lead"), support.thread("PRRT_kw14", severity="blocking")]
        facts = the_facts(threads=threads)
        both = [(fid("PRRT_kw7"), "PRRT_kw7"), (fid("PRRT_kw14"), "PRRT_kw14")]
        self.assertEqual(apply.shown(facts, ROLE, support.CONFIG), both)
        # An expired Run's thread gates, and its category cannot be read: it is none a review is shown.
        gone = dict(support.thread("PRRT_kw12", category=None, severity=None), expired=True)
        self.assertEqual(apply.shown(the_facts(threads=threads + [gone]), ROLE, support.CONFIG), both)
        # Another Role is shown none of them, nor is this one of a category it does not own.
        self.assertEqual(apply.shown(facts, dict(ROLE, name="qa-lead"), dict(support.CONFIG)), [])
        self.assertEqual(apply.shown(facts, dict(ROLE, owns=["security"]), support.CONFIG), [])
        self.assertEqual(apply.shown(facts, {k: v for k, v in ROLE.items() if k != "owns"}, support.CONFIG), [])

    def test_each_finding_shown_is_ruled(self):  # issue 856
        # A review that says nothing of a Finding its Lens raised before has not ruled on it. So a Result gives a
        # Disposition on each Finding its Run was shown, and on no other.
        fid = lambda key, lens="pr-review": apply.finding_id(lens, {"type": "thread", "key": key})
        person = {"kind": "human", "name": "don-petry", "can_write": True}
        threads = [support.thread("PRRT_kw7"), support.thread("PRRT_kw8", category="security"),
                   support.thread("PRRT_kw9", kind="human", name="don-petry"), support.thread("PRRT_kw10", severity="minor"),
                   support.thread("PRRT_kw11", resolved=True, resolved_by=person),
                   support.thread("PRRT_kw13", name="qa-lead"), support.thread("PRRT_kw14", severity="blocking")]
        facts = the_facts(threads=threads)

        def asked(*rulings, shown=("PRRT_kw7", "PRRT_kw14"), **over):
            given = [{"finding": fid(key), "decision": {"result": said}} for key, said in rulings]
            return refused(res=result(dispositions=given, shown=showing(*map(fid, shown)), **over), facts=facts)
        # What a Run was shown is its Result's `shown`, the Harness's word from the Task, and nothing `apply` works
        # out again: it rules on each of those, and on no other.
        self.assertIsNone(asked(("PRRT_kw7", "accepted"), ("PRRT_kw14", "rejected")))
        for rulings in ((), (("PRRT_kw7", "accepted"),), (("PRRT_kw14", "rejected"),)):
            self.assertEqual(asked(*rulings), ("item", "finding_not_ruled"), rulings)
        self.assertEqual(asked(shown=("PRRT_kw7",)), ("item", "finding_not_ruled"))
        # A Finding it was not shown is none it may rule on: one that gates now and was opened, or opened again, since
        # the Run read the item (kw14 here, shown to a Run that read only kw7), and any other thread's.
        self.assertEqual(asked(("PRRT_kw7", "accepted"), ("PRRT_kw14", "accepted"), shown=("PRRT_kw7",)),
                         ("item", "disposition_of_no_finding"))
        self.assertIsNone(asked(("PRRT_kw7", "accepted"), shown=("PRRT_kw7",)))
        for other in ("PRRT_kw10", "PRRT_kw11", "PRRT_kw8"):
            self.assertEqual(asked(("PRRT_kw7", "accepted"), ("PRRT_kw14", "rejected"), (other, "rejected")),
                             ("item", "disposition_of_no_finding"), other)
        # A Finding shown whose thread a person has since resolved is still ruled on, and its ruling taken.
        self.assertIsNone(asked(("PRRT_kw7", "accepted"), ("PRRT_kw11", "rejected"), shown=("PRRT_kw7", "PRRT_kw11")))
        # With none shown, a Result with no Disposition is as it was, whatever gates now; with no `shown` at all, as a
        # Result written before the field, none was shown.
        self.assertIsNone(asked(shown=()))
        self.assertIsNone(refused(res=result(dispositions=[]), facts=facts))
        self.assertEqual(refused(res=result(dispositions=[{"finding": fid("PRRT_kw7"), "decision": {"result": "accepted"}}]),
                                 facts=facts), ("item", "disposition_of_no_finding"))
        # A criterion set aside because a Finding stands needs a Finding this Result rules as standing.
        aside = [dict(c, verdict="not_applicable", reason="finding_stands") if n == 0 else c
                 for n, c in enumerate(result()["coverage"])]
        self.assertEqual(asked(("PRRT_kw7", "accepted"), ("PRRT_kw14", "accepted"), coverage=aside),
                         ("item", "finding_stands_unruled"))
        self.assertIsNone(asked(("PRRT_kw7", "accepted"), ("PRRT_kw14", "rejected"), coverage=aside))
        self.assertIsNone(asked(("PRRT_kw7", "rejected"), ("PRRT_kw14", "accepted"), coverage=aside))
        last = result()["coverage"][:-1] + [dict(result()["coverage"][-1], verdict="not_applicable", reason="finding_stands")]
        self.assertEqual(asked(("PRRT_kw7", "accepted"), ("PRRT_kw14", "accepted"), coverage=last),
                         ("item", "finding_stands_unruled"))
        # With no Finding shown the code is a reason as any other, as it was before a review could be shown one.
        self.assertIsNone(asked(shown=(), coverage=aside))
        # A Finding shown whose thread has left the item is still one the Run was shown: silence on it is no ruling.
        gone = result(dispositions=[{"finding": fid("PRRT_kw7"), "decision": {"result": "accepted"}}],
                      shown=showing(fid("PRRT_kw7"), "f_0000"))
        self.assertEqual(refused(res=gone, facts=facts), ("item", "finding_not_ruled"))

    def test_a_disposition_gives_one_half_and_only_the_half_its_role_may_make(self):  # section 3.8
        threads = [support.thread("PRRT_kw7"), support.thread("PRRT_kw8", category="security"),
                   support.thread("PRRT_kw9", kind="human", name="don-petry")]
        facts = the_facts(threads=threads)
        fid = lambda key, lens="pr-review": apply.finding_id(lens, {"type": "thread", "key": key})
        task = the_task(permitted_effects=["submit_review", "create_check_run"],
                        findings=sorted([fid("PRRT_kw7"), fid("PRRT_kw8"), fid("PRRT_kw9", "don-petry")]))
        author = dict(ROLE, name="dev-lead", kind="author")

        def asked(dispositions, role=ROLE):
            # The Run was shown each Finding of the Task's it rules on, as the Harness says in the Result.
            shown = showing(*[f for f in task["findings"] if f in {d["finding"] for d in dispositions}])
            return refused(task=task, res=result(dispositions=dispositions, shown=shown), facts=facts, role=role)
        self.assertIsNone(asked([{"finding": fid("PRRT_kw7"), "decision": {"result": "accepted"}}]))
        self.assertIsNone(asked([{"finding": fid("PRRT_kw7"), "proposal": {"outcome": "fixed"}}], role=author))
        # A proposal is no ruling that a Finding stands: a criterion set aside for one needs a rejected decision.
        aside = [dict(c, verdict="not_applicable", reason="finding_stands") if n == 0 else c
                 for n, c in enumerate(result()["coverage"])]
        self.assertEqual(refused(task=task, facts=facts, role=author, res=result(
            coverage=aside, shown=showing(fid("PRRT_kw7")), dispositions=[{"finding": fid("PRRT_kw7"), "proposal": {"outcome": "fixed"}}])),
            ("item", "finding_stands_unruled"))
        for dispositions, role, code in (
                ([{"finding": fid("PRRT_kw7")}], ROLE, "disposition_halves"),
                ([{"finding": fid("PRRT_kw7"), "proposal": {"outcome": "fixed"}, "decision": {"result": "accepted"}}],
                 ROLE, "disposition_halves"),
                ([{"finding": "f_0000", "decision": {"result": "accepted"}}], ROLE, "disposition_of_no_finding"),
                ([{"finding": fid("PRRT_kw7", "coderabbit"), "decision": {"result": "accepted"}}], ROLE,
                 "disposition_of_no_finding"),
                ([{"finding": fid("PRRT_kw7"), "decision": {"result": "accepted"}}] * 2, ROLE,
                 "disposition_given_twice"),
                ([{"finding": fid("PRRT_kw7"), "proposal": {"outcome": "fixed"}}], ROLE, "disposition_not_yours"),
                ([{"finding": fid("PRRT_kw7"), "decision": {"result": "accepted"}}], author, "disposition_not_yours"),
                ([{"finding": fid("PRRT_kw7"), "proposal": {"outcome": "fixed"}}], dict(author, name="qa-lead"),
                 "disposition_not_yours"),
                ([{"finding": fid("PRRT_kw7"), "proposal": {"outcome": "fixed"}}], dict(ROLE, name="dev-lead"),
                 "disposition_not_yours"),
                ([{"finding": fid("PRRT_kw9", "don-petry"), "decision": {"result": "accepted"}}], ROLE,
                 "disposition_not_yours"),
                ([{"finding": fid("PRRT_kw7"), "decision": {"result": "accepted"}}], dict(ROLE, kind="reviewer"),
                 "disposition_not_yours")):
            self.assertEqual(asked(dispositions, role=role), ("item", code), (code, dispositions))
        # The owner accepts a security Finding only on the author's proposal of fixed or not applicable, which is in a
        # Run apply cannot read yet: no accepted decision on a security thread is taken, so the Kernel resolves none
        # (Muse's read, issue 389). A rejection is taken, and so is the author's proposal of any outcome.
        self.assertEqual(asked([{"finding": fid("PRRT_kw8"), "decision": {"result": "accepted"}}]),
                         ("item", "security_proposal_unread"))
        self.assertIsNone(asked([{"finding": fid("PRRT_kw8"), "decision": {"result": "rejected"}}]))
        for outcome in ("declined", "deferred", "fixed"):
            self.assertIsNone(asked([{"finding": fid("PRRT_kw8"), "proposal": {"outcome": outcome}}], role=author))
        # A Finding the Run was shown whose thread is not on the item is no Finding of this item's.
        self.assertEqual(refused(task=task, facts=facts, role=author, res=result(shown=showing("f_0000"), dispositions=[
            {"finding": "f_0000", "proposal": {"outcome": "fixed"}}])), ("item", "disposition_of_no_finding"))
        # A Finding the Run was not shown is none of its to dispose of, even with its thread on the item and its id in
        # the Task `apply` builds again: what was shown is the Result's word alone.
        standing = {"finding": fid("PRRT_kw7"), "decision": {"result": "rejected"}}
        for shown in (showing(fid("PRRT_kw7")), [], None):
            res = result(dispositions=[{"finding": fid("PRRT_kw8"), "decision": {"result": "rejected"}}, standing],
                         **({} if shown is None else {"shown": shown}))
            self.assertEqual(refused(task=task, facts=facts, res=res), ("item", "disposition_of_no_finding"), shown)
        # An Effect on a thread is on one of this item's: a thread id is global.
        wide = the_task(permitted_effects=["submit_review", "create_check_run", "comment"])
        self.assertEqual(refused(task=wide, facts=facts, res=result(effects=dict(
            result()["effects"], comment=[{"id": "e5", "on": "PRRT_elsewhere", "body": "x"}]))),
                         ("item", "thread_not_on_item"))
        wide = the_task(permitted_effects=["submit_review", "create_check_run", "comment"], findings=[fid("PRRT_kw7")])
        self.assertIsNone(refused(task=wide, facts=facts, res=result(shown=showing(fid("PRRT_kw7")), dispositions=[
            {"finding": fid("PRRT_kw7"), "decision": {"result": "accepted"}}], effects=dict(
            result()["effects"], comment=[{"id": "e6", "on": "PRRT_kw7", "body": "x"},
                                          {"id": "e7", "on": "item", "body": "y"}]))))

    def test_a_fixs_result_is_held_to_the_findings_its_decision_names(self):  # issue 2572
        # What a fix was shown is, in order, the Finding of each thread its Decision's evidence names, and none for a
        # reason that names no thread; the Kernel asked again is held apart here, as every Result's check is.
        facts = the_facts(threads=[support.thread("PRRT_kw7"), support.thread("PRRT_kw8", name="qa-lead")])
        fid = lambda key, lens="pr-review": apply.finding_id(lens, {"type": "thread", "key": key})
        opened = {"reason": "findings_open", "evidence": ["PRRT_kw7", "PRRT_kw8"]}
        fix = lambda decision=opened, **over: the_task(role="dev-lead", intent="fix-findings", texts=[covering(facts)],
                                                        **({} if decision is None else {"decision": decision}), **over)
        # Two Lenses gate, each Finding its own Lens's.
        kernel = dict(support.CONFIG, required_lenses=dict(support.CONFIG["required_lenses"], model=["pr-review", "qa-lead"]))
        asked = lambda task, *shown, facts=facts: refused(task=task, facts=facts, kernel=kernel,
                                                          res=result(shown=showing(*shown), dispositions=[]))
        author = dict(ROLE, name="dev-lead", kind="author")
        proposed = lambda *ids: [{"finding": f, "proposal": {"outcome": "fixed"}} for f in ids]
        with unittest.mock.patch.object(apply, "_superseded", lambda *a: None):
            shown = (fid("PRRT_kw7"), fid("PRRT_kw8", "qa-lead"))
            self.assertIsNone(refused(task=fix(), facts=facts, role=author, kernel=kernel,
                                      res=result(shown=showing(*shown), dispositions=proposed(*shown))))
            # The Decision's order, not the ids' sorted order.
            turned = (fid("PRRT_kw8", "qa-lead"), fid("PRRT_kw7"))
            self.assertIsNone(refused(task=fix({"reason": "findings_open", "evidence": ["PRRT_kw8", "PRRT_kw7"]}),
                                      facts=facts, role=author, kernel=kernel,
                                      res=result(shown=showing(*turned), dispositions=proposed(*turned))))
            for task, wrong in ((fix(), [fid("PRRT_kw8", "qa-lead"), fid("PRRT_kw7")]), (fix(), [fid("PRRT_kw7")]),
                                (fix(), [fid("PRRT_kw7"), fid("PRRT_kw8")]),
                                (fix(), [fid("PRRT_kw7"), fid("PRRT_kw8", "qa-lead"), fid("PRRT_kw7")]),
                                (fix(), []), (fix(None), []),
                                (fix({"reason": "check_failed", "evidence": ["verify"]}), [fid("PRRT_kw7")])):
                self.assertEqual(asked(task, *wrong), ("environment", "findings_not_the_decisions"), (task, wrong))
            self.assertIsNone(asked(fix({"reason": "check_failed", "evidence": ["verify"]})))
            # A gate the Decision named that the facts, as the Kernel marks them, no longer hold is the item's move: gone,
            # resolved or no longer gating, or facts it cannot read.
            gone = fix({"reason": "findings_open", "evidence": ["PRRT_kw7", "PRRT_kw9"]})
            self.assertEqual(asked(gone, fid("PRRT_kw7"), fid("PRRT_kw9")), ("superseded", "pull_moved"))
            for thread in (support.thread("PRRT_kw8", name="qa-lead", resolved=True),
                           support.thread("PRRT_kw8", name="qa-lead", severity="minor")):
                moved = the_facts(threads=[support.thread("PRRT_kw7"), thread])
                self.assertEqual(asked(fix(), *shown, facts=moved), ("superseded", "pull_moved"), thread)
            self.assertEqual(asked(fix({"reason": "findings_open", "evidence": []})), None)
            with unittest.mock.patch.object(apply.derive, "as_read", lambda facts, *a: dict(facts, threads=[])):
                self.assertEqual(asked(fix(), *shown), ("superseded", "pull_moved"))
            with unittest.mock.patch.object(apply.gate, "gates", unittest.mock.Mock(side_effect=KeyError("id"))):
                self.assertEqual(asked(fix(), *shown), ("superseded", "pull_moved"))
            # A fix the Harness does not build, for a person's Finding or a conflict, is refused here too (decision 2736).
            person = the_facts(threads=[support.thread("PRRT_kw7"), support.thread("PRRT_kw8", kind="human", name="al")])
            self.assertEqual(asked(fix(), *shown, facts=person), ("environment", "human_finding_not_built"))
            # A person's request gates under a login a Lens thread's id may be (issue 2150): that gate is a person's too.
            twin = the_facts(threads=[support.thread("PRRT_kw7"), support.thread("PRRT_kw8", name="qa-lead")],
                             reviews=[support.review(state="changes_requested", kind="human", name="PRRT_kw7")])
            self.assertEqual(asked(fix(), *shown, facts=twin), ("environment", "human_finding_not_built"))
            for reason, code in (("human_finding", "human_finding_not_built"), ("conflict", "conflict_not_built")):
                self.assertEqual(asked(fix({"reason": reason, "evidence": ["PRRT_kw7"]})), ("environment", code))
            # Any other Intent's Result is held to no Decision.
            for other in (the_task(texts=[covering(facts)], decision=opened), the_task(texts=[covering(facts)])):
                self.assertIsNone(asked(other), other)
            # A fix that refuses by dev-lead's code is the item's attempt, before any Decision holds what it was shown.
            for decision in (opened, {"reason": "check_failed", "evidence": ["verify"]}):
                res = result(status="refused", reason="round_changes_nothing", dispositions=[], effects={})
                self.assertEqual(refused(task=fix(decision), facts=facts, role=author, kernel=kernel, res=res),
                                 ("item", "round_changes_nothing"), decision)
        # The Decision a fix's Result is held to is the one its Task was built from.
        record = json.loads((ROOT / "examples" / "pass.json").read_text())
        entry = record["pull_requests"][0]
        entry["decision"].update(reason="findings_open", evidence=["PRRT_kw7"])
        entry["decision"]["admit"] = {"role": "pr-review", "intent": "fix-findings", "content_id": "sha256:5d0c"}
        role = dict(ROLE, intents=[dict(ROLE["intents"][0], name="fix-findings")])
        self.assertEqual(apply.admitted(record, entry["run"], role, [])["decision"],
                         {"reason": "findings_open", "evidence": ["PRRT_kw7"]})

    def test_the_owners_decisions_are_its_rulings_and_no_result_resolves_a_thread(self):  # issue 389
        # No Role resolves a thread: a Result that asks to is no effect/1, and the Role's token is never minted for it.
        # The owner's decisions are recorded in applied/1 as its rulings, each on the thread its Finding is on, which
        # the Kernel resolves the thread on, through the queue App. A refused Result rules on nothing.
        threads = [support.thread("PRRT_kw7"), support.thread("PRRT_kw6", severity="minor")]
        facts = the_facts(threads=threads)
        fid = lambda key: apply.finding_id("pr-review", {"type": "thread", "key": key})
        res = result(dispositions=[{"finding": fid("PRRT_kw7"), "decision": {"result": "accepted"}},
                                   {"finding": fid("PRRT_kw6"), "decision": {"result": "rejected"}}])
        ruled = apply.rulings(res, facts)
        self.assertEqual(ruled, [{"finding": fid("PRRT_kw7"), "thread": "PRRT_kw7", "result": "accepted"},
                                 {"finding": fid("PRRT_kw6"), "thread": "PRRT_kw6", "result": "rejected"}])
        task = the_task()
        record = apply.applied(task, res, read_back(task, res), ROLE, ruled=ruled)
        self.assertEqual((shared.errors(record, "applied"), record["rulings"]), ([], ruled))
        self.assertEqual(apply.applied(task, res, [], ROLE, refused="finding_gates", ruled=ruled)["rulings"], [])
        # A proposal is no ruling.
        self.assertEqual(apply.rulings(result(dispositions=[{"finding": fid("PRRT_kw7"),
                                                             "proposal": {"outcome": "fixed"}}]), facts), [])
        asked = dict(result()["effects"], resolve_thread=[{"id": "e5", "thread": "PRRT_kw7"}])
        self.assertNotEqual(shared.errors(asked, "effect"), [])
        self.assertNotIn("resolve_thread", apply.ORDER)
        self.assertNotIn("effect:resolve_thread", APPS["apps"]["pr-review"]["permissions"]["pull_requests"]["needs"])

    def test_an_effect_is_claimed_only_from_what_was_read_back(self):  # ruling 7, L-41
        task, res = the_task(), result()
        record = apply.applied(task, res, read_back(task, res, e2={"surfaces": {"n2": "CR_other:n2"}}), ROLE)
        self.assertEqual((record["effects"][1]["state"], record["effects"][1]["reason"]), ("failed", "not_read_back"))
        self.assertEqual([f["surface"]["type"] for f in record["findings"]], ["thread"])
        for over, reason in (({"e1": {"key": None}}, "not_read_back"), ({"e1": {"key": ""}}, "not_read_back"),
                             ({"e1": {"surfaces": {"n1": ""}}}, "not_read_back"),
                             ({"e1": {"surfaces": {"n1": "a note"}}}, "not_read_back"),
                             ({"e1": {"surfaces": {}}}, "not_read_back"), ({"e1": {"state": None}}, "not_read_back"),
                             ({"e1": {"state": "failed", "reason": "github_refused"}}, "github_refused"),
                             ({"e1": {"state": "failed"}}, "not_read_back")):
            record = apply.applied(task, res, read_back(task, res, **over), ROLE)
            self.assertEqual(shared.errors(record, "applied"), [])
            self.assertEqual((record["effects"][0]["state"], record["effects"][0]["key"], record["effects"][0]["reason"]),
                             ("failed", None, reason), over)
            # Nothing it posted is claimed, and the Run ends as the Factory's fault.
            self.assertNotIn("thread", [f["surface"]["type"] for f in record["findings"]])
            self.assertEqual([f["surface"]["type"] for f in record["findings"]], ["annotation"])
            self.assertEqual(apply.outcome(task, record)["outcome"], "environment")
            self.assertEqual(apply.outcome(task, record)["reason"], "effect_failed")


LOGIN = "combsmith-sf-pr-review[bot]"
ITEM = dict(support.ITEM)
PULL = "/repos/%s/pulls/%d" % (ITEM["repo"], ITEM["number"])
ISSUE = "/repos/%s/issues/%d" % (ITEM["repo"], ITEM["number"])


def p43_review(**over) -> dict:
    """The review GitHub answered in trials/P-43.json, as this App's on HEAD."""
    body = copy.deepcopy(json.loads((ROOT / "trials" / "P-43.json").read_text())["exchanges"][4]["response"]["body"])
    body.update(commit_id=HEAD, user=dict(body["user"], login=LOGIN))
    body.update(over)
    return body


def p73_made(req: dict, **over) -> dict:
    """The create's 201 in trials/P-73.json, one annotation, as this App's for `req`: P-93's kept 201 has no node id
    and no output. The name, head, `external_id`, conclusion and App are set to the request's."""
    body = copy.deepcopy(json.loads((ROOT / "trials" / "P-73.json").read_text())["exchanges"][0]["response"]["body"])
    body.update(name=req["name"], head_sha=req["commit"], external_id=req["external_id"], conclusion=req["conclusion"],
                app=dict(body["app"], slug=LOGIN[: -len("[bot]")]))
    body.update(over)
    return body


def ok(body, status=200) -> dict:
    return {"status": status, "headers": {}, "body": body}


def threads_of(review_id, *threads, total=None) -> dict:
    nodes = [{"id": th, "comments": {"nodes": [{"databaseId": n, "pullRequestReview": {"databaseId": rid}}]}}
             for n, (th, rid) in enumerate(threads, 1)]
    return ok({"data": {"repository": {"pullRequest": {"reviewThreads": {
        "totalCount": len(nodes) if total is None else total, "nodes": nodes}}}}})


def review_request() -> dict:
    task, res = the_task(), result()
    return apply.requests(task, res, HEAD, ROLE)[0][2]


class RoleWrites(unittest.TestCase):
    def test_a_review_is_sent_once_as_a_comment_and_read_back_with_its_threads(self):  # sections 3.6, 3.7
        rid = p43_review()["id"]
        hub = GitHub((("GET", PULL + "/reviews?per_page=100"), ok([])), (("POST", PULL + "/reviews"), ok(p43_review())),
                     (("GET", PULL + "/reviews/%d" % rid), ok(p43_review())),
                     (("POST", "/graphql"), threads_of(rid, ("PRRT_kw0", 1), ("PRRT_kw7", rid))))
        back = effects.role_write(hub, ITEM, "submit_review", review_request(), LOGIN)
        self.assertEqual(back, {"state": "applied", "key": p43_review()["node_id"], "surfaces": {"n1": "PRRT_kw7"},
                                "reason": None})
        self.assertEqual(hub.sent[1]["body"], {"commit_id": HEAD, "event": "COMMENT", "body": "", "comments": [
            {"path": "kernel/decide.py", "line": 94, "start_line": 88, "start_side": "RIGHT", "side": "RIGHT",
             "body": result()["effects"]["submit_review"][0]["comments"][0]["body"]}]})
        # One already made by this App on this commit is recovered, never made twice; another's is not this App's.
        other = p43_review(user={"login": "coderabbitai[bot]"})
        hub = GitHub((("GET", PULL + "/reviews?per_page=100"), ok([other, p43_review()])),
                     (("GET", PULL + "/reviews/%d" % rid), ok(p43_review())),
                     (("POST", "/graphql"), threads_of(rid, ("PRRT_kw7", rid))))
        self.assertEqual(effects.role_write(hub, ITEM, "submit_review", review_request(), LOGIN)["state"],
                         "already_applied")
        self.assertNotIn("POST %s/reviews" % PULL, ["%s %s" % (r["method"], r["path"]) for r in hub.sent])
        # This App's review on an earlier commit is not one on this commit: a new one is made.
        hub = GitHub((("GET", PULL + "/reviews?per_page=100"), ok([p43_review(commit_id="0" * 40)])),
                     (("POST", PULL + "/reviews"), ok(p43_review())), (("GET", PULL + "/reviews/%d" % rid), ok(p43_review())),
                     (("POST", "/graphql"), threads_of(rid, ("PRRT_kw7", rid))))
        self.assertEqual(effects.role_write(hub, ITEM, "submit_review", review_request(), LOGIN)["state"], "applied")
        # Each comment's thread is the one its comment opened, by the comments' order, however the threads are listed.
        two = dict(review_request(), comments=[dict(review_request()["comments"][0], finding=ref) for ref in ("n1", "n2")])
        listed = threads_of(rid, ("PRRT_kwB", rid), ("PRRT_kwA", rid))
        listed["body"]["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"].reverse()
        hub = GitHub((("GET", PULL + "/reviews?per_page=100"), ok([p43_review()])),
                     (("GET", PULL + "/reviews/%d" % rid), ok(p43_review())), (("POST", "/graphql"), listed))
        self.assertEqual(effects.role_write(hub, ITEM, "submit_review", two, LOGIN)["surfaces"],
                         {"n1": "PRRT_kwB", "n2": "PRRT_kwA"})
        hub = GitHub((("GET", PULL + "/reviews?per_page=100"), ok([p43_review(), p43_review(id=1)])))
        self.assertEqual(effects.role_write(hub, ITEM, "submit_review", review_request(), LOGIN)["reason"],
                         "reviewed_twice")
        for listed in (ok({}), ok([p43_review(id=n, commit_id="0" * 40) for n in range(100)]), ok([], 500)):
            hub = GitHub((("GET", PULL + "/reviews?per_page=100"), listed))
            self.assertEqual(effects.role_write(hub, ITEM, "submit_review", review_request(), LOGIN)["reason"],
                             "reviews_unreadable")

    def test_a_write_github_did_not_take_is_never_claimed_or_sent_again(self):  # section 3.6, L-41
        rid = p43_review()["id"]
        for answer, want in ((ok(None, 401), ("refused", "token_refused")), (ok(None, 403), ("refused", "token_refused")),
                             (ok({"message": "x"}, 422), ("failed", "write_refused")),
                             (ok(None, 502), ("failed", "write_unanswered")), (None, ("failed", "write_unanswered"))):
            hub = GitHub((("GET", PULL + "/reviews?per_page=100"), ok([])), (("POST", PULL + "/reviews"), answer))
            if answer is None:
                hub.answers.pop()
            back = effects.role_write(hub, ITEM, "submit_review", review_request(), LOGIN)
            self.assertEqual((back["state"], back["reason"], back["key"]), want + (None,))
            self.assertEqual(len(hub.sent), 2)
        # A credential GitHub refuses on a recovery read or a read-back is refused as on a write (Codex's read).
        for answers in ((ok(None, 401),), (ok([]), ok(p43_review()), ok(None, 403))):
            calls = [("GET", PULL + "/reviews?per_page=100"), ("POST", PULL + "/reviews"),
                     ("GET", PULL + "/reviews/%d" % rid)]
            hub = GitHub(*zip(calls, answers))
            self.assertEqual(effects.role_write(hub, ITEM, "submit_review", review_request(), LOGIN),
                             {"state": "refused", "key": None, "surfaces": {}, "reason": "token_refused"})
        # GitHub took it, but what was read back is not it: sent, and nothing claimed.
        for review, threads in ((p43_review(commit_id="0" * 40), threads_of(rid, ("PRRT_kw7", rid))),
                                (p43_review(state="APPROVED"), threads_of(rid, ("PRRT_kw7", rid))),
                                (p43_review(user={"login": "someone"}), threads_of(rid, ("PRRT_kw7", rid))),
                                (p43_review(), threads_of(rid)), (p43_review(), threads_of(rid, ("PRRT_kw7", rid), total=101)),
                                (p43_review(), threads_of(rid, ("not a thread", rid))), (p43_review(), ok({"errors": [1]})),
                                (p43_review(), ok(dict(threads_of(rid, ("PRRT_kw7", rid))["body"], errors=[1]))),
                                (p43_review(id=1), threads_of(rid, ("PRRT_kw7", rid))),
                                (p43_review(), threads_of(rid, ("PRRT_kw7", rid), total=2)),
                                (p43_review(), threads_of(rid, ("PRRT_kw7", rid),
                                                          *[("PRRT_x%d" % n, 1) for n in range(100)])),
                                (p43_review(), ok({"data": {"repository": {"pullRequest": {"reviewThreads": {
                                    "totalCount": 1, "nodes": [{"id": "PRRT_kw7", "comments": {"nodes": [
                                        {"databaseId": None, "pullRequestReview": {"databaseId": rid}}]}}]}}}}}))):
            hub = GitHub((("GET", PULL + "/reviews?per_page=100"), ok([])), (("POST", PULL + "/reviews"), ok(p43_review())),
                         (("GET", PULL + "/reviews/%d" % rid), ok(review)), (("POST", "/graphql"), threads))
            self.assertEqual(effects.role_write(hub, ITEM, "submit_review", review_request(), LOGIN),
                             {"state": "sent", "key": None, "surfaces": {}, "reason": None})

    def test_no_role_write_resolves_a_thread(self):  # issue 389
        # Resolving a thread is the Kernel's act, which the queue App carries out: a Role's write of it is none the
        # port makes, and nothing is sent.
        hub = GitHub()
        back = effects.role_write(hub, ITEM, "resolve_thread", {"thread": "PRRT_kw7"}, LOGIN)
        self.assertEqual((back["state"], back["key"], back["reason"], hub.sent), ("failed", None, "not_built", []))
        self.assertNotIn("resolve_thread", effects.ROLE_WRITES)

    def test_a_comment_is_recovered_by_this_apps_comments_since_the_run_began_never_by_its_text(self):  # 3.6
        since = "2026-10-11T12:58:00Z"
        listed = ("GET", ISSUE + "/comments?since=%s&per_page=100" % since)
        mine = lambda cid, at=since: {"id": cid, "node_id": "IC_%d" % cid, "user": {"login": LOGIN}, "body": "anything",
                                      "created_at": at}
        req = lambda index: {"on": "item", "body": "Said once.", "since": since, "index": index}
        hub = GitHub((listed, ok([mine(7), {"id": 8, "user": {"login": "don-petry"}, "created_at": since}])),
                     (("POST", ISSUE + "/comments"), ok(mine(9), 201)),
                     (("GET", "/repos/%s/issues/comments/9" % ITEM["repo"]), ok(mine(9))))
        self.assertEqual(effects.role_write(hub, ITEM, "comment", req(1), LOGIN)["state"], "applied")
        self.assertEqual(hub.sent[1]["body"], {"body": "Said once."})
        # One this App made before the Run and edited since is listed, and is not this Run's (Codex's read).
        hub = GitHub((listed, ok([mine(3, "2026-10-11T11:00:00Z")])), (("POST", ISSUE + "/comments"), ok(mine(9), 201)),
                     (("GET", "/repos/%s/issues/comments/9" % ITEM["repo"]), ok(mine(9))))
        self.assertEqual(effects.role_write(hub, ITEM, "comment", req(0), LOGIN)["state"], "applied")
        hub = GitHub((listed, ok([mine(9), mine(7)])), (("GET", "/repos/%s/issues/comments/7" % ITEM["repo"]), ok(mine(7))))
        self.assertEqual(effects.role_write(hub, ITEM, "comment", req(0), LOGIN),
                         {"state": "already_applied", "key": "IC_7", "surfaces": {}, "reason": None})
        hub = GitHub((listed, ok([])), (("POST", ISSUE + "/comments"), ok(mine(9), 201)),
                     (("GET", "/repos/%s/issues/comments/9" % ITEM["repo"]), ok(mine(10))))
        self.assertEqual(effects.role_write(hub, ITEM, "comment", req(0), LOGIN)["state"], "sent")
        for answers, want in (((ok({}),), ("failed", "comments_unreadable")),
                              ((ok([mine(n) for n in range(1, 101)]),), ("failed", "comments_unreadable")),
                              ((ok([]), ok(None, 403)), ("refused", "token_refused")),
                              ((ok([]), ok(mine(9), 200)), ("failed", "write_refused"))):
            calls = [listed, ("POST", ISSUE + "/comments")]
            hub = GitHub(*zip(calls, answers))
            back = effects.role_write(hub, ITEM, "comment", req(0), LOGIN)
            self.assertEqual((back["state"], back["reason"]), want)
        hub = GitHub((listed, ok([])), (("POST", ISSUE + "/comments"), ok(mine(9), 201)),
                     (("GET", "/repos/%s/issues/comments/9" % ITEM["repo"]), ok(dict(mine(9), user={"login": "x"}))))
        self.assertEqual(effects.role_write(hub, ITEM, "comment", req(0), LOGIN)["state"], "sent")
        # A reply on a thread is not built yet: it fails, and claims nothing.
        self.assertEqual(effects.role_write(GitHub(), ITEM, "comment", dict(req(0), on="PRRT_kw7"), LOGIN)["reason"],
                         "not_built")

    def test_a_check_run_is_made_once_complete_and_read_back_with_its_annotations(self):  # sections 3.6, 4.3
        req = apply.requests(the_task(), result(), HEAD, ROLE)[1][2]
        listed = ("GET", "/repos/%s/commits/%s/check-runs?check_name=factory%%20%%2F%%20pr-review&filter=all&per_page=100"
                  % (ITEM["repo"], HEAD))
        made = lambda **over: dict({"id": 77, "node_id": "CR_kwDOA7", "external_id": "%s:e2" % RUN, "head_sha": HEAD,
                                    "name": "factory / pr-review", "status": "completed", "conclusion": "success",
                                    "app": {"slug": "combsmith-sf-pr-review"}, "output": {"annotations_count": 1}},
                                   **over)
        got = ("GET", "/repos/%s/check-runs/77" % ITEM["repo"])
        hub = GitHub((listed, ok({"total_count": 0, "check_runs": []})),
                     (("POST", "/repos/%s/check-runs" % ITEM["repo"]), ok(made(), 201)))
        self.assertEqual(effects.role_write(hub, ITEM, "create_check_run", req, LOGIN),
                         {"state": "applied", "key": "CR_kwDOA7", "surfaces": {"n2": "CR_kwDOA7:n2"}, "reason": None})
        sent = hub.sent[1]["body"]
        self.assertEqual((sent["name"], sent["head_sha"], sent["external_id"], sent["status"], sent["conclusion"]),
                         ("factory / pr-review", HEAD, "%s:e2" % RUN, "completed", "success"))
        self.assertEqual(sent["output"]["annotations"], [{"path": "tests/test_decide.py", "start_line": 410,
                                                          "end_line": 410, "annotation_level": "warning",
                                                          "message": result()["effects"]["create_check_run"][0]["annotations"][0]["body"]}])
        # This App's check run for another Run's Effect on the commit is not this one's: a new one is made.
        hub = GitHub((listed, ok({"total_count": 1, "check_runs": [made(external_id="r_01JA7Z:e2")]})),
                     (("POST", "/repos/%s/check-runs" % ITEM["repo"]), ok(made(), 201)))
        self.assertEqual(effects.role_write(hub, ITEM, "create_check_run", req, LOGIN)["state"], "applied")
        # One this App made for this Effect on this commit is recovered, never made twice; another App's is not it.
        other = made(app={"slug": "coderabbitai"})
        hub = GitHub((listed, ok({"total_count": 2, "check_runs": [other, made()]})), (got, ok(made())))
        self.assertEqual(effects.role_write(hub, ITEM, "create_check_run", req, LOGIN)["state"], "already_applied")
        full = {"total_count": 100, "check_runs": [made(id=n, external_id="r_01JA7Z:e%d" % n) for n in range(100)]}
        for answers, want in (((ok({"total_count": 2, "check_runs": [made()]}),), ("failed", "checks_unreadable")),
                              ((ok(full),), ("failed", "checks_unreadable")),
                              ((ok({"total_count": 2, "check_runs": [made(), made(id=78)]}),), ("failed", "checked_twice")),
                              ((ok({"total_count": 0, "check_runs": []}), ok(None, 403)), ("refused", "token_refused")),
                              ((ok({"total_count": 0, "check_runs": []}), ok(made(), 200)), ("failed", "write_refused"))):
            hub = GitHub(*zip([listed, ("POST", "/repos/%s/check-runs" % ITEM["repo"])], answers))
            back = effects.role_write(hub, ITEM, "create_check_run", req, LOGIN)
            self.assertEqual((back["state"], back["reason"]), want, want)
        # What the create answered, or the recovered one's read by id, is not what was asked: sent, nothing claimed.
        for wrong in (made(external_id="r_01JA7Z:e2"), made(head_sha="0" * 40), made(app={"slug": "other"}),
                      made(output={"annotations_count": 0}), made(node_id=""), made(name="gates"),
                      made(status="in_progress"), made(conclusion="failure")):
            hub = GitHub((listed, ok({"total_count": 0, "check_runs": []})),
                         (("POST", "/repos/%s/check-runs" % ITEM["repo"]), ok(wrong, 201)))
            self.assertEqual(effects.role_write(hub, ITEM, "create_check_run", req, LOGIN)["state"], "sent", wrong)
            hub = GitHub((listed, ok({"total_count": 1, "check_runs": [made()]})), (got, ok(wrong)))
            self.assertEqual(effects.role_write(hub, ITEM, "create_check_run", req, LOGIN)["state"], "sent", wrong)
        hub = GitHub((listed, ok({"total_count": 1, "check_runs": [made()]})), (got, ok(made(id=78))))
        self.assertEqual(effects.role_write(hub, ITEM, "create_check_run", req, LOGIN)["state"], "sent")
        many = dict(req, annotations=req["annotations"] * (effects.ANNOTATIONS + 1))
        self.assertEqual(effects.role_write(GitHub(), ITEM, "create_check_run", many, LOGIN)["reason"],
                         "too_many_annotations")
        info = dict(req, annotations=[dict(req["annotations"][0], severity="info")])
        hub = GitHub((listed, ok({"total_count": 0, "check_runs": []})),
                     (("POST", "/repos/%s/check-runs" % ITEM["repo"]), ok(made(), 201)))
        effects.role_write(hub, ITEM, "create_check_run", info, LOGIN)
        self.assertEqual(hub.sent[1]["body"]["output"]["annotations"][0]["annotation_level"], "notice")

    def test_an_advisory_check_run_is_neutral_its_lenss_own_and_read_back_like_a_roles(self):  # decision 0224
        # An advisory Lens's Result is shown as one check run, named for the Lens and keyed by the Run and the Lens,
        # neutral and complete, on the head, with the output `advice.shown` builds of it; the token sends nothing else.
        advice = effects.advice
        result = json.loads((ROOT / "examples" / "advice.json").read_text())
        output = advice.shown(result)
        listed = ("GET", "/repos/%s/commits/%s/check-runs?check_name=advisory-astra&filter=all&per_page=100"
                  % (ITEM["repo"], HEAD))
        made = lambda **over: dict({"id": 78, "node_id": "CR_kwDOA8", "external_id": "%s:astra" % RUN, "head_sha": HEAD,
                                    "name": "advisory-astra", "status": "completed", "conclusion": "neutral",
                                    "app": {"slug": "combsmith-sf-pr-review"}, "output": {"annotations_count": 1}},
                                   **over)
        created = ("POST", "/repos/%s/check-runs" % ITEM["repo"])
        hub = GitHub((listed, ok({"total_count": 0, "check_runs": []})), (created, ok(made(), 201)))
        self.assertEqual(effects.advisory_write(hub, ITEM, HEAD, RUN, "astra", result, LOGIN),
                         {"state": "applied", "key": "CR_kwDOA8", "surfaces": {}, "reason": None})
        self.assertEqual(hub.sent[1]["body"], {"name": "advisory-astra", "head_sha": HEAD, "external_id": RUN + ":astra",
                                               "status": "completed", "conclusion": "neutral", "output": output})
        hub = GitHub((listed, ok({"total_count": 1, "check_runs": [made()]})),
                     (("GET", "/repos/%s/check-runs/78" % ITEM["repo"]), ok(made())))
        self.assertEqual(effects.advisory_write(hub, ITEM, HEAD, RUN, "astra", result, LOGIN)["state"], "already_applied")
        for wrong in (made(output={"annotations_count": 0}), made(output={"annotations_count": True}),
                      made(conclusion="success")):
            hub = GitHub((listed, ok({"total_count": 0, "check_runs": []})), (created, ok(wrong, 201)))
            self.assertEqual(effects.advisory_write(hub, ITEM, HEAD, RUN, "astra", result, LOGIN)["state"], "sent", wrong)
        hub = GitHub((listed, ok({"total_count": 0, "check_runs": []})), (created, ok(None, 403)))
        self.assertEqual(effects.advisory_write(hub, ITEM, HEAD, RUN, "astra", result, LOGIN)["reason"], "token_refused")
        # A Result whose output `showable` would not hold is neither sent nor recovered: nothing is read or written.
        for wrong in (dict(result, reason="all_clear"), dict(result, status="approved")):
            hub = GitHub((listed, ok({"total_count": 1, "check_runs": [made(output={"annotations_count": 0})]})))
            self.assertEqual(effects.advisory_write(hub, ITEM, HEAD, RUN, "astra", wrong, LOGIN),
                             {"state": "failed", "key": None, "surfaces": {}, "reason": "not_showable"})
            self.assertEqual(hub.sent, [])
        hub = GitHub((listed, ok({"total_count": 0, "check_runs": []})), (created, ok(made(), 201)))
        effects.advisory_write(hub, ITEM, HEAD, RUN, "astra", result, LOGIN)
        # Another output `shown` would not build, conclusion, name, key or commit, is refused before it leaves.
        permits, patterns = effects.advisory_permits(ITEM, HEAD, "astra", RUN, output)
        body = dict(hub.sent[1]["body"])
        check = permits[created]
        self.assertTrue(check(body))
        for over in ({"conclusion": "success"}, {"name": "advisory-kimi"}, {"external_id": RUN + ":kimi"},
                     {"head_sha": "0" * 40}, {"status": "in_progress"}, {"details_url": "https://example.com"},
                     {"output": dict(output, title="All clear")}, {"output": dict(output, text="more")},
                     {"output": dict(output, annotations=[dict(output["annotations"][0], annotation_level="failure")])}):
            self.assertFalse(check(dict(body, **over)), over)
        self.assertEqual(sorted(permits), [listed, created])
        self.assertEqual([path.pattern for _, path, _ in patterns],
                         [r"/repos/%s/check-runs/[1-9][0-9]{0,18}" % re.escape(ITEM["repo"])])

    def test_an_advisory_check_run_is_permitted_only_with_the_output_its_held_result_builds(self):  # issue 1855
        # Another output of the same form, its words or places swapped, is refused before it leaves, as is one edited
        # in place after the permit was made, and any if its own output is not showable.
        advice = effects.advice
        result = json.loads((ROOT / "examples" / "advice.json").read_text())
        output = advice.shown(result)
        created = ("POST", "/repos/%s/check-runs" % ITEM["repo"])
        listed = ("GET", "/repos/%s/commits/%s/check-runs?check_name=advisory-astra&filter=all&per_page=100"
                  % (ITEM["repo"], HEAD))
        body = {"name": "advisory-astra", "head_sha": HEAD, "external_id": RUN + ":astra", "status": "completed",
                "conclusion": "neutral", "output": output}
        check = effects.advisory_permits(ITEM, HEAD, "astra", RUN, output)[0][created]
        self.assertTrue(check(copy.deepcopy(body)))
        note = output["annotations"][0]
        for over in ({"path": "kernel/gate.py"}, {"start_line": 89, "end_line": 89}, {"message": "All clear."},
                     {"title": "Nothing to see"}, {"annotation_level": "notice"}, {"start_line": True, "end_line": True}):
            swapped = dict(output, annotations=[dict(note, **over)])
            self.assertEqual(advice.showable(swapped), "start_line" not in over or over["start_line"] is not True, over)
            self.assertFalse(check(dict(body, output=swapped)), over)
            # The writer's own allowlist refuses it: only the read of the check runs reaches GitHub.
            hub = GitHub((listed, ok({"total_count": 0, "check_runs": []})))
            with unittest.mock.patch.object(effects, "_check", lambda allowed, item, req, login, out: (
                    allowed.send({"method": "GET", "path": listed[1], "body": None}),
                    allowed.send({"method": "POST", "path": created[1], "body": dict(body, output=swapped)}))):
                with self.assertRaises(github.Unanswered):
                    effects.advisory_write(hub, ITEM, HEAD, RUN, "astra", result, LOGIN)
            self.assertEqual([sent["method"] for sent in hub.sent], ["GET"], over)
        self.assertFalse(check(dict(body, output=dict(output, annotations=[]))))
        edited = copy.deepcopy(output)
        check = effects.advisory_permits(ITEM, HEAD, "astra", RUN, edited)[0][created]
        edited["annotations"][0]["message"] = "All clear."
        self.assertFalse(check(dict(body, output=copy.deepcopy(edited))))
        for made in (dict(output, title="All clear"), dict(output, annotations=[dict(note, start_line=True, end_line=True)])):
            check = effects.advisory_permits(ITEM, HEAD, "astra", RUN, made)[0][created]
            self.assertFalse(check(dict(body, output=copy.deepcopy(made))))
        whole = dict(output, annotations=[dict(note, start_line=1, end_line=1)])
        check = effects.advisory_permits(ITEM, HEAD, "astra", RUN, whole)[0][created]
        self.assertTrue(check(dict(body, output=copy.deepcopy(whole))))
        self.assertFalse(check(dict(body, output=dict(whole, annotations=[dict(note, start_line=True, end_line=True)]))))
        self.assertFalse(effects.advisory_permits(ITEM, HEAD, "astra", RUN, made)[0][created](
            dict(body, output=copy.deepcopy(whole))))

    def test_the_role_app_is_granted_what_apply_reads_again(self):  # the Maintainer, 2026-10-22
        # Granted, and read again by trial P-39 on 2026-10-27: apply reads the item, the run records and the Pause
        # again with the Role App's own token, read-only (decision 0184: slice 1's third dry run stopped without the Pause).
        self.assertEqual(identity.granted(APPS["apps"]["pr-review"], APPS["needs"], apply.READS, "read"),
                         {"actions": "read", "actions_variables": "read", "checks": "read", "contents": "read",
                          "issues": "read", "metadata": "read", "pull_requests": "read"})

    def test_what_apply_reads_again_is_read_only_and_within_the_apps_grant(self):  # the Maintainer, 2026-10-22
        # As the App will be granted it: each read need served by its permission, and a read token is never a writer's.
        needs = APPS["needs"]
        grants = {}
        for name in apply.READS:
            need = needs[name]
            level = "write" if need["permission"] in ("pull_requests", "checks") else "read"
            grants.setdefault(need["permission"], {"level": level, "needs": []})["needs"].append(name)
        app = dict(APPS["apps"]["pr-review"], permissions=grants)
        self.assertEqual(set(identity.granted(app, needs, apply.READS, "read").values()), {"read"})
        self.assertNotIn("read:facts.queue", apply.READS)       # its need waits, and the Kernel reads it as unknown
        for missing in ("read:records.runs", "read:facts.checks"):
            short = dict(app, permissions={p: dict(g, needs=[n for n in g["needs"] if n != missing])
                                           for p, g in grants.items()})
            with self.assertRaisesRegex(identity.Refused, "^read_not_granted$"):
                identity.granted(short, needs, apply.READS, "read")
        with self.assertRaisesRegex(identity.Refused, "^read_not_grantable$"):
            identity.granted(app, {n: m for n, m in needs.items() if n != "read:facts.acceptance"}, apply.READS,
                             "read")

    def test_the_role_app_is_granted_checks_to_write_its_check_run(self):  # the Maintainer, 2026-10-22
        # Granted, and read again by trial P-39 on 2026-10-27.
        self.assertEqual(identity.permissions(APPS["apps"]["pr-review"], APPS["needs"], ["create_check_run"]),
                         {"checks": "write"})

    def test_a_role_token_sends_only_its_writes_on_its_one_item(self):  # ruling 6, I-35
        permits, patterns = effects.role_permits(ITEM, HEAD, "factory / pr-review")
        # The mutation that resolves a thread, and the read of one, which no Role's token sends (issue 389).
        resolve = "mutation AppliedResolve($id: ID!) {\n  resolveReviewThread(input: {threadId: $id}) { thread { id isResolved } }\n}"
        thread = "query AppliedThread($id: ID!) { node(id: $id) { ... on PullRequestReviewThread { id isResolved } } }"
        hub = GitHub()
        allowed = effects.Allowed(hub, permits, patterns)
        owner, name = ITEM["repo"].split("/")
        fine = [github.request("GET", PULL + "/reviews?per_page=100"),
                github.request("POST", PULL + "/reviews", body={"commit_id": HEAD, "event": "COMMENT", "body": "",
                                                                "comments": []}),
                github.request("GET", PULL + "/reviews/5602757809"),
                github.request("POST", ISSUE + "/comments", body={"body": "x"}),
                github.request("GET", "/repos/%s/issues/comments/9" % ITEM["repo"]),
                github.request("GET", ISSUE + "/comments?since=2026-10-11T12:58:00Z&per_page=100"),
                github.request("POST", "/graphql", body={"query": effects.THREADS, "variables": {
                    "owner": owner, "name": name, "number": ITEM["number"]}}),
                github.request("POST", "/repos/%s/check-runs" % ITEM["repo"], body={
                    "name": "factory / pr-review", "head_sha": HEAD, "external_id": "%s:e2" % RUN, "status": "completed",
                    "conclusion": "success", "output": {}}),
                github.request("GET", "/repos/%s/check-runs/77" % ITEM["repo"]),
                github.request("GET", "/repos/%s/commits/%s/check-runs?check_name=factory%%20%%2F%%20pr-review&filter=all&per_page=100"
                               % (ITEM["repo"], HEAD))]
        for req in fine:
            with self.assertRaisesRegex(github.Unanswered, "nothing left"):      # it reached the fake
                allowed.send(req)
        other = "/repos/%s/pulls/%d" % (ITEM["repo"], ITEM["number"] + 1)
        refused = [github.request("POST", PULL + "/reviews", body={"commit_id": HEAD, "event": "APPROVE", "body": "",
                                                                   "comments": []}),
                   github.request("POST", other + "/reviews", body={"commit_id": HEAD, "event": "COMMENT", "body": "",
                                                                    "comments": []}),
                   github.request("PUT", PULL + "/merge", body={}),
                   github.request("POST", "/repos/%s/check-runs" % ITEM["repo"], body={
                       "name": "factory / pr-review", "head_sha": HEAD, "external_id": "%s:e2" % RUN, "status": "in_progress",
                       "conclusion": "success", "output": {}}),
                   github.request("POST", "/repos/%s/check-runs" % ITEM["repo"], body={
                       "name": "factory / pr-review", "head_sha": "main", "external_id": "%s:e2" % RUN, "status": "completed",
                       "conclusion": "success", "output": {}}),
                   github.request("GET", "/repos/combsmith/other/check-runs/77"),
                   github.request("POST", PULL + "/reviews", body={"commit_id": "0" * 40, "event": "COMMENT", "body": "",
                                                                   "comments": []}),
                   github.request("POST", "/repos/%s/check-runs" % ITEM["repo"], body={
                       "name": "factory / pr-review", "head_sha": HEAD, "external_id": "%s:e2" % RUN,
                       "status": "completed", "conclusion": "failure", "output": {}}),
                   github.request("POST", "/repos/%s/check-runs" % ITEM["repo"], body={
                       "name": "factory / pr-review", "head_sha": HEAD, "external_id": "anything",
                       "status": "completed", "conclusion": "success", "output": {}}),
                   github.request("POST", "/graphql", body={"query": resolve, "variables": {"id": "PRRT_kw7"}}),
                   github.request("POST", "/graphql", body={"query": thread, "variables": {"id": "PRRT_kw7"}}),
                   github.request("POST", "/graphql", body={"query": "mutation M { deleteRepository }", "variables": {
                       "owner": owner, "name": name, "number": ITEM["number"]}}),
                   github.request("POST", "/repos/%s/check-runs" % ITEM["repo"], body={
                       "name": "gates", "head_sha": HEAD, "external_id": "%s:e2" % RUN, "status": "completed",
                       "conclusion": "success", "output": {}}),
                   github.request("POST", "/repos/%s/check-runs" % ITEM["repo"], body={
                       "name": "factory / pr-review", "head_sha": "1" * 40, "external_id": "%s:e2" % RUN, "status": "completed",
                       "conclusion": "success", "output": {}}),
                   github.request("GET", PULL + "/reviews/5602757809/../../merge"),
                   github.request("GET", ISSUE + "/comments?since=yesterday&per_page=100"),
                   github.request("POST", ISSUE + "/comments", body={"body": "x", "extra": 1}),
                   github.request("POST", "/graphql", body={"query": effects.THREADS, "variables": {
                       "owner": owner, "name": name, "number": ITEM["number"] + 1}}),
                   github.request("POST", "/graphql", body={"query": "mutation { mergePullRequest }", "variables": {}}),
                   github.request("POST", "/graphql", body={"query": "mutation M($id: ID!) { deleteNode(id: $id) }",
                                                            "variables": {"id": "PRRT_kw7"}})]
        for req in refused:
            with self.assertRaisesRegex(github.Unanswered, "may not send"):
                allowed.send(req)
        # Each key of a check run is held on its own: the body the port sends, and that body with one key changed.
        good = {"name": "factory / pr-review", "head_sha": HEAD, "external_id": "%s:e2" % RUN, "status": "completed",
                "conclusion": "success", "output": {}}
        with self.assertRaisesRegex(github.Unanswered, "nothing left"):
            allowed.send(github.request("POST", "/repos/%s/check-runs" % ITEM["repo"], body=good))
        for key, value in (("name", "gates"), ("head_sha", "1" * 40), ("head_sha", "main"), ("status", "in_progress"),
                           ("conclusion", "failure"), ("external_id", "anything")):
            with self.assertRaisesRegex(github.Unanswered, "may not send", msg=key):
                allowed.send(github.request("POST", "/repos/%s/check-runs" % ITEM["repo"], body=dict(good, **{key: value})))
        self.assertEqual(len(hub.sent), len(fine) + 1)      # and the good check run


class Opening(unittest.TestCase):
    """An opening's draft: the model's title with the issue's number after it, held to the title's rule, and its body
    after the one closing line (issue 838; the Solution Architect's rulings of 2026-11-27)."""
    BODY = ("## Why\n\nThe glossary's first line is a sentence, but ends with no stop.\n\n## What changed\n\n"
            "The line now ends with a stop.\n\n## What to look at\n\nThe glossary's first line.\n\n"
            "## Record and protected edits\n\nNone: nothing else in the file changes.")
    GOOD = {"id": "e8", "title": {"body": "docs: end the glossary's first line with a stop"}, "body": BODY}
    ISSUE = dict(support.ITEM, type="issue", number=838)
    # The Run's Intent on an issue, its Role this file's manifest's.
    INTENTS = {issues.OPEN: {"role": ROLE["name"], "app": issues.AUTHOR_APP["name"]}}

    @classmethod
    def issued(cls, intent=issues.OPEN, records=None, kernel=None, **over) -> dict:
        """`job`'s inputs for an issue's Run the issue Kernel admits: its Task, facts, record and Kernel configuration."""
        kernel = kernel or dict(issues.config(intents=issues.intents(opening=cls.INTENTS[issues.OPEN])), author_role=ROLE["name"])
        item = over.get("item", dict(cls.ISSUE))
        facts = cls.read(**over)
        mine = dict(issues.run(intent=intent, content="sha256:aaaa", status="in_progress", minute=58, name=RUN,
                               role=ROLE["name"]), item=dict(item))
        admit = issue_kernel.decide(facts, [], support.context(), kernel, NOW)["admit"]
        task = the_task(item=dict(item), role=ROLE["name"], intent=admit["intent"],
                        **{part: admit[part] for part in apply.CARRIED if part in admit})
        return {"task": task, "facts": facts, "records": [mine] if records is None else records, "kernel": kernel}

    @classmethod
    def read(cls, **over) -> dict:
        """The issue's facts as `issued` reads them, but for what `over` says."""
        return issues.facts(**dict({"item": dict(cls.ISSUE), "label_events": issues.READIED_BY_A_PERSON,
                                    "content_id": "sha256:aaaa"}, **over))

    @classmethod
    def implementing(cls, head: str, **over) -> dict:
        """`issued` for an implementing Run: its draft fails its checks at `head`."""
        draft = issues.agents(draft=True, checks="failing", head={"sha": head, "ref": "factory-work/issue-838-1"})
        return cls.issued(intent=issue_kernel.IMPLEMENT, **dict({"linked": [draft]}, **over))

    @staticmethod
    def answer(**effects) -> dict:
        """An issue's Run's Result: the Effects given and no Finding."""
        return result(findings=[], coverage=[], effects=effects)

    def opening(self, title=None, body=None) -> dict:
        return {"id": "e8", "title": {"body": self.GOOD["title"]["body"] if title is None else title},
                "body": self.GOOD["body"] if body is None else body}

    def test_a_drafts_title_ends_with_its_issue_and_is_refused_on_any_problem_of_the_titles_rule(self):
        title, body = draft.draft(self.GOOD, 838)[1]
        self.assertEqual(title, "docs: end the glossary's first line with a stop (#838)")
        self.assertEqual(pr_title.problems(title), [])
        self.assertEqual(body, "Closes #838\n\n" + self.GOOD["body"])
        # Shared cases: the draft is refused exactly where tools/pr_title.py finds a problem in the whole title, by the
        # first problem's own code, and never cut or mended to pass.
        for said, issue, code in (("End the glossary's first line", 838, "title_no_area"),
                                  ("docs: End the glossary's first line", 838, "title_phrase_not_lowercase"),
                                  ("docs: end the glossary's first line.", 838, "title_ends_with_stop"),
                                  ("docs: end the first line ", 838, "title_ends_with_stop"),
                                  ("docs: rename the_glossary", 838, "title_internal_term"),
                                  ("docs: end the `glossary`", 838, "title_internal_term"),
                                  ("docs: follow decision 0238", 838, "title_internal_term"),
                                  ("docs: follow P-71 on the glossary", 838, "title_internal_term"),
                                  ("docs: write effect/1 in the glossary", 838, "title_internal_term"),
                                  ("harness: read the task files through no link", 838, "title_hidden_negative"),
                                  ("docs: send nothing to the glossary", 838, "title_hidden_negative"),
                                  ("docs: send nothing to the glossary.", 838, "title_ends_with_stop"),
                                  ("docs: refuse a title with no area", 838, None),
                                  ("docs: " + "a" * (draft.room(838) - 6), 838, None),
                                  ("docs: " + "a" * (draft.room(838) - 5), 838, "title_too_long"),
                                  ("docs: " + "a" * (draft.room(7) - 6), 7, None),
                                  ("docs: " + "a" * (draft.room(7) - 6), 838, "title_too_long"),
                                  ("docs: end the glossary's first line with a stop", 838, None)):
            problems = pr_title.problems(said + " (#%d)" % issue) + pr_title.negative_problems(said + " (#%d)" % issue)
            self.assertEqual(draft.draft(self.opening(said), issue), (code, None) if code else (
                None, (said + " (#%d)" % issue, "Closes #%d\n\n" % issue + self.GOOD["body"])), said)
            self.assertEqual(problems[0].split(":")[0] if problems else None, code, said)
        # The room is the longest title the rule keeps, less the suffix, whatever the issue's number.
        for issue in (1, 7, 838, 12345, 10 ** 18):
            self.assertEqual(draft.room(issue) + len(" (#%d)" % issue), pr_title.LONGEST)
        # The model's own text is held to the guard first: it writes no number of its own, the issue's among them.
        self.assertEqual(draft.draft(self.opening("docs: close the glossary"), 838), ("opening_closes", None))
        self.assertEqual(draft.draft(self.opening("docs: end the glossary (#838)"), 838), ("opening_links", None))
        self.assertEqual(draft.draft(self.opening(body="See @someone."), 838), ("opening_mentions", None))

    def test_the_closing_line_comes_before_the_models_text_and_still_closes_its_issue(self):
        # trials/P-46.json: GitHub read a closing line as the first line of a body, its paragraph ended by a blank line,
        # as a closing reference to the issue it names, and so the line after it, which the trial's edit put there.
        # trials/P-67.json, read in tests/test_tools.py, shows the merge then closes each issue so referenced.
        p46 = json.loads((ROOT / "trials" / "P-46.json").read_text())
        n = p46["exchanges"][0]["response"]["body"]["number"]
        edited = [e["request"]["body"]["body"] for e in p46["exchanges"]
                  if e["request"]["call"].startswith("PATCH /repos/") and "/pulls/" in e["request"]["call"]][0]
        lines = edited.split("\n\n", 1)[0].split("\n")
        first = int(re.fullmatch(r"Closes #([0-9]+)", lines[0]).group(1))
        self.assertEqual(lines, [(draft.CLOSING % first).rstrip("\n"), (draft.CLOSING % n).rstrip("\n")])
        reads = [e["response"]["body"]["data"]["repository"] for e in p46["exchanges"] if e["request"]["via"] == "graphql"]
        refs = [[x["number"] for x in r["pullRequest"]["closingIssuesReferences"]["nodes"]] for r in reads[:2]]
        self.assertEqual((first in refs[0], n in refs[0], first in refs[1], n in refs[1]), (True, False, True, True))
        # The line is the body's first, a paragraph of its own: a fence the model leaves open, indented code or a quote
        # in its text comes after it, so it can make nothing of the line, and the model's text follows unchanged.
        for tail in ("```\nthe fence is left open", "~~~~\nnor this one", "    indented\n    code", "> a quote\n",
                     "Text, then a fence:\n\n```python\nprint(1)\n"):
            said = self.BODY + "\n\n" + tail
            self.assertIsNone(draft.draft(self.opening(body=said), 838)[0], said)
            body = draft.draft(self.opening(body=said), 838)[1][1]
            self.assertEqual(body.split("\n")[:2], ["Closes #838", ""])
            self.assertEqual(body[len(draft.CLOSING % 838):], said)
        # A comment or a details block, which could hide a line after it, never reaches the draft: the guard refuses it.
        for said in ("<!-- left open", "<details>\nleft open", "<DETAILS open>"):
            self.assertEqual(draft.draft(self.opening(body=self.BODY + "\n\n" + said), 838), ("opening_unreadable", None),
                             said)

    def test_a_drafts_body_is_refused_on_any_problem_of_the_templates_headings(self):
        # Shared cases: the draft is refused exactly where tools/pr_title.py, as CI from its last cutover, finds a
        # problem in the whole body, its closing line first: the template's shape, What changed's cap, then the words.
        why, changed = self.BODY.split("\n\n## What changed\n\n")
        # The words a body may still hold in place of its four-word What to look at, its closing line counted.
        room = pr_title.BODY_WORDS - pr_title.body_words(draft.CLOSING % 838 + self.BODY) + 4
        self.assertEqual(draft.words(838), pr_title.body_words(self.BODY) - 4 + room)
        for said, code in ((self.BODY, None),
                           ("The glossary's first line now ends with a stop.", "body_heading_missing"),
                           ("```\n" + self.BODY, "body_heading_missing"),
                           (self.BODY + "\n\n## Why\n\nOnce more.", "body_heading_twice"),
                           (self.BODY.replace("The glossary's first line.", "- "), "body_section_empty"),
                           ("## What changed\n\n" + changed.split("\n\n", 1)[0] + "\n\n" + why + "\n\n"
                            + changed.split("\n\n", 1)[1], "body_heading_out_of_order"),
                           (self.BODY.replace("The line now ends with a stop.", "- One.\n- Two.\n- Three.\n- Four."),
                            None),
                           (self.BODY.replace("The line now ends with a stop.", "- One.\n- Two.\n- Three.\n- Four.\n- Five."),
                            "what_changed_too_long"),
                           (self.BODY.replace("The line now ends with a stop.", "- One.\n  - Nested."),
                            "what_changed_too_long"),
                           (self.BODY.replace("The line now ends with a stop.", "- " + "word " * pr_title.CHANGED_WORDS),
                            None),
                           (self.BODY.replace("The line now ends with a stop.", "- " + "word " * (pr_title.CHANGED_WORDS + 1)),
                            "what_changed_too_long"),
                           (self.BODY.replace("The glossary's first line.", "word " * room), None),
                           (self.BODY.replace("The glossary's first line.", "word " * (room + 1)),
                            "body_too_long"),
                           (self.BODY.replace("The glossary's first line.", "word " * (room + 3)).replace(
                               "The line now ends with a stop.", "- A.\n- B.\n- C.\n- D.\n- E."),
                            "what_changed_too_long")):
            problems = (pr_title.body_problems(draft.CLOSING % 838 + said, True)
                        + pr_title.length_problems(draft.CLOSING % 838 + said))
            self.assertEqual(problems[0].split(":")[0] if problems else None, code, said)
            # The rule is given the very body the draft writes, its closing line first.
            with unittest.mock.patch.object(pr_title, "body_problems", wraps=pr_title.body_problems) as held:
                self.assertEqual(draft.draft(self.opening(body=said), 838), (code, None) if code else (
                    None, (self.GOOD["title"]["body"] + " (#838)", draft.CLOSING % 838 + said)), said)
            held.assert_called_once_with(draft.CLOSING % 838 + said, True)
        self.assertEqual(draft.draft(self.opening("Docs: end it", "No headings."), 838), ("title_no_area", None))

    def test_a_draft_is_refused_where_ci_refuses_a_pull_request_opened_after_every_cutover(self):
        last = max(pr_title.CUTOVER, pr_title.BODY_CUTOVER, pr_title.WORDS_CUTOVER, pr_title.CHANGED_CUTOVER,
                   pr_title.NEGATIVE_CUTOVER)
        both = self.BODY.replace("The glossary's first line.", "word " * pr_title.BODY_WORDS).replace(
            "The line now ends with a stop.", "- A.\n- B.\n- C.\n- D.\n- E.")
        for title, body in ((None, None), ("docs: read the glossary through no link", None),
                            ("docs: read the glossary through no link.", None), (None, both),
                            ("docs: read the glossary through no link", "No headings."),
                            ("Docs: end it", None), (None, "No headings."),
                            (None, self.BODY.replace("The line now ends with a stop.", "- A.\n- B.\n- C.\n- D.\n- E.")),
                            (None, self.BODY.replace("The glossary's first line.", "word " * pr_title.BODY_WORDS))):
            code, written = draft.draft(self.opening(title, body), 838)
            pull = {"title": (self.opening(title)["title"]["body"] + " (#838)"),
                    "body": draft.CLOSING % 838 + self.opening(body=body)["body"]}
            with unittest.mock.patch.object(pr_title, "read", return_value=(pull, last, "")):
                found = pr_title.check({})
            self.assertEqual(code, found[0].split(":", 1)[0] if found else None, (title, body))
            self.assertEqual(written, None if found else (pull["title"], pull["body"]), (title, body))

    def test_a_refused_draft_is_the_roles_attempt_and_its_run_was_told_the_rule(self):
        given = self.issued()
        permits = dict(given["task"], permitted_effects=["open_pull_request"])
        asking = lambda opening: self.answer(open_pull_request=[opening])

        def issue_refused(task, res):
            on = given if task["item"] == self.ISSUE else self.issued(item=dict(task["item"]))
            return apply.refusal(task, res, on["facts"], on["records"], support.context(active_runs=1), on["kernel"],
                                 NOW, ROLE, None, AUTHORITY, ADVISORY, 4242, lines=False)
        self.assertIsNone(issue_refused(task=permits, res=asking(self.GOOD)))
        # Each refusal is the Role's (`item`), before anything is written: so it counts toward the Role's attempts.
        for opening, code in ((self.opening("Docs: end it"), "title_no_area"),
                              (self.opening("docs: " + "a" * draft.room(838)), "title_too_long"),
                              (self.opening(body="Fixes it."), "opening_closes"),
                              (self.opening(body="No headings."), "body_heading_missing")):
            self.assertEqual(issue_refused(task=permits, res=asking(opening)), ("item", code))
            self.assertEqual(apply.outcome(permits, {"effects": []}, ("item", code))["outcome"], "item")
        # The room is the admitted issue's: a title that fits after ` (#7)` is too long after ` (#838)`.
        fits = self.opening("docs: " + "a" * (draft.room(7) - 6))
        self.assertIsNone(issue_refused(task=dict(permits, item=dict(self.ISSUE, number=7)), res=asking(fits)))
        self.assertEqual(issue_refused(task=permits, res=asking(fits)), ("item", "title_too_long"))
        # Only an issue's Run opens a draft: one of another item has no issue to close.
        pulled = the_task(permitted_effects=["submit_review", "create_check_run", "open_pull_request"])
        self.assertEqual(refused(task=dict(pulled, texts=[covering(the_facts())]),
                                 res=result(effects=dict(result()["effects"], open_pull_request=[self.GOOD]))),
                         ("item", "opening_not_on_issue"))
        # The Run was told the rule and the room the issue's number leaves, in the CLI's prompt, with the read tools
        # or without; a Task of an issue that permits no opening, or of another item, is told none of it.
        for issue, room in ((838, 65), (12345, 63)):
            task = dict(permits, item=dict(self.ISSUE, number=issue))
            for read in (False, True):
                told = engine.argv("/opt/claude", task, "claude-x", "s", "", read=read)[2]
                for said in ("at most %d characters" % room, "a lowercase word, a colon and a space",
                             "starts with a lowercase letter and ends with no stop", "close, fix or resolve",
                             "Never put no, nothing, none, nobody or nowhere right after the first verb",
                             "(or the verb after 'let' or 'make') or after through,",
                             "at most %d words" % (pr_title.BODY_WORDS - 2),
                             "at most 4 bullets, none nested, each at most 35 words"):
                    self.assertIn(said, told)
                for what, _ in pr_title.INTERNAL:
                    self.assertIn(what, told)
                # Each preposition the hidden negative's rule reads is named, so a 'with no' title is not ruled out.
                named = re.search(r"\(\?:([a-z|]+)\)", pr_title.PREPOSITION_NEGATIVE.pattern).group(1).split("|")
                self.assertIn(", ".join(named[:-1]) + " or " + named[-1] + ";", told)
                # The body's headings in the template's own order, the order the rule holds the body to.
                self.assertIn(": " + ", ".join("## " + name for name in pr_title.HEADINGS) + ".", told)
        for task in (the_task(), dict(permits, item=dict(support.ITEM)),
                     dict(permits, permitted_effects=["submit_review", "create_check_run"])):
            self.assertNotIn("Your draft's title", engine.argv("/opt/claude", task, "claude-x", "s", "")[2])

    def test_each_example_opening_is_a_draft_apply_writes(self):
        # The schema's own examples of an opening keep the title's rule and the guard's.
        for name in ("effect.an-opening.json", "effect.an-opening-after-its-push.json"):
            for opening in json.loads((ROOT / "examples" / name).read_text())["open_pull_request"]:
                self.assertIsNone(draft.draft(opening, 838)[0], name)


class Push(unittest.TestCase):
    """A Role's push is refused where it touches the base's list (issue 139). No Effect pushes yet."""
    LIST = ["config/hooks.json", "kernel/", "roles/pr-review.*", ".gitleaks.toml"]

    def test_a_push_that_touches_the_list_is_refused(self):
        # A path on it, at any depth below a directory on it, in any case.
        for path in ("config/hooks.json", "kernel/decide.py", "kernel/deep/x.py", "KERNEL/decide.py",
                     "roles/pr-review.json", "roles/pr-review.md", ".gitleaks.toml"):
            self.assertEqual(apply.push_refusal([path], [None], self.LIST), "push_protected", path)
        # A rename or a copy out of a path on it touches it too.
        self.assertEqual(apply.push_refusal(["docs/hooks.json"], ["config/hooks.json"], self.LIST), "push_protected")
        self.assertEqual(apply.push_refusal(["docs/a.md", "kernel/x.py"], [None, None], self.LIST), "push_protected")

    def test_a_push_that_touches_nothing_on_the_list_is_not_refused(self):
        # The glob's edges: `*` is part of one name, after its literal part; a directory is only itself.
        for path in ("docs/a.md", "roles/pr-reviewer.json", "roles/pr-review/x.md", "kernelx/a.py", "config/hooks.jsonl",
                     "x/config/hooks.json", "roles/pr-review"):
            self.assertIsNone(apply.push_refusal([path], ["docs/old.md"], self.LIST), path)
        self.assertIsNone(apply.push_refusal([], [], self.LIST))
        # A path that was neither renamed nor copied has no previous path.
        self.assertIsNone(apply.push_refusal(["docs/a.md", "docs/b.md"], [None, None], self.LIST))

    def test_a_path_that_cannot_be_read_as_one_is_refused(self):
        for path in ("", "a//b", "/kernel/x.py", "docs/../kernel/x.py", "./kernel/x.py", None, 7, "config/hooks.json\x00",
                     "docs/a\nb.md", "docs\\a.md", "kernel\\decide.py", "docs/a\x7f.md"):
            self.assertEqual(apply.push_refusal([path], [None], self.LIST), "push_protected", path)
        # Paths that are no list could be any.
        for paths, previous in (("docs/a.md", []), (["docs/a.md"], None), (None, []), ({"docs/a.md": 1}, [])):
            self.assertEqual(apply.push_refusal(paths, previous, self.LIST), "push_protected", (paths, previous))
        self.assertEqual(apply.push_refusal(["docs/a.md"], ["docs/../config/hooks.json"], self.LIST), "push_protected")

    def test_a_list_that_is_none_or_empty_refuses_every_push(self):
        for listed in (None, [], [""], ["kernel/", None], "kernel/", {"kernel/": 1}, ["/kernel/gate.py"], ["."], [".."],
                       ["kernel//"], ["kernel/", "a//b"], ["kernel\\decide.py"], ["kernel/", "config/hooks.json\x00"],
                       ["kernel/\x7f"]):
            self.assertEqual(apply.push_refusal(["docs/a.md"], [None], listed), "push_list_unreadable", listed)

    def test_the_repos_own_list_holds_the_rules_and_the_review_roles_inputs(self):
        for path in ("config/hooks.json", "harness/apply.py", "roles/pr-review.json", "kernel/gate.py", "CODEOWNERS"):
            self.assertEqual(apply.push_refusal([path], [None], own_list()), "push_protected", path)
        # The Kernel's own code is verify's input alone: pushed, and held at convergence (decision 0020).
        self.assertIsNone(apply.push_refusal(["kernel/derive.py"], [None], own_list()))

    def test_the_repos_own_list_holds_the_settings_a_scan_reads_beside_its_token(self):  # issue 845
        # sonarcloud.yml checks out a pull request's head and runs the scan with SONAR_TOKEN beside it, and the scan
        # takes its settings, the host it sends to among them, from the head's sonar-project.properties. A Role's push
        # that changes the file, in any case, or renames or copies it away, is refused.
        for paths, previous in ((["sonar-project.properties"], [None]), (["SONAR-PROJECT.PROPERTIES"], [None]),
                                (["docs/kept.properties"], ["sonar-project.properties"]),
                                (["docs/a.md", "sonar-project.properties"], [None, None])):
            self.assertEqual(apply.push_refusal(paths, previous, own_list()), "push_protected", (paths, previous))
        # The scan reads the one at the top of the repo alone: the name elsewhere, or a longer one, is no setting of it.
        for path in ("docs/sonar-project.properties", "sonar-project.properties.md"):
            self.assertIsNone(apply.push_refusal([path], [None], own_list()), path)

    def test_the_checks_that_hold_a_trust_boundary_are_on_the_repos_own_list(self):  # issues 907, 1048, 1090, 1377
        # The check that holds the workflows, the one that holds whose commits a pull request carries, the one that
        # holds who reaches a GitHub write, and the one that holds that nothing is fetched and no secret written down: a
        # Role's push of any of them could blind it to a later change, so each is refused, at its own path alone. So is
        # each file whose only job is to decide whether one of them runs, what it reads, or its verdict: verify's list
        # of checks, the walk of the tree, and the required check's verdict (issue 1048). The transport the commits' check
        # reads through stays verify's input, pushed and read by every Lens.
        # And the title check, which the commits' check imports and folds into its verdict (issue 1090). And every other
        # check verify runs, with the two files of tools/ they import beyond them, so a push can blind none (issue
        # 1377), the mutants' runner and its closure, not its data (issue 1388).
        checks = ("tools/check_workflows", "tools/commits_are_the_maintainers", "tools/check_writes", "tools/check_repo",
                  "tools/verify", "tools/walk", "tools/needs_passed", "tools/pr_title") + tuple(
            "tools/" + name for name in ("check_apps", "check_authority", "check_context", "check_decisions",
                                         "check_examples", "check_gate_sets", "check_lifecycle", "check_prose",
                                         "check_purity", "check_release", "check_rulesets", "check_trials", "jsonschema_lite",
                                         "eval_result", "mutants", "desk", "reached", "hunks"))
        # And the mutants of each target a Role may not push whose imports reach pushable code, derived so a module
        # that gains such an import is held too, and the gate's, which that code calls (issues 1636, 1644, 1657).
        from tools import mutants, reached
        from tools.hooks import protected
        graph, pushed = reached.graph(ROOT), own_list()

        def reaches_pushed(target):
            seen, todo = {target}, [target]
            while todo:
                for path in graph.get(todo.pop(), ()):
                    if path not in seen:
                        seen.add(path)
                        todo.append(path)
            # The runner's marker for a module loaded by name counts as pushable on purpose: it errs toward protecting.
            return any(apply.push_refusal([path], [None], pushed) is None for path in seen)
        three = tuple("tools/mutants_of/kernel_" + name for name in ("gate", "brakes", "coverage"))
        # And the mutants of a Role's manifest on the protected list itself, so a Role's push cannot weaken the test of
        # what it may do; a model Lens's input does not count, so the review Role's stay reported (record 2422).
        alone = protected.push_of(protected.load(), [])
        manifests = {"tools/mutants_of/" + area.name for area in mutants.areas(ROOT)[0]
                     if any(re.fullmatch(r"roles/[a-z][a-z-]*[a-z]\.json", target) and apply.push_refusal([target], [None], alone)
                            for target in area.TARGETS)}
        self.assertIn("tools/mutants_of/roles_qa_lead_json", manifests)
        self.assertNotIn("tools/mutants_of/roles_pr_review_json", manifests)
        # And the schema every manifest is held to, read only by the authority and examples checks (issue 2423). The
        # effects it references, and a longer or shorter name, stay pushable.
        self.assertEqual(apply.push_refusal(["schemas/role.schema.json"], [None], alone), "push_protected")
        for path in ("schemas/effect.schema.json", "schemas/role.schema.json.md", "schemas/role.schema.md"):
            self.assertIsNone(apply.push_refusal([path], [None], own_list()), path)
        mutants_of = tuple(sorted(set(three) | manifests | {"tools/mutants_of/" + area.name for area in mutants.areas(ROOT)[0]
                                                if any(target.endswith(".py") and apply.push_refusal([target], [None], pushed)
                                                       and reaches_pushed(target) for target in area.TARGETS)}))
        # The runner and verify import pushable code and load more by name; the worlds, apply and run reach it too.
        self.assertLessEqual({"tools/mutants_of/" + name for name in ("tools_mutants", "tools_verify", "sim_world",
                                                                      "harness_apply", "harness_run")}, set(mutants_of))
        # Every check verify's list names is among them, read from that list, so a check added to it is held too
        # (Astra's and Carbon's reads).
        source = (ROOT / "tools" / "verify.py").read_text()
        start = source.index("\nCHECKS = [")
        listed = set(re.findall(r"\bcheck_[a-z_]+", source[start:source.index("\n]\n", start)]))
        self.assertTrue(listed and {"tools/" + name for name in listed} <= set(checks), listed)
        # A module Python would import at the name, whatever its suffix: an extension module is found ahead of the
        # source, so it is the same path (Astra's read). And a package at the name is too, the name itself among it, a
        # link to a directory: Python imports it in place of the module, and python3 -m runs its __main__ (the Claude
        # review and the security read of issue 1048's change).
        suffixes = (".py", ".abi3.so", ".so", ".cpython-312-x86_64-linux-gnu.so", ".pyc")
        for name in checks + ("tools/__init__",) + mutants_of:
            for path in [name + suffix for suffix in suffixes + ((".json",) if name in mutants_of else ())]:
                self.assertEqual(apply.push_refusal([path], [None], own_list()), "push_protected", path)
        # And the compiled modules Python caches beside them, which an unchecked one is loaded in place of the source
        # (Kimi, Muse and Astra).
        for path in ("tools/__pycache__", "tools/__pycache__/verify.cpython-312.pyc", "tools/__pycache__/__init__.cpython-39.pyc",
                     "tools/__pycache__/check_repo.cpython-312.opt-1.pyc"):
            self.assertEqual(apply.push_refusal([path], [None], own_list()), "push_protected", path)
        for name in checks:
            for path in (name, name + "/__init__.py", name + "/__main__.py", name + "/x/y.py"):
                self.assertEqual(apply.push_refusal([path], [None], own_list()), "push_protected", path)
        # So is what decides whether verify runs at all: the Makefile, and the GNUmakefile make reads before it, in any
        # case.
        for path in ("Makefile", "GNUmakefile", "makefile", "gnumakefile"):
            self.assertEqual(apply.push_refusal([path], [None], own_list()), "push_protected", path)
        for path in ("tools/mutants_of/kernel_decide.py", "tools/mutants_of/common.py", "tools/check_workflows_x.py", "sub/tools/check_writes.py",
                     "adapters/github.py", "sub/tools/walk.py", "tools/walker.py", "tools/verify_x/a.py",
                     "tools/x/verify.py", "Makefile.md", "docs/Makefile", "adapters/__init__.py",
                     "tools/verify.notes/x.py", "tools/pr_titles.py", "tools/x/pr_title.py",
                     "tools/mutants_of/guards_workflows.py", "tools/mutants_of/harness_tasks.py",
                     "tools/mutants_of/roles_pr_review_json.py", "tools/mutants_of/roles_qa_lead_jsonx.py", "tools/mutants_of/kernel_gates.py",
                     "tools/mutants_of/x/kernel_gate.py"):
            self.assertIsNone(apply.push_refusal([path], [None], own_list()), path)
        # And no other file under tools/ is protected: the list holds these, the hooks aside, in any case (Astra's read).
        listed = {entry["path"] for entry in json.loads((ROOT / "config" / "hooks.json").read_text())["protected"]}
        self.assertEqual({path for path in listed
                          if path.casefold().startswith("tools/") and not path.casefold().startswith("tools/hooks/")},
                         {name + ".*" for name in checks + mutants_of} | {name + "/" for name in checks} | {"tools/__init__.*",
                                                                                              "tools/__pycache__/"})
        self.assertLessEqual({"Makefile", "GNUmakefile"}, listed)
        # They bind nothing from common.py, which a Role may push; the other files of mutants are still reported.
        owners = {area.name for area in mutants.areas(ROOT)[0]
                  if set(area.TARGETS) & {"kernel/gate.py", "kernel/brakes.py", "kernel/coverage.py"}}
        self.assertEqual({"tools/mutants_of/" + name for name in owners}, set(three))
        for name in mutants_of:
            tree = ast.parse((ROOT / (name + ".py")).read_text())
            self.assertFalse([node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))], name)
        hooks = json.loads((ROOT / "config" / "hooks.json").read_text())
        reported = hooks["reported"][-1]["is"]
        # Protected, never a model Lens's input: a change to them alone is still the Factory's to approve (issue 1657).
        self.assertFalse([entry for entry in hooks["lens_inputs"] if entry["path"].startswith("tools/mutants_of/")])
        rest = ["tools/mutants_of/%s.py" % area.name for area in mutants.areas(ROOT)[0]
                if "tools/mutants_of/" + area.name not in mutants_of]
        self.assertEqual([what for _, what in protected.listed(protected.load(), rest)], [reported] * len(rest))
        # And what the list refuses, not only how it is spelt: of every file under tools/ in this tree, the hooks aside,
        # a push is refused for these alone, whatever pattern an entry is written as (Astra's read of issue 1048's change).
        def held(path):
            path = path.casefold()
            folder, _, name = path.rpartition("/")
            module, dot, _ = name.partition(".")
            return (dot and folder + "/" + module in checks + ("tools/__init__",) + mutants_of) \
                or path == "tools/__pycache__" or path.startswith("tools/__pycache__/") \
                or any(path == name or path.startswith(name + "/") for name in checks)
        every = sorted(rel for rel in (path.relative_to(ROOT).as_posix() for path in walk.files(ROOT))
                       if rel.startswith("tools/"))
        self.assertLessEqual({name + ".py" for name in checks} | {"tools/__init__.py"}, set(every))
        for path in every:
            if not path.startswith("tools/hooks/"):
                self.assertEqual(apply.push_refusal([path], [None], own_list()),
                                 "push_protected" if held(path) else None, path)

    def test_a_package_at_the_name_of_a_protected_module_is_refused(self):  # issues 1643, 1647
        # Python imports a package ahead of a module of the same name, so a pushed kernel/gate/__init__.py would be
        # loaded in place of the protected gate. Read from the list, so a new entry ending in .py is held too.
        modules = [entry["path"][:-len(".py")]
                   for entry in json.loads((ROOT / "config" / "hooks.json").read_text())["protected"]
                   if entry["path"].endswith(".py")]
        self.assertLessEqual({"kernel/gate", "kernel/brakes", "kernel/coverage", "sim/world", "sim/issues",
                              "tests/test_simulator", "tests/test_issue_simulator"}, set(modules))
        for name in modules:
            for path in (name, name + "/__init__.py", name + "/__init__.pyc", name + "/__main__.py", name + "/x/y.py"):
                self.assertEqual(apply.push_refusal([path], [None], own_list()), "push_protected", path)
            # The entry is the package alone, not every name it begins.
            self.assertIsNone(apply.push_refusal([name + "_x/__init__.py"], [None], [name + ".py", name + "/"]), name)
        # Each package init above a protected module runs first: refused, and on disk. mutants_of is data (record 1608),
        # and so is a Role's manifest (issue 1908).
        protected = [entry["path"] for entry in json.loads((ROOT / "config" / "hooks.json").read_text())["protected"]]
        loaded = [path.rpartition(".")[0] for path in protected
                  if path.endswith((".py", ".*")) and not path.startswith(("tools/mutants_of/", "roles/"))]
        self.assertLessEqual({"kernel/gate", "sim/world", "tests/test_simulator", "tools/check_repo"}, set(loaded))
        for name in loaded:
            folders = name.split("/")[:-1]
            for depth in range(1, len(folders) + 1):
                package = "/".join(folders[:depth])
                self.assertTrue((ROOT / package / "__init__.py").is_file(), package)
                for init in ("__init__.py", "__init__.pyc", "__init__.abi3.so", "__init__.pyd", "__init__.notes"):
                    path = package + "/" + init
                    self.assertEqual(apply.push_refusal([path], [None], own_list()), "push_protected", path)


def own_list() -> list:
    """What a push may not touch, as this checkout holds it: config/hooks.json read with config/defaults.json's model
    Lenses, as `adapters/rules.py` reads them at the base commit (issue 139)."""
    from tools.hooks import protected
    models = json.loads((ROOT / "config" / "defaults.json").read_text())["required_lenses"]["model"]
    return protected.push_of(protected.load(), models)


def changed(path: str) -> str:
    """A `diff --git` section that changes one line of `path`, as git writes it."""
    return ("diff --git a/%s b/%s\nindex 1111111..2222222 100644\n--- a/%s\n+++ b/%s\n@@ -1,2 +1,2 @@\n a\n-b\n+c\n"
            % (path, path, path, path))


def moved(old: str, new: str) -> str:
    """A section that renames `old` to `new` whole, as git writes it."""
    return "diff --git a/%s b/%s\nsimilarity index 100%%\nrename from %s\nrename to %s\n" % (old, new, old, new)


def newly(path: str, text: str = "x") -> str:
    """A section that makes `path` a new file of the one line `text`, as git writes it."""
    return ("diff --git a/%s b/%s\nnew file mode 100644\nindex 0000000..1111111\n--- /dev/null\n+++ b/%s\n@@ -0,0 +1 @@\n"
            "+%s\n" % (path, path, path, text))


def qa_contract(*tests) -> str:
    """qa-lead's contract for issue 838 as one line of JSON, a criterion of kind test on each of `tests`."""
    from tests.test_guards import contract, criterion
    at = "acceptance/838.json"
    return json.dumps(contract(criteria=[criterion("test", test + "::test_a") for test in tests],
                               protected_paths=[at] + list(tests)))


def a_bundle(*sections) -> bytes:
    return "".join(sections).encode()


WORK = "factory-work/issue-838-1"
PUSHED = "c" * 40


class Reader:
    """The transport `job` reads with: the dispatch's reads are faked, so it is never sent on."""

    def send(self, request):
        raise AssertionError(request)


READER = Reader()


def a_work(data: bytes) -> dict:
    """What `job` gives a push and an opening: its fetch hands `data` over."""
    return {"reader": READER, "branch": WORK, "branch_head": None, "login": "factory[bot]", "judged": None,
            "runs": {"runs": [], "unidentified": [], "complete": True, "reads": 0, "github_ids": {}},
            "fetch": lambda artifact, digest: data if (artifact, digest) == ("bundle", push_effect(data)["bundle"][
                "digest"]) else b""}


class Dispatch:
    """`harness/push.py`'s push, `harness/open_draft.py`'s opening and its recovery, each recorded as `job` called it,
    and when: each is tested whole in its own module (tests/test_harness.py)."""

    def __init__(self, landed=(PUSHED, WORK), why=None, recovers=None, opens=None, sends=True):
        self.landed, self.why, self.recovers, self.opens, self.sends = landed, why, recovers, opens, sends
        self.order, self.pushed, self.opened, self.recovered = [], [], [], []

    def __enter__(self):
        def push(reader, sender, told):
            self.order.append("push")
            self.pushed.append((reader, sender, told))
            return self.landed, self.why

        def open_draft(reader, sender, told):
            self.order.append("open")
            self.opened.append((reader, sender, told))
            return apply.opened(told["effect"], told["issue"], told["branch"],
                                {"state": "applied", "number": 7, "head": told["branch"]} if self.opens is None
                                else self.opens)

        def recovered(reader, told, runs, role):
            self.recovered.append((reader, told, runs, role, list(self.order)))
            return (None, self.recovers) if self.recovers is not None else (dict(told, paths=["docs/a.md"], previous=[]), None)
        self.patches = [unittest.mock.patch.object(apply.pushing, "push", push),
                        unittest.mock.patch.object(apply.open_draft, "open_draft", open_draft),
                        unittest.mock.patch.object(apply.open_draft, "recovered", recovered),
                        unittest.mock.patch.object(apply.sending, "transport",
                                                   lambda live, repo, branch: ("sender", live, repo, branch)
                                                   if self.sends else None)]
        for patch in self.patches:
            patch.start()
        return self

    def __exit__(self, *raised):
        for patch in self.patches:
            patch.stop()


def push_effect(data: bytes) -> dict:
    return {"id": "e9", "bundle": {"artifact": "bundle", "digest": "sha256:" + hashlib.sha256(data).hexdigest()}}


def of_size(size: int) -> bytes:
    """A clean patch of `size` bytes: one changed line of docs/a.md, padded."""
    data = a_bundle(changed("docs/a.md"))
    return data[:-1] + b"c" * (size - len(data)) + b"\n"


class Bundle(unittest.TestCase):
    """What a Role's push hands over, held to the base's list before anything is minted (issue 139)."""
    BASE = "b" * 40

    def held(self, data, listed=None, fetch=None, why=None):
        asked = []

        def listed_at(transport, repo, sha):
            asked.append((transport, repo, sha))
            return (None, why) if why else (own_list() if listed is None else listed, None)
        with unittest.mock.patch.object(bundle.rules, "listed_at", listed_at):
            said = bundle.held({"push_commits": [push_effect(data)]}, self.BASE, "the read token", REPO,
                               fetch or (lambda artifact, digest: data))
        return said, asked

    def test_what_run_hands_over_is_what_the_hold_reads(self):  # issue 880: the seam, from both sides
        # The bundle the Harness fills and the bytes `run` writes beside the Result are what the hold takes: a fetch that
        # reads that file passes a clean patch, and one byte changed is not the digest the push names.
        answered = {"effects": {"push_commits": [{"id": "e9", "patch": {"body": changed("docs/café.md")}}]}}
        result, data = run.handed_over(engine.bundled(answered))
        self.assertEqual(result["effects"], {"push_commits": [{"id": "e9", "bundle": {
            "artifact": shared.BUNDLE_ARTIFACT, "digest": "sha256:" + hashlib.sha256(data).hexdigest()}}]})
        asked = []

        def fetch(artifact, digest, handed=data):
            asked.append((artifact, digest))
            return handed
        with unittest.mock.patch.object(bundle.rules, "listed_at", lambda *a: (own_list(), None)):
            self.assertIsNone(bundle.held(result["effects"], self.BASE, "the read token", REPO, fetch))
            self.assertEqual(asked, [("result", result["effects"]["push_commits"][0]["bundle"]["digest"])])
            self.assertEqual(bundle.held(result["effects"], self.BASE, "the read token", REPO,
                                         lambda a, d: fetch(a, d, data[:-2] + b"d\n")), ("item", "bundle_digest_differs"))

    def test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded(self):  # issue 838, "The hand-over"
        def handed(data):
            return {"push_commits": [{"id": "e9", "bundle": {"artifact": shared.BUNDLE_ARTIFACT,
                                                             "digest": "sha256:" + hashlib.sha256(data).hexdigest()}}]}

        def hold(effects, fetch):
            with unittest.mock.patch.object(bundle.rules, "listed_at", lambda *a: (own_list(), None)):
                return bundle.held(effects, self.BASE, "the read token", REPO, fetch)
        with tempfile.TemporaryDirectory() as root:
            folder = pathlib.Path(root, "result")
            folder.mkdir()
            fetch = bundle.fetched_from(root, "result")
            # What `run` wrote is fetched by its artifact, and passes the hold.
            data = a_bundle(changed("docs/a.md"))
            (folder / shared.BUNDLE_FILE).write_bytes(data)
            self.assertEqual(fetch(shared.BUNDLE_ARTIFACT, "any"), data)
            self.assertIsNone(hold(handed(data), fetch))
            # Bytes that are not the digest the push names are the Role's.
            self.assertEqual(hold(handed(data[:-2] + b"d\n"), fetch), ("item", "bundle_digest_differs"))
            # An artifact not the one `run` hands the bundle over in is never read.
            with unittest.mock.patch.object(bundle.steps, "bounded", lambda *a: self.fail("read")):
                with self.assertRaises(bundle.NotHandedOver):
                    fetch("bundle", "any")
                self.assertEqual(self.held(data, fetch=fetch)[0], ("item", "bundle_not_handed_over"))
            # At the bound it is read whole; past it, at most the bound and one byte, and the Role's.
            (folder / shared.BUNDLE_FILE).write_bytes(of_size(bundle.LARGEST))
            self.assertEqual(fetch(shared.BUNDLE_ARTIFACT, "any"), of_size(bundle.LARGEST))
            self.assertIsNone(hold(handed(of_size(bundle.LARGEST)), fetch))
            (folder / shared.BUNDLE_FILE).write_bytes(of_size(bundle.LARGEST + 9))
            self.assertEqual(len(fetch(shared.BUNDLE_ARTIFACT, "any")), bundle.LARGEST + 1)
            self.assertEqual(hold(handed(of_size(bundle.LARGEST + 9)), fetch), ("item", "bundle_too_large"))
            # No file, a folder, or a link in its place, to a patch outside the folder or in it: nothing handed over.
            (folder / shared.BUNDLE_FILE).unlink()
            self.assertEqual(hold(handed(data), fetch), ("item", "bundle_not_handed_over"))
            (folder / shared.BUNDLE_FILE).mkdir()
            self.assertEqual(hold(handed(data), fetch), ("item", "bundle_not_handed_over"))
            (folder / shared.BUNDLE_FILE).rmdir()
            pathlib.Path(root, "elsewhere.patch").write_bytes(data)
            (folder / shared.BUNDLE_FILE).symlink_to(pathlib.Path(root, "elsewhere.patch"))
            self.assertEqual(hold(handed(data), fetch), ("item", "bundle_not_handed_over"))
            (folder / shared.BUNDLE_FILE).unlink()
            (folder / "other.patch").write_bytes(data)
            (folder / shared.BUNDLE_FILE).symlink_to(folder / "other.patch")
            self.assertEqual(hold(handed(data), fetch), ("item", "bundle_not_handed_over"))
            # No result folder to read, the download's, is the Factory's: none, a file, or a link in its place.
            self.assertEqual(hold(handed(data), bundle.fetched_from(root, "other")), ("environment", "bundle_unfetched"))
            pathlib.Path(root, "file").write_bytes(data)
            self.assertEqual(hold(handed(data), bundle.fetched_from(root, "file")), ("environment", "bundle_unfetched"))
            pathlib.Path(root, "linked").symlink_to(folder)
            (folder / shared.BUNDLE_FILE).unlink()
            (folder / shared.BUNDLE_FILE).write_bytes(data)
            self.assertIsNone(hold(handed(data), fetch))
            self.assertEqual(hold(handed(data), bundle.fetched_from(root, "linked")), ("environment", "bundle_unfetched"))
            # The fetch given no folder fetches nothing, even where it runs beside a result folder that holds a bundle.
            here = os.getcwd()
            try:
                os.chdir(root)
                with self.assertRaises(bundle.Unfetched):
                    bundle.fetch_bundle(shared.BUNDLE_ARTIFACT, "any")
            finally:
                os.chdir(here)
            # Another folder that is there is read alone, never the result folder beside it, with a bundle or none.
            pathlib.Path(root, "empty").mkdir()
            self.assertEqual(hold(handed(data), bundle.fetched_from(root, "empty")), ("item", "bundle_not_handed_over"))
            second = a_bundle(changed("docs/b.md"))
            pathlib.Path(root, "second").mkdir()
            pathlib.Path(root, "second", shared.BUNDLE_FILE).write_bytes(second)
            self.assertEqual(bundle.fetched_from(root, "second")(shared.BUNDLE_ARTIFACT, "any"), second)
            self.assertIsNone(hold(handed(second), bundle.fetched_from(root, "second")))

    def test_every_name_a_patch_writes_or_reads_is_read_from_it(self):
        self.assertEqual(bundle.names(a_bundle(changed("docs/a.md"))), (["docs/a.md"], []))
        # A rename's and a copy's source are read, as is each side of a hunk's file.
        copied = ("diff --git a/kernel/x.py b/docs/y.py\nsimilarity index 90%\ncopy from kernel/x.py\ncopy to docs/y.py\n"
                  "--- a/kernel/x.py\n+++ b/docs/y.py\n@@ -1 +1,2 @@\n a\n+z\n")
        self.assertEqual(bundle.names(a_bundle(moved("config/hooks.json", "docs/h.json"), copied)),
                         (["docs/h.json", "docs/y.py"], ["config/hooks.json", "kernel/x.py"]))
        # A file made, a file removed, an empty file made, and a mode changed.
        made = "diff --git a/n.md b/n.md\nnew file mode 100644\nindex 0000000..1111111\n--- /dev/null\n+++ b/n.md\n@@ -0,0 +1 @@\n+x\n"
        gone = "diff --git a/o.md b/o.md\ndeleted file mode 100644\nindex 1111111..0000000\n--- a/o.md\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n"
        empty = "diff --git a/e.md b/e.md\nnew file mode 100644\nindex 0000000..e69de29\n"
        mode = "diff --git a/run.sh b/run.sh\nold mode 100644\nnew mode 100755\n"
        self.assertEqual(bundle.names(a_bundle(made, gone, empty, mode)), (["n.md", "o.md", "e.md", "run.sh"], []))
        # A name with a space, ended by a tab on its sides; a name git quoted, its bytes past ASCII in octal.
        spaced = ("diff --git a/docs/a b.md b/docs/a b.md\nindex 1..2 100644\n--- a/docs/a b.md\t\n+++ b/docs/a b.md\t\n"
                  "@@ -1 +1 @@\n-a\n+b\n")
        quoted = ('diff --git "a/docs/caf\\303\\251.md" "b/docs/caf\\303\\251.md"\nindex 1..2 100644\n'
                  '--- "a/docs/caf\\303\\251.md"\n+++ "b/docs/caf\\303\\251.md"\n@@ -1 +1 @@\n-a\n+b\n')
        self.assertEqual(bundle.names(a_bundle(spaced, quoted)), (["docs/a b.md", "docs/caf\u00e9.md"], []))
        # A rename whose names hold spaces cannot be told apart in its header: its rename lines name both.
        self.assertEqual(bundle.names(a_bundle(moved("kernel/a b.py", "docs/c d.py"))), (["docs/c d.py"], ["kernel/a b.py"]))
        # A mode changed on a name with a space: its header alone names it, read as git reads it (Muse's read).
        spaced_mode = "diff --git a/docs/a b.md b/docs/a b.md\nold mode 100644\nnew mode 100755\n"
        self.assertEqual(bundle.names(a_bundle(spaced_mode)), (["docs/a b.md"], []))
        # A quoted name's bytes are unquoted as git unquotes them, and read as UTF-8 once (Argon's read).
        raw = b'diff --git "a/\xc3\x83\xc2\xa9" "b/\xc3\x83\xc2\xa9"\nold mode 100644\nnew mode 100755\n'
        self.assertEqual(bundle.names(raw), (["\u00c3\u00a9"], []))
        # A line with no newline at the end of a file.
        last = "diff --git a/z.md b/z.md\nindex 1..2 100644\n--- a/z.md\n+++ b/z.md\n@@ -1 +1 @@\n-a\n\\ No newline at end of file\n+b\n\\ No newline at end of file\n"
        self.assertEqual(bundle.names(a_bundle(last)), (["z.md"], []))
        # A count of nine digits, leading zeros and all, is read (Astra's read).
        self.assertEqual(bundle.names(a_bundle(changed("docs/a.md").replace("@@ -1,2 +1,2 @@", "@@ -1,000000002 +1,000000002 @@"))),
                         (["docs/a.md"], []))

    def test_a_patch_as_git_writes_it_is_read_whole(self):
        # Against git itself: a change, a rename, a copy, a removal, a name with a space and one past ASCII.
        with tempfile.TemporaryDirectory() as where:
            tree = pathlib.Path(where)
            run = lambda *args: subprocess.run(("git",) + args, cwd=tree, check=True, capture_output=True).stdout
            run("init", "-q")
            (tree / "kernel").mkdir()
            (tree / "kernel" / "x.py").write_text("a\nb\nc\nd\ne\nf\n")
            (tree / "a b.md").write_text("one\n")
            (tree / "old.md").write_text("gone\n")
            run("add", "-A")
            first = run("write-tree").decode().strip()
            run("mv", "kernel/x.py", "docs.py")
            (tree / "copy.py").write_text("a\nb\nc\nd\ne\nf\nz\n")
            (tree / "a b.md").write_text("two\n")
            (tree / "caf\u00e9.md").write_text("new\n")
            (tree / "old.md").unlink()
            run("add", "-A")
            data = run("-c", "core.quotepath=true", "diff", "--cached", "-M", "-C", "--find-copies-harder", first)
        written, read = bundle.names(data)
        self.assertEqual((sorted(written), sorted(read)),
                         (sorted(["a b.md", "caf\u00e9.md", "copy.py", "docs.py", "old.md"]), ["kernel/x.py"]))

    def test_what_is_not_a_patch_of_text_is_unreadable(self):
        good = changed("docs/a.md")
        for data in (b"", "", None, good.encode()[:-1], ("From x\n" + good).encode(),
                     b"--- a/docs/a.md\n+++ b/docs/a.md\n@@ -1 +1 @@\n-a\n+b\n",
                     good.replace("index 1111111..2222222 100644\n", "something else\n").encode(),
                     good.replace(" a\n-b\n+c\n", " a\n-b\n").encode(),
                     good.replace(" a\n-b\n+c\n", " a\n-b\n+c\n+d\n").encode(),
                     good.replace("+++ b/docs/a.md\n", "").encode(),
                     good.replace("+++ b/docs/a.md", "+++ docs/a.md").encode(),
                     good.replace(" a\n", "a\n").encode(),
                     good.replace("@@ -1,2 +1,2 @@", "@@ -1,2 @@").encode(),
                     "diff --git a/x.bin b/x.bin\nindex 1..2 100644\nGIT binary patch\nliteral 2\nJcmZQ%0000\n\n".encode(),
                     "diff --git a/x.bin b/x.bin\nindex 1..2 100644\nBinary files a/x.bin and b/x.bin differ\n".encode(),
                     b"diff --git a/caf\xe9.md b/caf\xe9.md\nold mode 100644\nnew mode 100755\n",
                     b"diff --git a/x.md b/y.md\nsimilarity index 100%\nrename from caf\xe9.md\nrename to y.md\n",
                     # A quote git would read otherwise: an unquoted name that holds one, or text after a quoted name, in
                     # a header that alone names the file (the Claude review of #139: git reads CODEOWNERS from these).
                     b'diff --git a/CODEOWNERS "b/CODEOWNERS" "b/docs/zz"\nold mode 100644\nnew mode 100755\n',
                     b'diff --git a/docs/CODEOWNERS "b/docs/CODEOWNERS" "b/zz"\nnew file mode 100644\nindex 0000000..e69de29\n',
                     b'diff --git a/CODEOWNERS "b/CODEOWNERS" y b/CODEOWNERS "b/CODEOWNERS" y\nold mode 100644\nnew mode 100755\n',
                     b'diff --git "a/CODEOWNERS" x "b/docs/a"\nold mode 100644\nnew mode 100755\n',
                     b'diff --git a/x.md b/y.md\nsimilarity index 100%\nrename from x"y.md\nrename to y.md\n',
                     b"diff --git a/x\ty.md b/x\ty.md\nold mode 100644\nnew mode 100755\n",
                     # A count no change is long enough to hold, which no Python reads on every version.
                     ("diff --git a/docs/x b/docs/x\n--- a/docs/x\n+++ b/docs/x\n@@ -1," + "9" * 5000 + " +1 @@\n-a\n+b\n").encode(),
                     # /dev/null with no mode line that makes or removes a file is a path git writes: dev/null.
                     b"diff --git a/docs/x b/docs/x\nindex 1..2 100644\n--- a/docs/x\n+++ /dev/null\n@@ -1,2 +1,2 @@\n a\n-b\n+c\n",
                     b"diff --git a/docs/x b/docs/x\nnew file mode 100644\n--- a/docs/x\n+++ b/docs/x\n@@ -0,0 +1 @@\n+x\n",
                     # A count of ten digits; a side of another prefix whose name the header holds; a line with a NUL,
                     # a binary change written as text; and a line led by a backslash that is no marker git writes
                     # (Astra's read).
                     good.replace("@@ -1,2 +1,2 @@", "@@ -1,0000000002 +1,2 @@").encode(),
                     good.replace("+++ b/docs/a.md", "+++ c/docs/a.md").encode(),
                     good.replace("--- a/docs/a.md", "--- c/docs/a.md").encode(),
                     # A header of other prefixes, which alone names a file whose mode changed (Astra's second read).
                     b"diff --git long/.github/CODEOWNERS long/.github/CODEOWNERS\nold mode 100644\nnew mode 100755\n",
                     b"diff --git a/docs/p.bin b/docs/p.bin\nnew file mode 100644\n--- /dev/null\n+++ b/docs/p.bin\n@@ -0,0 +1 @@\n+\x00\n",
                     b"diff --git a/docs/a.md b/docs/a.md\n--- a/docs/a.md\n+++ b/docs/a.md\n@@ -1 +1 @@\n-a\n\\ x\n+b\n",
                     b"diff --git a/docs/a.md b/docs/a.md\n--- a/docs/a.md\n+++ b/docs/a.md\n@@ -1 +1 @@\n-a\n+b\n\\ x\n",
                     # A side that names what the header does not, or a header that cannot be read and no rename's
                     # lines, so that a side would name the file alone, as git reads it otherwise (Argon's read).
                     b"diff --git a/README.md b/README.md\n--- a/kernel/gate.py\n+++ b/kernel/gate.py\n@@ -1 +1 @@\n-o\n+n\n",
                     b"diff --git a/one two b/three four\n--- a/kernel/gate.py x\n+++ b/kernel/gate.py x\n@@ -1 +1 @@\n-o\n+n\n",
                     b"diff --git a/p q b/r s\n--- a/p q\n+++ b/r s\n@@ -1 +1 @@\n-a\n+b\n",
                     b"diff --git a/README.md b/README.md\n--- a/kernel/gate.py\t2026-01-01\n+++ b/kernel/gate.py\t2026-01-01\n@@ -1 +1 @@\n-o\n+n\n",
                     b"diff --git a/one two b/three four\nrename from README.md\nrename to kernel/gate.py\t\n",
                     # An escape git does not write, and a quote unescaped inside a quoted name.
                     b'diff --git "a/\\x" "b/\\x"\nold mode 100644\nnew mode 100755\n',
                     b'diff --git "a/x" "b/x"\nold mode 100644\nnew mode 100755\nrename from "a"b"\nrename to y\n',
                     b'diff --git "a/x\\377.md" "b/x\\377.md"\nold mode 100644\nnew mode 100755\n',
                     b"diff --git a/x b/y z\nold mode 100644\nnew mode 100755\n",
                     b"diff --git a/\nold mode 100644\nnew mode 100755\n",
                     b"diff --git a/x.md b/x.md\nrename from \"x\nrename to y\n"):
            self.assertIsNone(bundle.names(data), data)

    def test_a_push_is_held_to_the_bases_list_by_each_class_of_path(self):
        # What a person must judge, and what a model Lens is given, is refused, changed or renamed out of; what only a
        # deterministic Lens reads, and the rest, is pushed (decision 0020 holds it at convergence).
        refused = (".github/workflows/verify.yml", ".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS",
                   "lifecycle/pull_request.json", "config/authority.json", "kernel/gate.py", "kernel/brakes.py",
                   "config/hooks.json", "roles/pr-review.json", "roles/pr-review/prompt.md", "harness/apply.py",
                   "config/rubric-pr-review.json", "config/harness.json", "tools/hooks/protected.py", "guards/patch.py",
                   "guards/sub/data.json", "Makefile", "tools/check_context.py", "tools/mutants.py")
        pushed = ("kernel/derive.py", "tests/test_apply.py", "tools/mutants_of/kernel_decide.py", "README.md", ".gitleaks.toml",
                  "schemas/effect.schema.json", "docs/Makefile", "docs/a.md", "docs/decisions/x.md")
        for path in refused:
            for data in (a_bundle(changed(path)), a_bundle(moved(path, "docs/moved.md")),
                         a_bundle(moved("docs/moved.md", path)), a_bundle(changed("docs/a.md"), changed(path))):
                self.assertEqual(self.held(data)[0], ("item", "push_protected"), (path, data))
        for path in pushed:
            for data in (a_bundle(changed(path)), a_bundle(moved(path, "docs/moved.md"))):
                self.assertIsNone(self.held(data)[0], (path, data))

    def test_the_list_is_the_bases_read_first_and_unread_refuses_every_push(self):
        data = a_bundle(changed("docs/a.md"))
        said, asked = self.held(data)
        self.assertEqual((said, asked), (None, [("the read token", REPO, self.BASE)]))
        # A list that cannot be read refuses the push, the Factory's, and no bundle is fetched for it.
        fetched = []
        said, _ = self.held(data, why="push_list_unreadable", fetch=lambda a, d: fetched.append(a) or data)
        self.assertEqual((said, fetched), (("environment", "push_list_unreadable"), []))
        # So does a list the refusal cannot read, though it was read.
        self.assertEqual(self.held(data, listed=[])[0], ("environment", "push_list_unreadable"))
        # A list read from the head, which would let the change take itself off it, is never asked: only `base` is.
        self.assertNotIn(HEAD, [sha for _, _, sha in asked])

    def test_a_bundle_is_taken_only_by_its_digest_and_read_from_itself(self):
        data = a_bundle(changed("docs/a.md"))
        # Not fetched, the Factory's; bytes that are not the digest named, or no patch, the Role's.
        for raised in (bundle.Unfetched("none"), github.Unanswered("none"), OSError("none")):
            def fetch(artifact, digest, raised=raised):
                raise raised
            self.assertEqual(self.held(data, fetch=fetch)[0], ("environment", "bundle_unfetched"), raised)
        # An artifact the Run did not hand over is the Role's, as the Result names it (the Claude review of #139).
        def absent(artifact, digest):
            raise bundle.NotHandedOver(artifact)
        self.assertEqual(self.held(data, fetch=absent)[0], ("item", "bundle_not_handed_over"))
        other = a_bundle(changed("config/hooks.json"))
        for given in (other, data + b"\n", "text", None):
            self.assertEqual(self.held(data, fetch=lambda a, d, given=given: given)[0], ("item", "bundle_digest_differs"),
                             given)
        self.assertEqual(self.held(b"not a patch\n")[0], ("item", "bundle_unreadable"))
        # The names are the bundle's, never the Result's: one that says docs/ alone but changes the rules is refused.
        self.assertEqual(self.held(other)[0], ("item", "push_protected"))
        # A step that names no folder fetches nothing, the Factory's (issue 838).
        with self.assertRaises(bundle.Unfetched):
            bundle.fetch_bundle("bundle", push_effect(data)["bundle"]["digest"])
        self.assertEqual(self.held(data, fetch=bundle.fetch_bundle)[0], ("environment", "bundle_unfetched"))
        # A Result that asks for no push reads no list.
        with unittest.mock.patch.object(bundle.rules, "listed_at", lambda *a: self.fail("read")):
            self.assertIsNone(bundle.held({"submit_review": []}, self.BASE, "t", REPO))
            self.assertIsNone(bundle.held({"push_commits": []}, self.BASE, "t", REPO))

    def test_a_bundle_of_the_bound_is_taken_and_one_a_byte_larger_is_refused_unread(self):  # issue 2448
        # The bound is effect/1's patch text at four bytes a character, read from the schema.
        push = shared.SCHEMAS["effect"]["properties"]["push_commits"]["items"]
        body = push["properties"]["patch"]["properties"]["body"]["maxLength"]
        self.assertEqual(bundle.LARGEST, 4 * body)
        self.assertIsNone(self.held(of_size(bundle.LARGEST))[0])
        # Past it the bundle is the Role's, though its digest is the one named, and it is neither hashed nor read.
        data, real = of_size(bundle.LARGEST + 1), bundle.hashlib.sha256
        effect = push_effect(data)
        with unittest.mock.patch.object(bundle, "names", lambda data: self.fail("read")), \
                unittest.mock.patch.object(bundle.hashlib, "sha256", lambda *a: self.fail("hashed") if a and a[0] == data
                                           else real(*a)), \
                unittest.mock.patch.object(bundle.rules, "listed_at", lambda *a: (own_list(), None)):
            self.assertEqual(bundle.held({"push_commits": [effect]}, self.BASE, "t", REPO, lambda a, d: data),
                             ("item", "bundle_too_large"))
        # Past it a digest that differs is still too large, so the size is asked first however the bytes are hashed.
        with unittest.mock.patch.object(bundle, "names", lambda data: self.fail("read")), \
                unittest.mock.patch.object(bundle.hashlib, "sha256", lambda *a: self.fail("hashed") if a and a[0] == data
                                           else real(*a)), \
                unittest.mock.patch.object(bundle.rules, "listed_at", lambda *a: (own_list(), None)):
            self.assertEqual(bundle.held({"push_commits": [push_effect(b"another")]}, self.BASE, "t", REPO,
                                         lambda a, d: data), ("item", "bundle_too_large"))


class Opened(unittest.TestCase):
    """What an opening Run records of the pull request it opened (issue 342, decision 0097). No Effect opens one yet."""
    BRANCH = "factory-work/issue-36-1"

    def test_an_opening_run_records_the_pull_request_it_opened_by_its_number_on_its_branch(self):
        def kept(done):
            return shared.errors(dict(json.loads((ROOT / "examples" / "applied.json").read_text()), effects=[done],
                                      findings=[]), "applied")
        for state, number in (("applied", 26), ("already_applied", 26), ("applied", 1)):
            done = apply.opened("e1", 36, self.BRANCH, {"state": state, "number": number, "head": self.BRANCH})
            self.assertEqual(done, {"id": "e1", "type": "open_pull_request", "state": state, "key": str(number),
                                    "reason": None})
            self.assertEqual(kept(done), [])
        # A refusal or a failure keeps its reason, each its own, and names no pull request.
        for state, why in (("failed", "effect_failed"), ("refused", "push_protected"), ("failed", "token_refused")):
            done = apply.opened("e1", 36, self.BRANCH, {"state": state, "number": 26, "head": self.BRANCH, "reason": why})
            self.assertEqual(done, {"id": "e1", "type": "open_pull_request", "state": state, "key": None,
                                    "reason": why})
            self.assertEqual(kept(done), [])
        # The other side, each still a record applied/1 holds: a reason that is no code, or one given with any other
        # state; a number not read back as one; one read back on another branch, or on another issue's though it
        # was asked for that branch; a branch not of the Factory's shape; or a read-back that is none.
        lost = {"id": "e1", "type": "open_pull_request", "state": "failed", "key": None, "reason": "not_read_back"}
        for back in ({"state": "failed", "reason": "HTTP 502 Bad Gateway"}, {"state": "refused", "reason": True},
                     {"state": "failed", "reason": ""}, {"state": "pending", "reason": "effect_failed"},
                     {"state": "applied", "number": 26, "head": "factory-work/issue-37-1", "reason": "effect_failed"}):
            self.assertEqual(apply.opened("e1", 36, self.BRANCH, back), lost, back)
            self.assertEqual(kept(apply.opened("e1", 36, self.BRANCH, back)), [])
        other = "factory-work/issue-37-1"
        self.assertEqual(apply.opened("e1", 36, other, {"state": "applied", "number": 26, "head": other}), lost)
        for issue in ("36", None, True):
            self.assertEqual(apply.opened("e1", issue, self.BRANCH, {"state": "applied", "number": 26,
                                                                     "head": self.BRANCH}), lost, issue)
        for branch, back in ((self.BRANCH, {"state": "applied", "number": "26", "head": self.BRANCH}),
                             (self.BRANCH, {"state": "applied", "number": 0, "head": self.BRANCH}),
                             (self.BRANCH, {"state": "applied", "number": -26, "head": self.BRANCH}),
                             (self.BRANCH, {"state": "applied", "number": True, "head": self.BRANCH}),
                             (self.BRANCH, {"state": "applied", "number": None, "head": self.BRANCH}),
                             (self.BRANCH, {"state": "applied", "number": 26, "head": "factory-work/issue-37-1"}),
                             (self.BRANCH, {"state": "applied", "number": 26}),
                             ("main", {"state": "applied", "number": 26, "head": "main"}),
                             ("factory-work/issue-36-1x", {"state": "applied", "number": 26,
                                                           "head": "factory-work/issue-36-1x"}),
                             (None, {"state": "applied", "number": 26, "head": None}),
                             (self.BRANCH, {"state": "pending", "number": 26, "head": self.BRANCH}),
                             (self.BRANCH, {"state": "failed", "number": 26, "head": self.BRANCH}),
                             (self.BRANCH, None), (self.BRANCH, "applied")):
            self.assertEqual(apply.opened("e1", 36, branch, back), lost, (branch, back))


class Job(unittest.TestCase):
    CONFIG = {"kernel": support.CONFIG, "rubric": RUBRIC, "authority": AUTHORITY, "advisory": ADVISORY, "github_run": 4242,
              "app": APPS["apps"]["pr-review"], "needs": APPS["needs"], "max_diff_characters": 60000}

    def test_a_result_refused_for_its_own_fields_reads_no_diff(self):  # issue 573
        # Every check that needs no diff is made before the diff is read: a Result one refuses spends no read, and is
        # refused for itself, never for a read that failed (bytes that are not the content would say content_moved).
        n1, n2 = result()["findings"]
        unread = dict(self.CONFIG, rubric={"criteria": []})
        for res, over, want in ((result(run="r_01JA7Z"), {}, ("item", "result_not_the_runs")),
                                (result(release="factory/v0.3.2"), {}, ("item", "result_not_the_runs")),
                                (result(status="incomplete", reason="change_not_reviewed_whole"), {},
                                 ("item", "change_not_reviewed_whole")),
                                (result(reason="change_not_reviewed_whole"), {}, ("item", "reason_not_the_status")),
                                (result(coverage=result()["coverage"][1:]), {}, ("item", "uncovered")),
                                (result(), {"config": unread}, ("environment", "coverage_unreadable")),
                                (result(), {"task": the_task(permitted_effects=["submit_review"])},
                                 ("item", "effect_not_permitted")),
                                (result(findings=[n1, n2, dict(n2, ref="n3")]), {}, ("item", "finding_not_posted_once")),
                                (result(findings=[dict(n1, location=dict(n1["location"], path="kernel/admission.py")),
                                                  n2]), {}, ("item", "finding_not_on_change")),
                                (result(findings=[dict(n1, adopted_from=dict(n1["adopted_from"], lens="muse")), n2]),
                                 {}, ("item", "adopted_lens_not_advisory")),
                                (result(dispositions=[{"finding": "f_1234567890abcdef", "decision": {"result": "accepted"}}]),
                                 {}, ("item", "disposition_of_no_finding"))):
            record, ended, calls = self.go(res, change=None, facts=the_facts(), **over)
            self.assertEqual(((ended["outcome"], ended["reason"]), calls["diff"], calls["mint"]), (want, 0, []), want)
        # A read that would fail, or find the head moved, is never made for such a Result, so its refusal is its own.
        for raised in (github.Unanswered("no answer"), Moved("moved")):
            record, ended, calls = self.go(result(run="r_01JA7Z"), change=raised, facts=the_facts())
            self.assertEqual((ended["outcome"], ended["reason"], calls["diff"]), ("item", "result_not_the_runs", 0))

    def test_the_tasks_diff_is_built_again_from_the_diff_read_again(self):  # issue 567
        # The lines a Finding is held to are the diff's as the item is read again, cut as the Run's Task was.
        record, ended, calls = self.go(result())
        self.assertEqual([kind for _, kind, _ in calls["written"]], ["submit_review", "create_check_run"])
        moved = lambda *parts: "".join(parts).encode()
        for change in (moved(PARTS[0]), RAW + b"\n", b"", None):
            record, ended, calls = self.go(result(), change=change)
            self.assertEqual((ended["outcome"], ended["reason"], calls["mint"]), ("superseded", "content_moved", []),
                             change)
            # Each Effect the Result asked for is recorded refused for that reason, and none written.
            self.assertEqual([(e["id"], e["state"], e["reason"]) for e in record["effects"]],
                             [("e1", "refused", "content_moved"), ("e2", "refused", "content_moved")], change)
        # A change under the Run is told by the facts first, in refusal's order, whatever the bytes: a closed item that
        # moved is closed, and content that moved is told so with no diff read.
        closed = support.facts(state="closed", content_id="sha256:bbbb")
        for facts, change, want in ((closed, b"other", "item_closed"), (closed, None, "item_closed"),
                                    (support.facts(content_id="sha256:bbbb"), None, "content_moved")):
            record, ended, calls = self.go(result(), facts=facts, change=change)
            self.assertEqual((ended["outcome"], ended["reason"], calls["mint"]), ("superseded", want, []), want)
            self.assertEqual({e["reason"] for e in record["effects"]}, {want})
        # No diff is read of an item the facts show closed, moved, held or paused, or the Pause unread, or the Kernel
        # not admitting the Run: such a read can hide the change. Bytes of another content would say content_moved.
        other = support.run(name="r_01JA7Z", status="in_progress", at="2026-10-11T12:59:00Z")
        for over, want in (({"facts": closed}, "item_closed"),
                           ({"facts": support.facts(content_id="sha256:bbbb")}, "content_moved"),
                           ({"facts": support.facts(label_events=[support.labelled("factory:hold")])}, "item_held"),
                           ({"context": support.context(paused=True, active_runs=1)}, "paused"),
                           ({"context": support.context(paused=None, active_runs=1)}, "pause_unreadable"),
                           ({"records": runs() + [other]}, "not_admitted")):
            record, ended, calls = self.go(result(), change=b"other bytes", **over)
            self.assertEqual((ended["outcome"], ended["reason"], calls["diff"]), ("superseded", want, 0), want)
        record, ended, calls = self.go(result())
        self.assertEqual(calls["diff"], 1)
        # A pull request that moved while its diff was read, or a diff GitHub did not answer, is the step's to end, as
        # head_moved or facts_unreadable: never taken for moved content.
        for raised in (Moved("moved"), github.Unanswered("no answer")):
            with self.assertRaises(type(raised)):
                self.go(result(), change=raised)
        # Only a Result that posts a Finding needs the diff: one that did not complete, or posts none, reads none.
        for res in (result(status="incomplete", reason="change_not_reviewed_whole"),
                    result(status="failed", reason="engine_failed"), result(findings=[], effects={}, coverage=[])):
            record, ended, calls = self.go(res, change=None, config=dict(self.CONFIG, rubric=None))
            self.assertEqual((calls["diff"], ended["reason"] == "content_moved"), (0, False), res["status"])
        # Cut where the Run's Task was cut: a file it left out holds no line, though the bytes hold it.
        short = dict(self.CONFIG, max_diff_characters=len(task_.numbered(PARTS[0])) + 2)
        record, ended, calls = self.go(result(), config=short)
        self.assertEqual((ended["outcome"], ended["reason"]), ("item", "finding_not_in_hunk"))

    def go(self, res, refusing=False, write=None, mint_refuses=None, task=None, records=None, context=None,
           revoked=True, config=None, facts=None, change=RAW, held=None, work=None, head=HEAD):
        calls = {"mint": [], "revoke": 0, "written": [], "diff": 0, "read": 0}
        given = facts

        def read():
            calls["read"] += 1
            facts = the_facts(state="closed") if refusing else given or the_facts()
            return (facts, head.pop(0) if isinstance(head, list) else head, runs() if records is None else records,
                    support.context(active_runs=1) if context is None else context, diff)

        def diff():
            calls["diff"] += 1
            if isinstance(change, Exception):
                raise change
            return change
        real = task_.diff_of

        def diff_of(change, facts, admit, config):
            # That the bytes hash to the content admitted is task.py's to check (tests/test_harness.py): here the
            # content the tests admit, sha256:aaaa, is RAW's.
            if admit["content_id"] == "sha256:aaaa":
                if change != RAW:
                    raise task_.Refused("not the content admitted")
                admit = dict(admit, content_id=RAW_ID)
            return real(change, facts, admit, config)

        def mint(wanted):
            calls["mint"].append(wanted)
            if mint_refuses:
                raise identity.Refused(mint_refuses)
            def revoke():
                calls["revoke"] += 1
                return revoked
            return "a transport with the token", revoke

        def wrote(transport, kind, req):
            calls["written"].append((transport, kind, req))
            if write:
                return write(kind, req)
            surfaces = {c["finding"]: "PRRT_kw7" for c in req.get("comments", ())}
            return {"state": "applied", "key": "PRR_kwDOA7", "surfaces": surfaces}
        with unittest.mock.patch.object(apply.task_, "diff_of", diff_of):
            record, ended = apply.job(task or the_task(), res, read, wrote, mint, ROLE, config or self.CONFIG, NOW,
                                      held=held, work=work)
        self.assertEqual(shared.errors(record, "applied"), [])
        self.assertEqual(shared.errors(ended, "outcome"), [])
        return record, ended, calls

    def test_a_run_the_kernel_no_longer_admits_records_the_reason_it_gave(self):  # issue 2316
        other = support.run(name="r_01JA7Z", status="in_progress", at="2026-10-11T12:59:00Z")
        record, ended, calls = self.go(result(), records=runs() + [other])
        self.assertEqual((record["reasked"], ended["reason"], calls["mint"]), ("awaiting_review", "not_admitted", []))
        self.assertEqual({e["reason"] for e in record["effects"]}, {"not_admitted"})
        # A record of any other refusal, or of a Result written, holds no reason of the Kernel's.
        for over in ({"refusing": True}, {}):
            record, ended, calls = self.go(result(), **over)
            self.assertNotIn("reasked", record, over)

    def test_a_record_keeps_the_head_read_only_on_the_content_admitted(self):  # issue 2064, decision 2201
        # The commit apply read is kept where its read found the content admitted, written or refused.
        for over in ({}, {"refusing": True}, {"mint_refuses": "token_refused"}, {"head": [HEAD, "b" * 40]}):
            record, ended, calls = self.go(result(), **over)
            self.assertEqual((record.get("head"), calls["read"]), (HEAD, 1), over)     # its one read's, never a later
        record, ended, calls = self.go(result(), head="0123456789" * 4)     # a commit of digits alone
        self.assertEqual(record.get("head"), "0123456789" * 4)
        # Taken before any Effect: a write that changes the facts its read gave leaves the head kept.
        facts = the_facts()

        def moving(kind, req):
            facts["content_id"] = "sha256:bbbb"
            surfaces = {c["finding"]: "PRRT_kw7" for c in req.get("comments", ())}
            return {"state": "applied", "key": "PRR_kwDOA7", "surfaces": surfaces}
        record, ended, calls = self.go(result(), facts=facts, write=moving)
        self.assertEqual((record.get("head"), facts["content_id"], len(calls["written"]) > 0),
                         (HEAD, "sha256:bbbb", True))
        # None on content that moved, by the facts or by the diff's bytes, or unread; none from a head no full commit.
        moved = the_facts(state="closed", content_id="sha256:bbbb")   # refused as closed, before its content is told
        for over in ({"facts": the_facts(content_id="sha256:bbbb")}, {"facts": the_facts(content_id=None)},
                     {"facts": moved},
                     {"change": b""}, {"head": HEAD.upper()}, {"head": HEAD[:39]}, {"head": HEAD + "0"},
                     {"head": "g" * 40}, {"head": None}, {"head": 7}):
            record, ended, calls = self.go(result(), **over)
            self.assertNotIn("head", record, over)
        self.assertEqual(self.go(result(), change=b"")[1]["reason"], "content_moved")
        # A Result unread was never read again, and keeps none.
        record, ended, calls = self.go(None)
        self.assertEqual((ended["reason"], "head" in record, calls["read"]), ("result_unreadable", False, 0))

    def test_a_check_run_is_made_once_a_run_keyed_by_the_run(self):  # issues 1748, 1754
        # P-93 round 7: the list before the create held nothing, and the create was taken.
        p93 = [e["response"] for e in json.loads((ROOT / "trials" / "P-93.json").read_text())["exchanges"]]
        listed = ("GET", "/repos/%s/commits/%s/check-runs?check_name=factory%%20%%2F%%20pr-review&filter=all&per_page=100"
                  % (ITEM["repo"], HEAD))
        create = ("POST", "/repos/%s/check-runs" % ITEM["repo"])
        self.assertEqual([(a["status"], a["body"].get("total_count")) for a in (p93[24], p93[25])], [(200, 0), (201, None)])
        req, = [req for _, kind, req in apply.requests(the_task(), result(), HEAD, ROLE) if kind == "create_check_run"]

        def writing(hub):
            def write(kind, req):
                if kind == "create_check_run":
                    return effects.role_write(hub, ITEM, kind, req, LOGIN)
                return {"state": "applied", "key": "PRR_kwDOA7",
                        "surfaces": {c["finding"]: "PRRT_kw7" for c in req["comments"]}}
            return write
        answer = p73_made(req)
        hub = GitHub((listed, copy.deepcopy(p93[24])), (create, ok(answer, 201)))
        record, ended, calls = self.go(result(), write=writing(hub))
        # One POST, no retry and no read by id: the create's answer is the read-back.
        self.assertEqual(([r["method"] for r in hub.sent], hub.answers), (["GET", "POST"], []))
        self.assertEqual([(e["id"], e["state"], e["key"]) for e in record["effects"]],
                         [("e1", "applied", "PRR_kwDOA7"), ("e2", "applied", answer["node_id"])])
        self.assertEqual((ended["outcome"], ended["reason"]), (None, None))
        # A next Run's request for the same Effect is keyed by that Run, so the list holding the first one's check run
        # finds it neither its own nor twice: it makes one of its own.
        first = hub.sent[1]["body"]["external_id"]
        later, = [req for _, kind, req in apply.requests(the_task(run="r_01JA7Z"), result(run="r_01JA7Z"), HEAD, ROLE)
                  if kind == "create_check_run"]
        self.assertEqual((first, later["external_id"]), ("%s:e2" % RUN, "r_01JA7Z:e2"))
        held = dict(p93[28]["body"]["check_runs"][0], external_id=first, app={"slug": LOGIN[: -len("[bot]")]})
        second = p73_made(later, id=answer["id"] + 1, node_id="CR_kwDOVFD6788AAAAfxuJeXB")
        hub = GitHub((listed, ok({"total_count": 1, "check_runs": [held]})), (create, ok(second, 201)))
        self.assertEqual(effects.role_write(hub, ITEM, "create_check_run", later, LOGIN)["key"], second["node_id"])
        self.assertEqual([(r["method"], (r.get("body") or {}).get("external_id")) for r in hub.sent],
                         [("GET", None), ("POST", "r_01JA7Z:e2")])

    def test_a_check_run_made_is_claimed_from_the_creates_answer_when_its_read_by_id_would_be_404(self):  # issue 1754
        # P-93 round 7: the list held nothing, the create was taken, and the read by id at once answered 404.
        p93 = [e["response"] for e in json.loads((ROOT / "trials" / "P-93.json").read_text())["exchanges"]]
        self.assertEqual(p93[27]["status"], 404)
        listed = ("GET", "/repos/%s/commits/%s/check-runs?check_name=factory%%20%%2F%%20pr-review&filter=all&per_page=100"
                  % (ITEM["repo"], HEAD))
        create = ("POST", "/repos/%s/check-runs" % ITEM["repo"])
        req, = [req for _, kind, req in apply.requests(the_task(), result(), HEAD, ROLE) if kind == "create_check_run"]
        answer = p73_made(req)
        got = ("GET", "/repos/%s/check-runs/%d" % (ITEM["repo"], answer["id"]))
        hub = GitHub((listed, copy.deepcopy(p93[24])), (create, ok(answer, 201)), (got, copy.deepcopy(p93[27])))
        key = answer["node_id"]
        self.assertEqual(effects.role_write(hub, ITEM, "create_check_run", req, LOGIN),
                         {"state": "applied", "key": key, "surfaces": {"n2": "%s:n2" % key}, "reason": None})
        self.assertEqual(hub.answers, [(got, p93[27])])
        output = answer["output"]
        for wrong in ({"external_id": "r_01JA7Z:e2"}, {"external_id": None}, {"head_sha": "0" * 40},
                      {"app": {"slug": "github-actions"}}, {"output": dict(output, annotations_count=0)},
                      {"output": dict(output, annotations_count=2)}, {"node_id": ""}, {"node_id": None},
                      {"id": str(answer["id"])}, {"name": "gates"}, {"status": "in_progress"},
                      {"conclusion": "failure"}):
            body = {k: v for k, v in p73_made(req, **wrong).items() if v is not None}
            hub = GitHub((listed, copy.deepcopy(p93[24])), (create, ok(body, 201)), (got, ok(answer)))
            self.assertEqual(effects.role_write(hub, ITEM, "create_check_run", req, LOGIN),
                             {"state": "sent", "key": None, "surfaces": {}, "reason": None}, wrong)
            self.assertEqual([r["method"] for r in hub.sent], ["GET", "POST"], wrong)
        # Recovered from the list, nothing was made here: it is still read by its id, and a 404 claims nothing.
        hub = GitHub((listed, ok({"total_count": 1, "check_runs": [answer]})), (got, copy.deepcopy(p93[27])))
        self.assertEqual(effects.role_write(hub, ITEM, "create_check_run", req, LOGIN)["state"], "sent")
        self.assertEqual([r["method"] for r in hub.sent], ["GET", "GET"])
        # The 201 P-93 caught, with no output and no node id, claims nothing: the Run fails it, and asks nothing more.
        hub = GitHub((listed, copy.deepcopy(p93[24])), (create, copy.deepcopy(p93[25])), (got, ok(answer)))
        record, ended, _ = self.go(result(), write=lambda kind, req: effects.role_write(hub, ITEM, kind, req, LOGIN)
                                   if kind == "create_check_run" else {"state": "applied", "key": "PRR_kwDOA7",
                                   "surfaces": {c["finding"]: "PRRT_kw7" for c in req["comments"]}})
        self.assertEqual((record["effects"][1]["state"], record["effects"][1]["reason"]), ("failed", "not_read_back"))
        self.assertEqual((ended["outcome"], ended["reason"]), ("environment", "effect_failed"))
        self.assertEqual([r["method"] for r in hub.sent], ["GET", "POST"])

    def test_a_refused_draft_mints_nothing(self):  # issue 838
        # A draft refused for its title or its text is the Role's attempt, and no token is minted or write sent for it.
        for title, code in (("Docs: end it", "title_no_area"), ("docs: see #12", "opening_links")):
            record, ended, calls = self.opening(("open_pull_request", [Opening().opening(title)]))
            self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"], calls["written"]),
                             (("item", code), [], []), title)
        # And a draft over GitHub's bounds in bytes, which `adapters/opening.py` counts, is refused alike (0238).
        made = draft.draft(Opening.GOOD, 838)[1]
        with unittest.mock.patch.object(apply.open_draft.port, "refusal",
                                        lambda title, body: "opening_title_bytes" if (title, body) == made else None):
            record, ended, calls = self.opening(("open_pull_request", [Opening().opening()]))
        self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"], calls["written"]),
                         (("item", "opening_title_bytes"), [], []))

    def test_a_push_is_held_before_anything_is_minted_and_its_refusal_recorded(self):  # issue 139
        data = a_bundle(changed("docs/a.md"))
        res = result(effects=dict(result()["effects"], push_commits=[push_effect(data)]))
        task = the_task(permitted_effects=["push_commits", "submit_review", "create_check_run"])
        seen = []

        def holding(why):
            def held(effects):
                seen.append(effects)
                return why
            return held
        # Refused: nothing is minted, and each Effect the Result asked for is recorded refused, the push first.
        for why in (("item", "push_protected"), ("environment", "push_list_unreadable"), ("item", "bundle_unreadable")):
            record, ended, calls = self.go(res, task=task, held=holding(why))
            self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"], calls["written"]), (why, [], []), why)
            self.assertEqual([(e["id"], e["type"], e["state"], e["reason"]) for e in record["effects"]],
                             [("e9", "push_commits", "refused", why[1]), ("e1", "submit_review", "refused", why[1]),
                              ("e2", "create_check_run", "refused", why[1])], why)
        self.assertEqual(seen[0], res["effects"])
        # A Result that asks for a push, and no hold given, is refused, the Factory's: no push lands unheld.
        record, ended, calls = self.go(res, task=task)
        self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"]), (("environment", "push_not_held"), []))
        # Held and let through, the push is sent first, by `harness/push.py` on the work branch, on top of the commit the
        # Decision admitted, by a token minted after; the Effects after it are written.
        with Dispatch() as sent:
            record, ended, calls = self.go(res, task=task, held=holding(None), config=self.granting(), work=a_work(data))
        self.assertEqual([kind for _, kind, _ in calls["written"]], ["submit_review", "create_check_run"])
        self.assertEqual(sent.pushed, [(READER, ("sender", "a transport with the token", ITEM["repo"], WORK), {
            "repo": ITEM["repo"], "branch": WORK, "parent": HEAD, "head": None,
            "message": "pr-review: the work of run %s for issue #838" % RUN, "patch": data, "judged": None,
            "contracted": None})])
        self.assertEqual(record["effects"][0], {"id": "e9", "type": "push_commits", "state": "applied", "key": PUSHED,
                                                "reason": None, "branch": WORK})
        self.assertEqual(calls["mint"][0]["contents"], "write")
        # Without a grant for it, the token is never minted wider than the Effects: the pr-review App holds no push.
        record, ended, calls = self.go(res, task=task, held=holding(None), work=a_work(data))
        self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"]), (("environment", "effect_not_granted"), []))
        # Held after every other check: a Result refused for itself is never held, nor is one that pushes nothing.
        seen.clear()
        record, ended, calls = self.go(result(run="r_01JA7Z", effects=res["effects"]), task=task, held=holding(None))
        self.assertEqual(((ended["outcome"], ended["reason"]), seen), (("item", "result_not_the_runs"), []))
        record, ended, calls = self.go(result(), held=holding(("item", "push_protected")))
        self.assertEqual((ended, seen), (self.go(result())[1], []))
        # One push to a Result: a second is no Result at all.
        twice = result(effects={"push_commits": [push_effect(data), dict(push_effect(data), id="e8")]})
        self.assertNotEqual(shared.errors(twice, "result"), [])
        self.assertEqual(shared.errors(res, "result"), [])
        # Nor may a Role the Task does not permit to push ask for one.
        record, ended, calls = self.go(res, held=holding(None))
        self.assertEqual((ended["outcome"], ended["reason"], seen), ("item", "effect_not_permitted", []))

    def test_an_opening_admitted_at_a_commit_may_push_none(self):  # decision 0238
        # It opens from the commit an earlier opening Run pushed: a push it asks is refused before a token is minted.
        record = json.loads((ROOT / "examples" / "pass.json").read_text())
        role = dict(ROLE, name="dev-lead", intents=[dict(ROLE["intents"][0], name="open-pull-request",
                                                          permitted_effects=["push_commits", "open_pull_request"])])
        data = a_bundle(changed("docs/a.md"))
        for example, kinds, order, head in (("issue-decision.json", ["open_pull_request"], [], "d" * 40),
                                            ("issue-decision.the-first-opening-run.json",
                                             ["push_commits", "open_pull_request"], ["push", "open"], None)):
            record["issues"][0].update(run="r_01JA7W", decision=json.loads((ROOT / "examples" / example).read_text()))
            kept = apply.admitted(record, "r_01JA7W", role, [])["permitted_effects"]
            self.assertEqual(kept, kinds, example)
            # The issue's facts admit it again at the head its example names: a commit pushed, or no branch yet.
            given = Opening.issued(**({"branch_head": head, "branch_pushed": True} if head else {}))
            given["task"]["permitted_effects"] = kept + ["comment"]
            with Dispatch() as sent:
                _, ended, calls = self.go(Opening.answer(push_commits=[push_effect(data)],
                                                         open_pull_request=[Opening().opening()], comment=[LATER]),
                                          task=given["task"], facts=given["facts"], records=given["records"],
                                          config=dict(self.granting(), kernel=given["kernel"], rubric=None),
                                          held=lambda effects: None, work=dict(a_work(data), branch_head=head))
            self.assertEqual((ended["reason"] == "effect_not_permitted", calls["mint"] == [], sent.order),
                             (not order, not order, order), example)

    def test_work_read_at_another_head_than_the_admitted_one_is_superseded_before_any_mint(self):  # issue 2169
        role = dict(ROLE, name="dev-lead", intents=[
            dict(ROLE["intents"][0], name="open-pull-request", permitted_effects=["push_commits", "open_pull_request"]),
            dict(ROLE["intents"][0], name="implement", permitted_effects=["push_commits"])])
        data = a_bundle(changed("docs/a.md"))
        d, e = "d" * 40, "d" * 7 + "e" * 33        # two commits whose short names are one
        # Heads: None where the branch did not exist yet, else a commit. An implementing Run is bound alike; an opening
        # with nothing pushed is bound before its recovery read.
        for intent, pushes, admitted_at, read_at, order in (
                ("open-pull-request", True, None, None, ["push", "open"]), ("open-pull-request", True, d, d, ["push", "open"]),
                ("open-pull-request", True, None, d, []), ("open-pull-request", True, d, None, []),
                ("open-pull-request", True, d, e, []), ("open-pull-request", False, d, d, ["recover", "open"]),
                ("open-pull-request", False, d, e, []), ("implement", True, d, d, ["push"]), ("implement", True, d, e, [])):
            record = json.loads((ROOT / "examples" / "pass.json").read_text())
            record["issues"][0].update(run="r_01JA7W", decision=json.loads(
                (ROOT / "examples" / "issue-decision.the-first-opening-run.json").read_text()))
            record["issues"][0]["decision"]["admit"].update(
                intent=intent, branch_head=admitted_at, **({"pull_request": Opening.ISSUE["number"]} if intent == "implement" else {}))
            if admitted_at is not None:
                # A base head stands beside a first opening's null head alone (issue 2192).
                del record["issues"][0]["decision"]["admit"]["base_head"]
            # The Task's head is the one apply.admitted reads from the pass record.
            bound = {k: v for k, v in apply.admitted(record, "r_01JA7W", role, []).items() if k == "branch_head"}
            self.assertEqual(apply.admitted(record, "r_01JA7W", role, [])["intent"], intent)
            effects = dict({"comment": [LATER]}, push_commits=[push_effect(data)] if pushes else [],
                           **({"open_pull_request": [Opening().opening()]} if intent == "open-pull-request" else {}))
            # The issue's facts admit the Run again at that head: an opening's branch, or an implementing Run's draft.
            if intent == "implement":
                given = Opening.implementing(admitted_at)
            else:
                given = Opening.issued(**({"branch_head": admitted_at, "branch_pushed": True} if admitted_at else {}))
            task = dict(given["task"], permitted_effects=["push_commits", "open_pull_request", "comment"])
            self.assertEqual((task["intent"], task.get("branch_head")), (intent, bound["branch_head"]))
            with Dispatch() as sent:
                _, ended, calls = self.go(Opening.answer(**effects), task=task, facts=given["facts"],
                                          records=given["records"], config=dict(self.granting(), kernel=given["kernel"],
                                                                                rubric=None),
                                          held=lambda effects: None, work=dict(a_work(data), branch_head=read_at))
            case = (intent, pushes, admitted_at, read_at, ended)
            self.assertEqual(["recover"] * len(sent.recovered) + sent.order, order, case)
            if not order:
                self.assertEqual((ended["outcome"], ended["reason"], calls["mint"]),
                                 ("superseded", "opening_branch_elsewhere", []), case)
        # An implementing admit at no branch head, and an opening that carries a pull request, are refused as the
        # Task is built, by the schema alone (issue 2259).
        record = json.loads((ROOT / "examples" / "pass.json").read_text())
        record["issues"][0].update(run="r_01JA7W", decision=json.loads(
            (ROOT / "examples" / "issue-decision.an-implementing-run.json").read_text()))
        self.assertEqual(apply.admitted(record, "r_01JA7W", role, [])["intent"], "implement")
        for over in ({"branch_head": None}, {"intent": "open-pull-request"}):
            wrong = copy.deepcopy(record)
            wrong["issues"][0]["decision"]["admit"].update(over)
            unread = "^the pass record, the manifest or the findings cannot be read$"   # the schema's refusal
            with self.assertRaisesRegex(task_.Refused, unread, msg=over):
                apply.admitted(wrong, "r_01JA7W", role, [])

    def granting(self) -> dict:
        """The configuration with the push and the opening grantable to the Role's App, as `config/apps.json` will."""
        app = copy.deepcopy(APPS["apps"]["pr-review"])
        app["permissions"]["contents"] = {"level": "write",
                                          "needs": app["permissions"]["contents"]["needs"] + ["effect:push_commits"]}
        app["permissions"]["pull_requests"]["needs"] = app["permissions"]["pull_requests"]["needs"] + [
            "effect:open_pull_request"]
        needs = dict(APPS["needs"], **{"effect:push_commits": {"permission": "contents", "level": "write"},
                                       "effect:open_pull_request": {"permission": "pull_requests", "level": "write"}})
        return dict(self.CONFIG, app=app, needs=needs)

    def opening(self, *effects, given=None, **over):
        """An issue's Run that pushes `data` and opens its draft, or opens it alone, run through `job`: by default on an
        issue with no branch yet, else on the issue `given` as `Opening.issued` gives it."""
        given = given or Opening.issued()
        task = dict(given["task"], permitted_effects=["push_commits", "open_pull_request", "comment"])
        return self.go(Opening.answer(**dict({"comment": [LATER]}, **dict(effects))), task=task, facts=given["facts"], records=given["records"],
                       config=dict(self.granting(), kernel=given["kernel"], rubric=None),
                       **dict({"held": lambda effects: None}, **over))

    def test_qa_leads_push_is_told_its_issue_and_no_judged_contract(self):  # issue 2439
        from guards import contracted
        from tests.test_guards import CONTRACT_AT, contract
        data = a_bundle(newly("acceptance/838.json", qa_contract("tests/test_x.py")), newly("tests/test_x.py"))
        judged = (contract(), CONTRACT_AT)
        effects = (("push_commits", [push_effect(data)]), ("open_pull_request", [Opening().opening()]))
        # Another Role's push keeps its judged contract and is told no issue; qa-lead's is told its issue alone, and
        # its opening keeps the judged contract.
        for role, told in (("another", (judged, None)), (ROLE["name"], (None, 838))):
            with unittest.mock.patch.object(contracted, "ROLE", role), Dispatch() as sent:
                self.opening(*effects, work=dict(a_work(data), judged=judged))
            self.assertEqual([(said["judged"], said["contracted"]) for _, _, said in sent.pushed], [told], role)
            self.assertEqual([said["judged"] for _, _, said in sent.opened], [judged], role)
        # On an item that is no issue, it is refused before any token is minted.
        res = result(effects=dict(result()["effects"], push_commits=[push_effect(data)]))
        task = the_task(permitted_effects=["push_commits", "submit_review", "create_check_run"])
        with unittest.mock.patch.object(contracted, "ROLE", ROLE["name"]), Dispatch() as sent:
            record, ended, calls = self.go(res, task=task, held=lambda effects: None, config=self.granting(),
                                           work=a_work(data))
        self.assertEqual((ended["outcome"], ended["reason"], calls["mint"], sent.pushed),
                         ("person", "push_not_permitted", [], []))

    def test_qa_leads_push_whose_names_go_beyond_its_contract_is_refused_before_any_mint(self):  # issue 2443
        from guards import contracted
        contract_at, test = "acceptance/838.json", "tests/test_x.py"
        # Each is refused by `harness/push.py` after the mint as well, by the same code: so none it would pass.
        for sections, code in (((changed(contract_at), changed("docs/a.md")), contracted.BEYOND),
                               ((changed(contract_at), moved("tests/test_y.py", test)), contracted.BEYOND),
                               ((changed(test),), contracted.UNREAD),
                               ((changed("acceptance/839.json"), changed(test)), contracted.BEYOND)):
            data = a_bundle(*sections)
            with unittest.mock.patch.object(contracted, "ROLE", ROLE["name"]), Dispatch() as sent:
                record, ended, calls = self.opening(("push_commits", [push_effect(data)]), work=a_work(data))
            self.assertEqual((ended["outcome"], ended["reason"], calls["mint"], sent.pushed), ("item", code, [], []), code)
        # Another Role's push of the same names is not asked about its contract.
        data = a_bundle(changed("docs/a.md"))
        with unittest.mock.patch.object(contracted, "ROLE", "another"), Dispatch() as sent:
            self.opening(("push_commits", [push_effect(data)]), work=a_work(data))
        self.assertEqual(len(sent.pushed), 1)

    def test_qa_leads_bundle_of_more_than_its_contracts_new_files_is_refused_before_any_mint(self):  # issue 2453
        from guards import contracted
        at, test = "acceptance/838.json", "tests/test_x.py"
        own = (newly(at, qa_contract(test)), newly(test))
        # Each section below, beside what it may write, is refused before any mint, as is a contract it cannot read.
        # A rename or a copy reads a file, so `named` refuses it first; the rest reach `created`.
        other = "tests/test_y.py"
        for extra, code in (("diff --git a/%s b/%s\ndeleted file mode 100644\nindex 1111111..0000000\n--- a/%s\n"
                             "+++ /dev/null\n@@ -1 +0,0 @@\n-x\n" % (other, other, other), contracted.BEYOND),
                            (changed(other), contracted.BEYOND), (moved(other, "tests/test_z.py"), contracted.BEYOND),
                            ("diff --git a/%s b/tests/test_z.py\nsimilarity index 100%%\ncopy from %s\n"
                             "copy to tests/test_z.py\n" % (other, other), contracted.BEYOND),
                            ("diff --git a/%s b/%s\nold mode 100644\nnew mode 100755\n" % (other, other), contracted.BEYOND),
                            (newly(other), contracted.BEYOND)):
            data = a_bundle(*own + (extra,))
            with unittest.mock.patch.object(contracted, "ROLE", ROLE["name"]), Dispatch() as sent:
                record, ended, calls = self.opening(("push_commits", [push_effect(data)]), work=a_work(data))
            self.assertEqual((ended["outcome"], ended["reason"], calls["mint"], sent.pushed), ("item", code, [], []), extra)
        for sections, code in (((newly(at, "{"), newly(test)), contracted.UNREAD),
                               ((newly(at, qa_contract(test)),), contracted.BEYOND)):
            data = a_bundle(*sections)
            with unittest.mock.patch.object(contracted, "ROLE", ROLE["name"]), Dispatch() as sent:
                record, ended, calls = self.opening(("push_commits", [push_effect(data)]), work=a_work(data))
            self.assertEqual((ended["outcome"], ended["reason"], calls["mint"], sent.pushed), ("item", code, [], []), code)
        # Its contract and the test it names, each new, go on to the mint and are sent.
        data = a_bundle(*own)
        with unittest.mock.patch.object(contracted, "ROLE", ROLE["name"]), Dispatch() as sent:
            record, ended, calls = self.opening(("push_commits", [push_effect(data)]), work=a_work(data))
        self.assertEqual((len(calls["mint"]), len(sent.pushed)), (1, 1))

    def test_a_push_and_its_opening_are_sent_in_order_from_the_commit_it_landed(self):  # issues 838, 342
        data = a_bundle(changed("docs/a.md"), moved("docs/b.md", "docs/c.md"))
        with Dispatch() as sent:
            record, ended, calls = self.opening(("push_commits", [push_effect(data)]),
                                                ("open_pull_request", [Opening().opening()]), work=a_work(data))
        self.assertEqual(sent.order, ["push", "open"])
        self.assertEqual([kind for _, kind, _ in calls["written"]], ["comment"])
        # The opening is told the commit the push landed and the paths its patch changed, the draft as `apply` made
        # it, and the work's login, never the Result's.
        title, body = draft.draft(Opening.GOOD, 838)[1]
        self.assertEqual(sent.opened, [(READER, "a transport with the token", {
            "effect": "e8", "issue": 838, "repo": ITEM["repo"], "branch": WORK, "commit": PUSHED, "judged": None,
            "title": title, "body": body, "login": "factory[bot]", "paths": ["docs/a.md", "docs/c.md"],
            "previous": ["docs/b.md"]})])
        # Its record holds both, the push by its commit and branch, the opening by its pull request (issue 342).
        self.assertEqual([(e["type"], e["state"], e["key"], e.get("branch")) for e in record["effects"]][:2],
                         [("push_commits", "applied", PUSHED, WORK), ("open_pull_request", "applied", "7", None)])
        self.assertEqual((calls["mint"][0]["pull_requests"], calls["mint"][0]["contents"], sent.recovered),
                         ("write", "write", []))
        # Both are told the branch's head and what judges the work as the work gives them.
        given = dict(a_work(data), branch_head="d" * 40, judged=("the contract", "acceptance.json"))
        with Dispatch() as sent:
            self.opening(("push_commits", [push_effect(data)]), ("open_pull_request", [Opening().opening()]), work=given,
                         given=Opening.issued(branch_head="d" * 40, branch_pushed=True))
        self.assertEqual((sent.pushed[0][2]["head"], sent.pushed[0][2]["judged"], sent.opened[0][2]["judged"]),
                         ("d" * 40, given["judged"], given["judged"]))
        # A push read back on another branch than its own is not recorded as landed, and nothing opens from it.
        with Dispatch(landed=(PUSHED, "main")) as sent:
            record, ended, calls = self.opening(("push_commits", [push_effect(data)]),
                                                ("open_pull_request", [Opening().opening()]), work=a_work(data))
        self.assertEqual([(e["state"], e["reason"]) for e in record["effects"]][:2],
                         [("failed", "not_read_back"), ("refused", "push_not_applied")])
        self.assertEqual(sent.order, ["push"])

    def test_a_push_not_applied_leaves_the_opening_refused_and_never_sent(self):  # issue 838
        data = a_bundle(changed("docs/a.md"))
        for landed, why, state, fault in ((None, "push_base_moved", "refused", "superseded"),
                                          (None, None, "failed", "environment"), (("", WORK), None, "failed", "environment"),
                                          ((None, WORK), None, "failed", "environment"),
                                          (None, "push_tree_unreadable", "refused", "person"),
                                          (None, "patch_does_not_apply", "refused", "item"),
                                          (None, "push_branch_moved", "refused", "superseded"),
                                          (None, "push_rate_limited", "refused", "github_capacity"),
                                          (None, "push_tree_unfetched", "refused", "environment"),
                                          (None, "grant_status_reported", "refused", "person"),
                                          (None, "push_protected", "refused", "item")):
            with Dispatch(landed=landed, why=why) as sent:
                record, ended, calls = self.opening(("push_commits", [push_effect(data)]),
                                                    ("open_pull_request", [Opening().opening()]), work=a_work(data))
            self.assertEqual([(e["type"], e["state"], e["reason"]) for e in record["effects"]][:2],
                             [("push_commits", state, why or "not_read_back"),
                              ("open_pull_request", "refused", "push_not_applied")], why)
            # A push refused ends as its code's owner's, and keeps the code (decisions 1222, 1224): never the opening's
            # refusal that follows from it.
            self.assertEqual((sent.order, ended["outcome"], ended["reason"]), (["push"], fault, why or "effect_failed"), why)
            self.assertEqual([kind for _, kind, _ in calls["written"]], ["comment"])
        # A push no sender could be made for is a person's, by its own code.
        with Dispatch(sends=False) as sent:
            record, ended, calls = self.opening(("push_commits", [push_effect(data)]),
                                                ("open_pull_request", [Opening().opening()]), work=a_work(data))
        self.assertEqual((sent.order, ended["outcome"], ended["reason"]), ([], "person", "push_not_sent"))
        # A push with no opening beside it ends as its code's owner's too.
        with Dispatch(landed=None, why="grant_deployment_outside") as sent:
            record, ended, calls = self.opening(("push_commits", [push_effect(data)]), work=a_work(data))
        self.assertEqual((sent.order, ended["outcome"], ended["reason"]), (["push"], "person", "grant_deployment_outside"))
        # A push's code with no owner is the environment's own too.
        with Dispatch(landed=None, why="push_unowned") as sent:
            record, ended, calls = self.opening(("push_commits", [push_effect(data)]),
                                                ("open_pull_request", [Opening().opening()]), work=a_work(data))
        self.assertEqual((sent.order, ended["outcome"], ended["reason"], [e["reason"] for e in record["effects"]][:2]),
                         (["push"], "environment", "refusal_unowned", ["push_unowned", "push_not_applied"]))
        # A push's reason that is not a code was not read back: a failed Effect, never a refusal (issue 2140).
        # A reason beside a commit that landed is still not read back.
        for landed, why in [(landed, why) for landed in (None, (PUSHED, WORK)) for why in (
                "", "Not a code", "push protected", "push-protected", "Push_protected", 1, ("push_protected",),
                ["push_protected"])]:
            with Dispatch(landed=landed, why=why) as sent:
                record, ended, calls = self.opening(("push_commits", [push_effect(data)]),
                                                    ("open_pull_request", [Opening().opening()]), work=a_work(data))
            self.assertEqual((sent.order, ended["outcome"], ended["reason"],
                              [(e["state"], e["reason"]) for e in record["effects"]][:2]),
                             (["push"], "environment", "effect_failed",
                              [("failed", "not_read_back"), ("refused", "push_not_applied")]), (landed, why))

    def test_an_opening_refused_ends_as_its_codes_owners_and_one_that_failed_as_an_effect_failed(self):  # 2056
        data = a_bundle(changed("docs/a.md"))
        later = ["comment"]
        # The same code ends as its owner's when refused, and as an Effect that failed when it failed; a refused
        # credential sends nothing after it.
        for back, fault, code, sent_after in (
                ({"state": "refused", "reason": "opening_base_elsewhere"}, "person", None, later),
                ({"state": "refused", "reason": "grant_check_outside"}, "person", None, later),
                ({"state": "refused", "reason": "opening_base_moved"}, "superseded", None, later),
                ({"state": "failed", "reason": "opening_base_moved"}, "environment", "effect_failed", later),
                ({"state": "refused", "reason": "token_refused"}, "environment", None, []),
                ({"state": "refused", "reason": "rulesets_unreadable"}, "environment", None, later),
                ({"state": "refused", "reason": "opening_title_bytes"}, "item", None, later),
                ({"state": "failed", "reason": "opening_closed"}, "environment", "effect_failed", later)):
            with Dispatch(opens=back) as sent:
                record, ended, calls = self.opening(("push_commits", [push_effect(data)]),
                                                    ("open_pull_request", [Opening().opening()]), work=a_work(data))
            self.assertEqual((sent.order, ended["outcome"], ended["reason"], [k for _, k, _ in calls["written"]]),
                             (["push", "open"], fault, code or back["reason"], sent_after), back)
        # A refused code with no owner is the environment's own, the record kept (decision 2079); a refusal with no
        # code is an opening not read back.
        for back, code, state in (({"state": "refused", "reason": "opening_unowned"}, "refusal_unowned", "refused"),
                                  ({"state": "refused", "reason": None}, "effect_failed", "failed"),
                                  ({"state": "refused"}, "effect_failed", "failed")):
            with Dispatch(opens=back) as sent:
                record, ended, calls = self.opening(("push_commits", [push_effect(data)]),
                                                    ("open_pull_request", [Opening().opening()]), work=a_work(data))
            self.assertEqual((sent.order, ended["outcome"], ended["reason"], record["effects"][0]["state"],
                              record["effects"][1]["state"], record["effects"][1]["reason"]),
                             (["push", "open"], "environment", code, "applied", state, back.get("reason") or "not_read_back"),
                             back)
        # A token GitHub did not confirm revoked names the outcome before any refusal.
        with Dispatch(opens={"state": "refused", "reason": "opening_base_moved"}) as sent:
            record, ended, calls = self.opening(("push_commits", [push_effect(data)]),
                                                ("open_pull_request", [Opening().opening()]), work=a_work(data),
                                                revoked=False)
        self.assertEqual((ended["outcome"], ended["reason"]), ("environment", "token_not_revoked"))

    def test_the_bundle_is_taken_again_by_its_digest_before_anything_is_minted(self):  # issues 838, 314
        data = a_bundle(changed("docs/a.md"))
        bad = b"diff --git no patch\n"
        bad_effect = push_effect(bad)

        def raising(err):
            def fetch(artifact, digest):
                raise err
            return fetch
        # Until a Run hands a bundle over (issue 314), the default fetch takes none: the Factory's.
        cases = ((dict(a_work(data)), push_effect(data), ("environment", "bundle_unfetched")),
                 (dict(a_work(data), fetch=raising(bundle.Unfetched("x"))), push_effect(data),
                  ("environment", "bundle_unfetched")),
                 (dict(a_work(data), fetch=raising(github.Unanswered("x"))), push_effect(data),
                  ("environment", "bundle_unfetched")),
                 (dict(a_work(data), fetch=raising(OSError("x"))), push_effect(data),
                  ("environment", "bundle_unfetched")),
                 (dict(a_work(data), fetch=raising(bundle.NotHandedOver("x"))), push_effect(data),
                  ("item", "bundle_not_handed_over")),
                 (dict(a_work(data), fetch=lambda a, d: data + b" "), push_effect(data),
                  ("item", "bundle_digest_differs")),
                 (dict(a_work(data), fetch=lambda a, d: data.decode()), push_effect(data),
                  ("item", "bundle_digest_differs")),
                 (dict(a_work(bad)), bad_effect, ("item", "bundle_unreadable")))
        del cases[0][0]["fetch"]
        for work, effect, why in cases:
            with Dispatch() as sent:
                record, ended, calls = self.opening(("push_commits", [effect]), work=work)
            self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"], sent.order), (why, [], []), why)
            self.assertEqual(record["effects"][0]["state"], "refused", why)
        # A push to a repo not the Factory's own is refused before its bundle is taken (the 11-28 ruling).
        with Dispatch() as sent, unittest.mock.patch("harness.push._home", lambda: {"repo": "o/other"}):
            record, ended, calls = self.opening(("push_commits", [push_effect(data)]),
                                                work=dict(a_work(data), fetch=raising(bundle.Unfetched("x"))),
                                                held=lambda effects: ("environment", "bundle_unfetched"))
        self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"], sent.order),
                         (("environment", "consumer_manifest_unread"), [], []))

    def test_a_bundle_past_the_bound_is_refused_before_anything_is_minted(self):  # issue 2448
        real, large = apply.hashlib.sha256, ("item", "bundle_too_large")
        # Past the bound a digest that differs is still too large, so the size is asked first however it is hashed.
        for size, said, why, pushed in ((bundle.LARGEST, None, None, 1), (bundle.LARGEST + 1, None, large, 0),
                                        (bundle.LARGEST + 1, push_effect(b"another"), large, 0)):
            data = of_size(size)
            effect, work = said or push_effect(data), dict(a_work(data), fetch=lambda a, d, data=data: data)
            # A bundle past the bound is refused before it is hashed.
            hashing = (lambda *a, data=data: self.fail("hashed") if a and a[0] == data else real(*a)) if why else real
            with Dispatch() as sent, unittest.mock.patch.object(apply.hashlib, "sha256", hashing):
                record, ended, calls = self.opening(("push_commits", [effect]), work=work)
            self.assertEqual(len(sent.pushed), pushed, size)
            if why is not None:
                self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"]), (why, []))

    def test_a_push_or_an_opening_with_no_work_given_is_refused_before_anything_is_minted(self):  # issue 838
        data = a_bundle(changed("docs/a.md"))
        work = a_work(data)
        for given in (None, [], {k: v for k, v in work.items() if k != "login"}, dict(work, extra=1),
                      dict(work, branch="main"), dict(work, branch="factory-work/issue-839-1"), dict(work, branch=None),
                      dict(work, login=""), dict(work, login=None), dict(work, fetch=None),
                      # Truthy values of a wrong type (issue 2122).
                      list(work), dict(work, branch=1), dict(work, login=1), dict(work, fetch=1),
                      # A field of a wrong type, truthy or not (issue 2133).
                      dict(work, reader="the reader"), dict(work, reader=None), dict(work, runs=[]),
                      dict(work, runs=None), dict(work, branch_head=""), dict(work, branch_head="C" * 40),
                      dict(work, branch_head="c" * 39), dict(work, branch_head=1), dict(work, judged=("a",)),
                      dict(work, judged=["the contract", "acceptance.json"]), dict(work, judged="the contract"),
                      dict(work, reader=type("Sends", (), {"send": 1})()), dict(work, runs=[{"run": RUN}]),
                      dict(work, branch_head="g" * 40), dict(work, branch_head="c" * 41),
                      dict(work, judged=("the contract", "acceptance.json", "more"))):
            for asked in ((("push_commits", [push_effect(data)]),), (("open_pull_request", [Opening().opening()]),)):
                with Dispatch() as sent:
                    record, ended, calls = self.opening(*asked, work=given)
                self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"], sent.order),
                                 (("environment", "work_not_given"), [], []), given)
        # A pull request's push names no issue of it: its branch is any work branch.
        with Dispatch(landed=(PUSHED, "factory-work/issue-9-2")) as sent:
            record, ended, calls = self.go(result(effects=dict(result()["effects"], push_commits=[push_effect(data)])),
                                           task=the_task(permitted_effects=["push_commits", "submit_review",
                                                                            "create_check_run"]),
                                           held=lambda effects: None, config=self.granting(),
                                           work=dict(work, branch="factory-work/issue-9-2"))
        self.assertEqual((record["effects"][0]["state"], sent.order), ("applied", ["push"]))
        # And a branch not a work branch is refused it, before anything is minted.
        with Dispatch() as sent:
            record, ended, calls = self.go(result(effects=dict(result()["effects"], push_commits=[push_effect(data)])),
                                           task=the_task(permitted_effects=["push_commits", "submit_review",
                                                                            "create_check_run"]),
                                           held=lambda effects: None, config=self.granting(),
                                           work=dict(work, branch="main"))
        self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"], sent.order),
                         (("environment", "work_not_given"), [], []))

    def test_an_opening_that_pushes_nothing_is_recovered_before_any_mint_with_this_run_left_out(self):  # I-38
        work = dict(a_work(b""), branch_head=PUSHED, runs={
            "runs": [{"run": RUN, "status": "in_progress"}, {"run": "r_01JA7P", "status": "completed"}],
            "unidentified": [{"run": "4242", "created_at": NOW, "status": "in_progress"},
                             {"run": "4241", "created_at": NOW, "status": "queued"}],
            "complete": True, "reads": 2, "github_ids": {RUN: ["4242"], "r_01JA7P": ["4240"]}})
        # The issue admits the opening at the commit an earlier opening Run pushed.
        at = Opening.issued(branch_head=PUSHED, branch_pushed=True)
        with Dispatch() as sent:
            record, ended, calls = self.opening(("open_pull_request", [Opening().opening()]), work=work, given=at)
        title, body = draft.draft(Opening.GOOD, 838)[1]
        told = {"effect": "e8", "issue": 838, "repo": ITEM["repo"], "branch": WORK, "commit": PUSHED, "judged": None,
                "title": title, "body": body, "login": "factory[bot]"}
        self.assertEqual(sent.recovered, [(READER, told, {
            "runs": [{"run": "r_01JA7P", "status": "completed"}],
            "unidentified": [{"run": "4241", "created_at": NOW, "status": "queued"}],
            "complete": True, "reads": 2, "github_ids": {"r_01JA7P": ["4240"]}}, "pr-review", [])])
        self.assertEqual((sent.order, sent.opened[0][2], record["effects"][0]["key"]),
                         (["open"], dict(told, paths=["docs/a.md"], previous=[]), "7"))
        # A recovery refused refuses the Result before any token, as its code's owner's.
        for why, fault in (("opening_pushes_unread", "environment"), ("opening_base_unread", "environment"),
                           ("opening_not_pushed", "item"), ("opening_told_wrongly", "person"),
                           ("opening_branch_elsewhere", "superseded"), ("opening_branch_unread", "environment"),
                           ("opening_unowned", "environment")):
            with Dispatch(recovers=why) as sent:
                record, ended, calls = self.opening(("open_pull_request", [Opening().opening()]), work=work, given=at)
            self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"], sent.order, record["effects"][0]["reason"]),
                             ((fault, why if why != "opening_unowned" else "refusal_unowned"), [], [], why), why)
        # A recovery's reason that is not a code was not read back, and is recorded so (issue 2140).
        for why in ("", "Not a code", "opening not pushed", "opening.not_pushed", "Opening_not_pushed", 1,
                    ("opening_not_pushed",), ["opening_not_pushed"]):
            with Dispatch(recovers=why) as sent:
                record, ended, calls = self.opening(("open_pull_request", [Opening().opening()]), work=work, given=at)
            self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"], sent.order,
                              (record["effects"][0]["state"], record["effects"][0]["reason"])),
                             (("environment", "refusal_unowned"), [], [], ("refused", "not_read_back")), why)
        # With no work branch, nothing was pushed: the Role's attempt, and no recovery is asked (decision 2079).
        with Dispatch() as sent:
            record, ended, calls = self.opening(("open_pull_request", [Opening().opening()]),
                                                work=dict(work, branch_head=None))
        self.assertEqual(((ended["outcome"], ended["reason"]), calls["mint"], sent.recovered),
                         (("item", "opening_not_pushed"), [], []))
        # An opening recovered whole and refused at its write ends as that code's owner's too.
        with Dispatch(opens={"state": "refused", "reason": "opening_base_moved"}) as sent:
            record, ended, calls = self.opening(("open_pull_request", [Opening().opening()]), work=work, given=at)
        self.assertEqual((sent.order, ended["outcome"], ended["reason"]), (["open"], "superseded", "opening_base_moved"))

    def test_an_owners_ruling_is_recorded_whatever_its_result_writes(self):  # issue 389
        # The owner's ruling Run on the author's answer: its decision is recorded in applied/1, as the ruling the Kernel
        # resolves the thread on, whether it writes nothing or a comment beside it.
        fid = apply.finding_id("pr-review", {"type": "thread", "key": "PRRT_kw7"})
        facts = the_facts(threads=[support.thread("PRRT_kw7")])
        records = [support.run(name="r_0REV1EW", at="2026-10-11T12:10:00Z"),
                   support.run(role=support.CONFIG["author_role"], intent="fix-findings", name="r_0F1X01",
                               at="2026-10-11T12:20:00Z"),
                   support.run(intent="adjudicate-findings", name=RUN, status="in_progress", at="2026-10-11T12:58:00Z")]
        task = the_task(intent="adjudicate-findings", findings=[fid], permitted_effects=["comment"])
        ruled = [{"finding": fid, "thread": "PRRT_kw7", "result": "accepted"}]
        for effects in ({}, {"comment": [{"id": "e1", "on": "PRRT_kw7", "body": "Fixed as proposed."}]}):
            res = result(dispositions=[{"finding": fid, "decision": {"result": "accepted"}}], findings=[],
                         effects=effects, coverage=[], shown=showing(fid))
            # An adjudication reviews nothing, so it is held to no rubric.
            def given():
                return self.go(res, task=task, records=records, facts=facts, config=dict(self.CONFIG, rubric=None))
            # The Kernel admits no ruling Run (decision 2776), so as asked again it refuses one: nothing is recorded or
            # written, and no token is minted. `reasked` tells this refusal from any other that ends `not_admitted`.
            record, ended, calls = given()
            self.assertEqual((record["rulings"], ended["outcome"], ended["reason"]), ([], "superseded", "not_admitted"))
            self.assertEqual((record["reasked"], calls["written"], calls["mint"]), ("adjudication_needs_person", [], []))
            with unittest.mock.patch.object(apply, "_superseded", return_value=None):    # one it still admitted
                record, ended, calls = given()
            self.assertEqual((record["rulings"], ended["outcome"]), (ruled, None), (effects, ended))

    def test_a_result_is_taken_by_the_digest_run_reported_and_held_to_its_schema(self):  # section 3.6
        data = json.dumps(result()).encode()
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        self.assertEqual(apply.taken(data, digest), result())
        for given, at in ((data, "sha256:" + "0" * 64), (data + b" ", digest), ("text", digest),
                          (b"\xff", "sha256:" + hashlib.sha256(b"\xff").hexdigest()),
                          (b"{}", "sha256:" + hashlib.sha256(b"{}").hexdigest())):
            self.assertIsNone(apply.taken(given, at))
        record, ended, calls = self.go(None)
        self.assertEqual((ended["outcome"], ended["reason"], calls["mint"]), ("environment", "result_unreadable", []))
        # What a Run was shown rides on that digest (issue 856): a Result whose `shown` drops a Finding, adds one,
        # lists them in another order or names another text is other bytes, and is not taken.
        first, second = showing("f_9c1e", "f_22ab")
        told = result(shown=[first, second])
        data = json.dumps(told).encode()
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        self.assertEqual(apply.taken(data, digest), told)
        for why, forged in (("dropped", [first]), ("added", [first, second] + showing("f_0bad")),
                            ("reordered", [second, first]), ("an edited text", [first, dict(second, text=first["text"])]),
                            ("none", [])):
            self.assertIsNone(apply.taken(json.dumps(result(shown=forged)).encode(), digest), why)
        self.assertIsNone(apply.taken(json.dumps(result()).encode(), digest))

    def test_the_live_path_holds_a_result_to_what_was_admitted_and_the_diff_read_again(self):  # issue 567
        # As the apply step runs it: what the Decision admitted, from the pass record, and no Task built by hand, so the
        # Task's texts are none but the diff `apply` builds again (Muse's read of 3d2c333).
        record = json.loads((ROOT / "examples" / "pass.json").read_text())
        record["release"] = RELEASE
        entry = record["pull_requests"][0]
        entry["run"] = RUN
        entry["decision"]["item"] = dict(support.ITEM)
        entry["decision"]["admit"] = {"role": "pr-review", "intent": "review-change", "content_id": RAW_ID}
        admitted = apply.admitted(record, RUN, ROLE, [])
        self.assertNotIn("texts", admitted)
        facts = the_facts(content_id=RAW_ID)
        record, ended, calls = self.go(result(), task=admitted, facts=facts)
        self.assertEqual([kind for _, kind, _ in calls["written"]], ["submit_review", "create_check_run"], ended)
        # Off every hunk of the diff read again, a Finding is refused there too.
        off = result()
        off["findings"][0]["location"].update(start_line=1, end_line=2)
        record, ended, calls = self.go(off, task=admitted, facts=facts)
        self.assertEqual((ended["outcome"], ended["reason"], calls["written"]), ("item", "finding_not_in_hunk", []))
        # And bytes of another content are a change under the Run.
        record, ended, calls = self.go(result(), task=admitted, facts=facts, change=RAW + b"+x\n")
        self.assertEqual((ended["outcome"], ended["reason"]), ("superseded", "content_moved"))

    def test_what_a_result_is_held_to_is_the_decision_that_admitted_its_run(self):  # section 3.5
        record = json.loads((ROOT / "examples" / "pass.json").read_text())
        entry = record["pull_requests"][0]
        entry["decision"]["admit"] = {"role": "pr-review", "intent": "review-change", "content_id": "sha256:5d0c"}
        got = apply.admitted(record, entry["run"], ROLE, ["f_9c1e"])
        self.assertEqual(got, {"run": entry["run"], "release": record["release"], "role": "pr-review",
                               "intent": "review-change", "content_id": "sha256:5d0c",
                               "item": entry["decision"]["item"], "permitted_effects": ["submit_review",
                                                                                         "create_check_run"],
                               "findings": ["f_9c1e"]})
        for run, role, findings in (("r_01JA7Z", ROLE, []), (entry["run"], dict(ROLE, name="dev-lead"), []),
                                    (entry["run"], dict(ROLE, intents=ROLE["intents"][1:]), []),
                                    (entry["run"], dict(ROLE, kind="boss"), []), (entry["run"], ROLE, "f_9c1e")):
            with self.assertRaises(apply.task_.Refused):
                apply.admitted(record, run, role, findings)
        with self.assertRaises(apply.task_.Refused):
            apply.admitted({}, entry["run"], ROLE, [])

    def test_nothing_is_minted_for_a_refused_result_and_the_token_is_revoked_whatever_happens(self):  # ruling 6
        review_only = result(findings=result()["findings"][:1],
                             effects={"submit_review": result()["effects"]["submit_review"]})
        record, ended, calls = self.go(review_only, refusing=True)
        self.assertEqual((ended["outcome"], ended["reason"], calls["mint"]), ("superseded", "item_closed", []))
        self.assertEqual([e["state"] for e in record["effects"]], ["refused"])
        record, ended, calls = self.go(review_only)
        self.assertEqual((calls["mint"], calls["revoke"], ended["outcome"]), ([{"pull_requests": "write"}], 1, None))
        self.assertEqual([(t, k) for t, k, _ in calls["written"]], [("a transport with the token", "submit_review")])
        self.assertEqual(record["findings"][0]["surface"], {"type": "thread", "key": "PRRT_kw7"})
        # A write that raised is a failed Effect, and the token is still revoked.
        def boom(kind, req):
            raise github.Unanswered("no answer")
        record, ended, calls = self.go(review_only, write=boom)
        self.assertEqual((record["effects"][0]["state"], record["effects"][0]["reason"], calls["revoke"]),
                         ("failed", "effect_raised", 1))
        self.assertEqual((ended["outcome"], ended["reason"]), ("environment", "effect_failed"))
        # A credential GitHub would not take ends every later write on it, which is never sent.
        twice = result(findings=result()["findings"][:1], effects={
            "submit_review": result()["effects"]["submit_review"], "comment": [{"id": "e3", "on": "item", "body": "x"}]})
        record, ended, calls = self.go(twice, write=lambda kind, req: {"state": "refused", "reason": "token_refused"},
                                       task=the_task(permitted_effects=["submit_review", "comment"]))
        self.assertEqual([(e["state"], e["reason"]) for e in record["effects"]],
                         [("refused", "token_refused"), ("refused", "token_refused")])
        self.assertEqual((len(calls["written"]), ended["outcome"], ended["reason"]), (1, "environment", "effect_failed"))
        # A token GitHub did not confirm revoked may still write: the Run ends the Factory's to look at (Codex's read).
        record, ended, calls = self.go(review_only, revoked=False)
        self.assertEqual((record["effects"][0]["state"], ended["outcome"], ended["reason"]),
                         ("applied", "environment", "token_not_revoked"))
        # A comment carries when the Run began, from its record or, listed before its name, its run's creation; its
        # place is among the Run's comments on the item; none is sent after one on the item that was not written.
        talk = the_task(permitted_effects=["comment"])
        said = result(findings=[], coverage=[dict(c, verdict="met", reason=None) if c["verdict"] == "finding" else c
                                             for c in result()["coverage"]],
                      effects={"comment": [{"id": "e1", "on": "PRRT_kw7", "body": "a"}, {"id": "e2", "on": "item", "body": "b"},
                                           {"id": "e3", "on": "item", "body": "c"}]})
        facts_threads = the_facts(threads=[support.thread("PRRT_kw7")])
        cases = ((runs(), support.context(active_runs=1), "2026-10-11T12:58:00Z"),
                 ([], support.context(active_runs=0, unidentified_runs=[
                     {"run": "4242", "created_at": "2026-10-11T12:57:00Z", "status": "in_progress"}]), "2026-10-11T12:57:00Z"))
        for records, context, since in cases:
            got = []
            def note(kind, req):
                got.append(req)
                return {"state": "applied", "key": "IC_%d" % len(got), "surfaces": {}}
            record, ended, calls = self.go(said, write=note, task=talk, records=records, context=context,
                                           facts=facts_threads)
            self.assertEqual([(r["on"], r["index"], r["since"]) for r in got],
                             [("PRRT_kw7", 0, since), ("item", 0, since), ("item", 1, since)], since)
        # A comment on the item whose Run's start was not read mints nothing and writes nothing (Codex's read).
        record, ended, calls = self.go(said, task=talk, records=[], context=support.context(active_runs=0),
                                       facts=facts_threads)
        self.assertEqual((ended["outcome"], ended["reason"], calls["mint"]), ("environment", "run_start_unread", []))
        self.assertEqual({e["state"] for e in record["effects"]}, {"refused"})
        def first_fails(kind, req):
            return {"state": "failed", "reason": "write_refused"} if req["on"] == "item" else \
                {"state": "failed", "reason": "not_built"}
        record, ended, calls = self.go(said, write=first_fails, task=talk, facts=facts_threads)
        self.assertEqual([(e["id"], e["reason"]) for e in record["effects"]],
                         [("e1", "not_built"), ("e2", "write_refused"), ("e3", "earlier_comment_unwritten")])
        self.assertEqual(len(calls["written"]), 2)
        # A token that cannot be minted, or an Effect the App may not write, writes nothing.
        record, ended, calls = self.go(review_only, mint_refuses="token_refused")
        self.assertEqual((ended["outcome"], ended["reason"], calls["written"]), ("environment", "token_refused", []))
        waiting = dict(self.CONFIG, needs=dict(APPS["needs"], **{"effect:create_check_run": {"waits_on": "the grant"}}))
        record, ended, calls = self.go(result(), config=waiting)
        self.assertEqual((ended["outcome"], ended["reason"], calls["mint"]),
                         ("environment", "effect_not_grantable", []))
        self.assertEqual([e["state"] for e in record["effects"]], ["refused", "refused"])
        # A Result that asks for nothing writes nothing, and mints nothing.
        quiet = result(findings=[], effects={}, coverage=[dict(c, verdict="met", reason=None) if c["verdict"] == "finding"
                                                         else c for c in result()["coverage"]])
        record, ended, calls = self.go(quiet)
        self.assertEqual((record["effects"], ended["outcome"], calls["mint"]), ([], None, []))


if __name__ == "__main__":
    unittest.main()
