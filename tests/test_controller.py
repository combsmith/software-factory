"""The Controller's pass, as a function of what it read (issue 193, PR 1): the context from the reads, the Kernel asked
through its two entry points, the pass record, the Runs named, the view, health, the alerts and the successor.

Each case gives the pass recorded facts and run records, as the ports give them and as `examples/` and the trials hold
them, and a fake mint, and holds what comes back. Nothing here reaches the network or reads a clock.
"""
from __future__ import annotations

import ast
import contextlib
import concurrent.futures
import copy
import datetime
import io
import json
import os
import pathlib
import random
import sys
import tempfile
import unittest
import unittest.mock
import zlib

from adapters import acceptance, daily, effects, github, keyword_spans, passes, records
import controller.__main__ as entry
from controller import configuration, pass_, shared
from controller import credentials as credentials_
from kernel.decide import decide
from tests import support
from tests import test_apply, test_decide, test_issue
from tools.hooks import protected
from tests.test_adapters import DISPATCHER, NAME, WORKFLOW, canary, exchanges, listing, outcome_of, outcome_zip, stored

ROOT = pathlib.Path(__file__).resolve().parent.parent
NOW = support.NOW                       # 2026-10-11T13:00:00Z
REPO = support.ITEM["repo"]
OTHER_REPO = "combsmith/markets"
CONTROLLER = json.loads((ROOT / "config" / "controller.json").read_text())
# The account of the App that opens the Factory's pull requests, as a test hands it to the issues port (issue 1059).
OPENS = (77, "Bot")
# Each stored credential's dates, as a table would hold them with none near its limit at NOW (issue 305).
CREDENTIALS = json.loads((ROOT / "examples" / "credential-ages.json").read_text())
TOKEN = {"id": 41898282, "type": "Bot"}       # the workflow's own token's account, as a configuration would hold it
RELAY = {"id": 900001, "type": "User"}        # a relay's account, as one would be held once the relay exists
APP_ACCOUNT = {"id": 5000001, "type": "Bot", "login": "combsmith-sf-controller[bot]"}  # the Controller App's, as a trial would record it
ROLE_ACCOUNT = {"id": 5000002, "type": "Bot", "login": "combsmith-sf-pr-review[bot]"}   # a Role App's


def written(issues: dict) -> dict:
    """`issues` as config/defaults.json writes it: each App by the name config/apps.json gives it, with no `[bot]`,
    which the pass adds as the issues port names an App (`pass_.issue_config`)."""
    plain = lambda name: name[:-len("[bot]")] if isinstance(name, str) and name.endswith("[bot]") else name
    return dict(issues, label_apps={k: plain(v) for k, v in issues["label_apps"].items()},
                intents={k: dict(v, app=plain(v["app"])) if v else v for k, v in issues["intents"].items()})


def config(**controller) -> dict:
    """What a pass is given: the Kernel's configuration, with issues served, each Work item's Lifecycle, the feed's
    table, the Controller's own, here with both accounts known, the Release, and the credentials' dates."""
    c = dict(copy.deepcopy(CONTROLLER), accounts=dict(CONTROLLER["accounts"], workflow_token=dict(TOKEN), relay=dict(RELAY),
                                                      controller=dict(APP_ACCOUNT),
                                                      roles={name: dict(ROLE_ACCOUNT) for name in CONTROLLER["accounts"]["roles"]},
                                                      # each Lens's App is its Role's account (decision 0223)
                                                      lenses=[dict(lens, id=ROLE_ACCOUNT["id"]) for lens in CONTROLLER["accounts"]["lenses"]]))
    c.update(controller)
    kernel = {k: v for k, v in copy.deepcopy(support.CONFIG).items() if k != "lifecycle"}
    kernel["issues"] = written(test_issue.config()["issues"])
    return {"kernel": kernel, "release": "factory/v0.3.1", "controller": c,
            "feed": json.loads((ROOT / "config" / "feed.json").read_text()),
            "lifecycles": {"pull_request": json.loads((ROOT / "lifecycle" / "pull_request.json").read_text()),
                           "issue": json.loads((ROOT / "lifecycle" / "issue.json").read_text())},
            "credentials": copy.deepcopy(CREDENTIALS)}


class Mint:
    """A fake mint: each id in turn, in the forms the schemas hold."""

    def __init__(self):
        self.count = 0

    def __call__(self, prefix: str) -> str:
        self.count += 1
        return "%s_%06dA" % (prefix, self.count)


def run(name="r_01JA6Z", number=42, intent="review-change", role="pr-review", status="completed",
        conclusion="success", outcome=None, at="2026-10-11T12:10:00Z", content="sha256:aaaa") -> dict:
    """A run record as the records port gives one."""
    return {"run": name, "item": dict(support.ITEM, number=number), "role": role, "intent": intent,
            "content_id": content, "status": status, "conclusion": None if status != "completed" else conclusion,
            "outcome": outcome, "started_at": at}


def unnamed(run_id: str, created: str = "2026-10-11T12:59:58Z", status: str = "in_progress") -> dict:
    """A run the records port lists before its name: its id, when its record was created and its status (issue 270)."""
    return {"run": run_id, "created_at": created, "status": status}


def listed(runs=(), unidentified=(), complete=True) -> dict:
    """What the records port returns. An unnamed Run given by its id alone is one in flight, created two seconds before
    the pass."""
    return {"runs": [copy.deepcopy(r) for r in runs],
            "unidentified": [unnamed(u) if isinstance(u, str) else dict(u) for u in unidentified], "complete": complete,
            "reads": [{"read": "runs", "date": "2026-10-11T12:59:58Z", "age": 0}]}


def pr(number=42, title="A title", **over) -> dict:
    facts = support.facts(item=dict(support.ITEM, number=number), **over)
    return {"facts": facts, "title": title}


def an_issue(number=7, repo=REPO, title="An issue", **over) -> dict:
    return {"facts": test_issue.facts(item=dict(test_issue.ITEM, number=number, repo=repo), **over), "title": title}


# Every Factory identity's writes since the pass, read whole, and the Effects recorded, read whole: a reconciliation
# with nothing to match and nothing short (decision 0061).
# Its window opens after every run these tests list, so none is read as a dispatch no pass recorded.
SEEN = {"schema": "seen/1", "since": "2026-10-12T00:00:00Z", "whole": True, "writes": [], "merged": []}
RECORDED = {"applied": [], "written": [], "whole": True}
NOT_FOUND = {"status": 404, "headers": {}, "body": None}    # GitHub holds no such variable: the ceiling's is unset


def reads(pulls=None, runs=(), unidentified=(), complete=True, pause=None, event="schedule", actor=None,
          attempt=1, issues=None, usage=None, records_=True, seen=SEEN, effects=RECORDED) -> dict:
    """What one pass read. By default: a scheduled run, no Pause anywhere, one pull request waiting for its review,
    the records port's list read whole, and a reconciliation that found nothing."""
    out = {"started": {"event": event, "actor": actor, "attempt": attempt},
           "pause": {"org": None, "repos": {REPO: None, OTHER_REPO: None}} if pause is None else pause,
           "advisory_ceiling": None, "advisory_off": None, "mutants_daily": {"run": 1, "conclusion": "success"},
           "records": listed(runs, unidentified, complete) if records_ else None,
           "pull_requests": [pr()] if pulls is None else pulls,
           "issues": [] if issues is None else issues,
           "facts_reads": [{"date": "2026-10-11T12:59:59Z", "age": 0}],
           "seen": copy.deepcopy(seen), "effects": copy.deepcopy(effects)}
    if usage is not None:
        out["usage"] = usage
    return out


def passed(r=None, cfg=None, now=NOW, previous=(), mint=None) -> dict:
    return pass_.run(reads() if r is None else r, config() if cfg is None else cfg, now,
                     list(previous) if previous is not None else None, mint or Mint())


def decisions(out: dict) -> list:
    return [e["decision"] for e in out["record"]["pull_requests"] + out["record"]["issues"]]


def earlier(now: str, since=None, started_by="schedule", read_at=None, pulls=None, runs=()) -> dict:
    """A pass record from an earlier pass at `now`, its chain begun at `since`."""
    out = passed(reads(pulls=[] if pulls is None else pulls, runs=runs), now=now, mint=Mint())
    record = out["record"]
    record["context"]["passes_since"] = now if since is None else since
    record["started_by"] = started_by
    if read_at is not None:
        record["reads"] = [{"read": "runs", "date": when, "age": 0} for when in read_at]
    return record


class Record(unittest.TestCase):
    def test_the_pass_record_holds_what_the_kernel_was_given_and_replays_it(self):  # decisions 0002, 0039
        # Every key of the context, every run record, each read's date and age, and each item's facts and Decision,
        # with the Run id minted beside the admission: replayed on a laptop, the Kernel gives the same Decision.
        out = passed(reads(pulls=[pr(7), pr(42)], runs=[run(number=42)]))
        record = out["record"]
        self.assertEqual(shared.errors(record, "pass"), [])
        self.assertEqual(sorted(record["context"]), ["active_runs", "github_deferred", "model_deferred_until",
                                                     "passes_since", "paused", "unidentified_runs"])
        self.assertEqual(record["runs"], [run(number=42)])
        self.assertEqual([r["read"] for r in record["reads"]], ["runs", "facts"])
        self.assertEqual((record["pass"], record["started_by"], record["release"]), ("p_000001A", "schedule",
                                                                                   "factory/v0.3.1"))
        got = [(e["decision"]["outcome"], e["decision"].get("action"), e["run"]) for e in record["pull_requests"]]
        self.assertEqual(got, [("admit", None, "r_000002A"), ("act", "issue_approval", "r_000003A")])
        kernel = dict(config()["kernel"], lifecycle=config()["lifecycles"]["pull_request"])
        for entry in record["pull_requests"]:
            self.assertEqual(decide(entry["facts"], record["runs"], pass_.given(record, entry), kernel, record["now"]),
                             entry["decision"])
        self.assertNotIn("A title", json.dumps(record))

    def test_a_pass_admits_no_more_runs_than_the_orgs_concurrency_leaves_room_for(self):  # decision 0003
        # Each Run the pass mints is counted active for every admission asked after it, so no Run, asked again at its
        # apply, finds as many others beside it as the limit. Each entry holds the count it was asked with, and
        # replays by it.
        from kernel import issue
        limit = config()["kernel"]["limits"]["org_max_active_runs"]
        self.assertGreaterEqual(limit, 3)       # the mixed case below has three issues to admit
        kernel = dict(config()["kernel"], lifecycle=config()["lifecycles"]["pull_request"])
        issues_kernel = dict(pass_.issue_config(config()["kernel"]), lifecycle=config()["lifecycles"]["issue"])

        def triaged(n):
            return an_issue(n, label_events=[test_issue.labelled(test_issue.TRIAGE, by=test_issue.CONTROLLER)])

        def replays(record):
            for entry in record["pull_requests"]:
                self.assertEqual(decide(entry["facts"], record["runs"], pass_.given(record, entry), kernel,
                                        record["now"]), entry["decision"])
            for entry in record["issues"]:
                self.assertEqual(issue.decide(entry["facts"], record["runs"], pass_.given(record, entry), issues_kernel,
                                              record["now"]), entry["decision"])

        def got(out):
            return [(e["decision"]["outcome"], e["decision"]["reason"], e["active_runs"])
                    for e in out["record"]["pull_requests"] + out["record"]["issues"]]
        # From no Run in flight: the limit's worth admitted, each at the count before it, and every one after deferred
        # at it, a deferral taking no slot.
        idle = passed(reads(pulls=[pr(n) for n in range(1, limit + 3)], runs=[]))
        self.assertEqual(shared.errors(idle["record"], "pass"), [])
        self.assertEqual(got(idle), [("admit", "awaiting_review", n) for n in range(limit)]
                         + [("defer", "concurrency", limit)] * 2)
        self.assertEqual([d["run"] for d in idle["dispatch"]],
                         [e["run"] for e in idle["record"]["pull_requests"] if e["run"] is not None])
        replays(idle["record"])
        # The issues are counted after the pull requests, and each issue admitted takes a slot too.
        seen = []
        real_issue = pass_.issue.decide
        with unittest.mock.patch.object(pass_.issue, "decide",
                                        lambda f, r, c, k, n: seen.append(r) or real_issue(f, r, c, k, n)):
            mixed = passed(reads(pulls=[pr(1)], issues=[triaged(7), triaged(8), triaged(9)],
                                 runs=[run(number=80)] + [run(number=90 + n, status="in_progress")
                                                          for n in range(limit - 3)]))
        # Each ask, the first and the second, is given the run records the record holds.
        self.assertTrue(seen and mixed["record"]["runs"] and all(r == mixed["record"]["runs"] for r in seen))
        self.assertEqual([(o, n) for o, _, n in got(mixed)],
                         [("admit", limit - 3), ("admit", limit - 2), ("admit", limit - 1), ("defer", limit)])
        replays(mixed["record"])
        # An approval's Run takes its slot whatever its place: it is counted before every admission, which the count
        # can defer and it cannot.
        approving = passed(reads(pulls=[pr(n) for n in range(1, limit)] + [pr(42)],
                                 runs=[run(number=42), run(number=90, status="in_progress")]))
        decided = [(e["decision"]["outcome"], e["decision"].get("action"), e["active_runs"])
                   for e in approving["record"]["pull_requests"]]
        self.assertEqual(decided, [("admit", None, n) for n in range(2, limit)] + [("defer", None, limit),
                                                                                 ("act", "issue_approval", 1)])
        self.assertEqual(len(approving["dispatch"]), limit - 1)
        replays(approving["record"])
        # Two approvals take two slots.
        two = passed(reads(pulls=[pr(1), pr(42), pr(43)],
                           runs=[run(number=42), run(name="r_01JA6Y", number=43)]
                           + [run(number=90 + n, status="in_progress") for n in range(limit - 2)]))
        self.assertEqual([(d["outcome"], d.get("action")) for d in decisions(two)],
                         [("defer", None), ("act", "issue_approval"), ("act", "issue_approval")])
        # At the limit and past it an approval still acts, and its Run is dispatched: the count bounds admissions alone.
        over = passed(reads(pulls=[pr(42)], runs=[run(number=42)] + [run(number=90 + n, status="in_progress")
                                                                       for n in range(limit + 1)]))
        self.assertEqual(([(d["outcome"], d.get("action")) for d in decisions(over)], len(over["dispatch"])),
                         ([("act", "issue_approval")], 1))
        # A queue act's Run, once its workflow is named, takes its slot so too; unnamed, it is an act and takes none.
        account = {"id": 349593770, "type": "Bot", "login": "combsmith-sf-queue[bot]"}
        queued = config(workflows=dict(CONTROLLER["workflows"], queue="queue.yml"))
        queued["controller"]["accounts"] = dict(queued["controller"]["accounts"], queue=account)
        busy = [run(number=2)] + [run(number=90 + n, status="in_progress") for n in range(limit - 1)]
        enqueue = reads(pulls=[pr(1), pr(2, reviews=[support.review()])], runs=busy)
        self.assertEqual([(d["outcome"], d.get("action")) for d in decisions(passed(enqueue, cfg=queued))],
                         [("defer", None), ("act", "enqueue")])
        self.assertEqual([(d["outcome"], d.get("action")) for d in decisions(passed(enqueue))],
                         [("admit", None), ("act", "enqueue")])
        # A count that is not whole is given to the Kernel as read, and every item defers on it; one below zero too.
        self.assertEqual([pass_.counted(c, 2) for c in (0, 3, -1, None, True)], [2, 5, -1, None, True])
        told = []
        real = pass_.pull_request.decide
        with unittest.mock.patch.object(pass_.pull_request, "decide",
                                        lambda f, r, c, k, n: told.append(c["active_runs"]) or real(f, r, c, k, n)):
            short = passed(reads(pulls=[pr(1), pr(2)], complete=False))
        self.assertEqual((told, [e["active_runs"] for e in short["record"]["pull_requests"]], short["dispatch"]),
                         ([None, None], [None, None], []))
        # A record written before an entry held its count, of either kind, is valid, and replays by the context's.
        old = passed(reads(pulls=[pr(1)], issues=[triaged(7)], runs=[]))["record"]
        for kind in ("pull_requests", "issues"):
            old[kind] = [{k: v for k, v in e.items() if k != "active_runs"} for e in old[kind]]
        self.assertEqual(shared.errors(old, "pass"), [])
        self.assertEqual([pass_.given(old, e) for e in old["pull_requests"] + old["issues"]], [old["context"]] * 2)
        replays(old)
        # One whose context's count stood at the limit replays its deferral by that count.
        full = passed(reads(pulls=[pr(1)], runs=[run(number=90 + n, status="in_progress") for n in range(limit)]))["record"]
        full["pull_requests"] = [{k: v for k, v in e.items() if k != "active_runs"} for e in full["pull_requests"]]
        self.assertEqual(decisions({"record": full})[0]["reason"], "concurrency")
        replays(full)

    def test_a_hand_approval_merged_between_passes_stays_information(self):
        # decision 0241: information until the window passes its leaving; a reopened one keeps it.
        from tests import test_decide
        facts = test_decide.changing(changed_paths=["docs/notes.md", "harness/run.py"], **test_decide.DEPENDENCY)
        facts["item"] = dict(support.ITEM, number=42)
        head, url = "a" * 40, "https://github.com/%s/pull/42" % REPO
        pull = {"facts": facts, "title": "t", "head": head}
        first = passed(reads(pulls=[pull], runs=[run(number=42)]), now="2026-10-11T12:00:00Z")["record"]
        approval = {"by": "approver", "kind": "approval", "item": dict(support.ITEM, number=42), "key": "PRR_h",
                    "at": "2026-10-11T12:30:00Z", "commit": head}
        seen = dict(SEEN, since="2026-10-11T00:00:00Z", writes=[approval])
        entry = {"alert": "hand_approval", "by": "approver", "write": "approval", "item": url, "key": "PRR_h"}
        records = [first]
        for now in ("2026-10-11T13:00:00Z", "2026-10-11T14:00:00Z", "2026-10-12T06:00:00Z"):
            r = dict(reads(pulls=[], seen=seen), gone=[42] if len(records) == 1 else [])
            out = passed(r, now=now, previous=records[-2:])["record"]
            self.assertEqual(shared.errors(out, "pass"), [], now)
            self.assertIn(entry, out["reconciliation"], now)
            self.assertNotIn("write_unmatched", out["alerts"], now)
            self.assertEqual(out["reconciled"]["hand"], [{"key": "PRR_h", "item": url, "head": head, "at": approval["at"]}], now)
            self.assertEqual(out["reconciled"]["left"], [{"number": 42, "at": "2026-10-11T13:00:00Z"}], now)
            records.append(out)
        # On another head it is unmatched, and its head alone is carried, as taken.
        other = passed(reads(pulls=[], seen=dict(seen, writes=[dict(approval, commit="b" * 40)])), previous=[first])["record"]
        self.assertEqual(("write_unmatched" in other["alerts"], "hand" in other["reconciled"], other["reconciled"]["taken"]),
                         (True, False, [{"key": "PRR_h", "item": url, "head": "b" * 40}]))
        # The pass whose window passes its leaving drops it; one that reads it open again keeps it.
        window = dict(SEEN, since="2026-10-11T14:00:00Z")
        gone = passed(reads(pulls=[], seen=window), now="2026-10-12T20:00:00Z", previous=records[-2:])["record"]
        self.assertEqual(("hand" in gone["reconciled"], gone["reconciled"]["left"]), (False, []))
        # Another repository's row of that number is not dropped by this one's leaving (issue 1190).
        far = dict(records[-1]["reconciled"]["hand"][0], item=url.replace(REPO, REPO + "-elsewhere"))
        theirs = dict(records[-1], reconciled=dict(records[-1]["reconciled"], hand=records[-1]["reconciled"]["hand"] + [far]))
        kept = passed(reads(pulls=[], seen=window), now="2026-10-12T20:00:00Z", previous=[records[-2], theirs])["record"]
        self.assertEqual(kept["reconciled"]["hand"], [far])
        back = passed(reads(pulls=[pull], seen=window, runs=[run(number=42)]), now="2026-10-12T20:00:00Z",
                      previous=records[-2:])["record"]
        self.assertEqual((back["reconciled"]["hand"], back["reconciled"]["left"]), (records[-1]["reconciled"]["hand"], []))
        # So does one it leaves out, read open though its facts could not be read.
        moved = {"facts": {"item": dict(support.ITEM, number=42)}, "title": None, "unread": "facts_unanswered"}
        out = passed(reads(pulls=[moved], seen=window), now="2026-10-12T20:00:00Z", previous=records[-2:])["record"]
        self.assertEqual(out["reconciled"]["hand"], records[-1]["reconciled"]["hand"])
        # Left, read open inside the window, approved, left out and closed: the old stamp drops nothing (issue 1191).
        late = dict(approval, at="2026-10-11T14:30:00Z")
        chain = [first]
        for now, pulls, gone_, writes in (("2026-10-11T13:00:00Z", [], [42], []), ("2026-10-11T14:00:00Z", [pull], [], []),
                                          ("2026-10-11T15:00:00Z", [moved], [], [late]), ("2026-10-12T20:00:00Z", [], [], []),
                                          ("2026-10-12T21:00:00Z", [pull], [], [late])):
            r = dict(reads(pulls=pulls, seen=dict(seen if now < "2026-10-12" else window, writes=writes),
                           runs=[run(number=42)] if pulls == [pull] else []),
                     gone=gone_)
            chain.append(passed(r, now=now, previous=chain[-2:])["record"])
        carried_ = [{"key": "PRR_h", "item": url, "head": head, "at": late["at"]}]
        self.assertEqual((chain[1]["reconciled"]["left"], chain[2]["reconciled"]["left"]),
                         ([{"number": 42, "at": "2026-10-11T13:00:00Z"}], []))
        left_out = passed(reads(pulls=[moved], seen=seen), now="2026-10-11T14:00:00Z", previous=chain[:2])["record"]
        self.assertEqual(left_out["reconciled"]["left"], [])
        unseen = passed(reads(pulls=[pull], seen=None, runs=[run(number=42)]), now="2026-10-11T14:00:00Z", previous=chain[:2])
        self.assertEqual(unseen["record"]["reconciled"]["left"], [])
        # One decided and one left out in the same pass both drop their stamps; one newly left is stamped.
        both = dict(chain[1], reconciled=dict(chain[1]["reconciled"], left=[{"number": n, "at": "2026-10-11T13:00:00Z"}
                                                                            for n in (42, 43)]))
        other_moved = {"facts": {"item": dict(support.ITEM, number=43)}, "title": None, "unread": "facts_unanswered"}
        mixed = dict(reads(pulls=[pull, other_moved], seen=seen, runs=[run(number=42)]), gone=[44])
        self.assertEqual(passed(mixed, now="2026-10-11T14:00:00Z", previous=[first, both])["record"]["reconciled"]["left"],
                         [{"number": 44, "at": "2026-10-11T14:00:00Z"}])
        self.assertEqual(chain[-2]["reconciled"].get("hand"), carried_)
        self.assertEqual(("write_unmatched" in chain[-1]["alerts"], chain[-1]["reconciled"].get("hand")), (False, carried_))

    def test_an_issue_decision_replays_through_the_issues_kernel_configuration(self):  # decisions 0002, 0218
        # Replayed through `pass_.issue_config`, as the pass asked it, the Controller's factory:triage counts.
        from kernel import issue
        from controller import __main__ as main
        triaged = an_issue(7, label_events=[test_issue.labelled(test_issue.TRIAGE, by=test_issue.CONTROLLER)])
        record = passed(reads(pulls=[], issues=[triaged]))["record"]
        (entry,) = record["issues"]
        self.assertEqual((entry["decision"]["state"], entry["decision"]["admit"]["intent"]), ("triage", "investigate-issue"))
        kernel = dict(pass_.issue_config(config()["kernel"]), lifecycle=config()["lifecycles"]["issue"])
        self.assertEqual(issue.decide(entry["facts"], record["runs"], pass_.given(record, entry), kernel, record["now"]),
                         entry["decision"])
        # As written, without the suffix, the App's label would not count.
        written_ = dict(config()["kernel"], lifecycle=config()["lifecycles"]["issue"])
        self.assertEqual(issue.decide(entry["facts"], record["runs"], record["context"], written_, record["now"])["reason"],
                         "label_not_counted")
        # The entry asks the same configuration first, for the names it reserves, and the pass asks it again: it is left
        # as written, so the Kernel is told each App's name with one suffix, and the label counts (issue 963).
        held = dict(config(), apps=json.loads((ROOT / "config" / "apps.json").read_text())["apps"])
        kept = copy.deepcopy(held["kernel"])
        main.reader(github.Replay([]), held)
        self.assertEqual(held["kernel"], kept)
        self.assertEqual(passed(reads(pulls=[], issues=[triaged]), cfg=held)["record"]["issues"][0]["decision"],
                         entry["decision"])
        # A name written with its suffix would be told with two, and no App's label or comment would count: the
        # configuration refuses it, an Intent's App as a label's, and its counter-example says so (issue 963).
        defaults = json.loads((ROOT / "config" / "defaults.json").read_text())
        self.assertEqual(shared.errors(defaults, "config"), [])
        suffixed = copy.deepcopy(defaults)
        suffixed["issues"]["label_apps"]["factory:ready"] = "combsmith-sf-readiness[bot]"
        self.assertTrue(shared.errors(suffixed, "config"))
        for intent in ("investigate-issue", "judge-readiness", "open-pull-request"):
            suffixed = copy.deepcopy(defaults)
            suffixed["issues"]["intents"][intent] = {"role": "readiness", "app": "combsmith-sf-readiness[bot]"}
            self.assertTrue(shared.errors(suffixed, "config"), intent)
            plain = copy.deepcopy(suffixed)
            plain["issues"]["intents"][intent]["app"] = "combsmith-sf-readiness"
            self.assertEqual(shared.errors(plain, "config"), [], intent)
        counter = json.loads((ROOT / "examples" / "invalid" / "config.an-issues-app-named-with-its-bot-suffix.json").read_text())
        self.assertTrue(shared.errors(counter, "config"))

    def test_an_issue_is_asked_of_the_issues_kernel_with_its_own_lifecycle(self):  # decision 0028
        out = passed(reads(pulls=[], issues=[an_issue(7), an_issue(8, repo=OTHER_REPO)]))
        got = [(d["schema"], d["state"], d["outcome"], d.get("action")) for d in decisions(out)]
        self.assertEqual(got, [("issue-decision/1", "new", "act", "accept")] * 2)
        self.assertEqual([i["url"] for i in out["view"]["items"]["items"]],
                         ["https://github.com/%s/issues/7" % REPO, "https://github.com/%s/issues/8" % OTHER_REPO])
        self.assertEqual(out["view"]["items"]["items"][0]["untrusted"], {"title": "An issue"})
        # The issue's own Lifecycle: under the pull request's, every wait reads as past its limit.
        stale = config()
        stale["lifecycles"]["issue"] = stale["lifecycles"]["pull_request"]
        waiting = an_issue(9, label_events=test_issue.READIED_BY_A_PERSON)
        right = passed(reads(pulls=[], issues=[waiting]))
        wrong = passed(reads(pulls=[], issues=[waiting]), cfg=stale)
        self.assertNotEqual(decisions(right)[0]["attention"], "stale")
        self.assertEqual(decisions(wrong)[0]["attention"], "stale")
        # An issue's repo is a scope even when no read of the Pause names it: then it was not read (the follow-on).
        unread = passed(reads(pulls=[], issues=[an_issue(8, repo=OTHER_REPO)], pause={"org": None, "repos": {REPO: None}}))
        self.assertIsNone(unread["record"]["context"]["paused"])
        # An issue's repo has a Pause of its own, and it is read.
        held = passed(reads(pulls=[], issues=[an_issue(8, repo=OTHER_REPO)],
                            pause={"org": None, "repos": {REPO: None, OTHER_REPO: "true"}}))
        self.assertEqual(decisions(held)[0]["reason"], "paused")

    def test_only_an_admission_or_an_approval_gets_a_run_id(self):  # decision 0039
        out = passed(reads(pulls=[pr(1), pr(2, reviews=[support.review()]), pr(3, state="closed")],
                           runs=[run(number=2)]))
        got = [(e["decision"]["outcome"], e["decision"].get("action"), e["run"]) for e in out["record"]["pull_requests"]]
        self.assertEqual(got, [("admit", None, "r_000002A"), ("act", "enqueue", None), ("nothing", None, None)])
        approval = passed(reads(runs=[run()]))["record"]["pull_requests"][0]
        self.assertEqual((approval["decision"].get("action"), approval["run"]), ("issue_approval", "r_000002A"))

    def test_an_admitted_review_is_told_beside_its_decision_whether_the_day_admits_its_readers(self):  # decision 0224
        # The yes or no is beside the Decision and never in it: it changes no Decision, and only an admitted review
        # holds one. Each review a pass admits counts the ones admitted before it, at the worst case.
        harness = {"readers": {"astra": {}}, "advisory_ceiling_usd_per_day": 5, "advisory_worst_case_usd": 2}
        told = dict(config(), harness=harness)

        def asks(read, cfg=told) -> list:
            record = passed(read, cfg=cfg)["record"]
            self.assertEqual(shared.errors(record, "pass"), [])
            return [(e["decision"]["outcome"], e.get("advisory_ask")) for e in record["pull_requests"]]
        self.assertEqual(asks(reads(pulls=[pr(1), pr(2), pr(3)])), [("admit", True), ("admit", True), ("admit", False)])
        # An entry that admits no review before them counts nothing against the day.
        self.assertEqual(asks(reads(pulls=[pr(3, state="closed"), pr(1), pr(2)])), [("nothing", None), ("admit", True), ("admit", True)])
        plain = passed(reads(pulls=[pr(1), pr(2), pr(3)]))["record"]["pull_requests"]
        with_it = passed(reads(pulls=[pr(1), pr(2), pr(3)]), cfg=told)["record"]["pull_requests"]
        self.assertEqual([e["decision"] for e in plain], [e["decision"] for e in with_it])
        # With no figure configured, or none of the configuration read, the answer is no.
        self.assertEqual(asks(reads(pulls=[pr(1)]), config()), [("admit", False)])
        self.assertEqual(asks(reads(pulls=[pr(1)]), dict(config(), harness=None)), [("admit", False)])
        self.assertEqual(asks(reads(pulls=[pr(1)]), dict(config(), harness=dict(harness, advisory_worst_case_usd=None))), [("admit", False)])
        # What the day spent and the reviews admitted before in the pass are counted together.
        three = dict(run("r_000009Z", number=9), advisory_asks=2, advisory_cost_usd=3)
        self.assertEqual(asks(reads(pulls=[pr(1), pr(2)], runs=[three])), [("admit", True), ("admit", False)])
        # The day's finished reads count what they cost, and one of another day counts nothing.
        spent = dict(run("r_000009Z", number=9), advisory_asks=2, advisory_cost_usd=3.5)
        self.assertEqual(asks(reads(pulls=[pr(1)], runs=[spent])), [("admit", False)])
        self.assertEqual(asks(reads(pulls=[pr(1)], runs=[dict(spent, advisory_cost_usd=3)])), [("admit", True)])
        self.assertEqual(asks(reads(pulls=[pr(1)], runs=[dict(spent, started_at="2026-10-10T12:10:00Z", ended_at="2026-10-10T12:20:00Z")])),
                         [("admit", True)])
        # One of another day whose end cannot be read may have ended today, and counts.
        self.assertEqual(asks(reads(pulls=[pr(1)], runs=[dict(spent, started_at="2026-10-10T12:10:00Z")])), [("admit", False)])
        # A pass whose records read an advisory cost is read whole as any other: its Runs are listed, and counted.
        advised_ = reads(pulls=[pr(1)], runs=[dict(spent, advisory_cost_usd=3)])
        advised_["records"]["reads"].append({"read": "advice_cost", "date": "2026-10-11T12:59:58Z", "age": 0})
        out = passed(advised_, cfg=told)
        self.assertEqual(shared.errors(out["record"], "pass"), [])
        self.assertEqual(([r["read"] for r in out["record"]["reads"]], len(out["record"]["runs"]), out["record"]["context"]["active_runs"]),
                         (["runs", "advice_cost", "facts"], 1, 0))
        self.assertEqual([(e["decision"]["outcome"], e.get("advisory_ask")) for e in out["record"]["pull_requests"]], [("admit", True)])
        from controller import reads as reads_
        self.assertEqual(reads_.run_records(advised_["records"]), (True, True))
        self.assertEqual(reads_.run_records(dict(advised_["records"], reads=advised_["records"]["reads"] + [{"read": "advice", "date": NOW, "age": 0}])), (False, False))
        self.assertEqual(reads_.run_records(dict(advised_["records"], reads=advised_["records"]["reads"] + [{"read": "advice_cost", "date": "not-a-date", "age": 0}])), (False, False))
        # Only a review is told: an admission of another Intent holds no answer.
        from controller import advisory as advisory_module
        with unittest.mock.patch.object(advisory_module, "REVIEWING", "fix-findings"):
            self.assertEqual(["advisory_ask" in e for e in passed(reads(pulls=[pr(1)]), cfg=told)["record"]["pull_requests"]], [False])
        # Each figure missing alone, or no reader, is a no.
        for odd in (dict(harness, advisory_ceiling_usd_per_day=None), dict(harness, readers={})):
            self.assertEqual(asks(reads(pulls=[pr(1)]), dict(config(), harness=odd)), [("admit", False)])
        # An entry that admits no review holds no answer: an approval here, the review having run.
        entries = passed(reads(pulls=[pr(42)], runs=[run(number=42)]), cfg=told)["record"]["pull_requests"]
        self.assertEqual([(e["decision"].get("action"), "advisory_ask" in e) for e in entries], [("issue_approval", False)])

    def test_the_pass_tells_reviews_by_the_ceiling_the_variable_lowers_and_records_both(self):  # issue 2381
        told = dict(config(), harness={"readers": {"astra": {}}, "advisory_ceiling_usd_per_day": 5,
                                       "advisory_worst_case_usd": 2})

        def told_by(lowered) -> tuple:
            read = reads(pulls=[pr(1), pr(2), pr(3)])
            if lowered is KeyError:
                del read["advisory_ceiling"]
            else:
                read["advisory_ceiling"] = lowered
            record = passed(read, cfg=told)["record"]
            self.assertEqual(shared.errors(record, "pass"), [])
            return [e.get("advisory_ask") for e in record["pull_requests"]], record["advisory_ceiling"]
        self.assertEqual(told_by(None), ([True, True, False], {"configured": 5, "variable": None, "applied": 5}))
        self.assertEqual(told_by("2"), ([True, False, False], {"configured": 5, "variable": 2, "applied": 2}))
        self.assertEqual(told_by("9.5"), ([True, True, False], {"configured": 5, "variable": 9.5, "applied": 5}))
        self.assertEqual(told_by("0"), ([False] * 3, {"configured": 5, "variable": 0, "applied": 0}))
        unread = {"configured": 5, "variable": None, "applied": None, "code": "advisory_ceiling_unreadable"}
        # A variable that could not be read, or a read the entry never handed, is never the configured figure.
        for odd in ("5 ", "abc", {"unreadable": True}, 5, KeyError):
            self.assertEqual(told_by(odd), ([False] * 3, unread), odd)

    def test_an_unreadable_ceiling_variable_raises_an_alert_of_its_own_and_no_pause(self):  # issue 2382
        def raised(lowered, **more) -> dict:
            read = reads(**more)
            if lowered is KeyError:
                del read["advisory_ceiling"]
            else:
                read["advisory_ceiling"] = lowered
            out = passed(read)
            self.assertEqual((shared.errors(out["record"], "pass"), shared.errors(out["view"]["health"], "health")),
                             ([], []))
            self.assertEqual((out["record"]["alerts"], out["view"]["health"]["alerts"]), (out["alerts"], out["alerts"]))
            return out
        for odd in ("$5", "abc", {"unreadable": True}, 5, KeyError):
            out = raised(odd)
            self.assertEqual(out["alerts"], ["advisory_ceiling_unreadable"], odd)
            self.assertEqual(out["view"]["health"]["pause"], {"state": "none", "by": []}, odd)
            self.assertEqual(decisions(out)[0]["outcome"], "admit", odd)
        # A ceiling lowered on purpose, to nought among others, or left unset, raises none.
        for figure in (None, "0", "2", "9.5"):
            self.assertEqual(raised(figure)["alerts"], [], figure)
        # It joins the pass's other alerts and hides none of them.
        self.assertEqual(raised("abc", pulls=[], pause={"org": "maybe", "repos": {}})["alerts"],
                         ["advisory_ceiling_unreadable", "pause_unreadable"])

    def test_the_pass_tells_each_review_the_readers_the_off_variable_switches_off(self):  # issue 2504
        told = dict(config(), harness={"readers": {"kimi": {}, "astra": {}}, "advisory_ceiling_usd_per_day": 5,
                                       "advisory_worst_case_usd": 2})

        def told_by(off) -> tuple:
            read = reads(pulls=[pr(1), pr(2), pr(3)])
            if off is KeyError:
                del read["advisory_off"]
            else:
                read["advisory_off"] = off
            record = passed(read, cfg=told)["record"]
            self.assertEqual(shared.errors(record, "pass"), [])
            self.assertEqual("advisory_off_unreadable" in record["alerts"], "code" in record["advisory_off"])
            return [(e.get("advisory_ask"), e.get("advisory_off")) for e in record["pull_requests"]], record["advisory_off"]
        self.assertEqual(told_by(None), ([(True, []), (True, []), (False, [])], {"variable": None, "off": []}))
        self.assertEqual(told_by("kimi"), ([(True, ["kimi"]), (True, ["kimi"]), (False, ["kimi"])],
                                           {"variable": ["kimi"], "off": ["kimi"]}))
        both = ["astra", "kimi"]
        self.assertEqual(told_by("kimi,astra"), ([(True, both), (True, both), (False, both)],
                                                 {"variable": ["kimi", "astra"], "off": both}))
        # A variable in no form, or a read the entry never handed, switches every reader off; the yes still stands.
        every = ["astra", "kimi"]
        for odd in ("carbon", "astra,", "kimi,kimi", "", 0, False, {}, {"unreadable": True}, 5, KeyError):
            self.assertEqual(told_by(odd), ([(True, every), (True, every), (False, every)],
                                            {"variable": None, "off": every, "code": "advisory_off_unreadable"}), odd)
        # A record that names readers beside the code, or another code, is in no form.
        record = passed(reads(pulls=[]), cfg=told)["record"]
        for odd in ({"variable": ["kimi"], "off": every, "code": "advisory_off_unreadable"},
                    {"variable": None, "off": every, "code": "the variable could not be read"}):
            self.assertNotEqual(shared.errors(dict(record, advisory_off=odd), "pass"), [], odd)
        # An entry's readers off are a list of names, never one name alone.
        record = passed(reads(pulls=[pr(1)]), cfg=told)["record"]
        entry = dict(record["pull_requests"][0], advisory_off="kimi")
        self.assertNotEqual(shared.errors(dict(record, pull_requests=[entry]), "pass"), [])
        # An entry that admits no review holds neither.
        entries = passed(reads(pulls=[pr(42)], runs=[run(number=42)]), cfg=told)["record"]["pull_requests"]
        self.assertEqual([("advisory_ask" in e, "advisory_off" in e) for e in entries], [(False, False)])

    def test_an_unreadable_off_variable_raises_an_alert_of_its_own_and_no_pause(self):  # issue 2504
        def raised(off, **more) -> dict:
            read = reads(**more)
            if off is KeyError:
                del read["advisory_off"]
            else:
                read["advisory_off"] = off
            out = passed(read)
            self.assertEqual((shared.errors(out["record"], "pass"), shared.errors(out["view"]["health"], "health")),
                             ([], []))
            self.assertEqual((out["record"]["alerts"], out["view"]["health"]["alerts"]), (out["alerts"], out["alerts"]))
            return out
        for odd in ("astra kimi", {"unreadable": True}, 5, KeyError):
            out = raised(odd)
            self.assertEqual(out["alerts"], ["advisory_off_unreadable"], odd)
            self.assertEqual(out["view"]["health"]["pause"], {"state": "none", "by": []}, odd)
            self.assertEqual(decisions(out)[0]["outcome"], "admit", odd)
        self.assertEqual(raised(None)["alerts"], [])
        self.assertEqual(raised("abc", pulls=[], pause={"org": "maybe", "repos": {}})["alerts"],
                         ["advisory_off_unreadable", "pause_unreadable"])

    def test_a_daily_run_short_of_success_raises_an_alert_and_no_pause(self):  # issue 2531
        def raised(listed, held=False, **more) -> dict:
            read = reads(**more)
            if listed is KeyError:
                del read["mutants_daily"]
            else:
                read["mutants_daily"] = listed
            out = passed(read)
            self.assertEqual((shared.errors(out["record"], "pass"), shared.errors(out["view"]["health"], "health")),
                             ([], []))
            self.assertEqual((out["record"]["alerts"], out["view"]["health"]["alerts"]), (out["alerts"], out["alerts"]))
            if not held:
                self.assertEqual(out["view"]["health"]["pause"], {"state": "none", "by": []}, listed)
                self.assertEqual(decisions(out)[0]["outcome"], "admit", listed)
            return out
        out = raised({"run": 7, "conclusion": "success"})
        self.assertEqual((out["alerts"], out["record"]["mutants_daily"]), ([], {"run": 7, "conclusion": "success"}))
        # Only a success shows that every mutant ran and none survived: each other conclusion is one alert.
        for word in daily.CONCLUSIONS[1:]:
            out = raised({"run": 7, "conclusion": word})
            self.assertEqual((out["alerts"], out["record"]["mutants_daily"]),
                             (["mutants_daily_failed"], {"run": 7, "conclusion": word}), word)
        # A list not read, one that named no run, or a read the entry never handed, is unread, and raised every pass.
        unread = {"run": None, "conclusion": None, "code": "mutants_daily_unread"}
        for odd in (daily.unread(), KeyError, None, {"run": 7}, {"run": 0, "conclusion": "success"},
                    {"run": "7", "conclusion": "success"}, {"run": True, "conclusion": "success"},
                    {"run": 7, "conclusion": "Success"}, {"run": 7, "conclusion": "success", "code": "x"}, "success"):
            out = raised(odd)
            self.assertEqual((out["alerts"], out["record"]["mutants_daily"]), (["mutants_daily_unread"], unread), odd)
        self.assertEqual(raised({"run": 7, "conclusion": "failure"}, True, pulls=[], pause={"org": "maybe", "repos": {}})
                         ["alerts"], ["mutants_daily_failed", "pause_unreadable"])
        self.assertEqual(raised(daily.unread(), True, pulls=[], pause={"org": "maybe", "repos": {}})["alerts"],
                         ["mutants_daily_unread", "pause_unreadable"])

    def test_a_records_unlisted_yeses_and_doubt_are_held_to_their_form(self):  # issue 932
        # The next pass reads back what a record carries, so its schema refuses any other shape of either field.
        base = passed(reads(pulls=[]))["record"]
        entry = {"run": "r_00000A", "told_at": "2026-10-11T12:00:00Z"}
        whole = dict(base, advisory_unlisted=[entry] * 1000, advisory_doubt_until="2026-10-11T13:00:00Z")
        self.assertEqual(shared.errors(whole, "pass"), [])
        for odd in ({"advisory_doubt_until": "2026-10-11T13:00:00"}, {"advisory_unlisted": [entry] * 1001},
                    {"advisory_unlisted": [{}]}, {"advisory_unlisted": [{"run": "r_00000A"}]},
                    {"advisory_unlisted": [dict(entry, extra=1)]}, {"advisory_unlisted": [dict(entry, run="bad")]},
                    {"advisory_unlisted": [dict(entry, told_at="2026-10-11T12:00:00")]}):
            self.assertTrue(shared.errors(dict(whole, **odd), "pass"), odd)

    def test_a_review_told_yes_a_pass_before_counts_until_its_run_is_listed(self):  # issue 932
        # Between a dispatch and GitHub's list of Runs no record holds the Run, so the yes a pass before told it is
        # counted at the worst case; once its record is listed, the record counts instead, and a no told counts nothing.
        harness = {"readers": {"astra": {}}, "advisory_ceiling_usd_per_day": 5, "advisory_worst_case_usd": 2}
        told = dict(config(), harness=harness)
        first = passed(reads(pulls=[pr(1), pr(2), pr(3)]), cfg=told, now="2026-10-11T12:59:30Z")["record"]
        self.assertEqual([e.get("advisory_ask") for e in first["pull_requests"]], [True, True, False])

        def asks(runs=(), previous=(first,)) -> list:
            record = passed(reads(pulls=[pr(4)], runs=list(runs)), cfg=told, previous=previous)["record"]
            self.assertEqual(shared.errors(record, "pass"), [])
            return [e.get("advisory_ask") for e in record["pull_requests"]]
        self.assertEqual(asks(), [False])                       # 2 + 2 unlisted, and 2 for this one, pass 5
        self.assertEqual(asks(previous=()), [True])
        ids = [e["run"] for e in first["pull_requests"]]
        listed = [dict(run(ids[i], number=i + 1), advisory_asks=1, advisory_cost_usd=1.5) for i in (0, 1)]
        self.assertEqual(asks(runs=listed), [True])             # 1.5 + 1.5 listed + 2; the no told counts nothing
        self.assertEqual(asks(runs=listed[:1]), [False])        # 1.5 listed + 2 unlisted + 2
        # With the records before unread, what they told is not known: no review is told yes.
        self.assertEqual(asks(previous=None), [False])
        # The older of the two records before counts as the newer does, and each record carries what is unlisted to the
        # next, so a lag longer than the two records read loses none, until its record is listed or an hour passes.
        quiet = passed(reads(pulls=[]), cfg=told, now="2026-10-11T12:59:40Z", previous=[first])["record"]
        self.assertEqual(sorted(e["run"] for e in quiet["advisory_unlisted"]), sorted(ids[:2]))
        self.assertEqual(asks(previous=(first, dict(quiet, advisory_unlisted=[]))), [False])
        later = passed(reads(pulls=[]), cfg=told, now="2026-10-11T12:59:50Z", previous=[first, quiet])["record"]
        self.assertEqual(asks(previous=(quiet, later)), [False])
        self.assertEqual(asks(previous=(dict(quiet, advisory_unlisted=[]), dict(later, advisory_unlisted=[]))), [True])
        self.assertEqual(asks(runs=listed, previous=(quiet, later)), [True])
        aged = [dict(e, told_at="2026-10-11T11:59:59Z") for e in later["advisory_unlisted"]]
        self.assertEqual(asks(previous=(dict(quiet, advisory_unlisted=[]), dict(later, advisory_unlisted=aged))), [True])
        hour = [dict(e, told_at="2026-10-11T12:00:00Z") for e in later["advisory_unlisted"]]
        self.assertEqual(asks(previous=(dict(quiet, advisory_unlisted=[]), dict(later, advisory_unlisted=hour))), [False])
        # One told in the pass's own second still counts.
        same = [dict(e, told_at=NOW) for e in later["advisory_unlisted"]]
        self.assertEqual(asks(previous=(dict(quiet, advisory_unlisted=[]), dict(later, advisory_unlisted=same))), [False])
        # Each yes keeps the moment it was first told as it is carried: two passes on, an hour after it, it lapses.
        self.assertEqual({e["told_at"] for e in quiet["advisory_unlisted"] + later["advisory_unlisted"]}, {first["now"]})
        self.assertEqual(asks(previous=(dict(first, now="2026-10-11T11:59:59Z", advisory_unlisted=[]),)), [True])
        self.assertEqual(asks(previous=(dict(first, now="2026-10-11T12:00:00Z", advisory_unlisted=[]),)), [False])
        # A Run told yes twice counts from the later: a stale carry does not let the yes a record's entries told lapse.
        stale = [dict(e, told_at="2026-10-11T11:59:59Z") for e in first["advisory_unlisted"]]
        self.assertEqual(asks(previous=(dict(first, advisory_unlisted=stale),)), [False])
        # A yes told at no moment, after the pass, or with no Run is carried no further, and that pass tells no yes and
        # says until when none may be told, an hour on.
        for odd in ([dict(e, told_at="2026-02-31T12:00:00Z") for e in later["advisory_unlisted"]],
                    [dict(e, told_at="2026-10-11T13:00:01Z") for e in later["advisory_unlisted"]],
                    later["advisory_unlisted"][:1] + [dict(later["advisory_unlisted"][1], told_at="2026-10-11T13:00:01Z")],
                    later["advisory_unlisted"] + [dict(later["advisory_unlisted"][0], told_at="2026-10-11T13:00:01Z")]):
            record = passed(reads(pulls=[pr(4)]), cfg=told, previous=[dict(later, advisory_unlisted=odd)])["record"]
            self.assertEqual([e.get("advisory_ask") for e in record["pull_requests"]], [False], odd)
            self.assertEqual(record.get("advisory_doubt_until"), "2026-10-11T14:00:00Z", odd)
            # A Run is carried at the time it was told that can be read, and one with none is not.
            good = sorted({e["run"] for e in odd if e["told_at"] == first["now"]})
            self.assertEqual([e["run"] for e in record["advisory_unlisted"]], good, odd)
        self.assertEqual(len(good), 2)
        runless = dict(first, pull_requests=[dict(e, run=None) for e in first["pull_requests"]], advisory_unlisted=[])
        self.assertEqual(shared.errors(runless, "pass"), [])
        record = passed(reads(pulls=[pr(4)]), cfg=told, previous=[runless])["record"]
        self.assertEqual(([e.get("advisory_ask") for e in record["pull_requests"]], record["advisory_unlisted"],
                          record.get("advisory_doubt_until")), ([False], [], "2026-10-11T14:00:00Z"))
        # A pass in doubt, its records before unread, says until when no review may be told yes, an hour on, and each
        # pass that reads it carries that on, so two such passes in a row lose no yes; past it, yes again.
        blind = passed(reads(pulls=[]), cfg=told, now="2026-10-11T12:59:40Z", previous=None)["record"]
        self.assertEqual((blind["advisory_unlisted"], blind["advisory_doubt_until"]), ([], "2026-10-11T13:59:40Z"))
        blind2 = dict(blind, now="2026-10-11T12:59:50Z")
        self.assertEqual(asks(previous=(blind, blind2)), [False])
        carried = passed(reads(pulls=[]), cfg=told, previous=[blind, blind2])["record"]
        self.assertEqual(carried["advisory_doubt_until"], "2026-10-11T13:59:40Z")
        stands = passed(reads(pulls=[pr(4)]), cfg=told, now="2026-10-11T13:59:40Z", previous=[dict(carried, now="2026-10-11T13:30:00Z")])["record"]
        self.assertEqual([e.get("advisory_ask") for e in stands["pull_requests"]], [False])     # to its last second, as a yes counts
        lapsed = passed(reads(pulls=[pr(4)]), cfg=told, now="2026-10-11T13:59:41Z", previous=[dict(carried, now="2026-10-11T13:30:00Z")])["record"]
        self.assertEqual(([e.get("advisory_ask") for e in lapsed["pull_requests"]], "advisory_doubt_until" in lapsed), ([True], False))
        self.assertNotIn("advisory_doubt_until", first)
        # Of two doubts that stand, the later is carried; a new one is never shortened by an earlier that stands.
        early, late = dict(blind, advisory_doubt_until="2026-10-11T13:30:00Z"), dict(blind2, advisory_doubt_until="2026-10-11T13:40:00Z")
        for pair in ((early, late), (late, early)):
            self.assertEqual(passed(reads(pulls=[]), cfg=told, previous=list(pair))["record"]["advisory_doubt_until"], "2026-10-11T13:40:00Z")
        unread = passed(reads(pulls=[]), cfg=told, previous=[dict(later, advisory_unlisted=odd, advisory_doubt_until="2026-10-11T13:10:00Z")])["record"]
        self.assertEqual(unread["advisory_doubt_until"], "2026-10-11T14:00:00Z")
        # A doubt more than an hour past its own record is no doubt carried, but a new one of an hour.
        far = passed(reads(pulls=[pr(4)]), cfg=told, previous=[dict(quiet, advisory_unlisted=[], advisory_doubt_until="9999-12-31T23:59:59Z")])["record"]
        self.assertEqual(([e.get("advisory_ask") for e in far["pull_requests"]], far["advisory_doubt_until"]), ([False], "2026-10-11T14:00:00Z"))
        # Nor is one before its own record's `now`, which no pass writes.
        before_ = passed(reads(pulls=[pr(4)]), cfg=told, previous=[dict(quiet, advisory_unlisted=[], advisory_doubt_until="2026-10-11T00:00:00Z")])["record"]
        self.assertEqual(([e.get("advisory_ask") for e in before_["pull_requests"]], before_["advisory_doubt_until"]), ([False], "2026-10-11T14:00:00Z"))
        edge = dict(quiet, advisory_unlisted=[], advisory_doubt_until="2026-10-11T13:59:40Z")      # its `now` an hour on
        self.assertEqual(passed(reads(pulls=[]), cfg=told, previous=[edge])["record"]["advisory_doubt_until"], "2026-10-11T13:59:40Z")
        # A doubt an hour past the last moment the form can write is that moment.
        self.assertEqual(pass_._hour_on("9999-12-31T23:30:00Z"), "9999-12-31T23:59:59Z")
        # More yeses than a record carries: those left off were told within the hour, so the record holds a doubt.
        many = [{"run": "r_%06dA" % n, "told_at": "2026-10-11T12:59:00Z"} for n in range(pass_.UNLISTED_MOST)]
        full = dict(quiet, advisory_unlisted=many)
        self.assertEqual(shared.errors(full, "pass"), [])
        wide = dict(told, harness=dict(harness, advisory_ceiling_usd_per_day=10000, advisory_worst_case_usd=1))
        over = passed(reads(pulls=[pr(4)]), cfg=wide, previous=[full])["record"]
        self.assertEqual(([e.get("advisory_ask") for e in over["pull_requests"]], len(over["advisory_unlisted"]),
                          over["advisory_doubt_until"]), ([True], pass_.UNLISTED_MOST, "2026-10-11T14:00:00Z"))
        self.assertNotIn("advisory_doubt_until", passed(reads(pulls=[]), cfg=wide, previous=[full])["record"])
        self.assertEqual(asks(previous=(dict(quiet, advisory_unlisted=[], advisory_doubt_until="2026-02-31T00:00:00Z"),)), [False])
        # A record written before the carry counts by its entries alone.
        older = {k: v for k, v in first.items() if k != "advisory_unlisted"}
        self.assertEqual(shared.errors(older, "pass"), [])
        self.assertEqual(asks(previous=(older,)), [False])
        # Across midnight it counts as any Run in flight does.
        night = passed(reads(pulls=[pr(1), pr(2)]), cfg=told, now="2026-10-10T23:59:30Z")["record"]
        dawn = passed(reads(pulls=[pr(4)]), cfg=told, now="2026-10-11T00:00:10Z", previous=[night])["record"]
        self.assertEqual([e.get("advisory_ask") for e in dawn["pull_requests"]], [False])
        # The record says each it told yes, and each unlisted it carries, by Run.
        self.assertEqual(sorted(e["run"] for e in first["advisory_unlisted"]), sorted(ids[:2]))
        # A Run GitHub lists that no run-name names counts at the worst case too, while it runs and for an hour after
        # GitHub made it; one finished and older counts nothing, so that an old one cannot shut the readers out for ever.
        tight = dict(told, harness=dict(harness, advisory_ceiling_usd_per_day=3))

        def unnamed_asks(*unnamed, cfg=tight) -> list:
            return [e.get("advisory_ask") for e in passed(reads(pulls=[pr(4)], unidentified=list(unnamed)), cfg=cfg)["record"]["pull_requests"]]
        fresh = {"run": "44574655101", "created_at": "2026-10-11T12:00:00Z", "status": "completed"}
        self.assertEqual(unnamed_asks(fresh), [False])
        self.assertEqual(unnamed_asks(), [True])
        self.assertEqual(unnamed_asks(dict(fresh, created_at="2026-10-11T11:59:59Z")), [True])
        # (One still running, of any age, defers every admission: the Kernel's, decision 0036.)
        # Each unnamed Run counts: two and this one at 2 each pass a ceiling of 5, which one and this one do not.
        two, roomy = [fresh, dict(fresh, run="44574655102")], copy.deepcopy(told)
        roomy["kernel"]["limits"]["max_unnamed_runs"] = 2             # so that the Kernel admits beside two
        self.assertEqual((unnamed_asks(*two, cfg=roomy), unnamed_asks(fresh, cfg=roomy)), ([False], [True]))

    def test_a_queue_act_gets_a_run_id_and_a_dispatch_once_its_workflow_is_named(self):  # issue 381
        # The queue App's acts, an enqueue, a dequeue and a resolution, are each a dispatched Run of the queue workflow,
        # named by run-name/1 with an Intent of its own, so the records port counts each. Until the configuration names
        # that workflow, each stays an act no write serves.
        account = {"id": 349593770, "type": "Bot", "login": "combsmith-sf-queue[bot]"}
        queued = config(workflows=dict(CONTROLLER["workflows"], queue="queue.yml"))
        queued["controller"]["accounts"] = dict(queued["controller"]["accounts"], queue=account)
        approved = reads(pulls=[pr(1), pr(2, reviews=[support.review()])], runs=[run(number=2)])
        out = passed(approved, cfg=queued)
        got = [(e["decision"].get("action"), e["run"]) for e in out["record"]["pull_requests"]]
        self.assertEqual(got, [(None, "r_000002A"), ("enqueue", "r_000003A")])
        self.assertEqual(out["dispatch"][1], {"run": "r_000003A", "name": "sf %s#2 enqueue-merge pr-review sha256:aaaa r_000003A" % REPO})
        self.assertEqual((records.named(out["dispatch"][1]["name"])["intent"], records.named(out["dispatch"][1]["name"])["item"]["type"]),
                         ("enqueue-merge", "pull_request"))
        self.assertEqual(out["acts"], [])
        # Named with no queue App's account beside it, a landed enqueue or dequeue would be counted nowhere: nothing is sent.
        alone = config(workflows=dict(CONTROLLER["workflows"], queue="queue.yml"))
        self.assertEqual([(e["decision"].get("action"), e["run"]) for e in passed(approved, cfg=alone)["record"]["pull_requests"]],
                         [(None, "r_000002A"), ("enqueue", None)])
        before = passed(approved)
        self.assertEqual([(e["decision"].get("action"), e["run"]) for e in before["record"]["pull_requests"]],
                         [(None, "r_000002A"), ("enqueue", None)])
        self.assertEqual([a["action"] for a in before["acts"]], ["enqueue"])
        # Each act by its own Intent.
        accepted = reads(pulls=[pr(2, threads=[support.thread(ruling="accepted")])], runs=[run(number=2)])
        person = support.thread(kind="human", name="don-petry", severity=None)
        gated = reads(pulls=[pr(2, queue=True, reviews=[support.review()], threads=[person])], runs=[run(number=2)])
        for given, intent in ((accepted, "resolve-thread"), (gated, "dequeue-merge")):
            out = passed(given, cfg=queued)
            self.assertEqual([records.named(d["name"])["intent"] for d in out["dispatch"]], [intent], intent)
            self.assertEqual(out["acts"], [], intent)
        # An act the queue App does not make stays one no write serves.
        out = passed(reads(pulls=[], issues=[an_issue(7)]), cfg=queued)
        self.assertEqual(([a["action"] for a in out["acts"]], out["dispatch"]), (["accept"], []))

    def test_the_queue_workflows_runs_are_read_once_it_is_named(self):  # issue 381
        self.assertEqual(entry.run_files(CONTROLLER), ["run.yml", "approve.yml"])
        named = dict(CONTROLLER, workflows=dict(CONTROLLER["workflows"], queue="queue.yml"))
        self.assertEqual(entry.run_files(named), ["run.yml", "approve.yml"])
        named["accounts"] = dict(CONTROLLER["accounts"], queue={"id": 349593770, "type": "Bot", "login": "combsmith-sf-queue[bot]"})
        self.assertEqual(entry.run_files(named), ["run.yml", "approve.yml", "queue.yml"])

    def test_the_runs_to_dispatch_are_named_by_their_run_names(self):  # section 3.10
        out = passed(reads(pulls=[pr(1), pr(2)], runs=[run(number=2)]))
        self.assertEqual(out["dispatch"], [
            {"run": "r_000002A", "name": "sf %s#1 review-change pr-review sha256:aaaa r_000002A" % REPO},
            {"run": "r_000003A", "name": "sf %s#2 issue-approval pr-review sha256:aaaa r_000003A" % REPO}])
        for sent in out["dispatch"]:
            back = records.named(sent["name"])
            self.assertEqual(back["run"], sent["run"])
        self.assertEqual(records.named(out["dispatch"][1]["name"])["intent"], "issue-approval")

    def test_a_record_that_cannot_validate_is_refused_and_nothing_is_dispatched(self):
        with self.assertRaises(pass_.Refused):
            passed(mint=lambda prefix: "%s_bad" % prefix)
        with self.assertRaises(pass_.Refused):
            passed(reads(pulls=[pr(1), pr(2)]), mint=lambda prefix: "%s_000001A" % prefix)
        for facts_reads in ([{"date": "yesterday", "age": 0}], [{}], ["x"], [{"date": NOW, "age": 0, "by": "x"}]):
            undated = reads()
            undated["facts_reads"] = facts_reads
            with self.assertRaises(pass_.Refused, msg=facts_reads):
                passed(undated)
        # A list of items that could not be read is no empty list (Codex's read).
        for change in ({"pull_requests": None}, {"issues": "x"}):
            with self.assertRaises(pass_.Refused, msg=change):
                passed(dict(reads(), **change))
        # A pass told nothing it can read of what started it or when to wait is no pass.
        for broken in ({"read_gap_seconds": 0},
                       {"accounts": dict(CONTROLLER["accounts"], workflow_token={"id": None, "type": None}, relay=None)},
                       {"schema": "controller/2"}):
            with self.assertRaises(pass_.Refused, msg=broken):
                passed(cfg=config(**broken))
        # A waiting stamp after the pass's own now, or on no real date, is refused before any dispatch (issue 1805).
        for at in ("2026-10-11T12:00:01Z", "2026-09-31T00:00:00Z"):
            with self.assertRaises(pass_.Refused, msg=at):
                passed(dict(reads(), waiting_issues=[{"number": 7, "at": at}]), now="2026-10-11T12:00:00Z")
            with self.assertRaises(pass_.Refused, msg=at):     # after one stamped in time (Astra)
                passed(dict(reads(), waiting_issues=[{"number": 6, "at": "2026-10-11T12:00:00Z"}, {"number": 8, "at": at}]),
                       now="2026-10-11T12:00:00Z")
        self.assertEqual(passed(dict(reads(), waiting_issues=[{"number": 7, "at": "2026-10-11T12:00:00Z"}]),
                                now="2026-10-11T12:00:00Z")["record"]["reconciled"]["waiting_issues"][0]["at"],
                         "2026-10-11T12:00:00Z")

    def test_an_item_whose_facts_are_not_facts_is_left_out_and_raises_one_alert(self):  # issue 193, security pass
        # A path git allows and the schema does not, such as one ending in a newline, from anyone's pull request: the
        # item is left out, and every other item is decided as it would be without it.
        bad = pr(43, changed_paths=[support.changed("evil\n")])
        worse = pr(44)
        del worse["facts"]["checks"]
        out = passed(reads(pulls=[pr(42, reviews=[support.review()]), bad, worse], runs=[run()]))
        alone = passed(reads(pulls=[pr(42, reviews=[support.review()])], runs=[run()]))
        self.assertEqual(decisions(out), decisions(alone))
        self.assertEqual(out["left_out"], [dict(support.ITEM, number=43), dict(support.ITEM, number=44)])
        self.assertEqual((out["alerts"], alone["alerts"]), (["facts_unreadable"], []))
        self.assertEqual(passed(reads(pulls=[{"facts": None, "title": "x"}]))["left_out"], [None])
        self.assertEqual(passed(reads(pulls=[{"facts": {}}, "x"]))["left_out"], [None, None])
        # An item whose repo is no repo's name is recorded as no item, and the pass record is still one (issue 913).
        for repo in ("o/r x", "o/r\u200b", "\u00f6/r", "o/r/s", "o/", "/r"):
            odd = passed(reads(pulls=[{"facts": {"item": dict(support.ITEM, repo=repo)}, "title": "x"}]))
            self.assertEqual([e["item"] for e in odd["record"]["left_out"]], [None], repo)
            self.assertEqual(shared.errors(odd["record"], "pass"), [], repo)
        # A good copy and a bad copy of one item: neither is decided (Argon's read of the merged pass).
        copies = passed(reads(pulls=[pr(42), {"facts": {"item": dict(support.ITEM, number=42)}, "title": "x"}]))
        self.assertEqual((decisions(copies), copies["dispatch"]), ([], []))
        self.assertEqual(copies["left_out"], [dict(support.ITEM, number=42)] * 2)
        # An item listed twice is decided neither time: one pass never dispatches two Runs on one item (Muse's read).
        twice = passed(reads(pulls=[pr(42), pr(42), pr(7)], issues=[an_issue(7), an_issue(7)]))
        self.assertEqual([d["item"]["number"] for d in decisions(twice)], [7])
        self.assertEqual(len(twice["dispatch"]), 1)
        self.assertEqual(twice["left_out"], [dict(support.ITEM, number=42)] * 2 + [dict(test_issue.ITEM, number=7)] * 2)

    def test_a_pull_request_that_moved_while_read_is_deferred_once_with_no_alert(self):  # issue 658
        # Moved while it was read, and not in the last pass: deferred, no facts and no act, with no alert, and the record
        # keeps why. Moved again in the next pass, it is the alert; read clean after a move, it is decided.
        item = dict(support.ITEM, number=43)

        def left(code="pull_moved"):
            return {"facts": {"item": dict(item)}, "title": None, "unread": code}
        clean = earlier("2026-10-11T12:50:00Z")
        once = passed(reads(pulls=[pr(42), left()], runs=[run()]), previous=[clean])
        alone = passed(reads(pulls=[pr(42)], runs=[run()]), previous=[clean])
        self.assertEqual((decisions(once), once["dispatch"]), (decisions(alone), alone["dispatch"]))
        self.assertEqual(once["alerts"], [])
        self.assertEqual(once["record"]["left_out"], [{"item": item, "code": "pull_moved"}])
        self.assertEqual(shared.errors(once["record"], "pass"), [])
        moved = dict(once["record"], now="2026-10-11T12:55:00Z")
        twice = passed(reads(pulls=[pr(42), left()], runs=[run()]), previous=[clean, moved])
        self.assertEqual(twice["alerts"], ["facts_unreadable"])
        # What the last record left out for another reason, or another item it left out as moved, or one it could not
        # name, makes this move a first (the Claude review).
        for held in ([{"item": item, "code": "facts_unanswered"}], [{"item": dict(item, number=44), "code": "pull_moved"}],
                     [{"item": None, "code": "pull_moved"}]):
            last = dict(clean, now="2026-10-11T12:55:00Z", left_out=held)
            out = passed(reads(pulls=[pr(42), left()], runs=[run()]), previous=[clean, last])
            self.assertEqual(out["alerts"], [], held)
        settled = passed(reads(pulls=[pr(42), pr(43)], runs=[run()]), previous=[clean, moved])
        self.assertEqual(([d["item"]["number"] for d in decisions(settled)], settled["alerts"]), ([42, 43], []))
        # An issue that moved once is graced as a pull request is, and one that moved twice in a row is the alert
        # (decision 0229, issue 839). The move is the item's own: an issue and a pull request of one number are two.
        theirs = dict(test_issue.ITEM, number=43)
        older_than_left_out = {k: v for k, v in clean.items() if k != "left_out"}
        issue_moved = {"facts": {"item": dict(theirs)}, "title": None, "unread": "pull_moved"}
        first = passed(reads(pulls=[pr(42)], issues=[issue_moved], runs=[run()]), previous=[clean])
        self.assertEqual((first["alerts"], decisions(first), first["record"]["left_out"]),
                         ([], decisions(alone), [{"item": theirs, "code": "pull_moved", "spans": []}]))
        self.assertEqual(shared.errors(first["record"], "pass"), [])
        again = dict(first["record"], now="2026-10-11T12:55:00Z")
        second = passed(reads(pulls=[pr(42)], issues=[issue_moved], runs=[run()]), previous=[clean, again])
        self.assertEqual(second["alerts"], ["facts_unreadable"])
        for last, entries in ((moved, {"issues": [issue_moved]}), (again, {"pulls": [pr(42), left()]})):
            out = passed(reads(**dict({"pulls": [pr(42)], "runs": [run()]}, **entries)), previous=[clean, last])
            self.assertEqual(out["alerts"], [], entries)
        both = passed(reads(pulls=[pr(42), left()], issues=[issue_moved], runs=[run()]), previous=[clean, again])
        self.assertEqual(both["alerts"], ["facts_unreadable"])
        # So is an issue's move after a last record that cannot say it is a first.
        for previous in (None, (), [older_than_left_out], [dict(clean, now="2026-10-11T12:50:00")]):
            out = passed(reads(pulls=[pr(42)], issues=[issue_moved], runs=[run()]), previous=previous)
            self.assertEqual(out["alerts"], ["facts_unreadable"], previous)
        # Any other code on an issue is the alert at once, as on a pull request.
        out = passed(reads(pulls=[pr(42)], issues=[dict(issue_moved, unread="facts_unanswered")], runs=[run()]), previous=[clean])
        self.assertEqual(out["alerts"], ["facts_unreadable"])
        # Any other read left out is the alert at once: one GitHub did not answer, or facts that are not facts.
        for entry in (left("facts_unanswered"), {"facts": {"item": dict(item)}, "title": None}, left("anything")):
            out = passed(reads(pulls=[pr(42), entry], runs=[run()]), previous=[clean])
            self.assertEqual(out["alerts"], ["facts_unreadable"], entry)
        self.assertEqual(out["record"]["left_out"], [{"item": item, "code": "not_facts"}])
        # A last record that cannot be read, none at all, or one written before it kept what it left out, cannot say the
        # move is a first: it is the alert.
        older = dict(clean)
        del older["left_out"]
        for previous in (None, (), [older], [dict(clean, now="2026-10-11T12:50:00")]):
            out = passed(reads(pulls=[pr(42), left()], runs=[run()]), previous=previous)
            self.assertEqual(out["alerts"], ["facts_unreadable"], previous)
        # An item listed twice is so whatever its read says; an item that names none is kept as null.
        twin = passed(reads(pulls=[left(), left()], runs=[run()]), previous=[clean])
        self.assertEqual((twin["alerts"], [e["code"] for e in twin["record"]["left_out"]]),
                         (["facts_unreadable"], ["listed_twice"] * 2))
        nameless = passed(reads(pulls=[{"facts": {"item": {"number": 0}}, "unread": "pull_moved"}]), previous=[clean])
        self.assertEqual((nameless["alerts"], nameless["record"]["left_out"]),
                         (["facts_unreadable"], [{"item": None, "code": "pull_moved"}]))

    def test_the_pass_asks_the_kernel_through_its_entry_points_alone(self):  # issue 193, ruling 8, amended for 270
        # The entry, `__main__.py`, is the one place that reads the clock and the environment (Entry, below).
        for module in sorted(m for m in (ROOT / "controller").glob("*.py") if m.name != "__main__.py"):
            tree = ast.parse(module.read_text())
            kernel = {a.asname or a.name: node.module + "." + a.name for node in ast.walk(tree)
                      if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "kernel"
                      for a in node.names}
            self.assertLessEqual(set(kernel.values()), {"kernel.decide", "kernel.issue", "kernel.terms"}, module)
            self.assertFalse([a.name for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names
                              if a.name.split(".")[0] in ("kernel", "time", "random", "os", "subprocess", "socket",
                                                          "urllib", "http")], module)
            used = {(n.value.id, n.attr) for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                    and isinstance(n.value, ast.Name) and n.value.id in kernel}
            # Each Lifecycle's decide, the scope's reading of the unnamed Runs (issue 270), and how an issue stands for
            # the pull request the Factory opened for it (decision 0232).
            self.assertLessEqual({attr for name, attr in used if kernel[name] != "kernel.terms"},
                                 {"decide", "left_alone", "unnamed_scope", "stands"}, module)
            self.assertNotIn("now()", module.read_text(), module)
            self.assertNotIn("today()", module.read_text(), module)
        # Of the adapters, the pass imports only one that reaches nothing out (issue 2531).
        self.assertEqual({a.name for n in ast.walk(ast.parse((ROOT / "controller" / "pass_.py").read_text())) if isinstance(
            n, ast.ImportFrom) and (n.module or "").split(".")[0] == "adapters" for a in n.names}, {"keyword_spans"})

    def test_the_records_carry_how_long_a_deferral_on_facts_read_short_has_lasted(self):  # issue 1313
        # Each pass gives a pull request's facts the start and the count of passes of its deferral on facts read short:
        # carried from the last record while that pass deferred it so at the head read now, this pass counted, else this
        # pass's time and one. The Kernel reads them, and no clock; past its bounds it calls a person.
        head, other = "a" * 40, "b" * 40

        def entry(at=head, short=True):
            e = pr(complete=dict(support.facts()["complete"], checks=not short))
            e["head"] = at
            return e

        def facts_of(out):
            f = out["record"]["pull_requests"][0]["facts"]
            return f["deferred_since"], f["deferred_passes"]
        times = ["2026-10-11T13:%02d:00Z" % m for m in (0, 20, 40, 41)]
        chain, kept = [], []
        for at in times[:3]:
            out = passed(reads(pulls=[entry()]), now=at, previous=kept[-2:])
            self.assertEqual(shared.errors(out["record"], "pass"), [], at)
            kept.append(out["record"])
            chain.append((facts_of(out), decisions(out)[0]["reason"], decisions(out)[0]["attention"]))
        self.assertEqual(chain, [((times[0], 1), "facts_incomplete", "none"), ((times[0], 2), "facts_incomplete", "none"),
                                 ((times[0], 3), "facts_incomplete_lasting", "needs_you")])
        self.assertEqual(kept[-1]["pull_requests"][0]["read_head"], head)
        # The pass's schema refuses a head read that is no commit, and nothing else of the record (cubic).
        named = copy.deepcopy(kept[-1])
        named["pull_requests"][0]["read_head"] = "main"
        self.assertEqual(shared.errors(named, "pass"), ["$.pull_requests[0].read_head: does not match ^[0-9a-f]{40}$"])
        # A lasting deferral is carried on as one.
        self.assertEqual(facts_of(passed(reads(pulls=[entry()]), now=times[3], previous=kept[-2:])), (times[0], 4))
        # A new head, a last pass that did not defer it so, or a head not read, starts it again.
        self.assertEqual(facts_of(passed(reads(pulls=[entry(other)]), now=times[3], previous=kept[-2:])), (times[3], 1))
        whole = passed(reads(pulls=[entry(short=False)]), now=times[2], previous=kept[:2])["record"]
        self.assertEqual(facts_of(passed(reads(pulls=[entry()]), now=times[3], previous=[kept[1], whole])), (times[3], 1))
        unknown = entry()
        del unknown["head"]
        out = passed(reads(pulls=[unknown]), now=times[3], previous=kept[-2:])
        self.assertEqual((facts_of(out), "read_head" in out["record"]["pull_requests"][0]), ((times[3], 1), False))
        headless = copy.deepcopy(kept[-1])
        del headless["pull_requests"][0]["read_head"]
        for now_read in (entry(), unknown):
            self.assertEqual(facts_of(passed(reads(pulls=[now_read]), now=times[3], previous=[kept[1], headless])),
                             (times[3], 1))
        # A last pass that took a queued pull request out acted, and did not defer it (Kimi).
        acted = copy.deepcopy(kept[-1])
        acted["pull_requests"][0]["decision"].update(outcome="act", action="dequeue", attention="none",
                                                     reason="facts_incomplete", content_id=support.facts()["content_id"])
        self.assertEqual(facts_of(passed(reads(pulls=[entry()]), now=times[3], previous=[kept[1], acted])), (times[3], 1))
        # A last pass that deferred it on another reason did not defer it on facts read short.
        other_reason = copy.deepcopy(kept[-1])
        other_reason["pull_requests"][0]["decision"].update(reason="capacity", attention="none")
        self.assertEqual(facts_of(passed(reads(pulls=[entry()]), now=times[3], previous=[kept[1], other_reason])),
                         (times[3], 1))
        # A count the record gives with no start carries no start: the push then counts (the Claude review).
        startless = copy.deepcopy(kept[-1])
        del startless["pull_requests"][0]["facts"]["deferred_since"]
        self.assertEqual(facts_of(passed(reads(pulls=[entry()]), now=times[3], previous=[kept[1], startless])), (None, 4))
        # Another pull request's deferral is not this one's: another number, or the same number in another repo (Astra).
        for item in (dict(support.ITEM, number=43), dict(support.ITEM, repo=OTHER_REPO)):
            theirs = entry()
            theirs["facts"]["item"] = item
            self.assertEqual(facts_of(passed(reads(pulls=[theirs]), now=times[3], previous=kept[-2:])), (times[3], 1), item)
        # Only the last pass counts: one that did not read this pull request breaks the run (Astra).
        gone = passed(reads(pulls=[]), now=times[2], previous=kept[:2])["record"]
        self.assertEqual(facts_of(passed(reads(pulls=[entry()]), now=times[3], previous=[kept[1], gone])), (times[3], 1))
        # A last record that lists it twice says nothing of it (Muse).
        twice = copy.deepcopy(kept[-1])
        twice["pull_requests"].append(copy.deepcopy(twice["pull_requests"][0]))
        self.assertEqual(facts_of(passed(reads(pulls=[entry()]), now=times[3], previous=[kept[1], twice])), (times[3], 1))
        # A push after the last pass starts it again, at the same head too: a push away and back (Astra).
        pushed = entry()
        pushed["facts"]["last_push_at"] = "2026-10-11T13:40:30Z"
        self.assertEqual(facts_of(passed(reads(pulls=[pushed]), now=times[3], previous=kept[-2:])), (times[3], 1))
        pushed["facts"]["last_push_at"] = times[2]
        self.assertEqual(facts_of(passed(reads(pulls=[pushed]), now=times[3], previous=kept[-2:])), (times[0], 4))
        # A push time the port could not read is the read's own time, a fork's at every pass: it restarts nothing
        # (codex, cubic). Nor does one that is no moment.
        for at in ("2026-10-11T13:40:30Z", "2026-11-31T00:00:00Z"):
            pushed["facts"].update(last_push_at=at, read_at="2026-10-11T13:40:30Z")
            self.assertEqual(facts_of(passed(reads(pulls=[pushed]), now=times[3], previous=kept[-2:])), (times[0], 4), at)
        # An issue's entry keeps no head read (Astra).
        issued = an_issue(7)
        issued["head"] = head
        out = passed(reads(pulls=[entry()], issues=[issued]), now=times[3], previous=kept[-2:])
        self.assertEqual((shared.errors(out["record"], "pass"), "read_head" in out["record"]["issues"][0]), ([], False))
        # Records that cannot be read give no start, which the Kernel reads as the last push, and a count of one; the
        # next pass carries the null start on.
        blind = passed(reads(pulls=[entry()]), now=times[1], previous=None)["record"]
        self.assertEqual((blind["pull_requests"][0]["facts"]["deferred_since"], blind["pull_requests"][0]["facts"]["deferred_passes"]),
                         (None, 1))
        self.assertEqual(facts_of(passed(reads(pulls=[entry()]), now=times[2], previous=[blind])), (None, 2))
        # A count a record cannot give starts it again.
        old = copy.deepcopy(kept[-1])
        del old["pull_requests"][0]["facts"]["deferred_passes"]
        self.assertEqual(facts_of(passed(reads(pulls=[entry()]), now=times[3], previous=[kept[1], old])), (times[3], 1))

    def test_the_records_carry_how_long_an_issues_deferral_on_facts_read_short_has_lasted(self):  # issue 1313
        # An issue's entry carries them as a pull request's does. It has no head and no push, so only a last pass that
        # did not defer it so, or did not read it, starts the count again: not a close or a reopening (Astra).
        def short(number=7, whole=False, **over):
            return an_issue(number, complete=dict(test_issue.facts()["complete"], timeline=whole), **over)
        pull = dict(pr(complete=dict(support.facts()["complete"], checks=False)), head="a" * 40)

        def facts_of(out, kind="issues"):
            f = out["record"][kind][0]["facts"]
            return f["deferred_since"], f["deferred_passes"]
        times = ["2026-10-11T13:%02d:00Z" % m for m in (0, 20, 40, 41)]
        chain, kept = [], []
        # Each record holds a pull request beside the issue, read short too, and the issue is closed in the first (Astra).
        for at, state in zip(times[:3], ("closed", "open", "open")):
            out = passed(reads(pulls=[pull], issues=[short(state=state)]), now=at, previous=kept[-2:])
            self.assertEqual(shared.errors(out["record"], "pass"), [], at)
            kept.append(out["record"])
            mine = out["record"]["issues"][0]["decision"]
            chain.append((facts_of(out), mine["reason"], mine["attention"]))
        self.assertEqual(chain, [((times[0], 1), "facts_incomplete", "none"), ((times[0], 2), "facts_incomplete", "none"),
                                 ((times[0], 3), "facts_incomplete_lasting", "needs_you")])
        # A lasting deferral is carried on as one, beside a pull request's of its own.
        out = passed(reads(pulls=[pull], issues=[short()]), now=times[3], previous=kept[-2:])
        self.assertEqual((facts_of(out), facts_of(out, "pull_requests")), ((times[0], 4), (times[0], 4)))
        # A last pass that read it whole, or did not read it, starts it again.
        whole = passed(reads(pulls=[], issues=[short(whole=True)]), now=times[2], previous=kept[:2])["record"]
        self.assertEqual(facts_of(passed(reads(pulls=[], issues=[short()]), now=times[3], previous=[kept[1], whole])),
                         (times[3], 1))
        gone = passed(reads(pulls=[], issues=[]), now=times[2], previous=kept[:2])["record"]
        self.assertEqual(facts_of(passed(reads(pulls=[], issues=[short()]), now=times[3], previous=[kept[1], gone])),
                         (times[3], 1))
        # Another issue's deferral is not this one's, nor a pull request's of the same number.
        self.assertEqual(facts_of(passed(reads(pulls=[], issues=[short(8)]), now=times[3], previous=kept[-2:])),
                         (times[3], 1))
        theirs = passed(reads(pulls=[pr(7, complete=dict(support.facts()["complete"], checks=False))], issues=[]),
                        now=times[2], previous=kept[:2])["record"]
        self.assertEqual(facts_of(passed(reads(pulls=[], issues=[short()]), now=times[3], previous=[kept[1], theirs])),
                         (times[3], 1))
        # Records that cannot be read give no start, which the Kernel reads as the chain's, and a count of one.
        self.assertEqual(facts_of(passed(reads(pulls=[], issues=[short()]), now=times[1], previous=None)), (None, 1))

    def test_an_issue_the_budget_skips_keeps_its_deferral_and_reaches_its_bound(self):  # issue 1459
        def short(number=7, whole=False):
            return an_issue(number, complete=dict(test_issue.facts()["complete"], timeline=whole))
        skip = {"facts": {"item": short()["facts"]["item"]}, "title": None, "unread": "issue_budget"}

        def facts_of(out, kind="issues"):
            f = out["record"][kind][0]["facts"]
            return f["deferred_since"], f["deferred_passes"]

        def chain(steps, minutes):
            kept, seen = [], []
            for read, at in zip(steps, minutes):
                out = passed(reads(pulls=[], issues=[read]), now="2026-10-11T13:%02d:00Z" % at, previous=kept[-2:])
                self.assertEqual(shared.errors(out["record"], "pass"), [], at)
                kept.append(out["record"])
                if out["record"]["issues"]:
                    f, d = out["record"]["issues"][0]["facts"], out["record"]["issues"][0]["decision"]
                    seen.append((f["deferred_since"], f["deferred_passes"], d["reason"]))
                else:
                    held = out["record"]["left_out"][0]
                    seen.append((held.get("deferred_since"), held.get("deferred_passes"), held["code"]))
            return kept, seen
        start = "2026-10-11T13:00:00Z"
        # Two skips in a row between reads: a skip carries the count unchanged, and the clock runs through it.
        kept, seen = chain([short(), skip, skip, short(), skip, short()], (0, 10, 20, 30, 40, 50))
        self.assertEqual(seen, [(start, 1, "facts_incomplete"), (start, 1, "issue_budget"), (start, 1, "issue_budget"),
                                (start, 2, "facts_incomplete"), (start, 2, "issue_budget"),
                                (start, 3, "facts_incomplete_lasting")])
        # Three reads under thirty minutes are not past the clock's bound.
        self.assertEqual(chain([short(), skip, short(), skip, short()], (0, 5, 10, 15, 20))[1][-1],
                         (start, 3, "facts_incomplete"))
        # A read that does not defer ends it: the skip after it carries nothing, and the next short read starts at one.
        _, seen = chain([short(), skip, short(whole=True), skip, short()], (0, 10, 20, 30, 40))
        self.assertEqual(seen[3:], [(None, None, "issue_budget"), ("2026-10-11T13:40:00Z", 1, "facts_incomplete")])
        # An issue left out for another reason, or after a pass whose list was unread, starts again.
        unanswered = dict(skip, unread="facts_unanswered")
        unlisted = {"facts": {"item": None}, "title": None, "unread": "issue_list_unreadable"}
        for other in (unanswered, unlisted):
            _, seen = chain([short(), other, short()], (0, 10, 40))
            self.assertEqual(seen[2], ("2026-10-11T13:40:00Z", 1, "facts_incomplete"), other["unread"])
        self.assertEqual(chain([short(), unanswered], (0, 10))[1][1], (None, None, "facts_unanswered"))
        # A record that names the issue's skip with another code carries nothing, nor one that names it twice.
        moved, twice = copy.deepcopy(kept[1]), copy.deepcopy(kept[1])
        moved["left_out"][0]["code"] = "facts_unanswered"
        twice["left_out"].append(copy.deepcopy(twice["left_out"][0]))
        # Nor one that names it beside an entry that did not defer, nor a pull request's skip of the same number.
        beside = passed(reads(pulls=[], issues=[short(whole=True)]), now="2026-10-11T13:10:00Z", previous=[kept[0]])
        beside = copy.deepcopy(beside["record"])
        beside["left_out"].append(copy.deepcopy(kept[1]["left_out"][0]))
        theirs = copy.deepcopy(kept[1])
        theirs["left_out"][0]["item"] = dict(theirs["left_out"][0]["item"], type="pull_request")
        for last in (moved, twice, beside):
            out = passed(reads(pulls=[], issues=[short()]), now="2026-10-11T13:40:00Z", previous=[kept[0], last])
            self.assertEqual(facts_of(out), ("2026-10-11T13:40:00Z", 1), last["left_out"])
        pull_short = pr(7, complete=dict(support.facts()["complete"], checks=False))
        out = passed(reads(pulls=[dict(pull_short, head="a" * 40)], issues=[]), now="2026-10-11T13:40:00Z",
                     previous=[kept[0], theirs])
        self.assertEqual(facts_of(out, "pull_requests"), ("2026-10-11T13:40:00Z", 1))
        # A pull request left out carries neither, though it deferred on facts read short.
        pull = dict(pr(complete=dict(support.facts()["complete"], checks=False)), head="a" * 40)
        first = passed(reads(pulls=[pull], issues=[]), now=start)["record"]
        gone = {"facts": {"item": pull["facts"]["item"]}, "title": None, "unread": "pull_moved"}
        out = passed(reads(pulls=[gone], issues=[]), now="2026-10-11T13:10:00Z", previous=[first])
        self.assertEqual(out["record"]["left_out"], [{"item": pull["facts"]["item"], "code": "pull_moved"}])
        # A count that is no integer starts again.
        last = ({}, start, {pass_.key(skip["facts"]["item"]): [{"deferred_since": start, "deferred_passes": "2"}]})
        self.assertEqual(pass_.deferral(short(), last, True, "2026-10-11T13:40:00Z"),
                         {"deferred_since": "2026-10-11T13:40:00Z", "deferred_passes": 1})

    def test_an_unread_issue_carries_its_keyword_spans(self):  # issues 985 and 994
        item, seen = dict(test_issue.ITEM), {"seen_at": test_issue.at(50), "gone_at": None}
        unread = lambda code, of=item: {"facts": {"item": of}, "title": None, "unread": code}

        def left(read, previous, at=10):
            out = passed(reads(pulls=[], issues=read), now="2026-10-11T13:%02d:00Z" % at, previous=previous)
            self.assertEqual(shared.errors(out["record"], "pass"), [])
            return out["record"]
        first = left([an_issue(7, linked=[test_issue.pr(11), test_issue.pr(12, keyword=False)])], [], 0)
        for code in ("issue_budget", "pull_moved", "facts_unanswered"):
            # Three passes in a row leave the issue unread: each carries what the two records before it gave.
            kept = [first]
            for at in (10, 20, 30):
                kept.append(left([unread(code)], kept[-2:], at))
                self.assertEqual(kept[-1]["left_out"][0]["spans"], [{"number": 11, "keyword_spans": [seen]}], (code, at))
            self.assertEqual(keyword_spans.read(kept[-2:], item), ({11: [seen]}, True), code)
            # The records before unread, or a chain they break, carry nothing: an empty copy would say first sight.
            self.assertNotIn("spans", left([unread(code)], None)["left_out"][0], code)
            broken = dict(kept[1], left_out=[{"item": item, "code": "not_facts"}])
            self.assertNotIn("spans", left([unread(code)], [first, broken], 20)["left_out"][0], code)
            # With no record before, no pass saw a keyword: the copy is empty.
            self.assertEqual(left([unread(code)], [])["left_out"][0]["spans"], [], code)
            # A pull request left out so carries none, nor an entry that names no item.
            pull = passed(reads(pulls=[unread(code, dict(support.ITEM))], issues=[unread(code, None)]),
                          now="2026-10-11T13:10:00Z", previous=[first])
            self.assertEqual([sorted(e) for e in pull["record"]["left_out"]], [["code", "item"]] * 2, code)
        # Nor does an issue whose facts are no facts, or one listed twice.
        faults = left([dict(an_issue(7), facts=dict(an_issue(7)["facts"], state="x")), an_issue(8), an_issue(8)], [first])
        self.assertEqual([(e["code"], sorted(e)) for e in faults["left_out"]],
                         [("not_facts", ["code", "item"])] + [("listed_twice", ["code", "item"])] * 2)

    def test_carried_keyword_spans_are_bounded(self):  # issue 985
        # An entry carries at most 25 pull requests of 8 spans each, a record 10,000 spans: one past a bound, none.
        issue_ = lambda n: dict(test_issue.ITEM, number=n)
        span = lambda n: {"seen_at": test_issue.at(n % 60), "gone_at": test_issue.at(n % 60)}

        def before(sizes: dict) -> list:
            return [{"issues": [], "alerts": [], "left_out": [
                {"item": issue_(n), "code": "issue_budget",
                 "spans": [{"number": pull + 1, "keyword_spans": [span(i) for i in range(spans)]} for pull in range(pulls)]}
                for n, (pulls, spans) in sizes.items()]}]

        def carried(pulls, spans, room=10000):
            entry = pass_.left_entry(issue_(7), "issue_budget", ({}, None, {}), before({7: (pulls, spans)}), room)
            return sum(len(row["keyword_spans"]) for row in entry["spans"]) if "spans" in entry else None
        self.assertEqual((pass_.SPANS_PULLS, pass_.SPANS_EACH, pass_.SPANS_RECORD), (25, 8, 10000))
        self.assertEqual([carried(25, 8), carried(26, 1), carried(1, 9), carried(26, 8)], [200, None, None, None])
        self.assertEqual([carried(25, 8, 200), carried(25, 8, 199), carried(0, 0, 0)], [200, None, 0])
        # Counted in the record's order: the fifty-first entry of 200 spans is past it; an empty one after is not.
        sizes = {n: (25, 8) if n < 52 else (0, 0) for n in range(1, 53)}
        entries = pass_.left_entries([issue_(n) for n in sizes], ["issue_budget"] * 52, ({}, None, {}), before(sizes))
        self.assertEqual([n for n, e in zip(sizes, entries) if "spans" not in e], [51])
        self.assertEqual((sum(len(row["keyword_spans"]) for e in entries for row in e.get("spans", ())), entries[51]["spans"]),
                         (10000, []))
        self.assertEqual(pass_.left_entries([issue_(1)], ["issue_budget"], ({}, None, {}), None), [
            {"item": issue_(1), "code": "issue_budget"}])
        # The room counts what each entry wrote, not the most one may: sixty entries of one span all carry.
        small = {n: (1, 1) for n in range(1, 61)}
        self.assertEqual(sum("spans" in e for e in pass_.left_entries(
            [issue_(n) for n in small], ["issue_budget"] * 60, ({}, None, {}), before(small))), 60)
        # A pull request's two spans keep their order through a skip and a read back.
        two = pass_.left_entry(issue_(7), "issue_budget", ({}, None, {}), before({7: (1, 2)}), 10000)
        self.assertEqual(two["spans"], [{"number": 1, "keyword_spans": [span(0), span(1)]}])
        self.assertEqual(keyword_spans.read([{"issues": [], "alerts": [], "left_out": [two]}], issue_(7)),
                         ({1: [span(0), span(1)]}, True))
        # A record at the bound is held to its schema.
        record = dict(json.loads((ROOT / "examples" / "pass.json").read_text()), left_out=entries)
        self.assertEqual(shared.errors(record, "pass"), [])
        row = entries[0]["spans"][0]
        refused = lambda spans: bool(shared.errors(dict(record, left_out=[dict(entries[0], spans=spans)]), "pass"))
        self.assertEqual([refused([row] * 25), refused([row] * 26), refused([dict(row, keyword_spans=[span(1)] * 9)]),
                          refused([dict(row, keyword=True)]), refused([dict(row, keyword_spans=[])]),
                          refused([{"number": 1}]), refused([{"keyword_spans": [span(1)]}]),
                          refused([dict(row, keyword_spans=[{"seen_at": test_issue.at(1)}])]),
                          refused([dict(row, keyword_spans=[{"gone_at": test_issue.at(1)}])]),
                          refused([dict(row, keyword_spans=[dict(span(1), seen_by="x")])])],
                         [False, True, True, True, True, True, True, True, True, True])
        # Written as a pass writes it, every time and number its own, such a record stays far under what a pass reads
        # of one (`adapters/passes.py`), raw and zipped as the upload zips it (deflate, level 6).
        rand = random.Random(985)
        when = lambda: (datetime.datetime(2026, 1, 1) + datetime.timedelta(seconds=rand.randrange(10 ** 8))).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        own = [dict(e, spans=[{"number": rand.randrange(10 ** 6, 10 ** 7), "keyword_spans": [
            {"seen_at": when(), "gone_at": when()} for _ in row["keyword_spans"]]} for row in e["spans"]])
               if "spans" in e else e for e in entries]
        written = (json.dumps(dict(record, left_out=own), indent=2, sort_keys=True) + "\n").encode()
        self.assertLess(len(written) * 2, passes.HELD)
        self.assertLess(len(zlib.compress(written, 6)) * 4, github.PASSED)


class Context(unittest.TestCase):
    def test_a_pause_on_the_org_or_the_repo_is_a_pause_and_any_other_value_is_unreadable(self):  # L-58
        def paused(org, repo=None, repos=None):
            pause = {"org": org, "repos": {REPO: repo} if repos is None else repos}
            return passed(reads(pause=pause))["record"]["context"]["paused"]
        self.assertIs(paused(None), False)
        self.assertIs(paused("false", "false"), False)
        self.assertIs(paused("true"), True)
        self.assertIs(paused(None, "true"), True)
        self.assertIs(paused("TRUE", "true"), True)       # a Pause that can be read is a Pause
        for value in ("True", "TRUE", "1", "yes", " true", "true ", "", True, False, 1, "False"):
            self.assertIsNone(paused(value), value)
            self.assertIsNone(paused(None, value), value)
        self.assertIsNone(paused(None, repos={}))         # the item's repo was not read
        # A repo read is a scope whether or not an item of it is decided: a paused repo with nothing open pauses the
        # pass, and so does one that cannot be read (Argon's read of the merged pass).
        for repos, want in (({REPO: "true"}, True), ({REPO: "maybe"}, None), ({REPO: None, OTHER_REPO: "true"}, True)):
            out = passed(reads(pulls=[], pause={"org": None, "repos": repos}))
            self.assertIs(out["record"]["context"]["paused"], want, repos)
        elsewhere = {"facts": support.facts(item=dict(support.ITEM, repo=OTHER_REPO, number=1)), "title": "x"}
        held = passed(reads(pulls=[elsewhere], pause={"org": None, "repos": {REPO: "true", OTHER_REPO: None}}))
        self.assertEqual((held["dispatch"], decisions(held)[0]["reason"]), ([], "paused"))
        self.assertIsNone(passed(reads(pause={"repos": {REPO: None}}))["record"]["context"]["paused"])
        self.assertIsNone(passed(reads(pause={}))["record"]["context"]["paused"])

    def test_the_count_of_active_runs_and_the_unidentified_are_read_from_the_records(self):  # decision 0036
        out = passed(reads(runs=[run("r_00000A", number=7, status="in_progress"),
                                 run("r_00000B", number=8, status="queued"), run("r_00000C")],
                           unidentified=["39086879694"]))
        context = out["record"]["context"]
        self.assertEqual((context["active_runs"], context["unidentified_runs"]), (2, [unnamed("39086879694")]))
        self.assertEqual(decisions(out)[0]["reason"], "run_unidentified")
        # A whole list past the thousand runs GitHub serves in one slice is counted as any other (issue 1737).
        many = [run("r_%07dA" % n, number=9) for n in range(1001)] + [run("r_00000B", number=8, status="queued")]
        self.assertEqual(passed(reads(pulls=[], runs=many))["record"]["context"]["active_runs"], 1)
        # Past the window a completed one defers nothing, and is one alert in the view, by its run id; past
        # max_unnamed_runs of them every Run defers, the scope raises runs_unnamed, and no successor starts (issue 270).
        old = [unnamed(str(i), created="2026-10-11T12:00:00Z", status="completed") for i in (1, 2)]
        one = passed(reads(runs=[], unidentified=old[:1]))
        self.assertEqual((decisions(one)[0]["outcome"], one["view"]["meta"]["alerts"], one["alerts"]),
                         ("admit", [{"alert": "run_unnamed", "run": "1"}], []))
        two = passed(reads(runs=[], unidentified=old))
        self.assertEqual((decisions(two)[0]["reason"], two["alerts"], len(two["view"]["meta"]["alerts"])),
                         ("runs_unnamed", ["runs_unnamed"], 2))
        # The bound holds the whole scope, so it is raised with no item to defer as well.
        self.assertEqual(passed(reads(pulls=[], runs=[], unidentified=old))["alerts"], ["runs_unnamed"])
        self.assertEqual(passed()["view"]["meta"]["alerts"], [])
        # An enqueue goes ahead past the bound, as it does beside a Run inside the window, and starts no successor.
        bound = passed(reads(pulls=[pr(reviews=[support.review()])], runs=[run()], unidentified=old))
        self.assertEqual(([d.get("action") for d in bound["acts"]], bound["successor"]), (["enqueue"], False))

    def test_a_list_of_runs_read_short_or_not_at_all_admits_nothing(self):  # L-53
        short = passed(reads(complete=False))
        self.assertEqual((short["record"]["context"]["active_runs"], decisions(short)[0]["outcome"]), (None, "defer"))
        self.assertIs(short["record"]["pull_requests"][0]["facts"]["complete"]["runs"], False)
        gone = passed(reads(records_=False))
        context = gone["record"]["context"]
        self.assertEqual((context["active_runs"], context["unidentified_runs"], gone["record"]["runs"]), (None, None, []))
        self.assertEqual(decisions(gone)[0]["outcome"], "defer")
        self.assertEqual([r["read"] for r in gone["record"]["reads"]], ["facts"])
        unread = reads()
        unread["pull_requests"][0]["facts"]["complete"]["runs"] = False
        self.assertEqual(decisions(passed(unread))[0]["outcome"], "defer")
        # A list that holds what is not a run record, an id that is not GitHub's or a read with no date is not a list,
        # nor is one with no read of the list itself: an outcome read alone is not one (#285).
        for change in ({"runs": [{}]}, {"runs": [dict(run(), status="done")]}, {"unidentified": ["39086879694"]},
                       {"unidentified": [unnamed("abc")]}, {"unidentified": [unnamed("")]},
                       {"unidentified": [dict(unnamed("7"), status="done")]},
                       {"unidentified": [dict(unnamed("7"), created_at="soon")]},
                       {"unidentified": [dict(unnamed("7"), more=1)]}, {"unidentified": [39086879694]},
                       {"unidentified": [dict(unnamed("7"), run=["7"])]}, {"unidentified": [dict(unnamed("7"), run=7)]},
                       {"reads": [{"read": "runs", "date": "yesterday", "age": 0}]},
                       {"reads": [{"read": "runs", "date": NOW, "age": -1}]}, {"reads": [{"read": "facts", "date": NOW, "age": 0}]},
                       {"reads": [{"read": "runs", "date": NOW, "age": True}]},
                       {"reads": [{"read": "runs", "date": NOW, "age": 0}, {"read": "facts", "date": NOW, "age": 0}]},
                       {"reads": [{"read": "outcome", "date": NOW, "age": 0}]}, {"reads": []}):
            odd = reads()
            odd["records"].update(change)
            out = passed(odd)
            self.assertEqual((out["record"]["runs"], out["record"]["context"]["unidentified_runs"]), ([], None), change)
            self.assertEqual(decisions(out)[0]["outcome"], "defer", change)

    def test_a_capacity_fault_defers_model_runs_for_its_window(self):  # section 3.10
        fault = run("r_00000F", number=9, conclusion="failure", outcome="capacity", at="2026-10-11T10:00:00Z")
        out = passed(reads(runs=[fault]))
        self.assertEqual(out["record"]["context"]["model_deferred_until"], "2026-10-11T15:00:00Z")
        self.assertEqual((decisions(out)[0]["reason"], out["alerts"]), ("capacity", ["capacity"]))
        self.assertEqual(out["view"]["health"]["faults"], [{"run": "r_00000F", "item": dict(support.ITEM, number=9),
                                                            "outcome": "capacity", "at": "2026-10-11T10:00:00Z"}])
        older = dict(fault, run="r_00000E", started_at="2026-10-11T08:30:00Z")
        newest = passed(reads(runs=[fault, older]))["record"]["context"]["model_deferred_until"]
        self.assertEqual(newest, "2026-10-11T15:00:00Z")
        later = passed(reads(runs=[fault]), now="2026-10-11T15:00:00Z")
        self.assertIsNone(later["record"]["context"]["model_deferred_until"])
        self.assertEqual(len(later["view"]["health"]["faults"]), 1)
        self.assertEqual(passed(reads(runs=[fault]), now="2026-10-11T15:00:01Z")["view"]["health"]["faults"], [])
        # A fault said to start after the pass defers nothing (Argon's read of the merged pass).
        ahead = passed(reads(runs=[dict(fault, started_at="2026-10-11T13:00:01Z")]))
        self.assertEqual((ahead["record"]["context"]["model_deferred_until"], ahead["alerts"]), (None, []))
        other = passed(reads(runs=[dict(fault, outcome="item")]))
        self.assertIsNone(other["record"]["context"]["model_deferred_until"])

    def test_a_github_limit_defers_a_pushing_roles_runs_in_its_installation_until_its_reset(self):  # decision 1269
        rule = CONTROLLER["github_capacity"]
        def epoch(at: str) -> int:
            return int((shared.moment(at) - shared.moment("1970-01-01T00:00:00Z")).total_seconds())
        def limited(reset="none", ended="2026-10-11T12:59:30Z", **over) -> dict:
            r = dict(run("r_00000G", conclusion="failure", outcome="github_capacity", at="2026-10-11T12:40:00Z"),
                     ended_at=ended, **over)
            return r if reset == "none" else dict(r, github_reset=reset)
        def until(*runs_, now=NOW):
            return pass_.github_deferred(list(runs_), now, rule)
        least, most = "2026-10-11T13:00:30Z", "2026-10-11T13:59:30Z"
        self.assertEqual((rule["least_seconds"], rule["most_seconds"]), (60, 3600))
        # GitHub's reset, held between the least and the most wait after the Run ended: past the cap it is the cap, in
        # the past the least wait, and a value that is no whole number, or none, the cap.
        self.assertEqual(until(limited(epoch("2026-10-11T13:30:00Z"))),
                         [{"role": "pr-review", "owner": "combsmith", "until": "2026-10-11T13:30:00Z"}])
        for reset, want in ((epoch("2026-10-11T15:00:00Z"), most), (10 ** 30, most), (epoch(least) + 1, "2026-10-11T13:00:31Z"),
                            (epoch("2026-10-11T12:00:00Z"), least), (-1, least), ("1760190000", most), (True, most),
                            (1760190000.5, most), (None, most), ("none", most)):
            self.assertEqual([w["until"] for w in until(limited(reset))], [want], reset)
        # The Run's start stands in for an end GitHub gave none of, and the pass's now for one said to be after it, and
        # at the end itself the wait holds; once it is past, nothing waits. The latest of a scope's waits holds in either
        # order, each Role and owner apart, an owner in any case; no other outcome waits.
        self.assertEqual([w["until"] for w in until(limited(ended=None))], ["2026-10-11T13:40:00Z"])
        self.assertEqual(until(limited(), now=most), [])
        self.assertEqual([w["until"] for w in until(limited(ended="2026-10-11T13:00:01Z"))], ["2026-10-11T14:00:00Z"])
        self.assertEqual([w["until"] for w in until(limited(epoch("2026-10-11T13:15:00Z"), ended=NOW))],
                         ["2026-10-11T13:15:00Z"])
        early, late = limited(epoch("2026-10-11T13:10:00Z")), limited(epoch("2026-10-11T13:50:00Z"))
        for order in ((early, late), (late, early)):
            self.assertEqual([w["until"] for w in until(*order)], ["2026-10-11T13:50:00Z"])
        elsewhere = dict(limited(), item=dict(support.ITEM, repo="combsmith-labs/x"))
        other = dict(early, role="dev-lead")
        upper = dict(early, item=dict(support.ITEM, repo="CombSmith/x"))
        self.assertEqual(until(early, limited(), elsewhere, other, upper),
                         [{"role": "dev-lead", "owner": "combsmith", "until": "2026-10-11T13:10:00Z"},
                          {"role": "pr-review", "owner": "combsmith", "until": most},
                          {"role": "pr-review", "owner": "combsmith-labs", "until": most}])
        self.assertEqual(until(dict(limited(), outcome="capacity"), dict(limited(), status="in_progress")), [])
        # The configuration's own waits are read, and a most below the least is the least.
        for policy, past, none in (({"least_seconds": 300, "most_seconds": 900}, "13:04:30", "13:14:30"),
                                   ({"least_seconds": 3600, "most_seconds": 1}, "13:59:30", "13:59:30")):
            got = [pass_.github_deferred([limited(reset)], NOW, policy)[0]["until"] for reset in (-1, None)]
            self.assertEqual(got, ["2026-10-11T%sZ" % past, "2026-10-11T%sZ" % none], policy)
        # The pass gives the Kernel the waits, the reset among them, and never the model's deferral, so a Role that
        # pushes waits alone; it is no attempt, raises no alert, and Runs of it on two items pause nothing.
        cfg = config()
        cfg["kernel"]["pushers"] = ["pr-review"]
        unended = {k: v for k, v in limited().items() if k != "ended_at"}
        for r, want in ((limited(), most), (unended, "2026-10-11T13:40:00Z"),
                        (limited(epoch("2026-10-11T13:05:00Z")), "2026-10-11T13:05:00Z")):
            out = passed(reads(runs=[r]), cfg=cfg)
            context = out["record"]["context"]
            self.assertEqual((context["github_deferred"], context["model_deferred_until"]),
                             ([{"role": "pr-review", "owner": "combsmith", "until": want}], None))
            self.assertEqual((decisions(out)[0]["reason"], out["alerts"]), ("github_capacity", []))
        many = [dict(limited(), run="r_0000G%d" % i, item=dict(support.ITEM, number=7 + i % 2)) for i in range(3)]
        out = passed(reads(runs=many))
        self.assertEqual((out["record"]["context"]["model_deferred_until"], out["alerts"],
                          out["view"]["health"]["pause"]["state"]), (None, [], "none"))
        self.assertEqual(decisions(passed(reads(runs=[limited()])))[0]["outcome"], "admit")
        short = passed(reads(runs=[limited()], complete=False), cfg=cfg)["record"]["context"]
        self.assertEqual((short["github_deferred"], short["active_runs"]), (None, None))
        empty = passed(reads(runs=[]), cfg=cfg)
        self.assertEqual((empty["record"]["context"]["github_deferred"], decisions(empty)[0]["outcome"]), ([], "admit"))

    def test_runs_that_never_ran_pause_admission_and_are_named_as_themselves(self):  # decision 0116
        # A Run GitHub started no job of writes no outcome, so one cause doing it to every dispatch would run each open
        # item to a Hold naming nothing. It counts toward the automatic pause, by the same rule, under its own name.
        def never(*numbers, at="2026-10-11T12:30:00Z", word="skipped"):
            return [dict(run("r_0000%02d" % i, number=n, conclusion="cancelled", at=at), never_ran=word)
                    for i, n in enumerate(numbers)]
        out = passed(reads(runs=never(7, 8, 7)))
        self.assertEqual(out["record"]["context"]["model_deferred_until"], "2026-10-11T13:30:00Z")
        self.assertEqual(decisions(out)[0]["outcome"], "defer")
        self.assertEqual(out["alerts"], ["runs_never_started"])
        self.assertEqual(out["view"]["health"]["pause"], {"state": "paused", "by": ["runs_never_started"]})
        # Each Run behind it is shown by GitHub's word, since a shim's `if:` and a broken Release have different remedies.
        shown = passed(reads(runs=never(7, 8, 9, word="startup_failure")))["view"]["health"]["faults"]
        self.assertEqual({(f["item"]["number"], f["outcome"]) for f in shown},
                         {(7, "startup_failure"), (8, "startup_failure"), (9, "startup_failure")})
        # The pause lapses within the hour, but the cause is still named, until a Run succeeds: a lasting cause runs each
        # item to a Hold that dispatches nothing more, and the name must not lapse before the person reads it.
        aged = never(7, 8, 9, at="2026-10-11T09:00:00Z")
        out = passed(reads(runs=aged))
        self.assertIsNone(out["record"]["context"]["model_deferred_until"])
        self.assertEqual(out["alerts"], ["runs_never_started"])
        self.assertEqual(out["view"]["health"]["pause"], {"state": "none", "by": []})
        cleared = aged + [run("r_SUCCES", number=9, at="2026-10-11T10:00:00Z")]
        self.assertEqual(passed(reads(runs=cleared))["alerts"], [])
        # A Run said to start after the pass counts for neither side, as the pause reads it.
        ahead = "2026-10-11T13:00:01Z"
        self.assertEqual(passed(reads(runs=aged + [run("r_SUCCES", number=9, at=ahead)]))["alerts"], ["runs_never_started"])
        self.assertEqual(passed(reads(runs=never(7, 8, 9, at=ahead)))["alerts"], [])
        # In the second of the pass it counts, as the pause reads it; and a time that is no moment counts for neither.
        self.assertEqual(passed(reads(runs=aged + [run("r_SUCCES", number=9, at="2026-10-11T13:00:00Z")]))["alerts"], [])
        impossible = never(7, 8, at="2026-10-11T09:00:00Z") + [dict(never(9)[0], run="r_NOTIME", started_at="2026-02-31T00:00:00Z")]
        self.assertEqual(passed(reads(runs=impossible))["alerts"], [])
        # In any order, since GitHub lists the newest first.
        self.assertEqual(passed(reads(runs=cleared[::-1]))["alerts"], [])
        self.assertEqual(passed(reads(runs=[cleared[-1]] + never(7, 8, 9, at="2026-10-11T11:00:00Z")))["alerts"],
                         ["runs_never_started"])
        self.assertEqual(passed(reads(runs=never(7, 8, at="2026-10-11T09:00:00Z")))["alerts"], [])
        self.assertEqual(passed(reads(runs=never(7, 7, 7, at="2026-10-11T09:00:00Z")))["alerts"], [])
        # A list not read whole names nothing from what it read.
        self.assertNotIn("runs_never_started", passed(reads(runs=aged, complete=False))["alerts"])
        # A word beside an outcome is the outcome's: an earlier attempt's `item` pauses nothing, and an `environment` is
        # named as one.
        items = [dict(r, outcome="item") for r in never(7, 8, 9)]
        self.assertIsNone(passed(reads(runs=items))["record"]["context"]["model_deferred_until"])
        self.assertEqual(passed(reads(runs=items))["alerts"], [])
        self.assertEqual(passed(reads(runs=items))["view"]["health"]["faults"], [])
        outage = [dict(r, outcome="environment") for r in never(7, 8, 9)]
        self.assertEqual(passed(reads(runs=outage))["alerts"], ["environment"])
        self.assertEqual({f["outcome"] for f in passed(reads(runs=outage))["view"]["health"]["faults"]}, {"environment"})
        # An outage a success ended is not named beside a streak after it.
        ended = [run("r_FAULT1", number=9, conclusion="failure", outcome="environment", at="2026-10-11T12:30:00Z"),
                 run("r_SUCCES", number=9, at="2026-10-11T12:31:00Z")] + never(7, 8, 9, at="2026-10-11T12:40:00Z")
        self.assertEqual(passed(reads(runs=ended))["alerts"], ["runs_never_started"])
        # By the same rule: too few, one item's alone, or a success after them holds nothing.
        for runs in (never(7, 8), never(7, 7, 7), never(7, 8, 9) + [run("r_SUCCES", number=9, at="2026-10-11T12:31:00Z")]):
            self.assertIsNone(passed(reads(runs=runs))["record"]["context"]["model_deferred_until"], runs)
            self.assertNotIn("runs_never_started", passed(reads(runs=runs))["alerts"], runs)
        # A person's cancel, or a concurrency group's, reads the same conclusion with no flag, and trips nothing.
        cancels = [run("r_0000%02d" % i, number=n, conclusion="cancelled", at="2026-10-11T12:30:00Z")
                   for i, n in enumerate((7, 8, 9, 10))]
        self.assertEqual(passed(reads(runs=cancels))["alerts"], [])
        self.assertIsNone(passed(reads(runs=cancels))["record"]["context"]["model_deferred_until"])
        # With an outage in the streak, each is named; alone, an outage stays `environment`.
        fault = run("r_FAULT0", number=9, conclusion="failure", outcome="environment", at="2026-10-11T12:30:00Z")
        both = passed(reads(runs=never(7, 8) + [fault]))
        self.assertEqual(both["alerts"], ["environment", "runs_never_started"])
        self.assertEqual(both["view"]["health"]["pause"]["by"], ["environment", "runs_never_started"])
        # It stops no act, so that only a person's Pause keeps a merge from being stopped.
        queued = pr(42, queue=True, reviews=[support.review()], author="donpetry-bot")
        self.assertEqual([d.get("action") for d in passed(reads(pulls=[queued], runs=[run()] + never(7, 8, 9)))["acts"]],
                         ["dequeue"])

    def test_an_automatic_pause_needs_agreeing_faults_from_runs_on_different_items_in_a_recent_window(self):  # L-59
        def faults(*numbers, outcome="environment", at="2026-10-11T12:30:00Z"):
            return [run("r_0000%02d" % i, number=n, conclusion="failure", outcome=outcome, at=at)
                    for i, n in enumerate(numbers)]

        def held(runs) -> bool:
            return "environment" in passed(reads(runs=runs))["alerts"]
        out = passed(reads(runs=faults(7, 8, 7)))
        context = out["record"]["context"]
        self.assertEqual((context["paused"], context["model_deferred_until"]), (False, "2026-10-11T13:30:00Z"))
        self.assertEqual(decisions(out)[0]["outcome"], "defer")
        self.assertEqual(out["view"]["health"]["pause"], {"state": "paused", "by": ["environment"]})
        self.assertEqual(out["alerts"], ["environment"])            # one cause, though it defers as capacity does
        for runs in (faults(7, 7, 7), faults(7, 8), faults(7, 8, 9, outcome="capacity"),
                     faults(7, 8, 9, at="2026-10-11T11:59:59Z"), faults(7, 8, 9, at="2026-10-11T13:00:01Z"),
                     faults(7, 8, 9) + [run("r_SUCCES", number=9, at="2026-10-11T12:31:00Z")],
                     [run("r_SUCCES", number=9, at="2026-10-11T12:31:00Z")] + faults(7, 8, 9),
                     faults(7, 8, 9, outcome="item")):
            self.assertFalse(held(runs), runs)
        # A success before the streak ends nothing. A streak an hour old has ended, as its hold has; a second younger
        # still holds.
        streak = [run("r_SUCCES", number=9, at="2026-10-11T12:00:00Z")] + faults(7, 8, 9, at="2026-10-11T12:00:01Z")
        self.assertTrue(held(streak))
        self.assertFalse(held(faults(7, 8, 9, at="2026-10-11T12:00:00Z")))
        # It stops no act: a dequeue goes ahead, so that only a person's Pause keeps a merge from being stopped.
        queued = pr(42, queue=True, reviews=[support.review()], author="donpetry-bot")
        out = passed(reads(pulls=[queued], runs=[run()] + faults(7, 8, 9)))
        self.assertEqual([d.get("action") for d in out["acts"]], ["dequeue"])
        both = passed(reads(runs=faults(7, 8, 9), pause={"org": "maybe", "repos": {REPO: None}}))
        self.assertEqual(both["view"]["health"]["pause"], {"state": "paused", "by": ["org", "environment"]})
        self.assertEqual(both["alerts"], ["environment", "pause_unreadable"])
        both = passed(reads(runs=faults(7, 8, 9) + [run("r_00000F", number=9, conclusion="failure", outcome="capacity")]))
        self.assertEqual(both["alerts"], ["capacity", "environment"])


class Chain(unittest.TestCase):
    def test_passes_since_restarts_only_after_a_gap_of_the_second_reading(self):  # decision 0043
        def since(*records, previous=True):
            return passed(previous=list(records) if previous else None)["record"]["context"]["passes_since"]
        self.assertEqual(since(earlier("2026-10-11T07:00:00Z", "2026-10-10T00:00:00Z")), "2026-10-10T00:00:00Z")
        self.assertEqual(since(earlier("2026-10-11T06:59:59Z", "2026-10-10T00:00:00Z")), NOW)
        self.assertEqual(since(), NOW)
        self.assertIsNone(since(previous=False))
        # A gap further back: the chain begins with the pass after it.
        chain = [earlier("2026-10-10T20:00:00Z", "2026-10-10T00:00:00Z"), earlier("2026-10-11T02:00:01Z"),
                 earlier("2026-10-11T08:00:00Z")]
        self.assertEqual(since(*chain), "2026-10-11T02:00:01Z")
        self.assertEqual(since(*reversed(chain)), "2026-10-11T02:00:01Z")
        unread = earlier("2026-10-11T08:00:00Z")
        unread["context"]["passes_since"] = None
        self.assertIsNone(since(unread))
        self.assertIsNone(since(earlier("2026-10-11T14:00:00Z")))
        self.assertIsNone(since(earlier("2026-10-11T12:00:00Z"), earlier("2026-10-11T14:00:00Z")))
        self.assertIsNone(since(earlier("2026-10-11T12:00:00Z"), earlier(NOW)))
        # A record that is not a pass record makes the records unreadable.
        broken = earlier("2026-10-11T08:00:00Z")
        del broken["context"]
        self.assertIsNone(since(broken))

    def test_the_first_pass_after_six_hours_with_none_raises_the_not_run_alert_and_the_next_clears_it(self):  # 0043
        before = earlier("2026-10-11T06:59:59Z")
        first = passed(previous=[before])
        self.assertEqual((first["alerts"], first["cleared"]), (["not_run"], []))
        self.assertEqual(first["view"]["health"]["previous_pass_at"], "2026-10-11T06:59:59Z")
        after = dict(copy.deepcopy(first["record"]), now=NOW)
        nxt = passed(previous=[before, after], now="2026-10-11T13:03:00Z")
        self.assertEqual((nxt["alerts"], nxt["cleared"]), ([], ["not_run"]))
        self.assertEqual(passed(previous=[after, before], now="2026-10-11T13:03:00Z")["cleared"], ["not_run"])
        again = passed(previous=[before, after], now="2026-10-11T19:00:01Z")
        self.assertEqual((again["alerts"], again["cleared"]), (["not_run"], []))
        for previous in ([earlier("2026-10-11T07:00:00Z")], []):
            out = passed(previous=previous)
            self.assertEqual((out["alerts"], out["cleared"]), ([], []))
        far = [earlier("2026-10-10T00:00:00Z"), earlier("2026-10-11T12:00:00Z"), earlier("2026-10-11T12:57:00Z")]
        self.assertEqual(passed(previous=far)["cleared"], [])

    def test_a_pass_its_own_token_started_reads_no_sooner_than_it_can_read_the_run_as_ended(self):  # decision 0115
        cfg = config()
        token = CONTROLLER["accounts"]["workflow_token"]
        started = {"event": "workflow_dispatch", "attempt": 1, "actor": {"id": token["id"], "type": token["type"]}}
        last = earlier("2026-10-11T12:59:30Z", read_at=["2026-10-11T12:59:00Z"])
        # At least the wait, none on a pass with no earlier record, and the gap where it is longer.
        self.assertEqual(pass_.wait_before_reading([], NOW, cfg, started), pass_.SUCCESSOR_WAIT)
        self.assertEqual(pass_.wait_before_reading([last], "2026-10-11T13:10:00Z", cfg, started), pass_.SUCCESSOR_WAIT)
        self.assertEqual(pass_.wait_before_reading([last], NOW, cfg, started), 120)
        self.assertEqual(pass_.wait_before_reading(None, NOW, cfg, started), 180)
        # Anything else started it, or what did cannot be read: no such wait.
        for other in (None, {"event": "schedule", "attempt": 1, "actor": None}, dict(started, attempt=2), dict(started, event="schedule"),
                      dict(started, actor={"id": 1, "type": "User"})):
            self.assertEqual(pass_.wait_before_reading([], NOW, cfg, other), 0, other)

    def test_a_pass_reads_no_sooner_than_three_minutes_after_the_last_pass_began_to_read(self):  # decision 0043, issue 1750
        cfg = config()
        last = earlier("2026-10-11T12:59:30Z", read_at=["2026-10-11T12:59:10Z", "2026-10-11T12:59:00Z"])
        self.assertEqual(pass_.wait_before_reading([last], NOW, cfg), 120)
        self.assertEqual(pass_.wait_before_reading([earlier("2026-10-11T12:00:00Z"), last], NOW, cfg), 120)
        self.assertEqual(pass_.wait_before_reading([last, earlier("2026-10-11T12:00:00Z")], NOW, cfg), 120)
        self.assertEqual(pass_.wait_before_reading([last], "2026-10-11T13:02:00Z", cfg), 0)
        self.assertEqual(pass_.wait_before_reading([last], "2026-10-11T13:01:59Z", cfg), 1)
        self.assertEqual(pass_.wait_before_reading([last], "2026-10-11T13:10:00Z", cfg), 0)
        self.assertEqual(pass_.wait_before_reading(None, NOW, cfg), 180)
        self.assertEqual(pass_.wait_before_reading([], NOW, cfg), 0)
        unread = copy.deepcopy(last)
        unread["now"] = "2026-02-30T12:00:00Z"
        self.assertEqual(pass_.wait_before_reading([unread], NOW, cfg), 180)
        broken = copy.deepcopy(last)
        del broken["runs"]
        self.assertEqual(pass_.wait_before_reading([broken], NOW, cfg), 180)
        # A record that cannot be placed before this pass makes the records unreadable, even beside one that can
        # (Argon's read of the merged pass).
        for odd in (unread, earlier(NOW), earlier("2026-10-11T13:00:01Z")):
            self.assertEqual(pass_.wait_before_reading([earlier("2026-10-11T12:00:00Z"), odd], NOW, cfg), 180, odd["now"])
        # A record with no read waits from its time.
        quiet = dict(copy.deepcopy(last), reads=[])
        self.assertEqual(pass_.wait_before_reading([quiet], NOW, cfg), 150)
        self.assertEqual((CONTROLLER["read_gap_seconds"], CONTROLLER["not_run_seconds"]), (180, 6 * 3600))
        # A pass that is its own re-run reads the records before it as unread (issue 1750, decision 1446).
        first = {"event": "schedule", "actor": None, "attempt": 1}
        self.assertEqual(pass_.records_before([quiet, last], first), [quiet, last])
        self.assertEqual(pass_.records_before([], first), [])
        self.assertIsNone(pass_.records_before(None, first))
        self.assertIsNone(pass_.records_before([], dict(first, attempt=2)))
        for attempt in (2, 3, 0, None, True, "1", 1.0):
            self.assertIsNone(pass_.records_before([last], dict(first, attempt=attempt)), attempt)
        for odd in (None, {}, {"event": "schedule"}, "1"):
            self.assertIsNone(pass_.records_before([last], odd), odd)
        # Through the entry, a first attempt waits from the record before it and tells its advisory yes; a re-run
        # stops before it reads the records at all (issue 1773).
        told = dict(config(), harness={"readers": {"astra": {}}, "advisory_ceiling_usd_per_day": 5,
                                       "advisory_worst_case_usd": 2})
        clock = 1_791_806_400 - 23 * 3600     # NOW

        def through(attempt, before=(last,)):
            started, slept, seen, asked = dict(first, attempt=attempt), [], [], []

            def read(transport, config_, run_id, previous, now, *rest):
                seen.append(previous)
                return reads(pulls=[pr(1)], attempt=attempt)
            with unittest.mock.patch.object(entry.passes, "records", lambda *a: asked.append(a) or list(before)), \
                    unittest.mock.patch.object(entry.passes, "started", lambda *a: started), \
                    unittest.mock.patch.object(entry, "read", read):
                try:
                    out = entry.one_pass(None, told, "123", clock=lambda: clock, sleep=slept.append)
                except entry.Stop as stop:
                    # A re-run, or an attempt unread, stops at once: no records asked, no wait, nothing read.
                    return stop.code, asked, slept, seen
            return slept, seen, [e.get("advisory_ask") for e in out["record"]["pull_requests"]]
        self.assertEqual(through(1), ([120], [[last]], [True]))
        for attempt in (2, 0):
            self.assertEqual(through(attempt), ("pass_rerun", [], [], []), attempt)
        for attempt in (True, 1.0, None):
            self.assertEqual(through(attempt), ("run_unreadable", [], [], []), attempt)

    def test_a_successor_starts_only_for_an_item_due_at_the_end(self):  # decisions 0036, 0043
        enqueued = reads(pulls=[pr(reviews=[support.review()])], runs=[run()])
        self.assertEqual([d.get("action") for d in passed(enqueued)["acts"]], ["enqueue"])
        self.assertIs(passed(enqueued)["successor"], True)
        self.assertIs(passed(reads(pulls=[], issues=[an_issue()]))["successor"], True)
        self.assertIs(passed(reads())["successor"], False)                       # an admission ends in a Run's end
        self.assertIs(passed(reads(runs=[run()]))["successor"], False)           # so does an approval
        self.assertIs(passed(reads(pulls=[]))["successor"], False)
        blind = reads(pulls=[pr(reviews=[support.review()])], runs=[run()], unidentified=["39086879694"])
        self.assertEqual([d.get("action") for d in passed(blind)["acts"]], ["enqueue"])
        self.assertIs(passed(blind)["successor"], False)
        unread = reads(pulls=[pr(reviews=[support.review()])], runs=[run()])
        unread["records"]["unidentified"] = "39086879694"
        self.assertIs(passed(unread)["successor"], False)
        # An act the pass before made too did not take: it is not due again at once, so the chain ends.
        last = earlier("2026-10-11T12:57:00Z", pulls=[pr(reviews=[support.review()])], runs=[run()])
        self.assertIs(passed(enqueued, previous=[last])["successor"], False)
        moved = reads(pulls=[pr(reviews=[support.review(content="sha256:bbbb")], content_id="sha256:bbbb")],
                      runs=[run(content="sha256:bbbb")])
        self.assertIs(passed(moved, previous=[last])["successor"], True)
        self.assertIs(passed(enqueued, previous=[earlier("2026-10-11T12:57:00Z"), earlier("2026-10-11T12:50:00Z",
                      pulls=[pr(reviews=[support.review()])], runs=[run()])])["successor"], True)

    def test_started_by_is_read_from_the_run_and_an_account_by_its_type_and_id(self):  # decision 0043
        def start(event, actor=None, attempt=1, cfg=None):
            return passed(reads(event=event, actor=actor, attempt=attempt), cfg=cfg)["record"]["started_by"]
        self.assertEqual(start("schedule", RELAY), "schedule")
        self.assertEqual(start("workflow_run", TOKEN), "own_repo")
        self.assertEqual(start("workflow_dispatch", TOKEN), "successor")
        self.assertEqual(start("workflow_dispatch", {"id": 36422719, "type": "User"}), "dispatch")
        self.assertEqual(start("workflow_dispatch", dict(TOKEN, type="User")), "dispatch")
        self.assertEqual(start("workflow_dispatch", dict(TOKEN, id=1)), "dispatch")
        self.assertEqual(start("workflow_dispatch", None), "dispatch")
        self.assertEqual(start("watch", RELAY), "relay")
        self.assertEqual(start("watch", TOKEN), "public")
        self.assertEqual(start("watch", None), "public")
        for attempt in (2, 0, True, None, "1", 1.0):
            self.assertEqual(start("schedule", attempt=attempt), "dispatch", attempt)
        self.assertEqual((start("watch", RELAY, attempt=1.0), start("workflow_dispatch", TOKEN, attempt=1.0)),
                         ("dispatch", "dispatch"))
        # An account the configuration holds as null is no one's: until a trial records it, none is named.
        held = config(accounts=dict(CONTROLLER["accounts"], workflow_token=None, relay=None))
        self.assertEqual(start("watch", RELAY, cfg=held), "public")
        self.assertEqual(start("workflow_dispatch", TOKEN, cfg=held), "dispatch")
        self.assertEqual({k: CONTROLLER["accounts"][k] for k in ("workflow_token", "relay", "controller", "maintainer")},
                         {"workflow_token": {"id": 41898282, "type": "Bot"}, "relay": None,
                          "controller": {"login": "combsmith-sf-controller[bot]", "id": 344165726, "type": "Bot"},
                          "maintainer": {"login": "don-petry", "id": 36422719}})
        self.assertEqual(passed(dict(reads(), started=None))["record"]["started_by"], "dispatch")


class Feed(unittest.TestCase):
    def test_one_cause_raises_one_alert(self):  # L-48, section 4.6
        paused = passed(reads(pulls=[pr(1), pr(2), pr(3)], pause={"org": "true", "repos": {REPO: None}}))
        self.assertEqual([d["reason"] for d in decisions(paused)], ["paused"] * 3)
        self.assertEqual((paused["alerts"], paused["view"]["health"]["alerts"]), (["paused"], ["paused"]))
        blind = passed(reads(pulls=[pr(1), pr(2)], unidentified=["1", "2"]))
        self.assertEqual(blind["alerts"], ["run_unidentified"])
        quiet = passed(reads(pulls=[], pause={"org": "maybe", "repos": {}}))
        self.assertEqual(quiet["alerts"], ["pause_unreadable"])
        self.assertEqual(quiet["view"]["health"]["pause"], {"state": "unreadable", "by": ["org"]})
        self.assertEqual(passed()["alerts"], [])
        # A cause that holds the whole scope is raised with no item to defer (Codex's read).
        fault = run("r_00000F", number=9, conclusion="failure", outcome="capacity", at="2026-10-11T12:00:00Z")
        for read, raised in ((reads(pulls=[], pause={"org": "true", "repos": {}}), ["paused"]),
                             (reads(pulls=[], pause={"org": "maybe", "repos": {}}), ["pause_unreadable"]),
                             (reads(pulls=[], runs=[fault]), ["capacity"]),
                             (reads(pulls=[], unidentified=["1"]), ["run_unidentified"]),
                             (reads(pulls=[], complete=False), ["capacity_unreadable", "reconciliation_unreadable"]),
                             (reads(pulls=[], records_=False), ["capacity_unreadable", "reconciliation_unreadable",
                                                                 "run_unidentified"])):
            self.assertEqual(passed(read)["alerts"], raised, raised)

    def test_a_credential_near_its_limit_raises_one_alert(self):  # L-37, issue 305
        # A credential's limit is the earlier of its expiry and its last rotation plus its period, at the start of that
        # day in UTC; within due_within_days of it, it is due, and with neither it never is (the Maintainer's choice:
        # expiry alone). However many are due, the alert is one, and the pass record and the health view name each by
        # its secret's name; the first pass after the row is updated clears it.
        def table(*rows, within=14):
            return {"schema": "credential-ages/1", "due_within_days": within, "credentials": [dict(r) if isinstance(r, dict) else r for r in rows]}

        def row(name="APPROVER_TOKEN", kind="write", rotated="2026-10-01", expires=None, every=90, expiring="given"):
            return {"name": name, "kind": kind, "stored": "environment", "environment": "factory-approve",
                    "workflows": ["approve-job.yml"], "rotated_on": rotated,
                    "expires": expires is not None if expiring == "given" else expiring, "expires_on": expires,
                    "rotate_every_days": every}

        due = credentials_.due
        # The edge: 2026-10-25 is fourteen days after midnight on the 11th, and a second more is not.
        self.assertEqual(due(table(row(expires="2026-10-25", every=None)), "2026-10-11T00:00:00Z"), (True, ["APPROVER_TOKEN"]))
        self.assertEqual(due(table(row(expires="2026-10-25", every=None)), "2026-10-10T23:59:59Z"), (False, []))
        self.assertEqual(due(table(row(rotated="2026-09-25", every=30)), "2026-10-11T00:00:00Z"), (True, ["APPROVER_TOKEN"]))
        self.assertEqual(due(table(row(rotated="2026-09-25", every=30)), "2026-10-10T23:59:59Z"), (False, []))
        self.assertEqual(due(table(row(rotated="2026-09-25", every=30), within=13), "2026-10-11T00:00:00Z"), (False, []))
        # A rotation at the very start of the day the pass reads is no rotation after it (the Claude review on #427).
        self.assertEqual(due(table(row(rotated="2026-10-11", every=90)), "2026-10-11T00:00:00Z"), (False, []))
        # The earlier limit governs, whichever it is.
        self.assertEqual(due(table(row(rotated="2026-10-01", expires="2026-10-20", every=90)), NOW), (True, ["APPROVER_TOKEN"]))
        self.assertEqual(due(table(row(rotated="2026-07-20", expires="2027-10-20", every=90)), NOW), (True, ["APPROVER_TOKEN"]))
        self.assertEqual(due(table(row(rotated="2026-10-01", expires="2027-10-20", every=90)), NOW), (False, []))
        # With neither an expiry nor a period, a credential never falls due by age, and its last rotation, a record
        # alone, is not read: a date is read only where it can bring the credential due.
        self.assertEqual(due(table(row(rotated="2016-10-01", every=None)), NOW), (False, []))
        self.assertEqual(due(table(row(rotated="2016-10-01", every=None)), "9999-12-31T23:59:59Z"), (False, []))
        for rotated in (None, "2026-10-12", "2026-02-30", "1 October 2026"):
            self.assertEqual(due(table(row(rotated=rotated, every=None)), NOW), (False, []), rotated)
            self.assertEqual(due(table(row(rotated=rotated, expires="2027-10-20", every=None)), NOW), (False, []), rotated)
        # A coordinate has no age; one given a date is a credential mislabelled, and due.
        coordinate = row("HELDOUT_OWNER", "coordinate", None, None, None)
        self.assertEqual(due(table(coordinate), NOW), (False, []))
        for field, value in (("rotated_on", "2026-10-01"), ("expires_on", "2027-01-01"), ("rotate_every_days", 90),
                             ("expires", True), ("expires", None)):
            self.assertEqual(due(table(dict(coordinate, **{field: value})), NOW), (True, ["HELDOUT_OWNER"]), field)
        self.assertEqual(due(table({k: v for k, v in coordinate.items() if k != "expires_on"}), NOW), (True, ["HELDOUT_OWNER"]))
        for kind in ("admin", None):     # a row with no dates is skipped only as a coordinate (the Claude review on #427)
            self.assertEqual(due(table(dict(coordinate, kind=kind)), NOW), (True, ["HELDOUT_OWNER"]), kind)
        # A row that cannot be read is due, by its name where it has one.
        # One that expires and whose expiry is not given is such a row: it is due until the Maintainer gives the day.
        for bad in (row(rotated=None), row(rotated="2026-10-12"), row(rotated="2026-02-30"), row(rotated="1 October 2026"),
                    row(expires="2027-13-01"), row(expires=20271001), row(every=0), row(every=True), row(every=90.0),
                    row(every="90"), row(kind="admin"), row(kind=None), row(expiring=True), row(expiring=True, every=None),
                    row(expires="2027-10-20", expiring=False), row(expiring=None), row(expiring="yes"),
                    row(expires="2027-1-5"), row(rotated="2026-1-5"),
                    {k: v for k, v in row().items() if k != "expires"}):
            self.assertEqual(due(table(bad, row("CONTROLLER_APP_KEY")), NOW), (True, ["APPROVER_TOKEN"]), bad)
        self.assertEqual(due(table(row(), row()), NOW), (True, ["APPROVER_TOKEN"]))
        # A period or a nearness past the calendar's end is unreadable, never a fault that stops the pass (the security
        # pass on #427).
        self.assertEqual(due(table(row(every=3000000), row("CONTROLLER_APP_KEY")), NOW), (True, ["APPROVER_TOKEN"]))
        self.assertEqual(due(table(row(), within=1000000000), NOW), (True, []))
        for nameless in (row(name=None), row(name="approver_token"), row(name="APPROVER TOKEN"), "APPROVER_TOKEN", None):
            self.assertEqual(due(table(nameless, row("CONTROLLER_APP_KEY")), NOW), (True, []), nameless)
        # A table that cannot be read is due whole; so is a moment that is none.
        for bad in (None, [], "credential-ages/1", table(), dict(table(row()), schema="credentials/2"),
                    dict(table(row()), due_within_days=0), dict(table(row()), due_within_days=True),
                    dict(table(row()), due_within_days="14"), {"schema": "credential-ages/1", "due_within_days": 14},
                    dict(table(row()), credentials={"APPROVER_TOKEN": row()})):
            self.assertEqual(due(bad, NOW), (True, []), bad)
        self.assertEqual(due(table(row()), "2026-10-11"), (True, []))
        # Through the pass: one alert however many are due, each named, in the record and the view; cleared after.
        cfg = config()
        cfg["credentials"] = table(row(rotated="2026-07-20"), row("CONTROLLER_APP_KEY", rotated=None),
                                   row("READER_APP_KEY"))
        out = passed(cfg=cfg)
        self.assertEqual((out["alerts"], out["record"]["alerts"], out["view"]["health"]["alerts"]),
                         (["credential_due"], ["credential_due"], ["credential_due"]))
        self.assertEqual((out["record"]["credentials_due"], out["view"]["health"]["credentials_due"]),
                         (["APPROVER_TOKEN", "CONTROLLER_APP_KEY"], ["APPROVER_TOKEN", "CONTROLLER_APP_KEY"]))
        self.assertEqual(passed(cfg=dict(cfg, credentials=None))["alerts"], ["credential_due"])
        cleared = passed(cfg=config(), previous=[out["record"]])
        self.assertEqual((cleared["alerts"], cleared["record"]["credentials_due"], cleared["view"]["health"]["credentials_due"]),
                         ([], [], []))
        self.assertEqual(passed(cfg={k: v for k, v in config().items() if k != "credentials"})["alerts"], ["credential_due"])
        # The table the Release holds is read, and one that cannot be read is read as none.
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "config").mkdir()
            self.assertIsNone(configuration._readable(pathlib.Path(d), "config", "credential-ages.json"))
            (pathlib.Path(d) / "config" / "credential-ages.json").write_text("{not json")
            self.assertIsNone(configuration._readable(pathlib.Path(d), "config", "credential-ages.json"))
        self.assertEqual(configuration.load(ROOT, "factory/v0.3.1", "controller")["credentials"],
                         json.loads((ROOT / "config" / "credential-ages.json").read_text()))

    def test_the_kernel_is_given_the_paths_only_a_person_decides_from_the_releases_own_list(self):  # decision 0207
        hooks = json.loads((ROOT / "config" / "hooks.json").read_text())
        want = [e["path"] for e in hooks["person_only"]]
        held = configuration.kernel(ROOT)
        self.assertEqual((want, held["person_only_paths"]), (["release/decision-points.json"], want))
        self.assertEqual(held["person_only_paths"], support.CONFIG["person_only_paths"])
        self.assertEqual(held["model_lens_inputs"], support.CONFIG["model_lens_inputs"])
        self.assertEqual(configuration.load(ROOT, "factory/v0.3.1", "controller")["kernel"]["person_only_paths"], want)
        # The list is the checkout's the Controller runs from, each path once as it is written, and a path a model
        # Lens of that checkout's defaults reads is left off. One with no such list names none, which the Kernel
        # reads as a list.
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "config").mkdir()
            (pathlib.Path(d) / "config" / "defaults.json").write_text((ROOT / "config" / "defaults.json").read_text())
            more, both = [{"path": "release/rings.json", "is": "x"}], [{"path": "harness/", "is": "x"}]
            other = dict(hooks, protected=hooks["protected"] + more + both,
                         person_only=hooks["person_only"] + more + both + more)
            (pathlib.Path(d) / "config" / "hooks.json").write_text(json.dumps(other))
            self.assertEqual(configuration.kernel(pathlib.Path(d))["person_only_paths"], want + ["release/rings.json"])
            (pathlib.Path(d) / "config" / "hooks.json").write_text(
                json.dumps({key: value for key, value in hooks.items() if key != "person_only"}))
            self.assertEqual(configuration.kernel(pathlib.Path(d))["person_only_paths"], [])

    def test_the_kernel_is_given_the_roles_granted_the_push_from_their_manifests(self):  # issue 838
        # One list: a Role whose Intent permits push_commits, the grant tools/check_authority.py holds; none yet.
        live = configuration.pushers(ROOT)
        self.assertEqual((configuration.kernel(ROOT)["pushers"], support.CONFIG["pushers"]), (live, live))
        with unittest.mock.patch.object(configuration, "pushers", lambda root: ["dev-lead"] if root == ROOT else None):
            self.assertEqual(configuration.kernel(ROOT)["pushers"], ["dev-lead"])
        manifest = json.loads((ROOT / "roles" / "pr-review.json").read_text())
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "roles").mkdir()
            for name, effects in (("dev-lead", ["comment"]), ("pr-review", ["submit_review"]), ("qa-lead", [])):
                pushing = dict(manifest["intents"][0], permitted_effects=effects + ["push_commits"])
                plain = dict(manifest["intents"][0], permitted_effects=effects)
                intents = {"dev-lead": [plain, pushing], "pr-review": [pushing, plain], "qa-lead": [plain]}[name]
                (pathlib.Path(d) / "roles" / ("%s.json" % name)).write_text(json.dumps(dict(manifest, name=name,
                                                                                         intents=intents)))
            self.assertEqual(configuration.pushers(pathlib.Path(d)), ["dev-lead", "pr-review"])

    def test_a_path_a_model_lens_reads_is_never_given_as_a_persons_alone(self):  # decision 0207
        # No path is on both lists today. Were one, a model Lens's input is the stricter name and is not masked: the
        # path is left off what the Kernel is given as a person's, so its change waits as a Lens's input does.
        hooks = json.loads((ROOT / "config" / "hooks.json").read_text())
        models = support.CONFIG["required_lenses"]["model"]
        own = [e["path"] for e in hooks["lens_inputs"] if e["lens"] in models]
        persons = [e["path"] for e in hooks["person_only"]]
        self.assertEqual([path for path in persons if path in own], [])
        both = [{"path": "harness/", "is": "x"}]
        held = protected.parse(json.dumps(dict(hooks, protected=hooks["protected"] + both,
                                               person_only=both + hooks["person_only"] + both)))
        self.assertEqual(configuration.person_only(held, models), persons)
        # Only a model Lens's own input is left off: with no model Lens named, the path is a person's alone.
        self.assertEqual(configuration.person_only(held, []), ["harness/"] + persons)
        kernel = support.config(model_lens_inputs=protected.model_inputs_of(held, models),
                                person_only_paths=configuration.person_only(held, models))
        self.assertEqual(kernel["model_lens_inputs"], support.CONFIG["model_lens_inputs"])
        for paths, reason, evidence in ((["harness/task.py"], "model_lens_input_needs_person", ["harness/"]),
                                        (["harness/task.py"] + persons, "model_lens_input_needs_person", ["harness/"] + persons),
                                        (persons, "path_needs_person", persons)):
            d = test_decide.go(test_decide.changing(**test_decide.AGENT, changed_paths=paths), test_decide.REVIEWED, cfg=kernel)
            self.assertEqual((d["state"], d["reason"], d["evidence"]), ("verifying", reason, evidence), paths)

    def test_a_write_no_effect_recorded_raises_one_alert_and_is_named_in_the_view(self):  # I-33, decision 0061
        # The pass reconciles what each Factory identity wrote with what the Factory recorded: one alert however many
        # writes, each named in the view by ids and codes, kept in the pass record so a rebuilt view says the same.
        approvals = [{"by": "approver", "kind": "approval", "item": support.ITEM, "key": "PRR_%d" % i,
                      "at": "2026-10-11T12:30:00Z"} for i in range(3)]
        out = passed(reads(seen=dict(SEEN, writes=approvals)))
        self.assertEqual((out["alerts"], out["record"]["alerts"], out["view"]["health"]["alerts"]),
                         (["write_unmatched"], ["write_unmatched"], ["write_unmatched"]))
        named = out["view"]["meta"]["reconciliation"]
        self.assertEqual([(a["alert"], a["key"]) for a in named], [("write_unmatched", "PRR_%d" % i) for i in range(3)])
        self.assertEqual((out["record"]["reconciliation"], out["view"]["meta"]["alerts"]), (named, []))
        rebuilt = pass_.rebuild([out["record"]], {}, config())
        self.assertEqual(rebuilt[0]["meta"]["reconciliation"], named)
        # Two writes GitHub gives no key for, a label added and taken off, are named once, and the pass is not refused.
        labels = [{"by": "controller", "kind": "label", "item": support.ITEM, "key": None, "at": at}
                  for at in ("2026-10-12T00:10:00Z", "2026-10-12T00:20:00Z")]
        out = passed(reads(seen=dict(SEEN, writes=labels)))
        self.assertEqual((out["alerts"], len(out["record"]["reconciliation"])), (["write_unmatched"], 1))
        # What reconciliation found is held to pass/1 with the record, before anything is dispatched: an entry the
        # record cannot hold refuses the pass whole (CodeRabbit's read).
        odd = [dict(labels[0], item=dict(support.ITEM, repo="combsmith/software factory"))]
        with self.assertRaises(pass_.Refused):
            passed(reads(seen=dict(SEEN, writes=odd)))
        # Matched, nothing is raised; what was seen or recorded that cannot be read raises the one alert that says so.
        done = {"schema": "applied/1", "run": "r_01JA7Q", "release": "factory/v0.3.1", "findings": [], "rulings": [],
                "effects": [{"id": "e1", "type": "approve", "state": "applied", "key": "PRR_0", "reason": None}]}
        self.assertEqual(passed(reads(seen=dict(SEEN, writes=approvals[:1]),
                                      effects=dict(RECORDED, applied=[done])))["alerts"], [])
        for read in (reads(seen=None), reads(effects=None), reads(seen=dict(SEEN, whole=False))):
            self.assertEqual(passed(read)["alerts"], ["reconciliation_unreadable"])
        # Until every Factory identity's account is known, reconciliation cannot tell their writes: it is short.
        unknown = config(accounts=dict(config()["controller"]["accounts"], controller=None))
        self.assertEqual(passed(cfg=unknown)["alerts"], ["reconciliation_unreadable"])

    def test_next_actor_and_the_decision_required_are_read_from_the_feed_table_alone(self):  # decision 0039
        held = pr(1, acts_since_writer=support.CONFIG["limits"]["max_acts_per_item"], reviews=[support.review()])
        asked = pr(5, threads=[support.thread(tid="PRRT_1", kind="human", name="a-colleague", severity=None)])
        out = passed(reads(pulls=[pr(2), held, pr(3, state="closed"), asked],
                           runs=[run(number=1), run("r_00000B", number=5, at="2026-10-11T12:05:00Z")]))
        items = out["view"]["items"]
        self.assertEqual((items["pass"], out["view"]["meta"]["pass"]), (out["record"]["pass"],) * 2)
        self.assertEqual([i["item"]["number"] for i in items["items"]], [2, 1, 5])
        self.assertEqual([(i["next_actor"], i["reason"]) for i in items["items"]],
                         [("factory", "awaiting_review"), ("maintainer", "act_ceiling"), ("maintainer", "human_finding")])
        # The last is a person's own pull request with a person's Finding: no fix is admitted on it (decision 0216), so
        # the feed names the person asked, by its attention, where it named the Factory by the admission.
        self.assertEqual(items["items"][1]["decision_required"],
                         {"question": "allowance_spent", "choices": ["renew_allowance", "close"], "evidence": []})
        self.assertEqual(items["items"][2]["decision_required"],
                         {"question": "a_person_is_asked", "choices": ["resolve_thread", "close"], "evidence": ["PRRT_1"]})
        self.assertIsNone(items["items"][0]["decision_required"])
        self.assertEqual(items["items"][0]["untrusted"], {"title": "A title"})
        self.assertEqual(items["items"][1]["url"], "https://github.com/%s/pull/1" % REPO)
        self.assertEqual((items["items"][1]["runs"], items["items"][1]["sources"]), (1, ["r_01JA6Z"]))
        self.assertEqual(out["view"]["meta"]["reaches_back_to"], "2026-10-11T12:05:00Z")
        # Attempts are counted as the brakes count them: completed Runs that failed by a fault of the item, or ran and
        # left no outcome (decision 0049), since a person with write access last acted (Codex's read). Every Run is
        # among `runs`.
        tried = [run("r_00000A", number=6, intent="fix-findings", role="dev-lead", conclusion="failure", outcome="item"),
                 run("r_00000B", number=6, intent="fix-findings", role="dev-lead", conclusion="failure",
                     outcome="environment"),
                 run("r_00000C", number=6, intent="fix-findings", role="dev-lead", conclusion="failure", outcome="item",
                     at="2026-10-11T11:00:00Z"),
                 run("r_00000D", number=6, at="2026-10-11T12:20:00Z"),
                 run("r_00000E", number=6, intent="fix-findings", role="dev-lead", status="in_progress"),
                 run("r_00000F", number=6, intent="fix-findings", role="dev-lead", conclusion="timed_out", outcome=None),
                 run("r_00000G", number=6, intent="fix-findings", role="dev-lead", conclusion="cancelled", outcome=None)]
        sixth = passed(reads(pulls=[pr(6)], runs=tried))["view"]["items"]["items"][0]
        self.assertEqual((sixth["attempts"], sixth["runs"]),
                         ([{"intent": "fix-findings", "count": 2}, {"intent": "review-change", "count": 0}], 7))
        # The table, changed, changes the feed: nothing else says who acts next or what is asked.
        cfg = config()
        cfg["feed"]["next_actor"]["by_outcome"][0]["actor"] = "lens"
        cfg["feed"]["next_actor"]["by_attention"][0]["actor"] = "author"
        cfg["feed"]["decision_required"] = [dict(row, question="something_else") if row["reason"] == "act_ceiling"
                                            else row for row in cfg["feed"]["decision_required"]]
        changed = passed(reads(pulls=[pr(2), held], runs=[run(number=1)]), cfg=cfg)["view"]["items"]["items"]
        self.assertEqual([i["next_actor"] for i in changed], ["lens", "author"])
        self.assertEqual(changed[1]["decision_required"]["question"], "something_else")
        paused = passed(reads(pause={"org": "true", "repos": {REPO: None}}))["view"]["items"]["items"][0]
        self.assertEqual((paused["reason"], paused["attention"], paused["decision_required"]), ("paused", "review", None))
        self.assertEqual(paused["next_actor"], "lens")          # by its State, as the table says for a review
        working = passed(reads(runs=[run(status="in_progress")]))["view"]["items"]["items"][0]
        self.assertEqual((working["attention"], working["next_actor"]), ("working", "factory"))

    def test_a_view_rebuilt_from_the_records_equals_the_view_written_pass_by_pass(self):  # decision 0002
        cfg, mint, written, kept = config(), Mint(), [], []
        steps = [("2026-10-11T13:00:00Z", reads(pulls=[pr(1), pr(2)])),
                 ("2026-10-11T13:05:00Z", reads(pulls=[pr(1), pr(2)], runs=[run(number=1, status="in_progress")])),
                 ("2026-10-11T13:10:00Z", reads(pulls=[pr(1)], runs=[run(number=1, status="in_progress")])),
                 ("2026-10-11T13:15:00Z", reads(pulls=[pr(1), pr(2)], runs=[run(number=1)])),
                 ("2026-10-11T13:20:00Z", reads(pulls=[pr(1), pr(2, state="closed")], runs=[run(number=1)])),
                 # A run unnamed past the window is an alert of that pass, and of the rebuild (issue 270).
                 ("2026-10-11T13:25:00Z", reads(pulls=[pr(1)], runs=[run(number=1)],
                                                unidentified=[unnamed("9", created="2026-10-11T13:00:00Z",
                                                                      status="completed")]))]
        for now, read in steps:
            out = pass_.run(read, cfg, now, list(kept), mint)
            kept.append(out["record"])
            written.append({"meta": out["view"]["meta"], "items": out["view"]["items"]})
        titles = {"https://github.com/%s/pull/%d" % (REPO, n): "A title" for n in (1, 2)}
        self.assertEqual(pass_.rebuild(list(reversed(kept)), titles, cfg), written)
        self.assertEqual([w["meta"]["alerts"] for w in written][-2:], [[], [{"alert": "run_unnamed", "run": "9"}]])

        def ages(n):
            return [[i["age_hours"] for i in w["items"]["items"] if i["item"]["number"] == n] for w in written]
        self.assertEqual(ages(1), [[0.0], [0.08], [0.17], [0.0], [0.08], [0.17]])
        # Read in a pass, missed by the next and read again: its time in its State starts again.
        self.assertEqual(ages(2), [[0.0], [0.08], [], [0.0], [], []])

    def test_the_three_thresholds_of_decision_0011_are_computed_and_shown(self):  # decision 0011
        thresholds = passed()["view"]["health"]["thresholds"]
        self.assertEqual(thresholds, {"job_minutes_share": {"value": None, "limit": 0.1, "met": None},
                                      "graphql_points_per_hour": {"value": None, "limit": 3000, "met": None},
                                      "decision_delay_p95_minutes": {"value": None, "limit": 15, "met": None}})
        usage = {"factory_job_minutes": 300, "org_job_minutes": 6000, "graphql_points_peak_hour": 3001}
        shown = passed(reads(usage=usage))["view"]["health"]["thresholds"]
        self.assertEqual(shown["job_minutes_share"], {"value": 0.05, "limit": 0.1, "met": True})
        self.assertEqual(shown["graphql_points_per_hour"], {"value": 3001, "limit": 3000, "met": False})
        level = passed(reads(usage={"graphql_points_peak_hour": 3000}))["view"]["health"]["thresholds"]
        self.assertEqual(level["graphql_points_per_hour"]["met"], True)
        # A share just over its limit is shown rounded, and is not met (Muse's read).
        over = passed(reads(usage={"factory_job_minutes": 10004, "org_job_minutes": 100000}))["view"]["health"]
        self.assertEqual(over["thresholds"]["job_minutes_share"], {"value": 0.1, "limit": 0.1, "met": False})
        for bad in ({"factory_job_minutes": 1, "org_job_minutes": 0}, {"factory_job_minutes": True, "org_job_minutes": 2},
                    {"factory_job_minutes": -1, "org_job_minutes": 2},
                    {"graphql_points_peak_hour": -1}, {"graphql_points_peak_hour": float("nan")}):
            shown = passed(reads(usage=bad))["view"]["health"]["thresholds"]
            self.assertEqual({k: v["value"] for k, v in shown.items()},
                             {"job_minutes_share": None, "graphql_points_per_hour": None,
                              "decision_delay_p95_minutes": None}, bad)
        # A push after the pass before is read at the next pass: the delay is from the push to that pass. Twenty
        # delays, of 2 to 19 minutes and two just under 20: the 95th percentile is the 19th, not the largest.
        before = earlier("2026-10-11T12:40:00Z", pulls=[pr(1, last_push_at="2026-10-11T12:00:00Z")])
        quick = [pr(n, last_push_at="2026-10-11T12:%02d:00Z" % (59 - n)) for n in range(1, 19)]
        slow = [pr(19, last_push_at="2026-10-11T12:40:02Z"), pr(20, last_push_at="2026-10-11T12:40:01Z")]
        shown = passed(reads(pulls=quick + slow), previous=[before])["view"]["health"]["thresholds"]
        self.assertEqual(shown["decision_delay_p95_minutes"], {"value": 19.97, "limit": 15, "met": False})
        old = passed(reads(pulls=[pr(1, last_push_at="2026-10-11T12:40:00Z")]), previous=[before])
        self.assertIsNone(old["view"]["health"]["thresholds"]["decision_delay_p95_minutes"]["value"])
        now = passed(reads(pulls=[pr(1, last_push_at=NOW)]), previous=[before])
        self.assertEqual(now["view"]["health"]["thresholds"]["decision_delay_p95_minutes"]["value"], 0.0)
        # A change a pass in between missed is read late by the first pass that read it (Codex's read).
        missed = earlier("2026-10-11T12:50:00Z")
        late = passed(reads(pulls=[pr(1, last_push_at="2026-10-11T12:45:00Z")]), previous=[before, missed])
        self.assertEqual(late["view"]["health"]["thresholds"]["decision_delay_p95_minutes"]["value"], 15.0)
        again = dict(copy.deepcopy(late["record"]), now="2026-10-11T12:55:00Z")
        once = passed(reads(pulls=[pr(1, last_push_at="2026-10-11T12:45:00Z")]), previous=[before, missed, again])
        self.assertEqual(once["view"]["health"]["thresholds"]["decision_delay_p95_minutes"]["value"], 10.0)
        # A change dated after the pass that read it is read late by the first pass after it (Argon's read).
        early = earlier("2026-10-11T12:50:00Z", pulls=[pr(1, last_push_at="2026-10-11T12:50:01Z")])
        later = passed(reads(pulls=[pr(1, last_push_at="2026-10-11T12:50:01Z")]), previous=[before, early])
        self.assertEqual(later["view"]["health"]["thresholds"]["decision_delay_p95_minutes"]["value"], 9.98)
        changed = an_issue(7, content_changed_at="2026-10-11T12:50:00Z")
        issue = passed(reads(pulls=[], issues=[changed]), previous=[before])
        self.assertEqual(issue["view"]["health"]["thresholds"]["decision_delay_p95_minutes"]["value"], 10.0)
        # Only the window's passes count: a change read two weeks and more ago is not.
        stale = earlier("2026-09-27T12:59:59Z", pulls=[pr(1)])
        late = dict(copy.deepcopy(before), now="2026-09-27T13:30:00Z")
        late["pull_requests"] = [{"facts": pr(1, last_push_at="2026-09-27T13:10:00Z")["facts"],
                                  "decision": before["pull_requests"][0]["decision"], "run": None}]
        far = passed(reads(pulls=[]), previous=[stale, late])["view"]["health"]
        self.assertEqual(far["thresholds"]["decision_delay_p95_minutes"]["value"], None)
        self.assertEqual(far["starts"]["schedule"], 2)

    def test_health_carries_the_last_pass_the_chain_and_what_started_the_passes(self):  # decision 0043
        chain = [earlier("2026-10-11T12:50:00Z", started_by="successor"),
                 earlier("2026-10-11T12:54:00Z", started_by="schedule"),
                 earlier("2026-10-11T12:57:00Z", started_by="successor")]
        health = passed(reads(event="workflow_dispatch", actor=TOKEN), previous=chain)["view"]["health"]
        self.assertEqual((health["last_pass_at"], health["previous_pass_at"], health["relay_started_at"]),
                         (NOW, "2026-10-11T12:57:00Z", None))
        self.assertEqual(health["chain"], {"since": "2026-10-11T12:50:00Z", "started_by": "successor", "successors": 2})
        self.assertEqual(health["starts"], {"schedule": 1, "relay": 0, "public": 0, "own_repo": 0, "successor": 3,
                                            "dispatch": 0})
        self.assertEqual(passed(previous=chain)["view"]["health"]["chain"]["successors"], 0)
        future = run("r_00000F", number=9, conclusion="failure", outcome="environment", at="2026-10-11T13:00:01Z")
        self.assertEqual(passed(reads(runs=[future]))["view"]["health"]["faults"], [])


class Ports(unittest.TestCase):
    def test_the_pass_record_keeps_its_alerts_for_the_tracking_issue(self):  # issue 193
        out = passed(reads(pulls=[pr(7)], records_=False))
        self.assertEqual(out["record"]["alerts"], sorted(out["alerts"]))
        self.assertTrue(out["record"]["alerts"])

    def test_the_pass_reads_what_the_records_port_gives(self):  # issue 192
        got = records.runs(github.Replay([listing("P-17", 3, rows={"name": NAME})]), canary(), "main", [WORKFLOW],
                           DISPATCHER, per_page=10, sleep=lambda s: None)
        out = passed(dict(reads(pulls=[pr(264)]), records=got))
        self.assertEqual(out["record"]["runs"], got["runs"])
        self.assertEqual(out["record"]["reads"][:-1], got["reads"])
        # A failed Run's outcome the port read is a read the pass keeps, stamped as one (#285), not a list it refuses.
        rows = listing("P-17", 3, rows={"name": NAME, "status": "completed", "conclusion": "failure"})
        github_id = rows["response"]["body"]["workflow_runs"][0]["id"]
        got = records.runs(github.Replay([rows] + stored(canary(), github_id, outcome_zip(outcome_of("r_01JA6Z", "item")))),
                           canary(), "main", [WORKFLOW], DISPATCHER, per_page=10, sleep=lambda s: None)
        out = passed(dict(reads(pulls=[pr(264)]), records=got))
        self.assertEqual(([r["outcome"] for r in out["record"]["runs"]], [r["read"] for r in out["record"]["reads"]]),
                         (["item"], ["runs", "outcome", "facts"]))


# The Controller's and the investigating Role's Bots, by ids the configuration holds, under logins they no longer show.
TRIAGE_BOT = ("an-old-login[bot]", 41, "Bot")
ANALYST_BOT = ("another-old-login[bot]", 42, "Bot")


def held_roles(**roles) -> dict:
    """The entry's configuration with the Controller's account TRIAGE_BOT's and the investigating Role's, ANALYST_BOT's,
    held under `roles` alone, as controller/1 holds a Role's App that is no Lens's; `roles` holds more, or other."""
    cfg = config()
    held = dict({"business-analyst": {"id": ANALYST_BOT[1], "type": "Bot", "login": "combsmith-sf-business-analyst[bot]"}}, **roles)
    cfg["controller"]["accounts"].update(controller=dict(APP_ACCOUNT, id=TRIAGE_BOT[1]),
                                         roles=dict(cfg["controller"]["accounts"]["roles"], **held))
    apps = json.loads((ROOT / "config" / "apps.json").read_text())["apps"]
    return dict(cfg, apps=dict(apps, **{"business-analyst": {"name": test_issue.ANALYST["name"][:-len("[bot]")]}}))


def issue_through_the_port(events=(), repo="o/r", exchanges=None, users=None) -> dict:
    """An issue's pass entry as the issues port reads it, its linked pull requests read by `adapters/linked.py`: by
    default issue 41 of `issue_read` in tests/test_adapters.py, with `events` on its timeline and no pull request."""
    from adapters import issues
    from tests.test_adapters import IDENTITIES, Router, issue_read
    found = issue_read(list(events)) if exchanges is None else exchanges
    router = Router(github.Replay(found), dict({"don-petry": "admin"}, **(users or {})))
    # The account reader is the entry's own, from the configuration: no set of accounts is built here (issue 901).
    _, accounts, _ = entry.reader(router, held_roles())
    accounts.repo = repo
    number = found[0]["response"]["body"]["number"]
    facts, title = issues.read(router, repo, number, accounts, lambda: "2026-10-11T12:00:00Z", identities=IDENTITIES, earlier=[])
    return {"facts": facts, "title": title}


def issue_passed(entry: dict, issues_config=None, repo="o/r", now="2026-10-11T12:30:00Z") -> dict:
    """The one Decision a pass makes on `entry`, its issues configured as config/defaults.json writes them."""
    cfg = config()
    cfg["kernel"]["issues"] = written(test_issue.config()["issues"] if issues_config is None else issues_config)
    out = passed(reads(pulls=[], issues=[entry], pause={"org": None, "repos": {repo: None}}), cfg=cfg, now=now)
    (decision,) = decisions(out)
    return decision


class Issues(unittest.TestCase):
    """The issues port's facts reach `kernel/issue.py` through the pass (S3)."""

    def test_with_no_app_declared_for_factory_triage_an_accepted_served_issue_gets_no_acceptance_act(self):  # row 10
        # The narrow turn-on: issues served, no App declared for a label, no triage Intent. Row 10 then adds nothing.
        narrow = dict(test_issue.SERVED, label_apps={"factory:triage": None, "factory:ready": None},
                      intents=dict(test_issue.INTENTS, **{test_issue.INVESTIGATE: None, test_issue.JUDGE: None}))
        entry = an_issue(7, repo="o/r", complete={"timeline": True, "linked": True, "runs": True})
        d = issue_passed(entry, narrow)
        self.assertEqual((d["state"], d["outcome"], d["reason"], d.get("action")), ("new", "nothing", "acceptance_due", None))
        # Declared, the same issue is accepted.
        declared = issue_passed(entry)
        self.assertEqual((declared["outcome"], declared.get("action")), ("act", "accept"))
        # A name that is no name stays none: the Kernel cannot read it, and defers.
        unnamed = dict(test_issue.SERVED, label_apps={"factory:triage": "", "factory:ready": None})
        self.assertEqual(issue_passed(entry, unnamed)["reason"], "issues_unreadable")

    def test_an_app_is_named_by_the_id_the_configuration_holds_so_its_label_and_comment_count(self):  # ruling A
        # The Controller's label and the investigating App's comment count by the App's id: the verdict is wanted next.
        # The investigating Role's App is held under `roles` alone, and its comment is still that Role's (issue 901).
        self.assertNotIn(ANALYST_BOT[1:], entry.accounts(held_roles()["controller"])[3])
        from tests.test_adapters import issue_event
        labelled = issue_event("labeled", 1, actor=TRIAGE_BOT, label={"name": "factory:triage"})
        said = issue_event("commented", 2, actor=ANALYST_BOT)
        d = issue_passed(issue_through_the_port([labelled, said]))
        self.assertEqual((d["state"], d["outcome"], d["admit"]["intent"]), ("triage", "admit", "judge-readiness"))
        # With no comment, the investigation is wanted: the label counted on its own.
        alone = issue_passed(issue_through_the_port([labelled]))
        self.assertEqual((alone["state"], alone["admit"]["intent"]), ("triage", "investigate-issue"))

    def test_issues_whose_apps_cannot_be_told_are_not_decided_and_the_pull_requests_are(self):  # issue 901
        # The entry's word that the issues' Apps cannot be told: no issue is decided, whatever was read, one alert says
        # so, and the pull request is decided as it is without the word.
        told = dict(reads(issues=[an_issue(7)]), issue_apps_unreadable=True)
        out, plain = passed(told), passed(reads(issues=[an_issue(7)]))
        self.assertEqual(([d["item"]["type"] for d in decisions(out)], out["record"]["left_out"]), (["pull_request"], []))
        self.assertEqual(out["record"]["pull_requests"], plain["record"]["pull_requests"])
        self.assertEqual(set(out["alerts"]) - set(plain["alerts"]), {"issue_apps_unreadable"})
        self.assertEqual(out["record"]["alerts"], sorted(out["alerts"]))
        self.assertEqual([d["item"]["type"] for d in decisions(plain)], ["pull_request", "issue"])
        # Anything but exact true is no such word.
        self.assertEqual(len(decisions(passed(dict(told, issue_apps_unreadable="yes")))), 2)

    def test_an_issue_left_unread_by_the_budget_raises_its_own_alert_and_no_other(self):  # decision 0234
        # Two issues the budget left unread: each kept in the record by its code, the budget's alert once, and no alert
        # of facts unread; the pull request is decided.
        home = support.ITEM["repo"]
        budget = lambda n: {"facts": {"item": {"repo": home, "type": "issue", "number": n}}, "title": None, "unread": "issue_budget"}
        out, plain = passed(reads(issues=[an_issue(7), budget(8), budget(9)])), passed(reads(issues=[an_issue(7)]))
        self.assertEqual(out["record"]["left_out"], [{"item": {"repo": home, "type": "issue", "number": n}, "code": "issue_budget",
                                                      "spans": []} for n in (8, 9)])
        self.assertEqual(set(out["alerts"]) ^ set(plain["alerts"]), {"issue_budget_spent"})
        self.assertEqual(out["record"]["alerts"], sorted(out["alerts"]))
        self.assertEqual([d["item"]["type"] for d in decisions(out)], ["pull_request", "issue"])
        # Beside a fault of the facts, that alert is raised too, by the fault alone.
        unread = {"facts": {"item": {"repo": home, "type": "issue", "number": 10}}, "title": None, "unread": "facts_unanswered"}
        self.assertLessEqual({"facts_unreadable", "issue_budget_spent"}, set(passed(reads(issues=[budget(8), unread]))["alerts"]))
        self.assertNotIn("facts_unreadable", passed(reads(issues=[budget(8)]))["alerts"])
        # The issues' codes are theirs alone: a pull request's entry with either is facts that are not facts.
        pull = {"facts": {"item": dict(support.ITEM, number=11)}, "title": None, "unread": "issue_budget"}
        for code in ("issue_budget", "issue_list_unreadable"):
            out = passed(reads(pulls=[dict(pull, unread=code)]))
            self.assertEqual(out["record"]["left_out"], [{"item": dict(support.ITEM, number=11), "code": "not_facts"}], code)
            self.assertIn("facts_unreadable", out["alerts"], code)
            self.assertFalse({"issue_budget_spent", "issue_list_unreadable"} & set(out["alerts"]), code)

    def test_an_issue_left_unread_by_the_budget_or_the_list_is_shown_as_the_pass_before_decided_it(self):  # decision 1167
        # Issue 7 decided, then left out by the budget, then by a list read short, then read again. The view shows it as
        # the record before decided it, one pass deep, and its time in its State passes over the passes that left it
        # unread; a rebuild from the records shows the same.
        cfg, mint, kept, written = config(), Mint(), [], []
        home = support.ITEM["repo"]
        budget = {"facts": {"item": {"repo": home, "type": "issue", "number": 7}}, "title": None, "unread": "issue_budget"}
        unlisted = {"facts": {"item": None}, "title": None, "unread": "issue_list_unreadable"}
        steps = [("2026-10-11T13:00:00Z", [an_issue(7)]), ("2026-10-11T13:05:00Z", [budget]),
                 ("2026-10-11T13:10:00Z", [unlisted]), ("2026-10-11T13:15:00Z", [an_issue(7)])]
        for now, issues in steps:
            out = pass_.run(reads(issues=issues), cfg, now, list(kept), mint)
            kept.append(out["record"])
            written.append(out["view"]["items"])
        shown = [[(i["reason"], i["age_hours"]) for i in w["items"] if i["item"]["type"] == "issue"] for w in written]
        first = shown[0][0][0]
        self.assertEqual(shown, [[(first, 0.0)], [(first, 0.08)], [], [(first, 0.25)]])
        bare = lambda views: [[dict(i, untrusted=None) for i in v["items"]] for v in views]
        self.assertEqual(bare(w["items"] for w in pass_.rebuild(list(kept), {}, cfg)), bare(written))
        # A list read short carries every issue the pass before decided (Kimi).
        first = pass_.run(reads(issues=[an_issue(7)]), cfg, "2026-10-11T14:00:00Z", [], mint)["record"]
        short = pass_.run(reads(issues=[unlisted]), cfg, "2026-10-11T14:05:00Z", [first], mint)
        self.assertEqual([(i["item"]["number"], i["age_hours"]) for i in short["view"]["items"]["items"]
                          if i["item"]["type"] == "issue"], [(7, 0.08)])
        self.assertEqual(bare(w["items"] for w in pass_.rebuild([first, short["record"]], {}, cfg))[-1],
                         bare([short["view"]["items"]])[0])        # a rebuild carries it the same (Carbon)
        # A carried issue's age walks back over every pass that read it in its State, not the last alone (Carbon).
        again = pass_.run(reads(issues=[an_issue(7)]), cfg, "2026-10-11T14:05:00Z", [first], mint)["record"]
        out = pass_.run(reads(issues=[budget]), cfg, "2026-10-11T14:10:00Z", [first, again], mint)
        self.assertEqual([(i["item"]["number"], i["age_hours"]) for i in out["view"]["items"]["items"]
                          if i["item"]["type"] == "issue"], [(7, 0.17)])
        # An issue left out for any other reason is not carried.
        moved = {"facts": {"item": {"repo": home, "type": "issue", "number": 7}}, "title": None, "unread": "facts_unanswered"}
        out = pass_.run(reads(issues=[moved]), cfg, "2026-10-11T13:20:00Z", list(kept), mint)
        self.assertEqual([i for i in out["view"]["items"]["items"] if i["item"]["type"] == "issue"], [])
        # Only the issue the budget left out is carried: one beside it left out for another reason is not (Carbon).
        both = pass_.run(reads(issues=[an_issue(7), an_issue(8)]), cfg, "2026-10-11T15:00:00Z", [], mint)["record"]
        eight = dict(moved, facts={"item": dict(moved["facts"]["item"], number=8)})
        out = pass_.run(reads(issues=[budget, eight]), cfg, "2026-10-11T15:05:00Z", [both], mint)
        self.assertEqual([i["item"]["number"] for i in out["view"]["items"]["items"] if i["item"]["type"] == "issue"], [7])
        # Each issue is carried on its own: one the pass decided, or left out by name, keeps no other out (Carbon).
        # And one no longer listed, beside one the budget left out, is not carried: the list was read whole (Carbon).
        for issues, shown in (([an_issue(8), budget], [8, 7]), ([an_issue(8), unlisted], [8, 7]), ([moved, unlisted], [8]),
                              ([budget], [7])):
            out = pass_.run(reads(issues=issues), cfg, "2026-10-11T15:05:00Z", [both], mint)
            self.assertEqual([i["item"]["number"] for i in out["view"]["items"]["items"] if i["item"]["type"] == "issue"],
                             shown)
        # A pull request a pass missed beside a list read short starts its age again: the list is the issues' (Carbon).
        out = pass_.run(reads(pulls=[], issues=[unlisted]), cfg, "2026-10-11T15:10:00Z", [both], mint)
        missed = out["record"]
        self.assertEqual(sorted((i["item"]["type"], i["item"]["number"]) for i in out["view"]["items"]["items"]),
                         [("issue", 7), ("issue", 8)])     # both issues carried, no pull request (Astra)
        again = pass_.run(reads(issues=[an_issue(7), an_issue(8)]), cfg, "2026-10-11T15:15:00Z", [both, missed], mint)
        self.assertEqual([i["age_hours"] for i in again["view"]["items"]["items"] if i["item"]["type"] == "pull_request"],
                         [0.0])
        # A short list carries no issue the pass decided, or left out by name for another reason (Astra).
        issues_of = lambda out: [(i["item"]["number"], i["age_hours"]) for i in out["view"]["items"]["items"]
                                 if i["item"]["type"] == "issue"]
        one = pass_.run(reads(issues=[an_issue(7)]), cfg, "2026-10-11T16:00:00Z", [], mint)["record"]
        for issues, shown in (([moved, unlisted], []), ([an_issue(7), unlisted], [(7, 0.08)])):
            self.assertEqual(issues_of(pass_.run(reads(issues=issues), cfg, "2026-10-11T16:05:00Z", [one], mint)), shown)
        # An issue's age counts only passes that read it in its State: a short list before its first read, or a pass
        # that left it out by name for another reason, starts it again (Astra).
        gap = pass_.run(reads(issues=[unlisted]), cfg, "2026-10-11T15:55:00Z", [], mint)["record"]
        self.assertEqual(issues_of(pass_.run(reads(issues=[an_issue(7)]), cfg, "2026-10-11T16:00:00Z", [gap], mint)),
                         [(7, 0.0)])
        for issues in ([moved], [moved, unlisted]):     # beside a short list too (Carbon)
            gone = pass_.run(reads(issues=issues), cfg, "2026-10-11T16:05:00Z", [one], mint)["record"]
            self.assertEqual(issues_of(pass_.run(reads(issues=[an_issue(7)]), cfg, "2026-10-11T16:10:00Z", [one, gone],
                                                 mint)), [(7, 0.0)])

    def test_an_issue_list_read_short_raises_its_own_alert_and_no_other(self):  # decision 0252
        # The list read short names no item: it is kept in the record by its code, raises its alert once and no alert of
        # facts unread, and the pull request is decided. Beside an issue the budget left unread, each raises its own.
        home = support.ITEM["repo"]
        unlisted = {"facts": {"item": None}, "title": None, "unread": "issue_list_unreadable"}
        out, plain = passed(reads(issues=[an_issue(7), unlisted])), passed(reads(issues=[an_issue(7)]))
        self.assertEqual(out["record"]["left_out"], [{"item": None, "code": "issue_list_unreadable"}])
        self.assertEqual(set(out["alerts"]) ^ set(plain["alerts"]), {"issue_list_unreadable"})
        self.assertEqual([d["item"]["type"] for d in decisions(out)], ["pull_request", "issue"])
        pulls = lambda passed_: [d for d in decisions(passed_) if d["item"]["type"] == "pull_request"]
        self.assertEqual(pulls(out), pulls(plain))      # the pull request is decided as with the list whole (Carbon)
        budget = {"facts": {"item": {"repo": home, "type": "issue", "number": 8}}, "title": None, "unread": "issue_budget"}
        both = passed(reads(issues=[an_issue(7), budget, unlisted]))
        self.assertEqual(set(both["alerts"]) ^ set(plain["alerts"]), {"issue_budget_spent", "issue_list_unreadable"})

    def test_the_pass_carries_the_issues_its_reads_owe_and_read_as_left(self):  # issue 916, decision 0235
        waiting = [{"number": 7, "at": "2026-10-01T00:00:00Z"}]
        read = dict(reads(), unread_issues=[9], gone_issues=[41], waiting_issues=waiting)
        out = passed(read)
        self.assertEqual([out["record"]["reconciled"][k] for k in ("owed_issues", "left_issues", "waiting_issues")],
                         [[9], [{"number": 41, "at": NOW}], waiting])  # issue 1739 for the waiting
        self.assertEqual(set(passed()["record"]["reconciled"]) & {"owed_issues", "left_issues", "waiting_issues"}, set())

    def test_a_person_whose_login_is_an_apps_name_without_its_suffix_is_not_that_app(self):  # ruling A
        # A User named as config/defaults.json writes the Controller's App is not it, with its token or through an App.
        from tests.test_adapters import issue_event
        name = written(test_issue.SERVED)["label_apps"]["factory:triage"]
        person = (name, 77, "User")
        for via in (None, {"id": 9, "slug": "some-app"}):
            labelled = issue_event("labeled", 1, actor=person, via=via, label={"name": "factory:triage"})
            d = issue_passed(issue_through_the_port([labelled], users={name: "read"}))
            self.assertEqual((d["state"], d["outcome"], d["reason"], d.get("label")),
                             ("new", "act", "label_not_counted", "factory:triage"), via)

    def test_p34s_issue_read_by_the_port_is_deferred_on_its_linked_pull_requests(self):  # P-34, S3
        # The canary's issue through the port and the pass defers on its linked pull requests, read short. Its GraphQL
        # answer is P-34's lastEditedAt in the port's own query, built here; trial P-72 recorded that query, and
        # tests.test_adapters replays it through read() (issue 831).
        from adapters import issues
        from tests.test_adapters import body, canary, exchanges as recorded, linked_read
        repo = canary()
        rest = recorded("P-34.rest")
        own = rest[1]["response"]["body"]
        owner, name = repo.split("/")
        edited = {"number": 42, "updatedAt": own["updated_at"],
                  "lastEditedAt": body("P-34", 0)["data"]["repository"]["issue"]["lastEditedAt"],
                  "timelineItems": {"pageInfo": {"hasNextPage": False}, "nodes": []}}
        asked = {"query": issues.QUERY, "variables": {"owner": owner, "name": name, "number": 42}}
        graphql = {"request": {"via": "graphql", "call": "POST /graphql", "headers": {}, "body": asked},
                   "response": {"status": 200, "headers": {},
                                "body": {"data": {"repository": {"nameWithOwner": repo, "issue": edited}}}}}
        # The port's own word on its linked pull requests reaches the pass (Carbon).
        named = linked_read(total=1, updated=own["updated_at"], repo=repo, number=42)
        entry = issue_through_the_port(repo=repo, exchanges=[rest[1], rest[0], graphql, named, rest[1]])
        self.assertEqual((entry["facts"]["linked"], entry["facts"]["complete"]["linked"]), ([], False))
        d = issue_passed(entry, repo=repo, now="2026-11-13T09:00:00Z")
        self.assertEqual((d["state"], d["outcome"], d["reason"], d["evidence"]), (None, "defer", "facts_incomplete", ["linked"]))
        self.assertEqual(entry["title"], own["title"])
        # Read whole, the Maintainer's closed issue is declined, and nothing is done.
        none = linked_read(updated=own["updated_at"], repo=repo, number=42)
        entry = issue_through_the_port(repo=repo, exchanges=[rest[1], rest[0], graphql, none, rest[1]])
        whole = issue_passed(entry, repo=repo, now="2026-11-13T09:00:00Z")
        self.assertEqual((whole["state"], whole["outcome"], whole["reason"]), ("declined", "nothing", "closed"))


class Hub:
    """GitHub as the entry meets it: each request answered by its method and path from the table given, any number of
    times, each recorded with the credential that sent it. A request the table does not hold is refused."""

    def __init__(self, table: dict):
        self.table, self.sent = dict(table), []

    def connect(self, credential: str):
        hub = self

        class Sent:
            def send(self, req):
                hub.sent.append((credential, req))
                key = (req["method"], req["path"])
                if key not in hub.table:
                    raise github.Unanswered("asked %s %s" % key)
                return copy.deepcopy(hub.table[key])
        return Sent()


def ticking():
    """A timer a second on at each read of it."""
    told = iter(range(10 ** 6))
    return lambda: next(told)


class Entry(unittest.TestCase):
    HOME = CONTROLLER["home"]["repo"]
    RUN = "777"
    TOKEN = "ghs_entrytoken"
    CLOCK = 1_791_806_400     # 2026-10-12T12:00:00Z

    @classmethod
    def setUpClass(cls):
        cls.key = test_apply.throwaway_key().decode()

    def table(self, numbers=(), total=None, pause=404, minted=201, repo_pause=None, ceiling=NOT_FOUND, off=NOT_FOUND,
              mutants="success"):
        from tests.test_adapters import a_daily_run, a_pass, open_page, passes_listed
        config = entry.configuration(ROOT, "factory/v0.3.1")
        runs = copy.deepcopy(exchanges("P-17")[4]["response"])
        runs["body"] = {"total_count": 0, "workflow_runs": []}
        started = copy.deepcopy(exchanges("P-9")[10]["response"])
        started["body"].update(id=int(self.RUN), event="schedule", repository={"full_name": self.HOME})
        listed_runs = "/repos/%s/actions/workflows/%%s/runs?branch=main&event=workflow_dispatch&per_page=100" % self.HOME
        return {
            ("GET", "/repos/%s/installation" % self.HOME):
                {"status": 200, "headers": {}, "body": {"id": 172571064, "app_id": config["app"]["app_id"]}},
            ("POST", "/app/installations/172571064/access_tokens"):
                {"status": minted, "headers": {}, "body": {
                    "token": self.TOKEN, "permissions": dict(entry.wanted(config), metadata="read"),
                    "repository_selection": "selected", "repositories": [{"full_name": self.HOME}]}},
            # This pass's own run, running, alone on the poller's list: no records before it.
            ("GET", passes_listed([])["request"]["call"].split()[1]):
                passes_listed([a_pass(int(self.RUN), status="in_progress")])["response"],
            ("GET", listed_runs % "run.yml"): runs,
            ("GET", listed_runs % "approve.yml"): runs,
            ("POST", "/graphql"): open_page(list(numbers), total)["response"],
            ("GET", "/repos/%s/actions/runs/%s" % (self.HOME, self.RUN)): started,
            # The org's Pause, read from the home repo's list of the org's variables (issue 362): by default one that
            # names it, set to false; otherwise GitHub's refusal.
            ("GET", "/repos/%s/actions/organization-variables?per_page=100" % self.HOME):
                {"status": 200, "headers": {}, "body": {"total_count": 1, "variables": [
                    {"name": "FACTORY_PAUSED", "value": "false"}]}} if pause == 404
                else {"status": pause, "headers": {}, "body": None},
            ("GET", "/repos/%s/actions/variables/FACTORY_PAUSED" % self.HOME):
                {"status": pause if repo_pause is None else repo_pause, "headers": {}, "body": None},
            ("GET", "/repos/%s/pulls/7" % self.HOME): {"status": 502, "headers": {}, "body": None},
            ("DELETE", "/installation/token"): {"status": 204, "headers": {}, "body": None},
            ("GET", "/repos/%s/actions/variables/%s" % (self.HOME, entry.pause_.CEILING)): dict(ceiling),
            ("GET", "/repos/%s/actions/variables/%s" % (self.HOME, entry.pause_.OFF)): dict(off),
            # The daily full mutant run's latest: by default a success, so that it raises no alert (issue 2531).
            ("GET", daily.path(self.HOME, "main")):
                {"status": 200, "headers": {}, "body": {"total_count": 1, "workflow_runs": [a_daily_run(conclusion=mutants)]}}
                if mutants else {"status": 403, "headers": {}, "body": None},
        }

    def test_the_entry_hands_the_pass_the_daily_run_as_read(self):  # issue 2531
        for mutants, held, alerts in (("success", {"run": 51815928947, "conclusion": "success"}, []),
                                      ("failure", {"run": 51815928947, "conclusion": "failure"}, ["mutants_daily_failed"]),
                                      (None, daily.unread(), ["mutants_daily_unread"])):
            with self.subTest(mutants=mutants):
                code, _, files, _ = self.run_entry(Hub(self.table(mutants=mutants)))
                said = [a for a in files["pass.json"]["alerts"] if a.startswith("mutants_daily")]
                self.assertEqual((code, files["pass.json"]["mutants_daily"], said), (0, held, alerts))

    def test_the_entry_hands_the_pass_the_ceiling_variable_as_read(self):  # issue 2381
        configured = entry.configuration(ROOT, "factory/v0.3.1")["harness"]["advisory_ceiling_usd_per_day"]
        for answer, held in ((NOT_FOUND, None),
                             ({"status": 200, "headers": {}, "body": {"name": entry.pause_.CEILING, "value": "0.5"}}, 0.5),
                             ({"status": 403, "headers": {}, "body": None}, "code")):
            with self.subTest(answer=answer["status"]):
                code, _, files, _ = self.run_entry(Hub(self.table(ceiling=answer)))
                shown = files["pass.json"]["advisory_ceiling"]
                self.assertEqual(code, 0)
                self.assertEqual(shown, {"configured": configured, "variable": None, "applied": configured}
                                 if held is None else {"configured": configured, "variable": None, "applied": None,
                                                       "code": "advisory_ceiling_unreadable"} if held == "code"
                                 else {"configured": configured, "variable": held, "applied": held})

    def test_the_entry_hands_the_pass_the_off_variable_as_read(self):  # issue 2504
        for answer, held in ((NOT_FOUND, {"variable": None, "off": []}),
                             ({"status": 200, "headers": {}, "body": {"name": entry.pause_.OFF, "value": "kimi"}},
                              {"variable": ["kimi"], "off": ["kimi"]}),
                             ({"status": 403, "headers": {}, "body": None}, None)):
            with self.subTest(answer=answer["status"]):
                code, _, files, _ = self.run_entry(Hub(self.table(off=answer)))
                shown = files["pass.json"]["advisory_off"]
                self.assertEqual(code, 0)
                if held is None:
                    self.assertEqual((shown["variable"], shown["code"]), (None, "advisory_off_unreadable"))
                    self.assertIn("kimi", shown["off"])
                else:
                    self.assertEqual(shown, held)

    def run_entry(self, hub, timer=None, err=None, quiet=False, pool=1, **environ):
        # None reads by the entry's own pool (decision 1138).
        env = {"RELEASE": "factory/v0.3.1", "GITHUB_RUN_ID": self.RUN, entry.KEY: self.key}
        env.update(environ)
        slept, printed = [], io.StringIO()
        sleep = lambda seconds: slept.append((seconds, len(hub.sent)))
        self.said = io.StringIO() if err is None else err
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(printed), support.releasing(env):
            code = entry.main(["out"] if os.makedirs(os.path.join(d, "out")) is None else [], {k: v for k, v in env.items()
                                                                                              if v is not None},
                              base=d, clock=lambda: self.CLOCK, sleep=sleep, connect=hub.connect,
                              timer=None if quiet else timer if timer is not None else ticking(), err=self.said,
                              **({} if pool is None else {"pool": pool}))
            named = ["pass.json", "writes.json"] + ["view/%s.json" % v for v in entry.VIEW]
            files = {n: json.loads(pathlib.Path(d, "out", n).read_text()) for n in named
                     if pathlib.Path(d, "out", n).is_file()}
            self.modes = {n: pathlib.Path(d, "out", n).stat().st_mode & 0o777 for n in files}
        return code, printed.getvalue(), files, slept

    def test_the_entry_writes_no_number_that_is_not_finite(self):  # issue 922
        # json.dumps writes NaN as the token NaN, which is no JSON: a value that slipped past its schema fails at the
        # write, and never leaves a file another reader cannot parse.
        views = {name: {} for name in entry.VIEW}
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(entry.writes_, "plan", lambda out: {}):
            os.mkdir(os.path.join(d, "a"))
            os.mkdir(os.path.join(d, "b"))
            with self.assertRaises(ValueError):
                entry.write({"record": {"cost": float("nan")}, "view": views}, os.path.join(d, "a"))
            self.assertEqual(os.listdir(os.path.join(d, "a")), [])       # no file is made, an empty one least of all
            # Nor when the number is in a document written after others: every text is made before any file (Astra).
            os.mkdir(os.path.join(d, "c"))
            with self.assertRaises(ValueError):
                entry.write({"record": {"cost": 1.5}, "view": dict(views, **{entry.VIEW[-1]: {"cost": float("inf")}})},
                            os.path.join(d, "c"))
            self.assertEqual(os.listdir(os.path.join(d, "c")), [])
            entry.write({"record": {"cost": 1.5}, "view": views}, os.path.join(d, "b"))
            self.assertEqual(json.loads(pathlib.Path(d, "b", "pass.json").read_text()), {"cost": 1.5})

    def floor_handed(self, pulls, issues, whole=True):
        """The floor the entry hands the records port, with the open pull requests and issues listed as created."""
        handed, real = [], entry.records.runs

        def runs(*a, **k):
            handed.append(k.get("floor"))
            return real(*a, **k)

        def listed(found, listed_whole):
            def items_(transport, repo, *a, created, **k):
                created.update(found)
                return list(found), listed_whole
            return items_
        with unittest.mock.patch.object(entry.items, "open_pull_requests", listed(pulls, True)), \
                unittest.mock.patch.object(entry.items, "open_issues", listed(issues, whole)), \
                unittest.mock.patch.object(entry.records, "runs", runs):
            code, _, _, _ = self.run_entry(Hub(self.table(numbers=list(pulls))))
        self.assertEqual((code, len(handed)), (0, 1))
        return handed[0]

    def test_the_floor_is_the_oldest_listed_creation_issues_included(self):  # issue 1742
        # The issue, opened 400 days back and listed again as reopened, moves the floor to its creation less `LIFE`.
        self.assertEqual(self.floor_handed({7: "2026-10-01T00:00:00Z"}, {5: "2025-09-07T08:00:00Z", 6: "2026-10-10T00:00:00Z"}),
                         "2025-08-03T08:00:00Z")
        self.assertEqual(self.floor_handed({7: "2026-08-01T00:00:00Z"}, {5: "2026-10-10T00:00:00Z"}), "2026-06-27T00:00:00Z")
        # Every item newer than BEHIND: now less 45 days.
        self.assertEqual(self.floor_handed({7: "2026-10-10T00:00:00Z"}, {}), "2026-08-28T12:00:00Z")

    def test_a_creation_that_is_no_time_or_an_issue_list_read_short_hands_no_floor(self):  # issue 1742
        for pulls, issues in (({7: None}, {}), ({7: "2026-10-01T00:00:00Z"}, {5: "2026-10-01"})):
            self.assertIsNone(self.floor_handed(pulls, issues), (pulls, issues))
        self.assertIsNone(self.floor_handed({7: "2026-10-01T00:00:00Z"}, {5: "2026-10-01T00:00:00Z"}, whole=False))

    def test_the_entry_reads_through_the_ports_and_hands_the_pass_nothing_else(self):  # #193 ruling 10, #196 PR 2
        hub = Hub(self.table(numbers=[7]))
        code, printed, files, slept = self.run_entry(hub)
        self.assertEqual((code, printed), (0, "passed\n"))
        self.assertEqual(sorted(files), ["pass.json", "view/health.json", "view/items.json", "view/meta.json",
                                         "writes.json"])
        record = files["pass.json"]
        self.assertEqual(shared.errors(record, "pass"), [])
        self.assertEqual(shared.errors(files["writes.json"], "writes"), [])
        self.assertEqual((record["now"], record["release"], record["started_by"]),
                         ("2026-10-12T12:00:00Z", "factory/v0.3.1", "schedule"))
        # The pull request whose snapshot could not be read is left out, as one alert; no pass record before this one
        # is no wait.
        self.assertEqual((record["pull_requests"], record["issues"]), ([], []))
        self.assertIn("facts_unreadable", record["alerts"])
        self.assertEqual([s for s, _ in slept], [0])
        # The App's JWT asks for the token alone, with every read its grant allows and no write; every read after goes
        # through that token, and the last request revokes it.
        through = [(c == self.TOKEN, r["method"], r["path"]) for c, r in hub.sent]
        self.assertEqual([t for t, _, _ in through[:2]], [False, False])
        self.assertTrue(all(t for t, _, _ in through[2:]))
        self.assertEqual(through[-1], (True, "DELETE", "/installation/token"))
        asked = hub.sent[1][1]["body"]["permissions"]
        self.assertEqual(asked, {"actions": "read", "actions_variables": "read", "checks": "read", "contents": "read",
                                 "issues": "read", "metadata": "read", "pull_requests": "read"})
        self.assertEqual({m for _, m, p in through[2:] if m != "GET"}, {"POST", "DELETE"})
        self.assertEqual({p for _, m, p in through[2:] if m == "POST"}, {"/graphql"})
        # Each file it writes is its own user's alone to read.
        self.assertEqual(set(self.modes.values()), {0o600})
        # Nothing it prints is a key, a token or GitHub's.
        self.assertNotIn(self.TOKEN, printed)
        # A Pause that cannot be read is unreadable; one GitHub holds as none is no Pause.
        self.assertIs(record["context"]["paused"], False)
        for org, repo in ((403, 404), (404, 403)):
            _, _, files, _ = self.run_entry(Hub(self.table(pause=org, repo_pause=repo)))
            self.assertIsNone(files["pass.json"]["context"]["paused"], (org, repo))

    def test_a_merged_pull_requests_unmatched_write_alarms_inside_the_window_and_not_past_it(self):  # issue 787
        # A pull request a pass before read as left is read again on every pass inside the window, as one that left, so
        # the machine user's write on it that nobody matched keeps raising write_unmatched, after its merge too (decision
        # 0198); once the window passes when it was first read gone, it is read no more, and nothing alarms for it. One
        # read short is owed, and read again as gone with its first stamp; owed past the window, it is read no more.
        inside, past = "2026-10-12T09:00:00Z", "2026-10-11T05:00:00Z"
        spied = []

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded, opened):
            transport.send({"method": "GET", "path": "/repos/%s/pulls/%d" % (repo, number)})
            transport.send({"method": "GET", "path": "/repos/%s/pulls/%d/later" % (repo, number)})
            return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40

        def read(transport, item, kept, identities, apps, since):
            spied.append((item["number"], kept))
            hand = [{"by": "approver", "kind": "approval", "item": item, "key": "PRR_hand%d" % item["number"],
                     "at": "2026-10-12T10:00:00Z"}]
            return (hand if kept == entry.seen_.GONE else [], [], True)

        before = json.loads((ROOT / "examples" / "pass.json").read_text())
        before.update(now="2026-10-12T11:00:00Z", pull_requests=[])
        before["reconciled"] = {"runs": [], "passes": [], "keys": [], "items": [], "dispatched": [], "owed": [13, 14],
                                "left": [{"number": 13, "at": inside}, {"number": 14, "at": past}]}
        table = self.table(numbers=[7])
        pull = copy.deepcopy(exchanges("P-17")[4]["response"])
        pull["headers"] = {"date": "Mon, 12 Oct 2026 11:59:30 GMT", "age": "2"}
        table[("GET", "/repos/%s/pulls/7" % self.HOME)] = table[("GET", "/repos/%s/pulls/7/later" % self.HOME)] = pull
        with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(entry.passes, "records", lambda *a: [before]), \
                unittest.mock.patch.object(entry.seen_, "read", read), \
                unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)), \
                unittest.mock.patch.object(entry.applied, "effects", lambda *a, **k: {"applied": [], "read": [], "at": {}, "items": {}, "whole": True}), \
                unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: {"written": [], "read": [], "at": {}, "whole": True}):
            code, _, files, _ = self.run_entry(Hub(table))
        self.assertEqual(code, 0)
        self.assertEqual(spied, [(7, {}), (13, entry.seen_.GONE)])
        record = files["pass.json"]
        self.assertIn("write_unmatched", record["alerts"])
        self.assertEqual([e["item"] for e in record["reconciliation"] if e["alert"] == "write_unmatched"],
                         ["https://github.com/%s/pull/13" % self.HOME])
        self.assertEqual(record["reconciled"]["left"], [{"number": 13, "at": inside}])
        self.assertEqual(record["reconciled"]["owed"], [])
        self.assertEqual(shared.errors(record, "pass"), [])
        # The same pass asks the records port for the costs of the day its own clock names and what the pass records
        # before it kept (decision 0224), the older's too where the later lists no Run, and is handed the Harness's
        # configuration, which holds the day's ceiling.
        asked = []
        real = entry.records.runs

        def runs(*a, **k):
            asked.append((k.get("day"), k.get("advised")))
            return real(*a, **k)
        kept = dict(before, runs=[dict(before["runs"][0], advisory_asks=1, advisory_cost_usd=0.5)])
        with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(entry.passes, "records", lambda *a: [kept, dict(kept, runs=[])]), \
                unittest.mock.patch.object(entry.seen_, "read", read), \
                unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)), \
                unittest.mock.patch.object(entry.applied, "effects", lambda *a, **k: {"applied": [], "read": [], "at": {}, "items": {}, "whole": True}), \
                unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: {"written": [], "read": [], "at": {}, "whole": True}), \
                unittest.mock.patch.object(entry.records, "runs", runs):
            code, _, files, _ = self.run_entry(Hub(table))
        self.assertEqual(code, 0)
        run_ = kept["runs"][0]
        self.assertEqual(asked, [(files["pass.json"]["now"][:10], {(run_["run"], run_["started_at"], 1): {"advisory_asks": 1, "advisory_cost_usd": 0.5}})])
        self.assertEqual(configuration.load(ROOT, "factory/v0.3.1", "controller")["harness"],
                         json.loads((ROOT / "config" / "harness.json").read_text()))
        real = configuration._json
        for instead in ("missing.json", "../Makefile"):     # a Harness configuration not there, or no JSON, is none
            with unittest.mock.patch.object(configuration, "_json", lambda root, *p: real(root, *p[:-1], instead if p[-1] == "harness.json" else p[-1])):
                self.assertIsNone(configuration.load(ROOT, "factory/v0.3.1", "controller")["harness"], instead)
        # Nor is one nested past what the reader can follow.
        with unittest.mock.patch.object(configuration, "_json", lambda root, *p: json.loads("[" * 100000 + "]" * 100000) if p[-1] == "harness.json" else real(root, *p)):
            self.assertIsNone(configuration.load(ROOT, "factory/v0.3.1", "controller")["harness"])

    def test_each_pull_request_opened_for_an_issue_is_told_how_its_issue_stands(self):  # decision 0232
        # For each open pull request whose facts name the issue it was opened for, the entry reads that issue once,
        # however many name it, open or closed, and the Kernel's `stands` fills the fact before the pass decides. One it
        # cannot read, or that moved while it was read, leaves the fact unread; a pull request opened for no issue, or
        # left out unread, asks nothing.
        person = {"kind": "human", "name": "don-petry", "can_write": True}
        hold = {"label": "factory:hold", "action": "labeled", "by": person, "at": "2026-10-12T10:00:00Z"}
        stood = {41: {"state": "open", "label_events": [hold], "complete": {"timeline": True}},
                 43: {"state": "closed", "label_events": [], "complete": {"timeline": False}},
                 45: {"state": "open", "label_events": [], "complete": {"timeline": True}}}
        names = {7: 41, 8: 41, 9: 42, 10: None, 11: 43, 12: 44, 13: 45, 14: 46}
        asked, readers = [], []

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded, opened):
            if number == 14:
                raise github.Unanswered("no")
            # The facts port gives no word of how an issue stands (decision 0232).
            found = support.facts(item=dict(support.ITEM, number=number), opened_for=names[number])
            del found["issue_stands"]
            return found, "A title", "a" * 40

        def read(transport, repo, number, accounts):
            # The pass's own account reader, which knows the machine user, the Lenses, the queue App and the Factory's
            # Apps, tells who placed or removed each label (decision 0232).
            asked.append((repo, number, accounts is readers[-1]))
            if number == 42:
                raise github.Unanswered("no")
            if number == 44:
                raise entry.facts_.Moved("moved")
            return copy.deepcopy(stood[number])

        def passed(refused=False, whole=True, at="stood", given=read):
            asked.clear()
            plain = entry.reader

            def told(transport, config):
                identities, who, _ = plain(transport, config)
                readers.append(who)
                return identities, who, refused
            with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.issues_, at, given), \
                    unittest.mock.patch.object(entry, "reader", told), \
                    unittest.mock.patch.object(entry.seen_, "read", lambda *a: ([], [], True)), \
                    unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)), \
                    unittest.mock.patch.object(entry.applied, "effects", lambda *a, **k: {"applied": [], "read": [], "at": {}, "items": {}, "whole": True}), \
                    unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: {"written": [], "read": [], "at": {}, "whole": whole}):
                code, _, files, _ = self.run_entry(Hub(self.table(numbers=sorted(names))))
            self.assertEqual(code, 0)
            record = files["pass.json"]
            self.assertEqual(shared.errors(record, "pass"), [])
            return {e["facts"]["item"]["number"]: (e["facts"].get("issue_stands", "not given"), e["decision"]["reason"])
                    for e in record["pull_requests"]}

        got = passed()
        self.assertEqual(asked, [(self.HOME, n, True) for n in (41, 42, 43, 44, 45)])
        self.assertEqual({n: got[n][0] for n in got}, {7: "held", 8: "held", 9: None, 10: "not given", 11: "closed",
                                                        12: None, 13: "open"})
        for n in (7, 8, 11):
            self.assertEqual(got[n][1], "issue_stopped", n)
        for n in (9, 12):
            self.assertEqual(got[n][1], "issue_stands_unreadable", n)
        for n in (10, 13):
            self.assertNotIn(got[n][1], ("issue_stopped", "issue_stands_unreadable"), n)
        # An issue that moved once while read is read once more, and its read fills the fact (record 2197).
        def once(transport, repo, number, accounts, *since):
            if number == 45 and (self.HOME, 45, True) not in asked or number == 44:
                asked.append((repo, number, accounts is readers[-1]))
                moved = entry.facts_.Moved("moved")
                moved.seen, moved.told = "2026-10-12T10:00:00Z", []
                raise moved
            return read(transport, repo, number, accounts)
        got = passed(at="_stood", given=once)
        self.assertEqual((asked[-2:], got[13][0]), ([(self.HOME, 45, True)] * 2, "open"))
        self.assertEqual((asked.count((self.HOME, 44, True)), got[12]), (2, (None, "issue_stands_unreadable")))
        # While the issues' Apps cannot be told (issue_apps_unreadable), or the tracking issue's number was not read, no
        # issue is read, and each pull request opened for one defers as unread, as the issues do (issue 901).
        for unread in ({"refused": True}, {"whole": False}):
            got = passed(**unread)
            self.assertEqual(asked, [], unread)
            self.assertEqual({n: got[n] for n in got if n != 10},
                             {n: (None, "issue_stands_unreadable") for n in (7, 8, 9, 11, 12, 13)}, unread)
            self.assertEqual(got[10][0], "not given", unread)

    def test_the_entry_gathers_what_reconciliation_reads(self):  # decisions 0061, 0112
        # What each snapshot kept is handed to the seen port, each item once; the machine user's pushes are read; a pull
        # request the pass before served and that has left is read as left; and the Effects are read by what no record
        # before read. The window is a day and `not_run_seconds` back from the read.
        spied, efforts = [], {}

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded, opened):
            kept["reviews"] = "kept of %d" % number     # what a snapshot had read before it failed is not handed on
            if number == 8:
                raise github.Unanswered("no")
            transport.send({"method": "GET", "path": "/repos/%s/pulls/%d" % (repo, number)})
            transport.send({"method": "GET", "path": "/repos/%s/pulls/%d/later" % (repo, number)})
            return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40

        def read(transport, item, kept, identities, apps, since):
            spied.append((item, kept, identities, apps, since))
            return ([], [], item["number"] != 8)

        def pushes(transport, repo, approver, since, clock):
            spied.append(("pushes", repo, approver["id"], since, clock()))
            return ([], True)

        def applied_read(transport, repo, runs, since, known, sleep):
            efforts["runs"], efforts["sleeps"] = (repo, since, known), efforts.get("sleeps", []) + [sleep]
            return {"applied": [], "read": ["r_01JA7Q"], "at": {}, "items": {}, "whole": True}

        def written_read(transport, repo, branch, poller, own, since, known, sleep):
            efforts["passes"], efforts["sleeps"] = (repo, branch, poller, own, since, known), efforts.get("sleeps", []) + [sleep]
            return {"written": [], "read": [{"id": 41, "attempt": 1}], "at": {}, "whole": True}

        before = json.loads((ROOT / "examples" / "pass.json").read_text())
        before["now"] = "2026-10-12T11:00:00Z"
        served = [dict(before["pull_requests"][0], facts=dict(before["pull_requests"][0]["facts"], item=dict(
            before["pull_requests"][0]["facts"]["item"], number=n))) for n in (7, 9)]
        before["pull_requests"] = served
        # When a Run began, as the records before read it from its jobs, is handed to the records port (decision 0193):
        # the last record's word, and the one before's for a Run the last does not list.
        before["runs"][0]["began_at"] = "2026-10-11T12:05:04Z"
        # So is whether each failed Run's Engine step started, as the records before read it with its outcome (issue 757).
        before["runs"][0].update(conclusion="failure", outcome="environment", engine_started=False)
        listed = entry.records.runs

        def runs(*args, **kw):
            efforts["began"], efforts["engines"], efforts["of"] = kw["began"], kw["engines"], kw["of"]
            efforts["most"] = kw.get("most")
            efforts["sleeps"] = efforts.get("sleeps", []) + [kw["sleep"]]
            return listed(*args, **kw)
        before["reconciled"] = {"runs": [{"id": "r_01JA00", "at": "2026-10-12T11:00:00Z"}],
                                "passes": [{"id": 40, "attempt": 1, "at": "2026-10-12T11:00:00Z"}], "keys": [], "items": [],
                                "dispatched": [], "owed": [11]}
        # The last of two records says what has left: the one before it names another that has not been served since.
        older = dict(before, now="2026-10-12T10:00:00Z", reconciled=dict(before["reconciled"], owed=[], runs=[]),
                     pull_requests=[dict(served[0], facts=dict(served[0]["facts"], item=dict(served[0]["facts"]["item"], number=12)))],
                     runs=[dict(before["runs"][0], began_at="2026-10-11T12:05:01Z", engine_started=True),
                           dict(before["runs"][0], run="r_01JA5Y", began_at="2026-10-11T12:05:09Z", engine_started=True)])
        table = self.table(numbers=[7, 8])
        pull = copy.deepcopy(exchanges("P-17")[4]["response"])
        pull["headers"] = {"date": "Mon, 12 Oct 2026 11:59:30 GMT", "age": "2"}
        table[("GET", "/repos/%s/pulls/7" % self.HOME)] = pull
        table[("GET", "/repos/%s/pulls/7/later" % self.HOME)] = dict(pull, headers={"date": "Mon, 12 Oct 2026 11:59:40 GMT", "age": "0"})
        with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(entry.passes, "records", lambda *a: [older, before]), \
                unittest.mock.patch.object(entry.seen_, "read", read), unittest.mock.patch.object(entry.seen_, "pushes", pushes), \
                unittest.mock.patch.object(entry.applied, "effects", applied_read), \
                unittest.mock.patch.object(entry.records, "runs", runs), \
                unittest.mock.patch.object(entry.passes, "written", written_read):
            code, _, files, slept = self.run_entry(Hub(table))
        self.assertEqual(code, 0)
        # Each port that waits waits by the entry's own sleep, never the clock's (issue 709): the records port, then the
        # applied and written reads.
        self.assertEqual(len(efforts["sleeps"]), 3)
        for k, waited in enumerate(efforts["sleeps"]):
            waited(k + 0.5)
        self.assertEqual([s[0] for s in slept[-3:]], [0.5, 1.5, 2.5])
        self.assertEqual(efforts["began"], {("r_01JA6Z", "2026-10-11T12:05:00Z"): "2026-10-11T12:05:04Z",
                                            ("r_01JA5Y", "2026-10-11T12:05:00Z"): "2026-10-11T12:05:09Z"})
        self.assertEqual(efforts["engines"], {("r_01JA6Z", "2026-10-11T12:05:00Z"): {"engine_started": False},
                                              ("r_01JA5Y", "2026-10-11T12:05:00Z"): {"engine_started": True}})
        # The port asks when a Run began only of the open pull requests' Runs, which are listed first (decision 0196).
        self.assertEqual(efforts["of"], [{"repo": self.HOME, "type": "pull_request", "number": n} for n in (7, 8)])
        # The pass reads at most so many failed Runs' outcomes (issue 1492).
        self.assertEqual(efforts["most"], entry.records.OUTCOMES)
        since = "2026-10-11T06:00:00Z"
        item = lambda n: {"repo": self.HOME, "type": "pull_request", "number": n}
        identities, apps = spied[0][2], spied[0][3]
        self.assertEqual([s[:2] for s in spied[:4]],
                         [(item(7), {"reviews": "kept of 7"}), (item(8), None), (item(9), entry.seen_.LEFT), (item(11), entry.seen_.LEFT)])
        self.assertTrue(all(s[4] == since for s in spied[:4]))
        self.assertEqual(identities[(344165726, "Bot")], "controller")
        self.assertEqual(identities[(344166014, "Bot")], "pr-review")
        catalogue = json.loads((ROOT / "config" / "apps.json").read_text())["apps"]
        self.assertEqual(apps, {catalogue[name]["app_id"]: name for name in ("controller", "pr-review", "qa-lead")})
        self.assertEqual(spied[4], ("pushes", self.HOME, CONTROLLER["accounts"]["approver"]["id"], since, "2026-10-12T12:00:00Z"))
        self.assertEqual(efforts["runs"], (self.HOME, since, {"r_01JA00"}))
        self.assertEqual(efforts["passes"], (self.HOME, "main", "poller.yml", int(self.RUN), since, {(40, 1)}))
        record = files["pass.json"]
        # The head read beside the facts is kept, for the status on the item.
        self.assertEqual([e["head"] for e in record["pull_requests"]], ["a" * 40])
        # The read that began each snapshot is kept; one whose snapshot could not be read has none.
        self.assertEqual([r for r in record["reads"] if r["read"] == "facts"], [{"read": "facts", "date": "2026-10-12T11:59:30Z", "age": 2}])
        # What it read goes into its record, for the next pass, after what the last one carried.
        self.assertEqual(record["reconciled"]["runs"], before["reconciled"]["runs"] + [{"id": "r_01JA7Q", "at": record["now"]}])
        self.assertEqual(record["reconciled"]["passes"], before["reconciled"]["passes"] + [{"id": 41, "attempt": 1, "at": record["now"]}])
        # What it could not read is owed, read again though it leaves, and not what it did read.
        self.assertEqual(record["reconciled"]["owed"], [8])
        # Each pull request read as left for the first time, of those served or owed, is stamped with now (issue 787).
        self.assertEqual(record["reconciled"]["left"], [{"number": n, "at": record["now"]} for n in (9, 11)])
        self.assertEqual(shared.errors(record, "pass"), [])
        # A seen read not answered, and the machine user's pushes not answered, are short, never a pass that fails.
        def refused(*a, **k):
            raise github.Unanswered("no")

        def whole(transport, item, kept, identities, apps, since):
            return ([], [], True)
        for reads_, pushes_ in ((refused, pushes), (whole, refused)):
            with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.seen_, "read", reads_), unittest.mock.patch.object(entry.seen_, "pushes", pushes_), \
                    unittest.mock.patch.object(entry.applied, "effects", applied_read), \
                    unittest.mock.patch.object(entry.passes, "written", written_read):
                code, _, files, _ = self.run_entry(Hub(self.table(numbers=[7])))
            self.assertEqual(code, 0)
            self.assertIn("reconciliation_unreadable", files["pass.json"]["alerts"])
        self.assertEqual(files["pass.json"]["reconciled"]["owed"], [])
        dated_table = self.table(numbers=[7])
        dated_table[("GET", "/repos/%s/pulls/7" % self.HOME)] = pull
        dated_table[("GET", "/repos/%s/pulls/7/later" % self.HOME)] = pull
        with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(entry.seen_, "read", whole), unittest.mock.patch.object(entry.seen_, "pushes", pushes), \
                unittest.mock.patch.object(entry.applied, "effects", lambda *a, **k: {"applied": [], "read": [], "at": {}, "items": {}, "whole": True}), \
                unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: {"written": [], "read": [], "at": {}, "whole": True}):
            _, _, files, _ = self.run_entry(Hub(dated_table))
        self.assertNotIn("reconciliation_unreadable", files["pass.json"]["alerts"])
        # What was recorded and could not be read whole is short, whichever half it was.
        for runs_whole, passes_whole in ((False, True), (True, False)):
            with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.seen_, "read", whole), unittest.mock.patch.object(entry.seen_, "pushes", pushes), \
                    unittest.mock.patch.object(entry.applied, "effects", lambda *a, **k: {"applied": [], "read": [], "at": {}, "items": {}, "whole": runs_whole}), \
                    unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: {"written": [], "read": [], "at": {}, "whole": passes_whole}):
                _, _, files, _ = self.run_entry(Hub(dated_table))
            self.assertIn("reconciliation_unreadable", files["pass.json"]["alerts"], (runs_whole, passes_whole))
        # An answer with no date, or an age that is no count, gives a facts read no stamp, and fails nothing.
        for headers in ({}, {"date": "Mon, 12 Oct 2026 11:59:30 GMT", "age": "x"}):
            undated = self.table(numbers=[7])
            undated[("GET", "/repos/%s/pulls/7" % self.HOME)] = dict(pull, headers=headers)
            undated[("GET", "/repos/%s/pulls/7/later" % self.HOME)] = dict(pull, headers=headers)
            with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.seen_, "read", whole), unittest.mock.patch.object(entry.seen_, "pushes", pushes), \
                    unittest.mock.patch.object(entry.applied, "effects", applied_read), \
                    unittest.mock.patch.object(entry.passes, "written", written_read):
                code, _, files, _ = self.run_entry(Hub(undated))
            self.assertEqual(code, 0, headers)
            self.assertEqual([r for r in files["pass.json"]["reads"] if r["read"] == "facts"], [], headers)
            self.assertEqual([e["facts"]["item"]["number"] for e in files["pass.json"]["pull_requests"]], [7], headers)
        # Beginnings are kept from pass records alone, each from before this pass. With one that is neither, or with
        # none, the port is still asked, with nothing kept: every Run's jobs are read afresh.
        for held in ([older, dict(before, now="2026-10-12T12:00:00Z")], [older, dict(before, release=7)], None):
            del efforts["began"], efforts["engines"]
            with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.passes, "records", lambda *a: held), \
                    unittest.mock.patch.object(entry.seen_, "read", whole), unittest.mock.patch.object(entry.seen_, "pushes", pushes), \
                    unittest.mock.patch.object(entry.applied, "effects", applied_read), \
                    unittest.mock.patch.object(entry.records, "runs", runs), \
                    unittest.mock.patch.object(entry.passes, "written", written_read):
                self.run_entry(Hub(self.table(numbers=[7])))
            self.assertEqual(efforts["began"], {}, held and held[1]["now"])
            self.assertEqual(efforts["engines"], {}, held and held[1]["now"])
        # With no record before it, nothing is known, so everything in the window is read.
        with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(entry.passes, "records", lambda *a: None), \
                unittest.mock.patch.object(entry.seen_, "read", read), unittest.mock.patch.object(entry.seen_, "pushes", pushes), \
                unittest.mock.patch.object(entry.applied, "effects", applied_read), \
                unittest.mock.patch.object(entry.passes, "written", written_read):
            _, _, files, _ = self.run_entry(Hub(self.table(numbers=[7])))
        self.assertEqual((efforts["runs"][2], efforts["passes"][5]), (set(), set()))
        # And it cannot say what has left, so what it saw is short, though each read of it was whole.
        self.assertIn("reconciliation_unreadable", files["pass.json"]["alerts"])
        # With the records unread, behind a pass that failed and lists none, the newest records behind it fill the Runs
        # cache, and that alone (issue 1491, part 2): the pass still waits the whole read gap, knows no chain, carries no
        # yes from them and asks the advisory costs afresh. Behind, unread or not before this pass, keeps nothing.
        told = dict(before, advisory_unlisted=[{"run": "r_01JAYS", "told_at": "2026-10-12T11:30:00Z"}],
                    runs=[dict(before["runs"][0], advisory_asks=1, advisory_cost_usd=0.5)])
        for case, (held, behind, kept) in enumerate(((None, [older, told], True), ([older, dict(told, now="2026-10-12T12:00:00Z")], [older, told], True),
                                   (None, [older, dict(told, release=7)], False), (None, [], False),
                                   (None, [older, dict(told, now="2026-10-12T12:00:00Z")], False), ([older, told], None, True),
                                   # One record alone, as a read cut short keeps, and a newer one behind an older that is not one.
                                   (None, [told], True), (None, [dict(older, release=7), told], True))):
            asked, cached = [], {}

            def cache(*args, **kw):
                cached.update(kw)
                return listed(*args, **kw)
            with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.passes, "records", lambda *a: held), \
                    unittest.mock.patch.object(entry.passes, "behind", lambda *a: asked.append(a[1:]) or list(behind)), \
                    unittest.mock.patch.object(entry.seen_, "read", read), unittest.mock.patch.object(entry.seen_, "pushes", pushes), \
                    unittest.mock.patch.object(entry.applied, "effects", applied_read), \
                    unittest.mock.patch.object(entry.records, "runs", cache), \
                    unittest.mock.patch.object(entry.passes, "written", written_read):
                code, _, files, slept = self.run_entry(Hub(self.table(numbers=[7])))
            record = files["pass.json"]
            self.assertEqual(code, 0, case)
            run_ = (told["runs"][0]["run"], told["runs"][0]["started_at"])
            self.assertEqual((run_ in cached["kept"], run_ in cached["began"], cached["engines"].get(run_)),
                             (kept, kept, {"engine_started": False} if kept else None), case)
            if behind is None:      # records read whole are the records: behind is never asked
                self.assertEqual(asked, [], case)
                self.assertEqual(cached["advised"], {(run_[0], run_[1], 1): {"advisory_asks": 1, "advisory_cost_usd": 0.5}})
                continue
            self.assertEqual(asked, [(self.HOME, "main", "poller.yml", int(self.RUN))], case)
            self.assertEqual(cached["advised"], {}, case)
            self.assertEqual(slept[0][0], CONTROLLER["read_gap_seconds"], case)
            self.assertIsNone(record["context"]["passes_since"], case)
            self.assertNotIn("r_01JAYS", [e["run"] for e in record["advisory_unlisted"]], case)
            self.assertEqual(record["advisory_doubt_until"], "2026-10-12T13:00:00Z", case)

    def test_a_snapshot_that_moved_is_kept_by_its_code_and_its_writes_are_owed_once(self):  # issue 658
        # A snapshot that moved while it was read is kept in the record as `pull_moved`, one GitHub did not answer as
        # `facts_unanswered`. Moved for the first time, its writes are not read: they are owed to the next pass, and this
        # reconciliation is whole. Moved again, or after a record that cannot say, it is read short, as any is.
        spied = []

        def snapshot(raised):
            def read(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded,
                     opened):
                if number == 8:
                    raise raised
                return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40
            return read

        def read(transport, item, kept, identities, apps, since):
            spied.append(item["number"])
            return ([], [], kept is not None)

        def entry_with(raised, records):
            del spied[:]
            with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot(raised)), \
                    unittest.mock.patch.object(entry.passes, "records", lambda *a: records), \
                    unittest.mock.patch.object(entry.seen_, "read", read), \
                    unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)), \
                    unittest.mock.patch.object(entry.applied, "effects",
                                               lambda *a, **k: {"applied": [], "read": [], "at": {}, "items": {}, "whole": True}), \
                    unittest.mock.patch.object(entry.passes, "written",
                                               lambda *a, **k: {"written": [], "read": [], "at": {}, "whole": True}):
                code, _, files, _ = self.run_entry(Hub(self.table(numbers=[7, 8])))
            self.assertEqual(code, 0)
            return files["pass.json"]

        before = json.loads((ROOT / "examples" / "pass.json").read_text())
        # No issue served before, so none is owed while issues are not served (issue 916).
        before.update(now="2026-10-12T11:58:00Z", left_out=[], issues=[])
        item = {"repo": self.HOME, "type": "pull_request", "number": 8}
        once = entry_with(entry.facts_.Moved("moved"), [before])
        self.assertEqual(once["left_out"], [{"item": item, "code": "pull_moved"}])
        self.assertEqual((7 in spied, 8 in spied, once["reconciled"]["owed"]), (True, False, [8]))
        self.assertFalse({"facts_unreadable", "reconciliation_unreadable"} & set(once["alerts"]))
        older = dict(before)
        del older["left_out"]
        for previous in ([dict(before, left_out=once["left_out"])], [older]):
            again = entry_with(entry.facts_.Moved("moved"), previous)
            self.assertEqual((8 in spied, again["reconciled"]["owed"]), (True, [8]))
            self.assertLessEqual({"facts_unreadable", "reconciliation_unreadable"}, set(again["alerts"]))
        unanswered = entry_with(github.Unanswered("no"), [before])
        self.assertEqual(unanswered["left_out"], [{"item": item, "code": "facts_unanswered"}])
        self.assertLessEqual({"facts_unreadable", "reconciliation_unreadable"}, set(unanswered["alerts"]))

    def test_each_snapshot_is_read_with_the_configured_accounts_and_kept(self):  # decisions 0005, 0060
        handed = []

        whos = []

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded, opened):
            handed.append((repo, number, identities, who.approver, who.lenses, who.factory, runs_whole, clock(), opener,
                           recorded))
            whos.append(who)
            self.assertIs(with_head, True)
            return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40
        from tests.test_steps import recorded_spy
        asked = []
        with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), recorded_spy(entry, asked):
            code, _, files, _ = self.run_entry(Hub(self.table(numbers=[7])))
        # What each open pull request's model Lenses recorded is read once a pass, held to the authority table.
        authority = json.loads((ROOT / "config" / "authority.json").read_text())
        self.assertEqual(asked, [{"repo": self.HOME, "numbers": [7], "lenses": {"pr-review"}, "authority": authority}])
        self.assertEqual(code, 0)
        self.assertEqual([e["facts"]["item"]["number"] for e in files["pass.json"]["pull_requests"]], [7])
        self.assertEqual(files["view/items.json"]["items"][0]["untrusted"]["title"], "A title")
        self.assertEqual(handed, [(self.HOME, 7, {"agent": set(), "maintainer": {(36422719, "User")},
                                                  "dependency": {(49699333, "Bot")}},
                                   (281750570, "User"), {(344166014, "Bot"): "pr-review"},
                                   {(344165726, "Bot"), (344166014, "Bot")}, True, "2026-10-12T12:00:00Z", None,
                                   ({}, True, []))])
        # What the opening Runs recorded is read once a pass, for the Role the configuration names, and handed to each
        # snapshot as it was read (issue 342).
        made, seen, got = {"named": {26: [("r_01JA7Q", 36)]}, "unreadable": set(), "whole": True}, [], []

        def read_opened(transport, repo, runs, role):
            seen.append((repo, role))
            return made
        with unittest.mock.patch.object(entry.facts_, "snapshot",
                                        lambda *a, **k: got.append(k["opened"]) or snapshot(*a, **k)), \
                unittest.mock.patch.object(entry.applied, "opened", read_opened), \
                unittest.mock.patch.object(entry.facts_, "opener_role", lambda kernel: "dev-lead"):
            self.run_entry(Hub(self.table(numbers=[7])))
        self.assertEqual((seen, got), ([(self.HOME, "dev-lead")], [made]))
        self.assertIs(got[0], made)
        # The queue App's account, as the configuration holds it, is told to the account reader (issue 389).
        self.assertIsNone(whos[0].queue)
        with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(entry, "queue_of", lambda controller: (5000009, "Bot")):
            self.run_entry(Hub(self.table(numbers=[7])))
        self.assertEqual(whos[-1].queue, (5000009, "Bot"))
        # The App that opens pull requests, as the configuration names it, is said to each snapshot (issue 295).
        handed.clear()
        with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(entry, "opener", lambda *told: (12, "Bot")):
            self.run_entry(Hub(self.table(numbers=[7])))
        self.assertEqual(handed[0][8], (12, "Bot"))
        # A list of runs read short is said to each snapshot.
        table = self.table(numbers=[7])
        path = "/repos/%s/actions/workflows/run.yml/runs?branch=main&event=workflow_dispatch&per_page=100" % self.HOME
        table[("GET", path)]["body"]["total_count"] = 1
        handed.clear()
        with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot):
            self.run_entry(Hub(table))
        self.assertIs(handed[0][6], False)
        # And holds its threads to nothing recorded, not whole: a Lens Run the list missed may have recorded one.
        self.assertEqual(handed[0][9], ({}, False, []))
        # The accounts as controller/1 holds them, each by id and type; the dispatcher is the pass's token's alone.
        held = copy.deepcopy(CONTROLLER)
        held["accounts"].update(lenses=[{"lens": "pr-review", "login": "combsmith-sf-pr-review[bot]", "id": 11}],
                                agents=[{"login": "combsmith-sf-dev-lead[bot]", "id": 12}],
                                controller={"id": 13, "type": "Bot", "login": "combsmith-sf-controller[bot]"},
                                maintainer=None, approver=None, dependencies=[])
        self.assertEqual(entry.accounts(held), ({"agent": {(12, "Bot")}, "maintainer": set(), "dependency": set()},
                                                (0, "User"), {(11, "Bot"): "pr-review"},
                                                {(11, "Bot"), (12, "Bot"), (13, "Bot")}))
        self.assertEqual(entry.dispatcher(dict(CONTROLLER, accounts=dict(CONTROLLER["accounts"], workflow_token=None))),
                         (0, "Bot"))
        self.assertEqual(entry.dispatcher(config()["controller"]), (41898282, "Bot"))

    def test_the_app_that_opens_pull_requests_is_read_from_the_configuration_by_its_role(self):  # issue 295
        # In slice 1 no Role opens a pull request, so none is bound to an issue by its branch.
        loaded = entry.configuration(ROOT, "factory/v0.3.1")
        self.assertIsNone(entry.opener(loaded["controller"], loaded["kernel"], loaded["apps"]))
        # The App of the Role named for open-pull-request, by the account controller/1 holds for that Role.
        kernel = copy.deepcopy(loaded["kernel"])
        kernel["issues"]["intents"]["open-pull-request"] = {"role": "dev-lead", "app": "combsmith-sf-dev-lead"}
        apps = dict(loaded["apps"], **{"dev-lead": dict(loaded["apps"]["pr-review"], name="combsmith-sf-dev-lead")})
        held = copy.deepcopy(loaded["controller"])
        held["accounts"]["roles"]["dev-lead"] = {"id": 12, "type": "Bot", "login": "combsmith-sf-dev-lead[bot]"}
        self.assertEqual(entry.opener(held, kernel, apps), (12, "Bot"))
        # A Role named whose App, or whose App's account, cannot be told is untold, never nobody.
        unheld = copy.deepcopy(held)
        unheld["accounts"]["roles"]["dev-lead"] = None
        other = copy.deepcopy(held)
        other["accounts"]["roles"]["dev-lead"]["login"] = "combsmith-sf-pr-review[bot]"
        renamed = copy.deepcopy(held)
        renamed["accounts"]["roles"]["dev-lead"]["login"] = "another[bot]"
        for told, app_list in ((unheld, apps), (other, apps), (held, loaded["apps"]),
                               (held, dict(apps, **{"dev-lead": dict(apps["dev-lead"], name="another")})),
                               (renamed, dict(apps, **{"dev-lead": dict(apps["dev-lead"], name="another")}))):
            self.assertEqual(entry.opener(told, kernel, app_list), acceptance.UNTOLD)

    def test_the_entry_waits_out_the_read_gap_before_it_reads(self):  # decision 0043
        from tests.test_adapters import a_pass, a_record, pass_stored, pass_zip, passes_listed
        before = dict(a_record("2026-10-12T11:59:00Z"), reads=[])
        table = self.table()
        listed = passes_listed([a_pass(int(self.RUN)), a_pass(30, run_started_at="2026-10-12T11:58:00Z")])
        table[("GET", listed["request"]["call"].split()[1])] = listed["response"]
        found = pass_stored(30, pass_zip(before))
        table[("GET", found[0]["request"]["call"].split()[1])] = found[0]["response"]
        table[("GET", found[1]["request"]["call"].split()[1])] = found[2]["response"]
        hub = Hub(table)
        code, _, files, slept = self.run_entry(hub)
        self.assertEqual(code, 0)
        # The last pass's read began a minute ago: two minutes more, waited before anything but its own run and the
        # records is read.
        self.assertEqual(slept, [(120, 6)])
        self.assertEqual([r["path"].split("?")[0].rsplit("/", 1)[-1] for _, r in hub.sent[2:6]],
                         [self.RUN, "runs", "artifacts", "zip"])
        self.assertEqual(files["view/health.json"]["previous_pass_at"], "2026-10-12T11:59:00Z")
        # Records that cannot be read wait the whole gap, and the pass knows no chain.
        table[("GET", listed["request"]["call"].split()[1])] = {"status": 502, "headers": {}, "body": None}
        code, _, files, slept = self.run_entry(Hub(table))
        self.assertEqual((code, [s for s, _ in slept]), (0, [CONTROLLER["read_gap_seconds"]]))
        self.assertIsNone(files["pass.json"]["context"]["passes_since"])

    def test_a_pass_its_own_token_started_waits_for_the_run_that_woke_it_to_end(self):  # decision 0115
        # The entry reads what started it before it waits: a pass the workflow's own token dispatched waits, one a
        # schedule started does not.
        token = CONTROLLER["accounts"]["workflow_token"]
        table = self.table()
        started = table[("GET", "/repos/%s/actions/runs/%s" % (self.HOME, self.RUN))]
        _, _, _, slept = self.run_entry(Hub(table))
        self.assertEqual([s for s, _ in slept], [0])
        started["body"].update(event="workflow_dispatch", actor={"id": token["id"], "type": token["type"], "login": "github-actions[bot]"})
        _, _, _, slept = self.run_entry(Hub(table))
        self.assertEqual([s for s, _ in slept], [pass_.SUCCESSOR_WAIT])
        self.assertEqual(pass_.SUCCESSOR_WAIT, 30)

    def test_the_open_issues_are_listed_from_served_from_and_each_read_as_a_pull_request_is(self):  # S3
        # Listed from `issues.served_from`, each issue is read with the pull requests' account reader and dated as they
        # are; one not read is left out by its code, and a list read short stops the pass.
        since, spied = "2026-10-01T00:00:00Z", {"listed": [], "read": [], "who": [], "identities": [], "controller": [],
                                                "heads": [], "repo": []}
        real, head = entry.configuration, "3b8e5d1c0a9f7e6d5c4b3a291807f6e5d4c3b2a1"

        def served(root, release):
            found = real(root, release)
            found["kernel"]["issues"]["served_from"] = since
            # One App declared by its id, the Controller's, and one the configuration holds no account of.
            found["kernel"]["issues"]["label_apps"] = {"factory:triage": found["apps"]["controller"]["name"],
                                                       "factory:ready": "combsmith-sf-readiness"}
            found["kernel"]["issues"]["intents"] = dict(found["kernel"]["issues"]["intents"], **{
                "investigate-issue": {"role": "business-analyst", "app": "combsmith-sf-business-analyst"}})
            return found

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded, opened):
            spied["who"].append(who)
            return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40

        records_runs = entry.records.runs

        def answered(*a, **k):
            # The records port's own answer, kept by identity: each issue read is handed this very list (head match).
            found = records_runs(*a, **k)
            spied.setdefault("runs", []).append(found)
            return found

        listed_by_the_port = entry.items.open_issues

        def listing(listed, whole=True):
            # What GitHub lists is `listed`; the port itself leaves out what it is handed, so a number it could not be
            # handed fails as it would (Carbon).
            def open_issues(transport, repo, after, *, apart, created):
                spied["listed"].append((repo, after, apart))
                if listed is None:
                    return listed_by_the_port(transport, repo, after, apart=apart, created=created)
                if whole is None:
                    raise github.Unanswered("no")
                with unittest.mock.patch.object(entry.items, "_listed", lambda *a: (list(listed), whole)):
                    return listed_by_the_port(transport, repo, after, apart=apart, created=created)
            return open_issues

        def read(transport, repo, number, accounts, clock, *, identities, earlier, kernel, controller, base_head, opener,
                     runs, role):
            spied["read"].append((repo, number, accounts))
            spied.setdefault("openers", []).append(opener)
            # The records port's list and the Role that opens pull requests, whose Runs' pushes tell a head (head match).
            spied.setdefault("pushes", []).append((runs, role))
            spied["heads"].append(base_head)
            spied["identities"].append((identities, earlier))
            spied["controller"].append(controller)
            # Issue 3 is the Controller's tracking issue, as the port tells it by the App it is handed (decision 0233).
            if number == 3 and controller == (CONTROLLER["accounts"]["controller"]["id"], "Bot"):
                raise entry.issues_.Tracking("ours")
            spied.setdefault("kernel", []).append(kernel)
            if number == 6:
                raise entry.facts_.Moved("moved")
            if number == 9:
                raise github.Unanswered("no")
            transport.send({"method": "GET", "path": "/repos/%s/issues/%d" % (repo, number)})
            return test_issue.facts(item=dict(test_issue.ITEM, repo=repo, number=number), read_at=clock()), "Issue five"

        def entry_with(listed, whole=True, configured=served, recorded=True, tracked=True, previous=None, based=False):
            for found in spied.values():
                del found[:]
            # The passes before recorded their tracking issue's write under its number, 8, unless none is `tracked`.
            wrote = {"id": "w1", "type": "tracking_issue", "item": None, "run": None, "state": "already_applied", "key": "8",
                     "reason": None}
            written = {"written": [{"schema": "written/1", "pass": "p_01JA7Q", "release": "factory/v0.3.1",
                                    "writes": [wrote] if tracked else []}],
                       "read": [{"id": 41, "attempt": 1}], "at": {}, "whole": recorded}
            held = entry.passes.records if previous is None else (lambda *a: previous)
            table = self.table(numbers=[7])
            for number in (3, 5):
                table[("GET", "/repos/%s/issues/%d" % (self.HOME, number))] = {
                    "status": 200, "headers": {"date": "Mon, 12 Oct 2026 11:59:30 GMT", "age": "2"}, "body": {}}
            table[("GET", "/repos/%s/issues/10" % self.HOME)] = {
                "status": 200, "headers": {"date": "Mon, 12 Oct 2026 11:59:00 GMT", "age": "0"}, "body": {}}
            if based:   # the default branch and its ref, as GitHub answers them; "repo", the branch's name alone
                table[("GET", "/repos/%s" % self.HOME)] = {
                    "status": 200, "headers": {"date": "Mon, 12 Oct 2026 11:59:40 GMT", "age": "5"}, "body": {"default_branch": "main"}}
            if based is True:
                table[("GET", "/repos/%s/git/ref/heads/main" % self.HOME)] = {
                    "status": 200, "headers": {"date": "Mon, 12 Oct 2026 10:00:00 GMT", "age": "7200"},
                    "body": {"ref": "refs/heads/main", "object": {"type": "commit", "sha": head}}}
            hub = Hub(table)
            with unittest.mock.patch.object(entry, "configuration", configured), \
                    unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.items, "open_issues", listing(listed, whole)), \
                    unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: written), \
                    unittest.mock.patch.object(entry.passes, "records", held), \
                    unittest.mock.patch.object(entry.issues_, "read", read), \
                    unittest.mock.patch.object(entry, "opener", lambda *a: OPENS), \
                    unittest.mock.patch.object(entry.facts_, "opener_role", lambda kernel: "dev-lead"), \
                    unittest.mock.patch.object(entry.records, "runs", answered):
                code, printed, files, _ = self.run_entry(hub)
            spied["graphql"] = [r for _, r in hub.sent if r["path"] == "/graphql"]
            spied["repo"] = [r for _, r in hub.sent if r["path"] in ("/repos/%s" % self.HOME, "/repos/%s/git/ref/heads/main" % self.HOME)]
            return code, printed, files

        code, printed, files = entry_with([5, 6, 9])
        self.assertEqual((code, printed), (0, "passed\n"))
        record = files["pass.json"]
        # The listing is handed the number the passes recorded their tracking issue under, to leave it out (issue 901).
        self.assertEqual(spied["listed"], [(self.HOME, since, [8])])
        self.assertEqual([n for _, n, _ in spied["read"]], [5, 6, 9])
        # Each by a copy of the reader the pull requests were read with, its answers shared (decision 1138), whose
        # requests the issues' budget counts (decision 0234).
        self.assertTrue(all(who.answers is spied["who"][0].answers and vars(who).keys() == vars(spied["who"][0]).keys()
                            and isinstance(who.transport, entry.Counted) for _, _, who in spied["read"]))
        # Each is handed the account of the App that opens the Factory's pull requests, which names its work branch (#1059).
        self.assertEqual(spied["openers"], [OPENS] * 3)
        # And the one run list the pass read, with the Role that opens pull requests, whose opening Runs' records tell
        # whether a work branch's head is one the Factory pushed (the head match).
        handed = spied["pushes"]
        self.assertEqual(len(handed), 3)
        self.assertTrue(all(runs is spied["runs"][-1] for runs, _ in handed))
        self.assertEqual({role for _, role in handed}, {"dev-lead"})
        # Each is read with the pull requests' class accounts, and the pass records before this pass, here none.
        self.assertEqual(spied["identities"], [(entry.facts_.accounts_of(CONTROLLER)[0], [])] * 3)
        # And the Kernel's configuration, which says whether a draft's checks are read (decision 0217, issue 878).
        self.assertEqual([k["author_role"] for k in spied["kernel"]], [None] * 3)
        self.assertTrue(all("required_lenses" in k for k in spied["kernel"]))
        # The reader names each App the configuration holds by its account's id, as REST spells its Bot's login.
        catalogue = json.loads((ROOT / "config" / "apps.json").read_text())["apps"]
        self.assertEqual(spied["who"][0].apps, {(CONTROLLER["accounts"]["controller"]["id"], "Bot"):
                                                catalogue["controller"]["name"] + "[bot]",
                                                (CONTROLLER["accounts"]["roles"]["pr-review"]["id"], "Bot"):
                                                catalogue["pr-review"]["name"] + "[bot]",
                                                (CONTROLLER["accounts"]["roles"]["qa-lead"]["id"], "Bot"):
                                                catalogue["qa-lead"]["name"] + "[bot]"})
        # Each name the issues' Kernel is told is an App's is reserved, held by an id or not (Carbon).
        self.assertEqual(spied["who"][0].reserved, {catalogue["controller"]["name"] + "[bot]", "combsmith-sf-readiness[bot]",
                                                    "combsmith-sf-business-analyst[bot]"})
        item = lambda n: {"repo": self.HOME, "type": "issue", "number": n}
        self.assertEqual([e["decision"]["item"] for e in record["issues"]], [item(5)])
        self.assertEqual(record["left_out"], [{"item": item(6), "code": "pull_moved", "spans": []},
                                              {"item": item(9), "code": "facts_unanswered", "spans": []}])
        self.assertIn("facts_unreadable", record["alerts"])
        self.assertEqual([r for r in record["reads"] if r["read"] == "facts"], [{"read": "facts", "date": "2026-10-12T11:59:30Z", "age": 2}])
        shown = [i for i in files["view/items.json"]["items"] if i["url"].endswith("/issues/5")]
        self.assertEqual([i["untrusted"] for i in shown], [{"title": "Issue five"}])
        # Two issues read whole: each read is dated by its own first answer, so the older is never stamped as fresh as
        # the other (issue 963).
        code, _, files = entry_with([5, 10])
        self.assertEqual((code, [r for r in files["pass.json"]["reads"] if r["read"] == "facts"]),
                         (0, [{"read": "facts", "date": "2026-10-12T11:59:30Z", "age": 2},
                              {"read": "facts", "date": "2026-10-12T11:59:00Z", "age": 0}]))
        # The default branch's head is read once for the pass and handed to each issue as its `base_head`, dated as a facts
        # read; unread, each is handed none and no read of it is dated; with no issue to read it is not asked (0226, 0242).
        code, _, files = entry_with([5, 10], based=True)
        self.assertEqual((code, spied["heads"], len(spied["repo"])), (0, [head, head], 2))
        self.assertEqual([r for r in files["pass.json"]["reads"] if r["read"] == "facts"][:2],      # the repo's and the ref's
                         [{"read": "facts", "date": "2026-10-12T11:59:40Z", "age": 5},
                          {"read": "facts", "date": "2026-10-12T10:00:00Z", "age": 7200}])
        self.assertEqual((entry_with([5, 10])[0], spied["heads"], len(spied["repo"])), (0, [None, None], 1))
        code, _, files = entry_with([5, 10], based="repo")        # the repo answered, its ref not: nothing is dated for it
        self.assertEqual((code, spied["heads"], [r["date"] for r in files["pass.json"]["reads"] if r["read"] == "facts"]),
                         (0, [None, None], ["2026-10-12T11:59:30Z", "2026-10-12T11:59:00Z"]))
        for listed, whole, recorded in (([], True, True), ([5], False, True), ([5], True, False)):
            entry_with(listed, whole, recorded=recorded, based=True)
            self.assertEqual(spied["repo"], [], (listed, whole, recorded))
        # A list read short, or not answered, reads no issue; the pull requests are decided as ever, and the pass leaves
        # out one entry naming no item, by the list's code, with its alert and no other for it (decision 0252).
        for whole in (False, None):
            code, printed, files = entry_with([5], whole)
            record = files["pass.json"]
            self.assertEqual((code, printed, spied["read"], record["issues"]), (0, "passed\n", [], []), whole)
            self.assertEqual(record["left_out"], [{"item": None, "code": "issue_list_unreadable"}])
            self.assertEqual(len(record["pull_requests"]), 1)
            self.assertIn("issue_list_unreadable", record["alerts"])
            self.assertNotIn("facts_unreadable", record["alerts"])
            self.assertEqual(keyword_spans.UNLISTED, entry.reads_.UNLISTED)
        # The passes' records not read whole: the tracking issue's number may be one not read, so no issue is read, and
        # each listed is left out as unread; the pull requests are decided as ever (issue 901).
        code, printed, files = entry_with([5, 8], recorded=False)
        self.assertEqual((code, spied["read"], files["pass.json"]["issues"]), (0, [], []))
        self.assertEqual(files["pass.json"]["left_out"], [{"item": item(n), "code": "facts_unanswered", "spans": []}
                                                          for n in (5, 8)])
        self.assertEqual(len(files["pass.json"]["pull_requests"]), 1)
        # They were handed to the port as none to leave out, never as unread: it cannot take that (Carbon, Kimi).
        self.assertEqual(spied["listed"], [(self.HOME, since, ())])
        # Read whole with no tracking issue written: none is known, and each listed is read and decided (Muse, Kimi).
        code, _, files = entry_with([5], tracked=False)
        self.assertEqual((code, spied["listed"], [n for _, n, _ in spied["read"]]), (0, [(self.HOME, since, ())], [5]))
        self.assertEqual(([e["decision"]["item"] for e in files["pass.json"]["issues"]], files["pass.json"]["left_out"]),
                         ([item(5)], []))
        # This pass read no write of it, but the last record carried its number, 8: it is left out by that (Astra, Muse).
        last = json.loads((ROOT / "examples" / "pass.json").read_text())
        last.update(now="2026-10-12T11:00:00Z", pull_requests=[], reconciled={
            "runs": [], "passes": [], "items": [], "dispatched": [], "owed": [],
            "keys": [{"where": "written", "type": "tracking_issue", "key": "8", "at": "2026-10-12T11:00:00Z"}]})
        code, _, files = entry_with([8, 5], tracked=False, previous=[last])
        # Each issue is read with every record the entry read, oldest first.
        self.assertEqual([earlier for _, earlier in spied["identities"]], [[last]])
        older = dict(last, now="2026-10-12T10:57:00Z")
        entry_with([8, 5], tracked=False, previous=[last, older])
        self.assertEqual([earlier for _, earlier in spied["identities"]], [[older, last]])
        self.assertEqual((code, spied["listed"], [n for _, n, _ in spied["read"]]), (0, [(self.HOME, since, [8])], [5]))
        self.assertEqual([e["decision"]["item"] for e in files["pass.json"]["issues"]], [item(5)])
        # No record numbers the tracking issue, 3, as when its write left the records' window or its opening went
        # unanswered: it is listed, told at its own read by the App the entry hands the port, and is neither decided nor
        # left out; the others are read on (decision 0233).
        code, _, files = entry_with([3, 5, 9], tracked=False)
        self.assertEqual((code, [n for _, n, _ in spied["read"]]), (0, [3, 5, 9]))
        self.assertEqual(spied["controller"], [(CONTROLLER["accounts"]["controller"]["id"], "Bot")] * 3)
        self.assertEqual(([e["decision"]["item"] for e in files["pass.json"]["issues"]], files["pass.json"]["left_out"]),
                         ([item(5)], [{"item": item(9), "code": "facts_unanswered", "spans": []}]))
        # With no Controller App named the port is handed none, and nothing is told as its tracking issue.
        def unnamed(root, release):
            found = served(root, release)
            found["controller"]["accounts"]["controller"] = None
            return found
        code, _, files = entry_with([3, 5], tracked=False, configured=unnamed)
        self.assertEqual((code, spied["controller"], [e["decision"]["item"] for e in files["pass.json"]["issues"]]),
                         (0, [None, None], [item(3), item(5)]))
        # No date: nothing is listed, asked or read; the one GraphQL read is the pull requests' list.
        code, _, files = entry_with(None, configured=real)
        self.assertEqual((code, spied["listed"], spied["read"], files["pass.json"]["issues"]), (0, [(self.HOME, None, [8])], [], []))
        self.assertEqual(len(spied["graphql"]), 1)

    def test_the_issue_reads_stop_at_the_passs_budget_and_those_left_out_by_it_are_read_first_by_the_next(self):  # 0234
        # Seven issues listed, every pass the same. Each read sends `cost` requests through the transport the entry
        # hands the port, counted as sent, answered or not; once `max_issue_requests` are spent no further read starts.
        since, read, real = "2026-10-01T00:00:00Z", [], entry.configuration
        written = {"written": [], "read": [], "at": {}, "whole": True}

        def run(budget, cost, previous, listed=(1, 2, 3, 4, 5, 6, 7)):
            def served(root, release):
                found = real(root, release)
                found["kernel"]["issues"]["served_from"] = since
                found["controller"]["max_issue_requests"] = budget
                return found

            def snapshot(transport, repo, number, identities, who, runs_whole, clock, **k):
                return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40

            def issue(transport, repo, number, accounts, clock, *, identities, earlier, **_):
                read.append(number)
                for at in range(cost):
                    # Every other request is the account reader's permission read, which is counted too (Claude).
                    through = accounts.transport if at % 2 else transport
                    try:
                        through.send({"method": "GET", "path": "/repos/%s/issues/%d" % (repo, number)})
                    except github.Unanswered:
                        pass
                return test_issue.facts(item=dict(test_issue.ITEM, repo=repo, number=number), read_at=clock()), "An issue"
            del read[:]
            with unittest.mock.patch.object(entry, "configuration", served), \
                    unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.items, "open_issues", lambda *a, **k: (list(listed), True)), \
                    unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: written), \
                    unittest.mock.patch.object(entry.passes, "records", lambda *a: previous), \
                    unittest.mock.patch.object(entry.issues_, "read", issue):
                code, _, files, _ = self.run_entry(Hub(self.table(numbers=[7])))
            self.assertEqual(code, 0)
            record = files["pass.json"]
            # The next pass reads it as the record before it, an hour on.
            return list(read), dict(record, now="2026-10-12T11:00:00Z")
        item = lambda n: {"repo": self.HOME, "type": "issue", "number": n}
        # A budget of three, a request an issue: three read, the rest left out by the budget, each named, with the
        # budget's alert once and no alert of facts unread for them.
        first, record = run(3, 1, None)
        self.assertEqual(first, [1, 2, 3])
        self.assertEqual(record["left_out"], [{"item": item(n), "code": "issue_budget"} for n in (4, 5, 6, 7)])
        self.assertEqual(([e["decision"]["item"]["number"] for e in record["issues"]], record["alerts"].count("issue_budget_spent")),
                         ([1, 2, 3], 1))
        self.assertNotIn("facts_unreadable", record["alerts"])
        # Those the record before left out by the budget are read first, in the order it left them out, then the rest in
        # the listing's: so, the list unchanged, every issue is read within ceil(7 / 3) = 3 passes, and in every three in
        # a row after. In the listing's order among them, 7 would be passed over for good from the third pass on.
        passes = [first]
        for _ in range(5):
            got, record = run(3, 1, [record])
            passes.append(got)
        self.assertEqual(passes, [[1, 2, 3], [4, 5, 6], [7, 1, 2], [3, 4, 5], [6, 1, 2], [7, 3, 4]])
        for at in range(len(passes) - 2):
            self.assertEqual(sorted(set(sum(passes[at:at + 3], []))), [1, 2, 3, 4, 5, 6, 7], at)
        # A read already begun finishes: at two requests an issue, the second starts at two of three and ends at four;
        # the third does not start. And every pass reads one issue at least, however dear.
        self.assertEqual(run(3, 2, None)[0], [1, 2])
        self.assertEqual(run(1, 5, None)[0], [1])
        # With the budget never spent, every issue is read, and no budget's alert is raised.
        got, record = run(100, 1, None)
        self.assertEqual((got, record["left_out"], "issue_budget_spent" in record["alerts"]), ([1, 2, 3, 4, 5, 6, 7], [], False))
        # A last record that holds no left out entries, or none by the budget, gives the listing's order.
        self.assertEqual(run(3, 1, [dict(record, left_out=[{"item": item(6), "code": "facts_unanswered"}])])[0], [1, 2, 3])
        bare = dict(record)
        del bare["left_out"]
        self.assertEqual(run(3, 1, [bare])[0], [1, 2, 3])
        # Only the last record's debts are read first, never an older one's (Astra).
        owing = lambda numbers, now: dict(record, now=now, left_out=[{"item": item(n), "code": "issue_budget"} for n in numbers])
        self.assertEqual(run(1, 1, [owing([2, 3], "2026-10-12T10:00:00Z"), owing([3, 1], "2026-10-12T11:00:00Z")], listed=(1, 2, 3))[0], [3])
        # An issue the record before left out by the budget that is no longer listed is passed over; one left out twice
        # is read once; a pull request left out is no issue.
        self.assertEqual(run(3, 1, [dict(record, left_out=[{"item": item(9), "code": "issue_budget"},
                                                           {"item": item(6), "code": "issue_budget"},
                                                           {"item": item(6), "code": "issue_budget"},
                                                           {"item": dict(item(2), type="pull_request"), "code": "issue_budget"},
                                                           {"item": item(5), "code": "issue_budget"}])])[0], [6, 5, 1])
        # A last record whose list was read short is passed over: the queue is the newest one's that read the issues.
        short = dict(record, now="2026-10-12T11:00:00Z", issues=[], left_out=[{"item": None, "code": "issue_list_unreadable"}])
        self.assertEqual(run(1, 1, [owing([3, 1], "2026-10-12T10:00:00Z"), short], listed=(1, 2, 3))[0], [3])
        self.assertEqual(run(1, 1, [short], listed=(1, 2, 3))[0], [1])
        # A number listed twice is read twice, owed or not, and both are left out as listed twice, never decided (Kimi).
        got, record = run(100, 1, [dict(record, left_out=[{"item": item(6), "code": "issue_budget"}])], listed=(5, 6, 6))
        self.assertEqual((got, [e["code"] for e in record["left_out"] if e["item"] == item(6)]), ([6, 6, 5], ["listed_twice"] * 2))
        self.assertEqual([e["decision"]["item"]["number"] for e in record["issues"]], [5])

    def test_a_queues_or_a_lenss_name_declared_as_an_issues_app_refuses_the_issues_alone_and_the_pull_requests_are_decided(self):
        # The reader tells the queue App and a Lens's App by their ids, as a queue and a Lens, never as an App by its
        # name: one named for a label or an Intent could have no act read as that App's. No issue is listed, read or
        # decided, and the pass says `issue_apps_unreadable`; the pull requests are read and decided as ever (issue 901).
        real = entry.configuration
        queue = {"id": 5000009, "type": "Bot", "login": "combsmith-sf-queue[bot]"}
        renamed = {"lens": "pr-review", "login": "an-old-login[bot]", "id": CONTROLLER["accounts"]["roles"]["pr-review"]["id"]}
        other = {"lens": "coderabbit", "login": "coderabbitai[bot]", "id": 136622811}
        intent = lambda app: {"label_apps": {"factory:triage": "combsmith-sf-controller", "factory:ready": None},
                              "intents": {"investigate-issue": {"role": "business-analyst", "app": app},
                                          "judge-readiness": None, "open-pull-request": None}}
        whos, asked = [], []

        def snapshot(transport, repo, number, identities, who, *a, **k):
            whos.append(who)
            return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40

        def entry_with(issues, **accounts):
            def told(root, release):
                found = real(root, release)
                found["kernel"]["issues"] = dict(found["kernel"]["issues"], served_from="2026-10-01T00:00:00Z", **issues)
                found["controller"]["accounts"].update(accounts)
                return found
            hub = Hub(self.table(numbers=[7]))
            with unittest.mock.patch.object(entry, "configuration", told), \
                    unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.items, "open_issues", lambda t, repo, since, **k: asked.append(since) or ([], since is None)):
                code, printed, files, _ = self.run_entry(hub)
            record = files.get("pass.json", {})
            return (code, printed, "issue_apps_unreadable" in record.get("alerts", ()),
                    [e["decision"]["item"]["number"] for e in record.get("pull_requests", ())], record.get("issues"),
                    record.get("left_out"), asked[-1])
        ready = lambda name: {"label_apps": {"factory:triage": "combsmith-sf-controller", "factory:ready": name}}
        # The issues are listed as with no date, so none is; pull request 7 is decided, and nothing is written for an issue.
        # The listing is asked with no date (decision 0252: a list read short no longer stops the pass to show it).
        refused = (0, "passed\n", True, [7], [], [], None)
        # The pull requests' reader does not reserve the name that collides, whichever App's it is and wherever it is
        # declared, so no snapshot is refused for it; a name that does not collide stays reserved.
        unreserved = lambda issues, **accounts: (entry_with(issues, **accounts), whos[-1].reserved)
        refused = (refused, {"combsmith-sf-controller[bot]"})
        self.assertEqual(unreserved(ready("combsmith-sf-pr-review")), refused)
        self.assertEqual(unreserved(intent("combsmith-sf-pr-review")), refused)
        self.assertEqual(unreserved(ready("combsmith-sf-queue"), queue=queue), refused)
        self.assertEqual(unreserved(intent("combsmith-sf-queue"), queue=queue), refused)
        self.assertEqual(unreserved(ready("bors"), queue=dict(queue, login="bors[bot]")), refused)
        # A Lens is told by the login the configuration holds for it, and by the name its id is configured under.
        self.assertEqual(unreserved(ready("coderabbitai"), lenses=[other]), refused)
        self.assertEqual(unreserved(intent("coderabbitai"), lenses=[other]), refused)
        self.assertEqual(unreserved(ready("combsmith-sf-pr-review"), lenses=[renamed]), refused)
        self.assertEqual(unreserved(ready("combsmith-sf-pr-review"), lenses=[dict(renamed, lens="coderabbit")]), refused)
        # The queue, and a Lens held under no Role, are told too by the name config/apps.json gives their code, though
        # the login held for each is another.
        self.assertEqual(unreserved(ready("combsmith-sf-queue"), queue=dict(queue, login="an-old-login[bot]")), refused)
        self.assertEqual(unreserved(ready("combsmith-sf-pr-review"), lenses=[dict(renamed, id=5000010)]), refused)
        # The queue's name with no queue App held, and any other App's, are no queue's and no Lens's: the issues are
        # listed from their date, here by a listing that is whole only with no date, so no issue is read and the pull
        # requests are decided, with one entry naming no item (decision 0252).
        for issues, accounts in ((ready("combsmith-sf-queue"), {}), (ready("combsmith-sf-readiness"), {"queue": queue}),
                                 (intent("combsmith-sf-business-analyst"), {})):
            self.assertEqual(entry_with(issues, **accounts),
                             (0, "passed\n", False, [7], [], [{"item": None, "code": "issue_list_unreadable"}],
                              "2026-10-01T00:00:00Z"), issues)

    def test_the_served_issues_writes_are_read_for_reconciliation(self):  # issue 837
        # Each served issue's writes are read by the seen port as an open pull request's are, with nothing kept by a
        # snapshot, whether its facts were read or not. One whose writes cannot be read whole, or not at all, leaves
        # reconciliation short, which says so; it is not owed as a pull request is, since what is owed is read as a pull
        # request that left.
        real, spied, order = entry.configuration, [], []

        def served(root, release):
            found = real(root, release)
            found["kernel"]["issues"]["served_from"] = "2026-10-01T00:00:00Z"
            return found

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded, opened):
            return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40

        def issue_read(transport, repo, number, accounts, clock, *, identities, earlier, kernel, controller, base_head, opener,
                           runs, role):
            if number == 6:
                raise entry.facts_.Moved("moved")
            # Issue 8 is the Controller's tracking issue, told at its own read: it is no served issue, and its writes
            # are not read (decision 0233, as decision 0230 leaves to it).
            if number == 8:
                raise entry.issues_.Tracking("ours")
            return test_issue.facts(item=dict(test_issue.ITEM, repo=repo, number=number), read_at=clock()), "An issue"
        before = json.loads((ROOT / "examples" / "pass.json").read_text())
        before["now"] = "2026-10-12T11:00:00Z"
        before["pull_requests"] = [dict(before["pull_requests"][0], facts=dict(before["pull_requests"][0]["facts"], item=dict(
            before["pull_requests"][0]["facts"]["item"], number=7)))]
        before["reconciled"] = {"runs": [], "passes": [], "keys": [], "items": [], "dispatched": [], "owed": []}
        before["issues"] = []   # none served before: no issue has left (issue 916)

        def entry_with(short=(), unanswered=(), wrote=(), recorded=True):
            del spied[:], order[:]

            def read(transport, item, kept, identities, apps, since):
                spied.append((item, kept, since, identities, apps))
                order.append("seen")
                if item["number"] in unanswered:
                    raise github.Unanswered("no")
                # What a Factory identity wrote on the issue, where the port is handed the identities to tell it by.
                writes = [{"by": by, "kind": "label", "item": dict(item), "key": None, "at": "2026-10-12T11:30:00Z"}
                          for by in set(identities.values()) & set(wrote)] if item["type"] == "issue" else []
                return (writes, [], item["number"] not in short)
            with unittest.mock.patch.object(entry, "configuration", served), \
                    unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.items, "open_issues", lambda transport, repo, after, **k: (
                        order.append("listed") or [5, 6, 8], True)), \
                    unittest.mock.patch.object(entry.issues_, "read", issue_read), \
                    unittest.mock.patch.object(entry.passes, "records", lambda *a: [before]), \
                    unittest.mock.patch.object(entry.seen_, "read", read), \
                    unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)), \
                    unittest.mock.patch.object(entry.applied, "effects", lambda *a, **k: order.append("applied") or {
                        "applied": [], "read": [], "at": {}, "items": {}, "whole": True}), \
                    unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: order.append("passes") or {
                        "written": [], "read": [], "at": {}, "whole": recorded}):
                code, _, files, _ = self.run_entry(Hub(self.table(numbers=[7])))
            self.assertEqual(code, 0)
            return files["pass.json"]
        item = lambda kind, n: {"repo": self.HOME, "type": kind, "number": n}
        record = entry_with()
        self.assertEqual([s[:2] for s in spied], [(item("pull_request", 7), {}), (item("issue", 5), None), (item("issue", 6), None)])
        # The passes' records are read before the issues are listed, for the tracking issue's numbers; the Runs' Effects
        # after every write is seen, as a Run still running may record what it wrote in between (security read).
        self.assertEqual(order, ["passes", "listed", "seen", "seen", "seen", "applied"])
        self.assertEqual({s[2] for s in spied}, {"2026-10-11T06:00:00Z"})
        self.assertNotIn("reconciliation_unreadable", record["alerts"])
        self.assertNotIn("write_unmatched", record["alerts"])
        # An issue's writes are told by the identities and the Apps a pull request's are, and what the port gives of
        # them reaches reconciliation: the Controller's label on a served issue, which no Effect recorded, is the alert,
        # named by the issue's page.
        self.assertEqual([s[3:] for s in spied[1:]], [spied[0][3:]] * 2)
        self.assertEqual(spied[0][3][(CONTROLLER["accounts"]["controller"]["id"], "Bot")], "controller")
        record = entry_with(wrote=("controller",))
        self.assertIn("write_unmatched", record["alerts"])
        self.assertEqual([(e["by"], e["write"], e["item"]) for e in record["reconciliation"]],
                         [("controller", "label", "https://github.com/%s/issues/%d" % (self.HOME, n)) for n in (5, 6)])
        for missed in ({"short": (5,)}, {"unanswered": (5,)}, {"short": (6,)}):
            record = entry_with(**missed)
            self.assertIn("reconciliation_unreadable", record["alerts"], missed)
            self.assertEqual(record["reconciled"]["owed"], [], missed)
        # What an issue read short gives still reaches reconciliation: the Controller's label read before the read fell
        # short is the alert, beside the shortness (Astra).
        record = entry_with(short=(5,), wrote=("controller",))
        self.assertTrue({"write_unmatched", "reconciliation_unreadable"} <= set(record["alerts"]))
        self.assertEqual([e["item"] for e in record["reconciliation"] if e["alert"] == "write_unmatched"],
                         ["https://github.com/%s/issues/%d" % (self.HOME, n) for n in (5, 6)])
        # A pull request read short is owed still, and an issue beside it changes nothing of that, read whole, short or
        # unanswered (Astra).
        self.assertEqual(entry_with(short=(7,))["reconciled"]["owed"], [7])
        for missed in ({"short": (7, 5)}, {"short": (7,), "unanswered": (5,)}):
            record = entry_with(**missed)
            self.assertIn("reconciliation_unreadable", record["alerts"], missed)
            self.assertEqual(record["reconciled"]["owed"], [7], missed)
        # While the passes' records are not read whole, the tracking issue's number is not read, and that issue could be
        # among those listed: no issue's writes are read, and reconciliation is short by the records alone (issue 901).
        record = entry_with(recorded=False)
        self.assertEqual([s[0] for s in spied], [item("pull_request", 7)])
        self.assertIn("reconciliation_unreadable", record["alerts"])

    def test_an_issue_that_left_is_read_with_its_close_and_one_read_short_is_owed(self):  # issue 916, decision 0235
        # Issue 41 was served by the pass before and is no longer listed: it has left, closed between the passes, and
        # its writes are read as a pull request's that left are, with its close. A Factory label on it, or its close,
        # that no Effect recorded is the alert. Read whole, it is kept as left, stamped, and read as gone while the
        # window holds it; read short, it is owed to the next pass. Where the issues were not listed, every issue served
        # or owed before is owed again, and reconciliation is short.
        real, spied = entry.configuration, []

        def served(root, release):
            found = real(root, release)
            found["kernel"]["issues"]["served_from"] = "2026-10-01T00:00:00Z"
            return found

        def off(root, release):
            found = real(root, release)
            found["kernel"]["issues"]["served_from"] = None
            return found

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded, opened):
            return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40

        failing = []
        told = []

        def issue_read(transport, repo, number, accounts, clock, *, identities, **_):
            if number in failing:
                raise github.Unanswered("no")
            if number in told:
                raise entry.issues_.Tracking("told at its own read")
            return test_issue.facts(item=dict(test_issue.ITEM, repo=repo, number=number), read_at=clock()), "An issue"
        example = json.loads((ROOT / "examples" / "pass.json").read_text())
        example["pull_requests"] = [dict(example["pull_requests"][0], facts=dict(example["pull_requests"][0]["facts"],
                                                                                 item=dict(example["pull_requests"][0]["facts"]["item"], number=7)))]
        held, handed, probes = {"runs": [], "passes": [], "keys": [], "items": [], "dispatched": [], "owed": []}, [], []

        def entry_with(before, short=(), wrote=(), recorded=True, serving="2026-10-01T00:00:00Z", listing=(5,), tracked=(),
                       unanswered=(), ended=(), repo=True, whole=True, older=()):
            del spied[:], handed[:], probes[:]
            answers = list(repo) if isinstance(repo, tuple) else None

            def probe(transport, home):
                probes.append(home)
                return answers.pop(0) if answers is not None else repo
            tracking = [{"schema": "written/1", "pass": "p_01JA7Q", "release": "factory/v0.3.1",
                         "writes": [{"id": "w%d" % n, "type": "tracking_issue", "item": None, "run": None,
                                     "state": "already_applied", "key": str(n), "reason": None} for n in tracked]}]
            dated = lambda root, release: dict(served(root, release)) if serving else off(root, release)

            def read(transport, item, kept, identities, apps, since, **kw):
                spied.append((item["type"], item["number"], kept))
                handed.append((item["number"], dict(kw, told="told") if "told" in kw else kw))
                if item["number"] in unanswered:
                    raise github.Unanswered("no")
                if item["number"] in ended:
                    # As the port does: whole only where the repo was read, and then told with its answer.
                    if kw["repo_read"]:
                        kw["told"].append({"item": dict(item), "answer": 404})
                    return ([], [], kw["repo_read"])
                writes = [{"by": by, "kind": kind, "item": dict(item), "key": None, "at": "2026-10-12T11:30:00Z"}
                          for by in set(identities.values()) & set(wrote) for kind in ("label", "close")] \
                    if item["type"] == "issue" and kept is not None else []
                return (writes, [], item["number"] not in short)
            with unittest.mock.patch.object(entry, "configuration", dated), \
                    unittest.mock.patch.object(entry.seen_, "repo_read", probe), \
                    unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry.items, "open_issues", lambda transport, repo, after, **k: ([n for n in listing if n not in k.get("apart", ())] if after else [], whole)), \
                    unittest.mock.patch.object(entry.issues_, "read", issue_read), \
                    unittest.mock.patch.object(entry.passes, "records", lambda *a: list(older) + [before]), \
                    unittest.mock.patch.object(entry.seen_, "read", read), \
                    unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)), \
                    unittest.mock.patch.object(entry.applied, "effects",
                                               lambda *a, **k: {"applied": [], "read": [], "at": {}, "items": {}, "whole": True}), \
                    unittest.mock.patch.object(entry.passes, "written",
                                               lambda *a, **k: {"written": tracking if tracked else [], "read": [], "at": {},
                                                                "whole": recorded}):
                code, _, files, _ = self.run_entry(Hub(self.table(numbers=[7])))
            self.assertEqual(code, 0)
            return files["pass.json"]
        issue = lambda n: dict(example["issues"][0], facts=dict(example["issues"][0]["facts"],
                                                                item=dict(example["issues"][0]["facts"]["item"], number=n)))
        before = dict(example, now="2026-10-12T11:00:00Z", issues=[issue(5), issue(41)], left_out=[], reconciled=dict(held))
        record = entry_with(before)
        self.assertEqual([s for s in spied if s[0] == "issue"], [("issue", 41, entry.seen_.LEFT), ("issue", 5, None)])
        self.assertEqual((record["reconciled"]["left_issues"], "owed_issues" in record["reconciled"]),
                         ([{"number": 41, "at": record["now"]}], False))
        self.assertNotIn("reconciliation_unreadable", record["alerts"])
        # The Controller's label on it, and its close, which no Effect recorded, are the alert.
        record = entry_with(before, wrote=("controller",))
        self.assertIn("write_unmatched", record["alerts"])
        self.assertEqual(sorted({e["write"] for e in record["reconciliation"]}), ["close", "label"])
        # One a pass before left out unread is served by it, and is read as left too.
        unread = dict(before, issues=[issue(5)], left_out=[{"item": issue(41)["facts"]["item"], "code": "facts_unanswered"}])
        entry_with(unread)
        self.assertIn(("issue", 41, entry.seen_.LEFT), spied)
        # The last pass's record says what it served and left out, never an older one's (pull request 1124).
        earlier = dict(before, now="2026-10-12T10:57:00Z", issues=[issue(5)], left_out=[])
        earlier["pass"] = "p_01JA7N"
        entry_with(before, older=(earlier,))
        self.assertIn(("issue", 41, entry.seen_.LEFT), spied)
        entry_with(unread, older=(earlier,))
        self.assertIn(("issue", 41, entry.seen_.LEFT), spied)
        # Nor is what an older pass served, or left out, read again: the last pass read it as served.
        for older in (dict(earlier, issues=[issue(5), issue(41)]),
                      dict(earlier, left_out=[{"item": issue(41)["facts"]["item"], "code": "facts_unanswered"}])):
            entry_with(dict(before, issues=[issue(5)]), older=(older,))
            self.assertEqual([s for s in spied if s[1] == 41], [], older)
        # Read short, it is owed as well as kept as left, as a pull request is, and reconciliation is short; the next pass
        # reads it again, as gone while the window holds its stamp, or as left where only owed.
        record = entry_with(before, short=(41,))
        self.assertEqual((record["reconciled"]["owed_issues"], record["reconciled"]["left_issues"]),
                         ([41], [{"number": 41, "at": record["now"]}]))
        self.assertIn("reconciliation_unreadable", record["alerts"])
        owing = dict(before, issues=[issue(5)], reconciled=dict(held, owed_issues=[41]))
        entry_with(owing)
        self.assertIn(("issue", 41, entry.seen_.LEFT), spied)
        # Kept as left inside the window, it is read as gone; past the window it is read no more.
        kept = dict(before, issues=[issue(5)], reconciled=dict(held, left_issues=[{"number": 41, "at": "2026-10-12T10:00:00Z"}]))
        record = entry_with(kept)
        self.assertIn(("issue", 41, entry.seen_.GONE), spied)
        self.assertEqual(record["reconciled"]["left_issues"], [{"number": 41, "at": "2026-10-12T10:00:00Z"}])
        old = dict(kept, reconciled=dict(held, left_issues=[{"number": 41, "at": "2026-10-01T10:00:00Z"}]))
        record = entry_with(old)
        self.assertEqual([s for s in spied if s[1] == 41], [])
        self.assertNotIn("left_issues", record["reconciled"])
        # The issues not listed, for want of the tracking issue's number: every issue served, owed or kept as left before
        # is owed again, those owed before first, none is read, and reconciliation is short.
        both = dict(before, reconciled=dict(held, owed_issues=[9], left_issues=[{"number": 12, "at": "2026-10-12T10:00:00Z"}]))
        record = entry_with(both, recorded=False)
        self.assertEqual([s for s in spied if s[0] == "issue"], [])
        self.assertEqual(record["reconciled"]["owed_issues"], [9, 5, 12, 41])
        self.assertIn("reconciliation_unreadable", record["alerts"])
        # So with issues served no more, its records read whole: the issues served before are owed, and it is short.
        record = entry_with(before, serving=None)
        self.assertEqual((record["reconciled"]["owed_issues"], [s for s in spied if s[0] == "issue"]), ([5, 41], []))
        self.assertIn("reconciliation_unreadable", record["alerts"])
        # So too where the issue owed is stamped inside the window (issue 1780).
        inside = dict(before, issues=[], reconciled=dict(held, owed_issues=[9],
                                                         waiting_issues=[{"number": 9, "at": "2026-10-12T10:30:00Z"}]))
        record = entry_with(inside, serving=None)
        self.assertEqual((record["reconciled"]["owed_issues"], "reconciliation_unreadable" in record["alerts"]), ([9], True))
        # And with nothing served before or owed there is nothing to owe, and nothing short.
        record = entry_with(dict(before, issues=[]), serving=None)
        self.assertNotIn("owed_issues", record["reconciled"])
        self.assertNotIn("reconciliation_unreadable", record["alerts"])
        # So with the issue list read short: no issue that left can be told, and one it listed is no tracking issue, so
        # every issue served before is owed, none is read, and reconciliation is short (decision 0252).
        record = entry_with(before, listing=(41,), whole=False)
        self.assertEqual((record["reconciled"]["owed_issues"], [s for s in spied if s[0] == "issue"]), ([5, 41], []))
        self.assertIn("reconciliation_unreadable", record["alerts"])
        # The tracking issue, left out unread by a pass that could not tell it, is never read as one that left (Claude).
        record = entry_with(dict(before, left_out=[{"item": issue(9)["facts"]["item"], "code": "facts_unanswered"}]),
                            tracked=(9,), listing=(5, 9))
        self.assertEqual([s for s in spied if s[1] == 9], [])
        self.assertNotIn("owed_issues", record["reconciled"])
        # Nor where no record numbers it and its own read tells it, listed again (codex).
        told.append(9)
        record = entry_with(dict(before, left_out=[{"item": issue(9)["facts"]["item"], "code": "facts_unanswered"}]),
                            listing=(5, 9))
        del told[:]
        self.assertEqual(([s for s in spied if s[1] == 9], "owed_issues" in record["reconciled"]), ([], False))
        # Owed, or kept as left, by a pass that could not tell it, it is never read as left either (Muse).
        # Owed with a stamp from before the window, its stamp leaves with it and keeps nothing short (Astra, 1780).
        for held_ in (dict(held, owed_issues=[9]), dict(held, left_issues=[{"number": 9, "at": "2026-10-12T10:00:00Z"}]),
                      dict(held, owed_issues=[9], waiting_issues=[{"number": 9, "at": "2026-09-01T00:00:00Z"}])):
            record = entry_with(dict(before, reconciled=held_), tracked=(9,), listing=(5, 9))
            self.assertEqual(([s for s in spied if s[1] == 9], "owed_issues" in record["reconciled"],
                              "waiting_issues" in record["reconciled"], "reconciliation_unreadable" in record["alerts"],
                              [e for e in record["reconciliation"] if e["alert"] == "issue_waiting_long"]),
                             ([], False, False, False, []), held_)
        record = entry_with(dict(before, issues=[], reconciled=held_), tracked=(9,), listing=(9,), whole=False)
        self.assertEqual(("waiting_issues" in record["reconciled"], "reconciliation_unreadable" in record["alerts"]), (False,) * 2)
        # Owed and listed again, it is read once, as served (Muse).
        entry_with(dict(before, issues=[issue(5)], reconciled=dict(held, owed_issues=[41])), listing=(5, 41))
        self.assertEqual([s for s in spied if s[1] == 41], [("issue", 41, None)])
        # Owed and stamped inside the window, it is read once, as gone: read short it stays owed, read whole the debt is
        # paid and the stamp kept; a write on it then is still the alert (Claude, Astra).
        both = dict(before, issues=[issue(5)], reconciled=dict(held, owed_issues=[41],
                                                               left_issues=[{"number": 41, "at": "2026-10-12T10:00:00Z"}]))
        record = entry_with(both, short=(41,))
        self.assertEqual([s for s in spied if s[1] == 41], [("issue", 41, entry.seen_.GONE)])
        self.assertEqual(record["reconciled"]["owed_issues"], [41])
        record = entry_with(both, wrote=("controller",))
        self.assertEqual((record["reconciled"]["left_issues"], "owed_issues" in record["reconciled"]),
                         ([{"number": 41, "at": "2026-10-12T10:00:00Z"}], False))
        self.assertIn("write_unmatched", record["alerts"])
        # Owed with its stamp past the window, it is read as left again and stamped anew, never dropped unread (Kimi).
        stale = dict(both, reconciled=dict(held, owed_issues=[41], left_issues=[{"number": 41, "at": "2026-10-01T10:00:00Z"}]))
        record = entry_with(stale)
        self.assertEqual([s for s in spied if s[1] == 41], [("issue", 41, entry.seen_.LEFT)])
        self.assertEqual(record["reconciled"]["left_issues"], [{"number": 41, "at": record["now"]}])
        # Served again after its stamp, reopened, and closed once more, it is read as left with its new close and stamped
        # anew (security); listed again, it is read once, as served (Claude).
        reopened = dict(before, reconciled=dict(held, left_issues=[{"number": 41, "at": "2026-10-12T10:00:00Z"}]))
        record = entry_with(reopened)
        self.assertEqual([s for s in spied if s[1] == 41], [("issue", 41, entry.seen_.LEFT)])
        self.assertEqual(record["reconciled"]["left_issues"], [{"number": 41, "at": record["now"]}])
        served_again = entry_with(reopened, listing=(5, 41))
        self.assertEqual([s for s in spied if s[1] == 41], [("issue", 41, None)])
        # Served again, it keeps no stamp, so a pass between that cannot list the issues owes it, and the next reads it as
        # left with its new close, stamped anew (Kimi, Astra).
        self.assertNotIn("left_issues", served_again["reconciled"])
        unlisted = entry_with(dict(served_again, now="2026-10-12T11:00:00Z"), serving=None)
        record = entry_with(dict(unlisted, now="2026-10-12T11:00:00Z"))
        self.assertEqual([s for s in spied if s[1] == 41], [("issue", 41, entry.seen_.LEFT)])
        self.assertEqual(record["reconciled"]["left_issues"], [{"number": 41, "at": record["now"]}])
        # So too where it was listed but its own read failed, and it was left out unread (Claude).
        failing.append(41)
        left_unread = entry_with(reopened, listing=(5, 41))
        del failing[:]
        self.assertEqual(([e["code"] for e in left_unread["left_out"]], "left_issues" in left_unread["reconciled"]),
                         (["facts_unanswered"], False))
        # Not listed, a stamp past the window is owed no more (Claude).
        record = entry_with(dict(before, issues=[], reconciled=dict(held, left_issues=[{"number": 41, "at": "2026-10-01T10:00:00Z"}])),
                            serving=None)
        self.assertNotIn("owed_issues", record["reconciled"])
        # An open issue served now and read short is not owed: the next pass reads it as served, or as left.
        record = entry_with(before, short=(5,))
        self.assertEqual(("owed_issues" in record["reconciled"], "reconciliation_unreadable" in record["alerts"]), (False, True))
        # One served before and one owed, both gone from the listing, are each read as left in the same pass (Astra).
        record = entry_with(dict(before, reconciled=dict(held, owed_issues=[9])))
        self.assertEqual([s for s in spied if s[0] == "issue"], [("issue", 9, entry.seen_.LEFT),
                                                                  ("issue", 41, entry.seen_.LEFT), ("issue", 5, None)])
        # Read short with a write on it, the write still reaches reconciliation, and the issue is owed (Astra).
        record = entry_with(before, short=(41,), wrote=("controller",))
        self.assertEqual((record["reconciled"]["owed_issues"], "write_unmatched" in record["alerts"]), ([41], True))
        self.assertEqual(sorted(e["write"] for e in record["reconciliation"] if e["item"].endswith("/issues/41")
                                and e["alert"] != "issue_waiting_long"), ["close", "label"])
        # Its read not answered, as left or as gone, it is owed, and reconciliation is short (Kimi).
        for start in (before, kept):
            record = entry_with(start, unanswered=(41,))
            self.assertEqual((record["reconciled"]["owed_issues"], "reconciliation_unreadable" in record["alerts"]), ([41], True))
        # A second pass with the issues still not listed keeps owing it, and stays short (Astra).
        first = entry_with(before, serving=None)
        record = entry_with(dict(first, now=before["now"], issues=[], left_out=[]), serving=None)
        self.assertEqual((record["reconciled"]["owed_issues"], "reconciliation_unreadable" in record["alerts"]), ([5, 41], True))
        # The repo is read once for the issues that left, before their reads, and handed to each of them, never to an open
        # one's; one not found ends whole where the repo was read, named once as information, the repo read once more
        # after them; it is owed where the repo was not read, before or after (decision 1145).
        gone = lambda n: {"alert": "issue_gone", "by": None, "write": "other", "key": "404",
                          "item": "https://github.com/%s/issues/%d" % (self.HOME, n)}
        record = entry_with(before)
        self.assertEqual((probes, handed), ([self.HOME], [(7, {}), (41, {"repo_read": True, "told": "told"}), (5, {})]))
        record = entry_with(before, ended=(41,))
        self.assertEqual((probes, handed), ([self.HOME] * 2, [(7, {}), (41, {"repo_read": True, "told": "told"}), (5, {})]))
        self.assertEqual(("owed_issues" in record["reconciled"], record["alerts"], record["reconciliation"]), (False, [], [gone(41)]))
        record = entry_with(kept, ended=(41,))
        self.assertEqual(("owed_issues" in record["reconciled"], record["reconciliation"], len(probes)), (False, [gone(41)], 2))
        two = dict(before, reconciled=dict(held, owed_issues=[9]))
        record = entry_with(two, ended=(9, 41))
        self.assertEqual((record["reconciliation"], len(probes)), ([gone(9), gone(41)], 2))
        for start in (before, kept):
            # Not read before the reads, the issue is owed whatever a later read of the repo answers (Carbon), and
            # named only as owed from before the window (issue 1780).
            for repo in (False, (True, False), (False, True)):
                record = entry_with(start, ended=(41,), repo=repo)
                self.assertEqual((record["reconciled"]["owed_issues"], "reconciliation_unreadable" in record["alerts"],
                                  [e["alert"] for e in record["reconciliation"]]), ([41], True, ["issue_waiting_long"]), repo)
        # So too where its stamp, from the record two back, is inside the window.
        record = entry_with(before, ended=(41,), repo=(True, False), older=(earlier,))
        self.assertEqual((record["reconciled"]["owed_issues"], "reconciliation_unreadable" in record["alerts"],
                          record["reconciliation"]), ([41], True, []))
        # Nothing left, nothing kept as left: the repo is not read.
        entry_with(dict(before, issues=[issue(5)]))
        self.assertEqual(probes, [])

    def budgeted(self, before, budget, listing=(5,), issue_cost=0, short=(), cost=1, whole=True, earlier=(),
                 wrote=()) -> tuple:
        """`(the pass record, each issue's seen read in order as (number, kind))` of a pass with `max_issue_requests`
        of `budget`, `listing` the open issues, `cost` requests to each issue's seen read, and `earlier` the records
        before `before`, oldest first."""
        real, reads = entry.configuration, []

        def served(root, release):
            found = real(root, release)
            found["kernel"]["issues"]["served_from"] = "2026-10-01T00:00:00Z"
            found["controller"]["max_issue_requests"] = budget
            return found

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, **k):
            return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40

        def issue_read(transport, repo, number, accounts, clock, **_):
            for _ in range(issue_cost):
                try:
                    transport.send({"method": "GET", "path": "/repos/%s/issues/%d" % (repo, number)})
                except github.Unanswered:
                    pass
            return test_issue.facts(item=dict(test_issue.ITEM, repo=repo, number=number), read_at=clock()), "An issue"

        def read(transport, item, kept, identities, apps, since, **kw):
            if item["type"] == "issue":
                reads.append((item["number"], kept))
                for _ in range(cost):
                    try:
                        transport.send({"method": "GET", "path": "/repos/%s/issues/%d/timeline" % (self.HOME, item["number"])})
                    except github.Unanswered:
                        pass
            writes = [{"by": "controller", "kind": "label", "item": dict(item), "key": None, "at": "2026-10-12T11:30:00Z"}
                      ] if item["type"] == "issue" and item["number"] in wrote else []
            return (writes, [], item["number"] not in short)
        with unittest.mock.patch.object(entry, "configuration", served), \
                unittest.mock.patch.object(entry.seen_, "repo_read", lambda *a: True), \
                unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(entry.items, "open_issues", lambda *a, **k: (list(listing), whole)), \
                unittest.mock.patch.object(entry.issues_, "read", issue_read), \
                unittest.mock.patch.object(entry.passes, "records", lambda *a: list(earlier) + [before]), \
                unittest.mock.patch.object(entry.seen_, "read", read), \
                unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)), \
                unittest.mock.patch.object(entry.applied, "effects",
                                           lambda *a, **k: {"applied": [], "read": [], "at": {}, "items": {}, "whole": True}), \
                unittest.mock.patch.object(entry.passes, "written",
                                           lambda *a, **k: {"written": [], "read": [], "at": {}, "whole": True}):
            code, _, files, _ = self.run_entry(Hub(self.table(numbers=[7])))
        self.assertEqual(code, 0)
        return files["pass.json"], reads

    def test_the_issues_read_as_left_stop_at_the_passs_budget_and_the_rest_are_owed(self):  # issue 997, decision 0235
        # Issue 5 is served; 41 to 44 were served by the pass before and have left. Each issue's seen read sends one
        # request; those of the issues that left are counted against `max_issue_requests`, apart from the issues' reads.
        spied = []
        example = json.loads((ROOT / "examples" / "pass.json").read_text())
        example["pull_requests"] = [dict(example["pull_requests"][0], facts=dict(example["pull_requests"][0]["facts"],
                                                                                 item=dict(example["pull_requests"][0]["facts"]["item"], number=7)))]
        held = {"runs": [], "passes": [], "keys": [], "items": [], "dispatched": [], "owed": []}

        def run(before, budget, **kw):
            record, reads = self.budgeted(before, budget, **kw)
            spied[:] = [r for r in reads if r[1] is not None]
            return record
        issue = lambda n: dict(example["issues"][0], facts=dict(example["issues"][0]["facts"],
                                                                item=dict(example["issues"][0]["facts"]["item"], number=n)))
        before = dict(example, now="2026-10-12T11:00:00Z", issues=[issue(n) for n in (5, 41, 42, 43, 44)], left_out=[],
                      reconciled=dict(held))
        # A budget of three: three are read as left and stamped; the fourth is not read, nor stamped, but owed, and
        # reconciliation is short, though issue 5 waits in the window.
        record = run(before, 3, earlier=[dict(before, now="2026-10-12T10:00:00Z")])
        self.assertEqual(spied, [(n, entry.seen_.LEFT) for n in (41, 42, 43)])
        self.assertEqual((record["reconciled"]["owed_issues"], [e["number"] for e in record["reconciled"]["left_issues"]]),
                         ([44], [41, 42, 43]))
        self.assertIn("reconciliation_unreadable", record["alerts"])
        # With room, the next pass reads the one owed first, as left, then those stamped as gone, and owes nothing more.
        record = run(dict(record, now="2026-10-12T11:00:00Z"), 100)
        self.assertEqual(spied, [(44, entry.seen_.LEFT)] + [(n, entry.seen_.GONE) for n in (41, 42, 43)])
        self.assertNotIn("owed_issues", record["reconciled"])
        # One owed is read before one newly left, or one kept as left, whatever their numbers; those not begun are owed
        # in the order they would have been read.
        owing = dict(before, issues=[issue(5), issue(41)], reconciled=dict(held, owed_issues=[50], left_issues=[
            {"number": 30, "at": "2026-10-12T10:00:00Z"}]))
        record = run(owing, 1)
        self.assertEqual(spied, [(50, entry.seen_.LEFT)])
        self.assertEqual(record["reconciled"]["owed_issues"], [41, 30])
        # One owed and always short goes behind those owed and not begun, so it never holds them back.
        stuck = dict(before, issues=[issue(5)], reconciled=dict(held, owed_issues=[60, 61]))
        record = run(stuck, 1, short=(60,))
        self.assertEqual((spied, record["reconciled"]["owed_issues"]), ([(60, entry.seen_.LEFT)], [61, 60]))
        rotated = dict(record, now="2026-10-12T11:00:00Z")
        record = run(rotated, 1, short=(60,))
        self.assertEqual((spied, record["reconciled"]["owed_issues"]), ([(61, entry.seen_.LEFT)], [60]))
        # A pass that cannot list the issues owes them all again in that order, the rest after.
        unlisted = run(rotated, 1, whole=False)
        self.assertEqual(unlisted["reconciled"]["owed_issues"], [61, 60, 5])
        # It counts requests, not issues: at two a read, the second starts at two of three and the third does not.
        run(before, 3, cost=2)
        self.assertEqual(spied, [(41, entry.seen_.LEFT), (42, entry.seen_.LEFT)])
        # Those kept as left spend it too: past it one is owed and keeps its stamp.
        kept = dict(before, issues=[issue(5)], reconciled=dict(held, left_issues=[
            {"number": n, "at": "2026-10-12T10:00:00Z"} for n in (30, 31)]))
        record = run(kept, 1)
        self.assertEqual((spied, record["reconciled"]["owed_issues"], record["reconciled"]["left_issues"]),
                         ([(30, entry.seen_.GONE)], [31], kept["reconciled"]["left_issues"]))
        self.assertIn("reconciliation_unreadable", record["alerts"])
        # The owed are read in the order owed, not by number, within one kind too.
        run(dict(before, issues=[issue(5)], reconciled=dict(held, owed_issues=[61, 60])), 1)
        self.assertEqual(spied, [(61, entry.seen_.LEFT)])
        # The issues' own reads spend none of it.
        record = run(before, 3, issue_cost=5)
        self.assertEqual((spied, record["reconciled"]["owed_issues"]), ([(n, entry.seen_.LEFT) for n in (41, 42, 43)], [44]))
        # With room for all, all are read and nothing is owed.
        record = run(before, 100)
        self.assertEqual(len(spied), 4)
        self.assertNotIn("owed_issues", record["reconciled"])
        self.assertNotIn("reconciliation_unreadable", record["alerts"])

    def test_open_issues_past_the_budget_wait_their_turn_and_are_short_only_past_the_window(self):  # issue 1739
        # The window starts at 2026-10-11T06:00:00Z. Each seen read sends one request, all of them on one budget.
        example = json.loads((ROOT / "examples" / "pass.json").read_text())
        example["pull_requests"] = [dict(example["pull_requests"][0], facts=dict(example["pull_requests"][0]["facts"],
                                                                                 item=dict(example["pull_requests"][0]["facts"]["item"], number=7)))]
        held = {"runs": [], "passes": [], "keys": [], "items": [], "dispatched": [], "owed": []}
        issue = lambda n: dict(example["issues"][0], facts=dict(example["issues"][0]["facts"],
                                                                item=dict(example["issues"][0]["facts"]["item"], number=n)))
        before = dict(example, now="2026-10-12T11:00:00Z", issues=[issue(n) for n in (5, 6, 7)], left_out=[],
                      reconciled=dict(held))
        unreadable = lambda record: "reconciliation_unreadable" in record["alerts"]
        # Past the budget an open issue is not read: it waits. With no record two back, when the last pass read is
        # unknown, its stamp is a second before the window's start, and it is short (security).
        record, reads = self.budgeted(before, 2, listing=(5, 6, 7))
        self.assertEqual(reads, [(5, None), (6, None)])
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-11T05:59:59Z"}])
        self.assertNotIn("owed_issues", record["reconciled"])
        self.assertTrue(unreadable(record))
        # Its stamp is the record two back's now, before the last pass's reads, which read the writes of each issue it
        # listed, left out or not: so a run of issues past the facts budget is never stamped short (security).
        earlier = [dict(before, now="2026-10-12T10:00:00Z", issues=[issue(n) for n in (5, 6, 7, 8)])]
        unasked = dict(before, left_out=[{"item": dict(issue(9)["facts"]["item"]), "code": "facts_unanswered"}])
        record, _ = self.budgeted(unasked, 2, listing=(5, 6, 7, 8, 9), earlier=earlier)
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": n, "at": "2026-10-12T10:00:00Z"} for n in (7, 8, 9)])
        self.assertFalse(unreadable(record))
        # After a pass that decided no issue, unlisted, refused or blind to the tracking issue, and so may have read
        # none's writes, the records read cannot tell when one last did: a second before the window's start (security).
        unlisted = dict(before, issues=[], left_out=[dict(entry.reads_.UNLISTED_ENTRY)])
        record, _ = self.budgeted(unlisted, 2, listing=(5, 6, 7), earlier=earlier)
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-11T05:59:59Z"}])
        self.assertTrue(unreadable(record))
        # One that decided none, but read the writes of one that moved or the budget left out, has two back (security).
        for code in ("pull_moved", "issue_budget"):
            read = dict(before, issues=[], left_out=[{"item": dict(issue(5)["facts"]["item"]), "code": code}])
            record, _ = self.budgeted(read, 2, listing=(5, 6, 7), earlier=earlier)
            self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-12T10:00:00Z"}], code)
            self.assertFalse(unreadable(record), code)
        # One that left an issue out unasked read none's writes (Astra).
        record, _ = self.budgeted(dict(unasked, issues=[]), 2, listing=(5, 6, 7), earlier=earlier)
        self.assertEqual({w["at"] for w in record["reconciled"]["waiting_issues"]}, {"2026-10-11T05:59:59Z"})
        self.assertTrue(unreadable(record))
        # Nor is an issue left out unasked beside a pull request that moved (Astra).
        mixed = dict(before, issues=[], left_out=[{"item": dict(issue(5)["facts"]["item"]), "code": "facts_unanswered"},
                                                  {"item": dict(issue(8)["facts"]["item"], type="pull_request"),
                                                   "code": "pull_moved"}])
        record, _ = self.budgeted(mixed, 2, listing=(5, 6, 7), earlier=earlier)
        self.assertEqual({w["at"] for w in record["reconciled"]["waiting_issues"]}, {"2026-10-11T05:59:59Z"})
        self.assertTrue(unreadable(record))
        # A pull request that moved is no issue read.
        pulled = dict(before, issues=[], left_out=[{"item": dict(issue(5)["facts"]["item"], type="pull_request"),
                                                    "code": "pull_moved"}])
        record, _ = self.budgeted(pulled, 2, listing=(5, 6, 7), earlier=earlier)
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-11T05:59:59Z"}])
        # A write after the last pass read the issue but before its now is not lost: once the window passes the
        # stamp two back, the wait is short.
        record, _ = self.budgeted(before, 2, listing=(5, 6, 7), earlier=[dict(before, now="2026-10-11T05:59:59Z")])
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-11T05:59:59Z"}])
        self.assertTrue(unreadable(record))
        # It is never stamped fresher than after a pass that decided one (Neon); a pass refused for its Apps decides none.
        record, _ = self.budgeted(dict(before, issues=[]), 2, listing=(5, 6, 7), earlier=[dict(before, now="2026-10-11T05:59:59Z")])
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-11T05:59:59Z"}])
        self.assertTrue(unreadable(record))
        # Two passes that read no issue's writes leave the last that did unread, as only two records are: short,
        # however recent the oldest record (Carbon, security).
        blind = dict(before, issues=[])
        record, _ = self.budgeted(blind, 2, listing=(5, 6, 7), earlier=[dict(blind, now="2026-10-12T10:00:00Z")])
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-11T05:59:59Z"}])
        self.assertTrue(unreadable(record))
        # So with a reading pass before them, past the two records kept (security).
        record, _ = self.budgeted(blind, 2, listing=(5, 6, 7), earlier=[earlier[0], dict(blind, now="2026-10-12T10:30:00Z")])
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-11T05:59:59Z"}])
        self.assertTrue(unreadable(record))
        # Of three records, the stamp is the one two back, not the oldest: pinned should more records be kept (security).
        record, _ = self.budgeted(before, 2, listing=(5, 6, 7), earlier=[dict(before, now="2026-10-11T05:00:00Z"), earlier[0]])
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-12T10:00:00Z"}])
        self.assertFalse(unreadable(record))
        # One after a reading pass two back, then a blind last pass, is short.
        record, _ = self.budgeted(blind, 2, listing=(5, 6, 7), earlier=[dict(before, now="2026-10-12T10:00:00Z")])
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-11T05:59:59Z"}])
        self.assertTrue(unreadable(record))
        # The next pass reads those waiting first, in the record's order whatever their stamps, then the rest as listed.
        waiting = dict(before, reconciled=dict(held, waiting_issues=[
            {"number": 6, "at": "2026-10-12T10:00:00Z"}, {"number": 7, "at": "2026-10-12T09:00:00Z"}]))
        record, reads = self.budgeted(waiting, 2, listing=(5, 6, 7))
        self.assertEqual(reads, [(6, None), (7, None)])
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 5, "at": "2026-10-11T05:59:59Z"}])
        # Those that left go first; one still waiting keeps its first stamp, whole exactly at the window's start.
        left = dict(before, issues=[issue(n) for n in (5, 6, 41)], reconciled=dict(held, waiting_issues=[
            {"number": 6, "at": "2026-10-11T06:00:00Z"}]))
        record, reads = self.budgeted(left, 1, listing=(5, 6), earlier=[dict(before, now="2026-10-12T10:00:00Z")])
        self.assertEqual(reads, [(41, entry.seen_.LEFT)])
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 6, "at": "2026-10-11T06:00:00Z"},
                                                                  {"number": 5, "at": "2026-10-12T10:00:00Z"}])
        self.assertFalse(unreadable(record))
        # One second older, it is short, and says which issue waits.
        aged = dict(left, reconciled=dict(held, waiting_issues=[{"number": 6, "at": "2026-10-11T05:59:59Z"}]))
        record, _ = self.budgeted(aged, 1, listing=(5, 6))
        self.assertTrue(unreadable(record))
        self.assertEqual(record["reconciled"]["waiting_issues"][0], {"number": 6, "at": "2026-10-11T05:59:59Z"})
        # Read at last, it is short still: its read misses what came before the window.
        record, reads = self.budgeted(aged, 100, listing=(5, 6))
        self.assertEqual((reads[-2:], unreadable(record)), ([(6, None), (5, None)], True))
        # One waiting that leaves the served set is read as left, and waits no more.
        record, reads = self.budgeted(left, 100, listing=(5,))
        self.assertEqual(reads, [(6, entry.seen_.LEFT), (41, entry.seen_.LEFT), (5, None)])
        self.assertNotIn("waiting_issues", record["reconciled"])
        self.assertFalse(unreadable(record))
        # It counts requests: at two a read, the second open issue waits; those not waiting go in the listing's order.
        record, reads = self.budgeted(before, 2, listing=(7, 5, 6), cost=2)
        self.assertEqual((reads, [e["number"] for e in record["reconciled"]["waiting_issues"]]), ([(7, None)], [5, 6]))
        # One begun and read short is short at once, and keeps waiting with its first stamp, so no later pass stamps
        # it anew; one read short that did not wait waits from now on (Carbon).
        record, reads = self.budgeted(waiting, 100, listing=(5, 6, 7), short=(6, 5))
        self.assertEqual((reads, unreadable(record)), ([(6, None), (7, None), (5, None)], True))
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 6, "at": "2026-10-12T10:00:00Z"},
                                                                  {"number": 5, "at": "2026-10-11T05:59:59Z"}])
        # One waiting read short alone is short too, its stamp in the window (Astra).
        record, _ = self.budgeted(waiting, 100, listing=(5, 6, 7), short=(6,))
        self.assertEqual((record["reconciled"]["waiting_issues"], unreadable(record)),
                         ([{"number": 6, "at": "2026-10-12T10:00:00Z"}], True))
        # One owed and still open is read before those waiting; past the budget it stays owed, keeping its stamp behind
        # those waiting, never taking a turn among them (security, issue 1780).
        owed = dict(waiting, reconciled=dict(waiting["reconciled"], owed_issues=[5, 6]))
        record, reads = self.budgeted(owed, 1, listing=(5, 6, 7))
        self.assertEqual((reads, record["reconciled"]["owed_issues"], unreadable(record)), ([(5, None)], [6], True))
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 7, "at": "2026-10-12T09:00:00Z"},
                                                                  {"number": 6, "at": "2026-10-12T10:00:00Z"}])
        # Read short, it stays owed too, behind the one not begun.
        record, _ = self.budgeted(owed, 1, listing=(5, 6, 7), short=(5,))
        self.assertEqual((record["reconciled"]["owed_issues"], record["reconciled"]["waiting_issues"]),
                         ([6, 5], [{"number": 7, "at": "2026-10-12T09:00:00Z"}, {"number": 6, "at": "2026-10-12T10:00:00Z"},
                                   {"number": 5, "at": "2026-10-11T05:59:59Z"}]))
        # One waiting that leaves while the budget is spent is owed, its turn over, and keeps its stamp (issue 1780).
        record, reads = self.budgeted(dict(left, reconciled=dict(left["reconciled"], owed_issues=[50])), 1, listing=(5,))
        self.assertEqual((reads, record["reconciled"]["owed_issues"], record["reconciled"]["waiting_issues"]),
                         ([(50, entry.seen_.LEFT)], [6, 41], [{"number": 5, "at": "2026-10-11T05:59:59Z"},
                                                              {"number": 6, "at": "2026-10-11T06:00:00Z"},
                                                              {"number": 41, "at": "2026-10-11T05:59:59Z"}]))
        # Where the issues cannot be listed, none is read and none can be told to have left: those waiting keep waiting,
        # and one now owed is stamped behind them (issue 1780).
        record, reads = self.budgeted(waiting, 100, listing=(5, 6, 7), whole=False)
        self.assertEqual((reads, record["reconciled"]["waiting_issues"]),
                         ([], waiting["reconciled"]["waiting_issues"] + [{"number": 5, "at": "2026-10-11T05:59:59Z"}]))

    def waiting_before(self, waiting, listing):
        """A pass record listing `listing` as open issues, with `waiting` as `(number, stamp)` waiting in that order."""
        example = json.loads((ROOT / "examples" / "pass.json").read_text())
        issue = lambda n: dict(example["issues"][0], facts=dict(example["issues"][0]["facts"],
                                                                item=dict(example["issues"][0]["facts"]["item"], number=n)))
        held = {"runs": [], "passes": [], "keys": [], "items": [], "dispatched": [], "owed": [],
                "waiting_issues": [{"number": n, "at": at} for n, at in waiting]}
        return dict(example, now="2026-10-12T11:00:00Z", issues=[issue(n) for n in listing], left_out=[], reconciled=held)

    def test_a_waiting_issue_keeps_its_unmatched_write_alert_until_it_is_read_whole(self):  # issue 1752
        alerted = lambda record: [e["item"] for e in record["reconciliation"] if e["alert"] == "write_unmatched"]
        six, seven = ("https://github.com/%s/issues/%d" % (self.HOME, n) for n in (6, 7))
        later = lambda record: dict(record, now="2026-10-12T11:00:00Z")
        behind = lambda record, *first: dict(later(record), reconciled=dict(record["reconciled"], waiting_issues=[
            {"number": n, "at": "2026-10-12T09:00:00Z"} for n in first]))
        found, _ = self.budgeted(self.waiting_before([], (5, 6, 7)), 3, listing=(5, 6, 7), wrote=(6,))
        self.assertEqual(alerted(found), [six])
        record, reads = self.budgeted(behind(found, 7, 5), 1, listing=(5, 6, 7), wrote=(7,))
        self.assertEqual((reads, [e["number"] for e in record["reconciled"]["waiting_issues"]]), ([(7, None)], [5, 6]))
        self.assertEqual((alerted(record), "write_unmatched" in record["alerts"]), ([seven, six], True))
        record, reads = self.budgeted(later(record), 1, listing=(5, 6, 7))
        self.assertEqual((reads, alerted(record)), ([(5, None)], [seven, six]))
        # Begun and read short, it still waits, and its alert stands.
        record, reads = self.budgeted(later(record), 1, listing=(5, 6, 7), short=(6,))
        self.assertEqual((reads, alerted(record)), ([(6, None)], [seven, six]))
        # Each read whole ends its own alert alone.
        record, reads = self.budgeted(later(record), 1, listing=(5, 6, 7))
        self.assertEqual((reads, alerted(record)), ([(7, None)], [six]))
        record, reads = self.budgeted(later(record), 2, listing=(5, 6, 7))
        self.assertEqual((reads, alerted(record), "write_unmatched" in record["alerts"]), ([(5, None), (6, None)], [], False))

    def test_an_issue_read_short_on_every_pass_does_not_stop_the_other_waiting_issues_being_read(self):  # issue 1800
        # Issue 5 waits longest and reads short on every pass; at a budget of one, 6 and 7 are still read in turn.
        record = self.waiting_before([(5, "2026-10-12T08:00:00Z"), (6, "2026-10-12T09:00:00Z"),
                                      (7, "2026-10-12T09:00:00Z")], (5, 6, 7))
        turns = []
        for _ in range(4):
            record, reads = self.budgeted(record, 1, listing=(7, 6, 5), short=(5,))
            record = dict(record, now="2026-10-12T11:00:00Z")
            turns += reads
        self.assertEqual(turns, [(5, None), (6, None), (7, None), (5, None)])
        self.assertEqual(record["reconciled"]["waiting_issues"], [{"number": 6, "at": "2026-10-11T05:59:59Z"},
                                                                  {"number": 7, "at": "2026-10-11T05:59:59Z"},
                                                                  {"number": 5, "at": "2026-10-12T08:00:00Z"}])

    def test_an_issue_read_short_is_carried_behind_those_not_begun(self):  # issue 1800
        before = self.waiting_before([(5, "2026-10-12T08:00:00Z"), (6, "2026-10-12T09:00:00Z")], (5, 6, 7))
        record, reads = self.budgeted(before, 1, listing=(5, 6, 7), short=(5,))
        self.assertEqual(reads, [(5, None)])
        self.assertEqual([e["number"] for e in record["reconciled"]["waiting_issues"]], [6, 7, 5])
        # Each read short goes behind the one not begun, in the order read (Astra).
        record, reads = self.budgeted(before, 2, listing=(5, 6, 7), short=(5, 6))
        self.assertEqual(reads, [(5, None), (6, None)])
        self.assertEqual([e["number"] for e in record["reconciled"]["waiting_issues"]], [7, 5, 6])
        # Equal stamps: the record's order holds, not the listing's (Astra).
        tied = self.waiting_before([(6, "2026-10-12T09:00:00Z"), (5, "2026-10-12T09:00:00Z")], (5, 6))
        record, reads = self.budgeted(tied, 1, listing=(5, 6))
        self.assertEqual(reads, [(6, None)])

    def test_an_issue_read_short_then_not_begun_stays_ahead_of_one_that_waits_later(self):  # issue 1800
        # The record stands for a pass that read 9 short behind 6; issue 4 starts waiting now, behind them both.
        before = self.waiting_before([(6, "2026-10-12T09:00:00Z"), (9, "2026-10-12T08:00:00Z")], (4, 6, 9))
        record, reads = self.budgeted(before, 1, listing=(4, 6, 9))
        self.assertEqual(reads, [(6, None)])
        self.assertEqual([e["number"] for e in record["reconciled"]["waiting_issues"]], [9, 4])

    def test_an_owed_issue_keeps_its_stamp_until_it_is_read_whole(self):  # issue 1780
        # The window starts at 2026-10-11T06:00:00Z. Issue 6 waits, then closes while owed issue 50 spends the budget.
        unreadable = lambda record: "reconciliation_unreadable" in record["alerts"]
        stamps = lambda record: {e["number"]: e["at"] for e in record["reconciled"].get("waiting_issues", [])}
        earlier = lambda record: [dict(record, now="2026-10-12T10:00:00Z")]

        def passes(before, budget, **given):
            record, reads = self.budgeted(before, budget, **given)
            # Every issue owed has its stamp, on every pass.
            self.assertLessEqual(set(record["reconciled"].get("owed_issues", [])), set(stamps(record)))
            return record, reads

        def owes(waiting, owed, listing=(5,), budget=1, short=(), whole=True, tail=True, served=(5, 6)):
            before = self.waiting_before(waiting, served)
            before["reconciled"]["owed_issues"] = list(owed)
            record, reads = passes(before, budget, listing=listing, short=short, whole=whole,
                                   earlier=earlier(before) if tail else ())
            return dict(record, now="2026-10-12T11:00:00Z"), reads
        for at, short in (("2026-10-11T06:00:00Z", False), ("2026-10-11T05:59:59Z", True)):
            record, reads = owes([(6, at)], [50])
            self.assertEqual((reads, record["reconciled"]["owed_issues"], stamps(record)[6]),
                             ([(50, entry.seen_.LEFT)], [6], at))
            # Read whole at last, it reads only from the window's start: short where its stamp is older.
            record, reads = passes(record, 100, listing=(5,))
            self.assertEqual((reads[0], 6 in stamps(record), unreadable(record)), ((6, entry.seen_.LEFT), False, short), at)
            # And the short pass names it, by the stamp it had, though it is owed no more (Astra).
            self.assertEqual([(e["item"], e["key"]) for e in record["reconciliation"] if e["alert"] == "issue_waiting_long"],
                             [("https://github.com/%s/issues/6" % self.HOME, at)] if short else [], at)
            record, _ = passes(dict(record, now="2026-10-12T11:00:00Z"), 100, listing=(5,))
            self.assertFalse(unreadable(record), at)
        # Left and read short, it keeps its stamp too.
        record, _ = owes([(6, "2026-10-12T09:00:00Z")], [50], budget=100, short=(6,))
        self.assertEqual(stamps(record)[6], "2026-10-12T09:00:00Z")
        # Owed by a pass that could not list, then open and not begun, it keeps its first stamp.
        record, _ = owes([(6, "2026-10-12T09:00:00Z")], [], listing=(5, 6), whole=False)
        self.assertEqual((record["reconciled"]["owed_issues"], stamps(record)[6]), ([5, 6], "2026-10-12T09:00:00Z"))
        record, reads = passes(record, 1, listing=(5, 6))
        self.assertEqual((reads, record["reconciled"]["owed_issues"]), ([(5, None)], [6]))
        self.assertEqual(stamps(record)[6], "2026-10-12T09:00:00Z")
        # First owed, read whole by the last pass, it takes a first wait's stamp: two back's now.
        record, _ = owes([], [50])
        self.assertEqual((record["reconciled"]["owed_issues"], stamps(record)[6]), ([6], "2026-10-12T10:00:00Z"))
        # Owed by a record with no stamp for it, and not begun, it takes a second before the window, never two back's now,
        # so the pass that reads it whole is short (Muse, Astra).
        record, _ = owes([], [50, 6])
        self.assertEqual((record["reconciled"]["owed_issues"], stamps(record)[6]), ([6], "2026-10-11T05:59:59Z"))
        record, _ = passes(record, 100, listing=(5,))
        self.assertTrue(unreadable(record))
        # Owed by a record with no stamp for it, it is short when read whole, and whole the pass after.
        record, reads = owes([], [6], budget=100, tail=False)
        self.assertEqual((reads[0], unreadable(record)), ((6, entry.seen_.LEFT), True))
        record, _ = passes(record, 100, listing=(5,))
        self.assertFalse(unreadable(record))
        # Owed and open, its stamp takes no turn among the waiting: owed first, then the waiting in the record's order,
        # and the record holds those waiting before those owed.
        record, reads = owes([(7, "2026-10-12T09:00:00Z"), (6, "2026-10-12T08:00:00Z")], [7], listing=(5, 6, 7),
                             short=(7,), served=(5, 6, 7))
        self.assertEqual((reads, list(stamps(record))), ([(7, None)], [6, 5, 7]))

    def test_a_short_pass_names_each_waiting_issue_stamped_before_the_window(self):  # issue 1811
        # The window starts at 2026-10-11T06:00:00Z: 6 waits from a second before it, 7 from inside it, and 5 starts
        # waiting now, stamped two back's now; 6 read short is in both records' lists, and named once.
        before = self.waiting_before([(6, "2026-10-11T05:59:59Z"), (7, "2026-10-12T09:00:00Z")], (5, 6, 7))
        record, _ = self.budgeted(before, 1, listing=(5, 6, 7), short=(6,),
                                  earlier=[dict(before, now="2026-10-12T10:00:00Z")])
        named = [e for e in record["reconciliation"] if e["alert"] == "issue_waiting_long"]
        self.assertIn("reconciliation_unreadable", record["alerts"])
        self.assertEqual(named, [{"alert": "issue_waiting_long", "by": None, "write": "other",
                                  "item": "https://github.com/%s/issues/6" % self.HOME, "key": "2026-10-11T05:59:59Z"}])
        # Stamped at the window's start, it is inside it, and no entry names it.
        inside = self.waiting_before([(6, "2026-10-11T06:00:00Z"), (7, "2026-10-12T09:00:00Z")], (5, 6, 7))
        record, _ = self.budgeted(inside, 1, listing=(5, 6, 7), short=(6,),
                                  earlier=[dict(inside, now="2026-10-12T10:00:00Z")])
        self.assertEqual([e for e in record["reconciliation"] if e["alert"] == "issue_waiting_long"], [])
        # Read whole at last, it waits no more, yet its read missed what came before the window: still named.
        record, _ = self.budgeted(before, 1, listing=(5, 6, 7), earlier=[dict(before, now="2026-10-12T10:00:00Z")])
        self.assertNotIn(6, [e["number"] for e in record["reconciled"]["waiting_issues"]])
        self.assertIn("reconciliation_unreadable", record["alerts"])
        self.assertEqual([e["item"] for e in record["reconciliation"] if e["alert"] == "issue_waiting_long"],
                         ["https://github.com/%s/issues/6" % self.HOME])
        # None waited before; those left waiting now take two back's stamp, a second before the window: each named.
        none = self.waiting_before([], (5, 6, 7))
        record, _ = self.budgeted(none, 1, listing=(5, 6, 7), earlier=[dict(none, now="2026-10-11T05:59:59Z")])
        self.assertIn("reconciliation_unreadable", record["alerts"])
        self.assertEqual([(e["item"], e["key"]) for e in record["reconciliation"] if e["alert"] == "issue_waiting_long"],
                         [("https://github.com/%s/issues/%d" % (self.HOME, n), "2026-10-11T05:59:59Z") for n in (6, 7)])
        # One owed from before the window, closed and not begun, is named too (issue 1780).
        owed = self.waiting_before([(6, "2026-10-11T05:59:59Z")], (5, 6))
        owed["reconciled"]["owed_issues"] = [50, 6]
        record, _ = self.budgeted(owed, 1, listing=(5,), earlier=[dict(owed, now="2026-10-12T10:00:00Z")])
        self.assertEqual([e["item"] for e in record["reconciliation"] if e["alert"] == "issue_waiting_long"],
                         ["https://github.com/%s/issues/6" % self.HOME])

    def test_a_record_that_stamps_a_waiting_issue_after_its_own_time_is_unreadable(self):  # issue 1802
        first = passed(reads(pulls=[]), now="2026-10-11T12:00:00Z")["record"]
        stamped = lambda at: dict(first, reconciled=dict(first["reconciled"], waiting_issues=[
            {"number": 6, "at": "2026-10-11T11:00:00Z"}, {"number": 7, "at": at}]))
        chain = lambda at: passed(reads(pulls=[]), previous=[stamped(at)])["record"]["context"]["passes_since"]
        self.assertEqual(chain("2026-10-11T12:00:00Z"), "2026-10-11T12:00:00Z")
        self.assertIsNone(chain("2026-10-11T12:00:01Z"))
        # A day 31 in a 30-day month fits the schema's pattern and sorts before now as text, yet is no time (security).
        self.assertIsNone(chain("2026-09-31T00:00:00Z"))
        self.assertEqual(entry.reads_.stamped_late(stamped("2026-10-11T12:00:01Z")),
                         ["$.reconciled.waiting_issues[1].at: no time at or before the record's now"])
        self.assertEqual(entry.reads_.stamped_late(first), [])
        # Late and first in its list, or in the earlier of two records, the whole chain is still unreadable (Astra).
        early = dict(first, reconciled=dict(first["reconciled"], waiting_issues=[
            {"number": 7, "at": "2026-10-11T12:00:01Z"}, {"number": 8, "at": "2026-10-11T12:00:00Z"}]))
        later = passed(reads(pulls=[]), now="2026-10-11T12:05:00Z", previous=[first])["record"]
        history = lambda records: passed(reads(pulls=[]), previous=records)["record"]["context"]["passes_since"]
        self.assertIsNotNone(history([first, later]))
        self.assertIsNone(history([early, later]))
        # Late mid-list in the later record, or in a record between two others, the chain is unreadable (Astra).
        self.assertIsNone(history([first, dict(later, reconciled=dict(later["reconciled"], waiting_issues=[
            {"number": 6, "at": "2026-10-11T12:04:00Z"}, {"number": 7, "at": "2026-10-11T12:05:01Z"},
            {"number": 8, "at": "2026-10-11T12:05:00Z"}]))]))
        middle = passed(reads(pulls=[]), now="2026-10-11T12:04:00Z", previous=[first])["record"]
        self.assertIsNotNone(history([first, middle, later]))
        self.assertIsNone(history([first, dict(middle, reconciled=dict(middle["reconciled"], waiting_issues=[
            {"number": 7, "at": "2026-10-11T12:04:01Z"}])), later]))
        # A record whose own now is no real date bounds no stamp, so its waits are refused (Astra, Carbon).
        self.assertEqual(len(entry.reads_.stamped_late(dict(stamped("2026-10-11T11:00:00Z"), now="2026-09-31T12:00:00Z"))), 2)

    def test_an_issue_whose_linked_pull_requests_were_not_read_defers_through_the_entry(self):  # S3, Astra
        # Through the real port: an issue that read whole would be accepted defers while its linked pull requests are read
        # short.
        from tests.test_adapters import issue_read, linked_read, passes_listed
        reads_ = issue_read()
        own, events, edits = (r["response"] for r in reads_[:3])
        edits["body"]["data"]["repository"]["nameWithOwner"] = self.HOME
        named = [linked_read(total=1, repo=self.HOME)["response"]]
        # The Controller's tracking issue, 8, is open and updated since `served_from`, so GitHub lists it: it is left out
        # by the number the pass before recorded writing it under, never read, and the list is still whole (issue 901).
        listed = {"data": {"repository": {"nameWithOwner": self.HOME, "issues": {
            "totalCount": 2, "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [{"number": 8}, {"number": 41}]}}}}
        wrote = {"id": "w1", "type": "tracking_issue", "item": None, "run": None, "state": "applied", "key": "8", "reason": None}
        written = {"written": [{"schema": "written/1", "pass": "p_01JA7Q", "release": "factory/v0.3.1", "writes": [wrote]}],
                   "read": [{"id": 41, "attempt": 1}], "at": {}, "whole": True}
        real = entry.configuration

        def served(root, release):
            found = real(root, release)
            found["kernel"]["issues"] = dict(found["kernel"]["issues"], served_from="2026-10-01T00:00:00Z",
                                             label_apps={"factory:triage": found["apps"]["controller"]["name"], "factory:ready": None})
            return found

        table = self.table(numbers=[])
        table.update({("GET", "/repos/%s/issues/41" % self.HOME): own,
                      ("GET", "/repos/%s/issues/41/timeline?per_page=100" % self.HOME): events,
                      ("GET", "/repos/%s/collaborators/don-petry/permission" % self.HOME):
                          {"status": 200, "headers": {}, "body": {"permission": "admin"}}})
        hub = Hub(table)
        connect = hub.connect

        def routed(credential):
            through = connect(credential)

            class Routed:
                def send(self, req):
                    query = (req.get("body") or {}).get("query", "") if req["path"] == "/graphql" else ""
                    if query.startswith(("query OpenIssues", "query IssueEdits", "query IssueLinked")):
                        hub.sent.append((credential, req))
                        if "IssueLinked" in query:
                            return copy.deepcopy(named[0])
                        return copy.deepcopy({"status": 200, "headers": {}, "body": listed} if "OpenIssues" in query else edits)
                    return through.send(req)
            return Routed()
        hub.connect = routed
        with unittest.mock.patch.object(entry, "configuration", served), \
                unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: written):
            code, printed, files, _ = self.run_entry(hub)
        self.assertEqual((code, printed), (0, "passed\n"))
        self.assertEqual((files["pass.json"]["left_out"], [r["path"] for _, r in hub.sent if r["path"].endswith("/issues/8")]), ([], []))
        (decided,) = files["pass.json"]["issues"]
        d = decided["decision"]
        self.assertEqual((d["item"]["number"], d["outcome"], d["reason"], d["evidence"]), (41, "defer", "facts_incomplete", ["linked"]))
        # Nothing is written for the issue: the one write is the tracking issue's, which reports the pass's alerts.
        self.assertEqual([w["type"] for w in files["writes.json"]["writes"]], ["tracking_issue"])
        # Read whole, with records holding nothing of it: whole, and accepted.
        named[0] = linked_read(repo=self.HOME)["response"]
        hub.sent.clear()
        with unittest.mock.patch.object(entry, "configuration", served), \
                unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: written):
            code, _, files, _ = self.run_entry(hub)
        (decided,) = files["pass.json"]["issues"]
        self.assertEqual((code, decided["decision"]["outcome"], decided["decision"].get("action")), (0, "act", "accept"))
        # No record in the window numbers it, as for a tracking issue open longer than the window: the real port reads
        # issue 8 once, sees the Controller's App opened it with the body the write step writes, and asks nothing more
        # of it. It is neither decided nor left out, and the issue beside it is (decision 0233).
        app = CONTROLLER["accounts"]["controller"]
        body = effects.rendered({"pass": "p_01JA7Q", "now": "2026-10-12T11:00:00Z", "release": "factory/v0.3.1"},
                                 ["write_failed"])
        hub.table[("GET", "/repos/%s/issues/8" % self.HOME)] = dict(own, body=dict(
            own["body"], number=8, body=body, user={"login": app["login"], "id": app["id"], "type": app["type"]}))
        hub.sent.clear()
        with unittest.mock.patch.object(entry, "configuration", served), \
                unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: dict(written, written=[])):
            code, _, files, _ = self.run_entry(hub)
        self.assertEqual((code, files["pass.json"]["left_out"], [d["decision"]["item"]["number"] for d in files["pass.json"]["issues"]]),
                         (0, [], [41]))
        self.assertEqual([r["path"] for _, r in hub.sent if "/issues/8" in r["path"]], ["/repos/%s/issues/8" % self.HOME])
        # With the records not read, the list short, it defers (issue 734).
        hub.table[("GET", passes_listed([])["request"]["call"].split()[1])] = passes_listed([], total=1)["response"]
        with unittest.mock.patch.object(entry, "configuration", served), \
                unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: written):
            code, _, files, _ = self.run_entry(hub)
        (decided,) = files["pass.json"]["issues"]
        d = decided["decision"]
        self.assertEqual((code, d["outcome"], d["reason"], d["evidence"]), (0, "defer", "facts_incomplete", ["linked"]))

    def test_no_served_issues_runs_are_asked_when_they_began(self):  # issue 836, decision 0231
        # With issues served, the entry still hands the records port the open pull requests alone: no issue rule reads
        # when a Run began, so an issue's Runs spend none of the port's bound. The passes' records are read whole and
        # name no tracking issue, so every issue listed is read (issue 901).
        real, handed, listed = entry.configuration, [], entry.records.runs

        def served(root, release):
            found = real(root, release)
            found["kernel"]["issues"]["served_from"] = "2026-10-01T00:00:00Z"
            return found

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded, opened):
            return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40

        def issue_read(transport, repo, number, accounts, clock, *, identities, earlier, kernel, controller, base_head, opener,
                           runs, role):
            return test_issue.facts(item=dict(test_issue.ITEM, repo=repo, number=number), read_at=clock()), "An issue"

        def runs(*args, **kw):
            handed.append(kw["of"])
            return listed(*args, **kw)
        with unittest.mock.patch.object(entry, "configuration", served), \
                unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(entry.items, "open_issues", lambda transport, repo, after, **k: ([5, 6], True)), \
                unittest.mock.patch.object(entry.issues_, "read", issue_read), \
                unittest.mock.patch.object(entry.passes, "written", lambda *a, **k: {"written": [], "read": [], "at": {}, "whole": True}), \
                unittest.mock.patch.object(entry.records, "runs", runs):
            code, _, files, _ = self.run_entry(Hub(self.table(numbers=[7])))
        self.assertEqual((code, handed), (0, [[{"repo": self.HOME, "type": "pull_request", "number": 7}]]))
        self.assertEqual([e["decision"]["item"]["number"] for e in files["pass.json"]["issues"]], [5, 6])

    def test_nothing_is_owed_for_an_issue_that_moved(self):  # issue 839, decision 0229
        # A pull request that moved once has its writes owed to the next pass. An issue that moved is graced too, and
        # owes nothing: the entry reads no writes by an issue's facts. So a moved issue of a served pull request's
        # number leaves that pull request's writes read, and nothing owed.
        real, spied = entry.configuration, []

        def served(root, release):
            found = real(root, release)
            found["kernel"]["issues"]["served_from"] = "2026-10-01T00:00:00Z"
            return found

        def snapshot(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded, opened):
            return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40

        def moved(transport, repo, number, accounts, clock, *, identities, earlier, kernel, controller, base_head, opener,
                      runs, role):
            raise entry.facts_.Moved("moved")

        def read(transport, item, kept, identities, apps, since, **_):
            spied.append(item)
            return ([], [], True)
        before = json.loads((ROOT / "examples" / "pass.json").read_text())
        before["now"] = "2026-10-12T11:00:00Z"
        before["pull_requests"] = [dict(before["pull_requests"][0], facts=dict(before["pull_requests"][0]["facts"], item=dict(
            before["pull_requests"][0]["facts"]["item"], number=7)))]
        before["reconciled"] = {"runs": [], "passes": [], "keys": [], "items": [], "dispatched": [], "owed": []}
        before["left_out"] = []
        with unittest.mock.patch.object(entry, "configuration", served), \
                unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                unittest.mock.patch.object(entry.items, "open_issues", lambda transport, repo, after, **k: ([7], True)), \
                unittest.mock.patch.object(entry.issues_, "read", moved), \
                unittest.mock.patch.object(entry.passes, "records", lambda *a: [before]), \
                unittest.mock.patch.object(entry.seen_, "read", read), \
                unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)), \
                unittest.mock.patch.object(entry.applied, "effects",
                                           lambda *a, **k: {"applied": [], "read": [], "at": {}, "items": {}, "whole": True}), \
                unittest.mock.patch.object(entry.passes, "written",
                                           lambda *a, **k: {"written": [], "read": [], "at": {}, "whole": True}):
            code, _, files, _ = self.run_entry(Hub(self.table(numbers=[7])))
        record = files["pass.json"]
        self.assertEqual((code, record["alerts"]), (0, []))
        self.assertEqual(record["left_out"], [{"item": {"repo": self.HOME, "type": "issue", "number": 7}, "code": "pull_moved"}])
        self.assertIn({"repo": self.HOME, "type": "pull_request", "number": 7}, spied)
        self.assertEqual(record["reconciled"]["owed"], [])

    def stopped_at_its_run(self, answer):
        """The entry, its own run answered as given, with what it slept; and what it asked after that read, where only
        the token's revoke may follow."""
        run = ("GET", "/repos/%s/actions/runs/%s" % (self.HOME, self.RUN))
        table = self.table()
        table[run] = answer
        hub = Hub(table)
        code, printed, files, slept = self.run_entry(hub)
        sent = [(r["method"], r["path"]) for _, r in hub.sent]
        return (code, printed, files, slept), sent[sent.index(run) + 1:]

    def test_a_pass_that_is_a_rerun_stops_at_once_and_writes_nothing(self):  # issue 1773
        started = self.table()[("GET", "/repos/%s/actions/runs/%s" % (self.HOME, self.RUN))]
        for attempt in (2, 3):
            rerun = copy.deepcopy(started)
            rerun["body"]["run_attempt"] = attempt
            out, sent = self.stopped_at_its_run(rerun)
            self.assertEqual(out, (1, "pass_rerun\n", {}, []), attempt)
            self.assertEqual(sent, [("DELETE", "/installation/token")], attempt)
        # Its first attempt, beside it, passes.
        self.assertEqual(self.run_entry(Hub(self.table()))[:2], (0, "passed\n"))

    def test_a_pass_whose_attempt_cannot_be_read_stops_unread(self):  # issue 1773
        started = self.table()[("GET", "/repos/%s/actions/runs/%s" % (self.HOME, self.RUN))]
        unread = copy.deepcopy(started)
        unread["body"]["run_attempt"] = "1"
        for answer in ({"status": 502, "headers": {}, "body": None}, unread):
            out, sent = self.stopped_at_its_run(answer)
            self.assertEqual(out, (1, "run_unreadable\n", {}, []), answer["status"])
            self.assertEqual(sent, [("DELETE", "/installation/token")], answer["status"])

    def test_the_records_before_are_read_only_after_the_passs_own_attempt(self):  # issue 1773
        hub = Hub(self.table())
        self.assertEqual(self.run_entry(hub)[:2], (0, "passed\n"))
        paths = [r["path"] for _, r in hub.sent]
        own = paths.index("/repos/%s/actions/runs/%s" % (self.HOME, self.RUN))
        listed = [n for n, p in enumerate(paths) if "/actions/workflows/%s/runs" % CONTROLLER["workflows"]["poller"] in p]
        self.assertTrue(listed)
        self.assertLess(own, min(listed))

    def test_what_the_entry_cannot_read_writes_nothing(self):
        for environ, want in (({"RELEASE": None}, "release_untagged"), ({"RELEASE": "v1"}, "release_untagged"),
                              ({"GITHUB_RUN_ID": "1/2"}, "run_unreadable"), ({"GITHUB_RUN_ID": None}, "run_unreadable"),
                              ({entry.KEY: None}, "key_unreadable"), ({entry.KEY: ""}, "key_unreadable")):
            hub = Hub(self.table())
            code, printed, files, _ = self.run_entry(hub, **environ)
            self.assertEqual((code, printed, files, hub.sent), (1, want + "\n", {}, []), environ)
        # A token GitHub would not give: nothing read, nothing to revoke.
        hub = Hub(self.table(minted=403))
        self.assertEqual(self.run_entry(hub)[:3], (1, "token_refused\n", {}))
        self.assertEqual(len(hub.sent), 2)
        # A list of open pull requests read short: nothing written, and the token revoked.
        hub = Hub(self.table(numbers=[7], total=2))
        self.assertEqual(self.run_entry(hub)[:3], (1, "pull_requests_unreadable\n", {}))
        self.assertEqual((hub.sent[-1][0], hub.sent[-1][1]["path"]), (self.TOKEN, "/installation/token"))
        # The run records are read after that list, for the port is handed its items: here they are not read at all.
        self.assertEqual([r["path"] for _, r in hub.sent if "/actions/workflows/run.yml/runs" in r["path"]], [])
        # A token GitHub did not revoke fails the step, after the pass is written.
        table = self.table()
        table[("DELETE", "/installation/token")] = {"status": 500, "headers": {}, "body": None}
        code, printed, files, _ = self.run_entry(Hub(table))
        self.assertEqual((code, printed, "pass.json" in files), (1, "token_not_revoked\n", True))
        # A folder outside the directory it runs in, or one not empty, is refused before anything is read.
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            os.makedirs(os.path.join(d, "inside"))
            os.makedirs(os.path.join(d, "elsewhere"))
            hub = Hub(self.table())
            env = {"RELEASE": "factory/v0.3.1", "GITHUB_RUN_ID": self.RUN, entry.KEY: self.key}
            self.assertEqual(entry.main(["../elsewhere"], env, base=os.path.join(d, "inside"), connect=hub.connect), 2)
            os.makedirs(os.path.join(d, entry.FOLDER))
            self.assertEqual(entry.main([], env, base=d, connect=hub.connect), 2)     # its folder already there
            self.assertEqual(entry.main(["."], env, base=d, connect=hub.connect), 2)
            self.assertEqual(hub.sent, [])
        # The workflow's form, with no argument: the pass is written into a new folder of its own, `pass/`.
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), support.releasing(env):
            self.assertEqual(entry.main([], env, base=d, clock=lambda: self.CLOCK, sleep=lambda s: None,
                                        connect=Hub(self.table()).connect), 0)
            self.assertTrue(pathlib.Path(d, entry.FOLDER, "pass.json").is_file())
            self.assertEqual(os.stat(os.path.join(d, entry.FOLDER)).st_mode & 0o777, 0o700)

    def test_each_stage_of_a_pass_is_timed_in_the_log_alone_and_times_no_read_differently(self):  # issue 1025
        # The Solution Architect's ruling: one JSON line a stage on standard error, its name, seconds and whole-number
        # counts, and nothing in the pass record. The wait is timed apart from the reads, and the poller's list apart
        # from its artifacts, the gone pull requests' reads from the open ones', the carry and the record's check apart.
        def entered(**given):
            hub = Hub(self.table(numbers=[7]))
            with unittest.mock.patch.object(entry, "mint_id", lambda prefix: prefix + "_" + "A" * 20):
                code, printed, files, slept = self.run_entry(hub, **given)
            return code, printed, files, [(c, r["method"], r["path"]) for c, r in hub.sent], self.said
        code, printed, files, sent, said = entered()
        self.assertEqual((code, printed), (0, "passed\n"))
        lines = [json.loads(line) for line in said.getvalue().splitlines()]
        stages = [line["stage"] for line in lines]
        self.assertLessEqual({"records_before", "wait", "pull_request_list", "runs", "lens_records", "open_pull_requests",
                              "seen_open", "seen_pushes", "poller_list", "issue_list", "pause", "decide", "write"}, set(stages))
        self.assertLess(stages.index("wait"), stages.index("pull_request_list"))
        self.assertEqual(stages.count("decide"), 1)
        self.assertEqual(len(stages), len(set(stages)))
        # The wait is timed as it was, the timer read once at each end of it: a second on.
        self.assertEqual(lines[stages.index("wait")]["seconds"], 1.0)
        # The pass times nothing itself: its carry's rebuild and record's check are in "decide", the carry's size beside.
        carried = ("hand", "taken", "runs", "passes", "keys", "items", "dispatched", "owed", "left", "owed_issues",
                   "left_issues", "waiting_issues", "hands")
        decided, held = lines[stages.index("decide")], files["pass.json"]["reconciled"]
        self.assertEqual({k: decided[k] for k in carried if k in decided}, {k: len(held[k]) for k in carried if k in held})
        # Each by its name, the issues' and the hands' among them.
        full = {k: [{"number": 1}] * (n + 1) for n, k in enumerate(carried)}
        self.assertEqual(entry.Stages().carried({"reconciled": dict(full, other=[1])}), {k: len(full[k]) for k in carried})
        for line in lines:
            # Its name, its seconds and its counts, each a number this module made: nothing from outside.
            self.assertTrue(set(line) <= {"stage", "seconds", "count"} | set(carried), line)
            self.assertTrue(all(type(v) is int for k, v in line.items() if k not in ("stage", "seconds")), line)
            self.assertEqual(type(line["seconds"]), float, line)
        self.assertEqual(dict((l["stage"], l.get("count")) for l in lines)["pull_request_list"], 1)
        # Not in the record: the pass record and the plan are those of a pass with no timer, read for read, in order,
        # and that pass says nothing; one whose timer gives no number says each stage with no seconds.
        quiet = entered(quiet=True)
        self.assertEqual(quiet[:4], (code, printed, files, sent))
        self.assertEqual(quiet[4].getvalue(), "")
        for odd in (None, 10 ** 400, float("inf"), float("nan"), "1"):
            numbered = entered(timer=lambda odd=odd: odd)
            self.assertEqual(numbered[:4], (code, printed, files, sent), odd)
            self.assertEqual({json.loads(line)["seconds"] for line in numbered[4].getvalue().splitlines()}, {None}, odd)
        # A timer that fails, or a stream that does, says less and fails nothing.
        def broken():
            raise OSError("no clock")

        class Closed:
            def write(self, text):
                raise OSError("closed")

            def flush(self):
                raise OSError("closed")
        failing = entered(timer=broken)
        self.assertEqual(failing[:4], (code, printed, files, sent))
        self.assertEqual({json.loads(line)["seconds"] for line in failing[4].getvalue().splitlines()}, {None})
        self.assertEqual(entered(err=Closed())[:4], (code, printed, files, sent))

    def test_the_open_pull_requests_are_read_four_at_once_and_kept_in_the_listed_order(self):  # decision 1138
        # By default four snapshots at once and no more, the record the one read one at a time writes, in the listed
        # order though the first listed ends last; one login asked once. Threads wait on each other; the one bounded
        # wait is for a fifth that never comes.
        numbers, login, rate = [3, 5, 7, 9, 11, 13], "alice", {"status": 403, "headers": {"x-ratelimit-remaining": "0"}}
        pulls = {n: "/repos/%s/pulls/%d" % (self.HOME, n) for n in numbers}
        permission = "/repos/%s/collaborators/%s/permission" % (self.HOME, login)

        def in_pass():
            frame = sys._getframe()     # the pass's thread alone has run_entry on its stack
            while frame is not None and frame.f_code.co_name != "run_entry":
                frame = frame.f_back
            return frame is not None

        def once(future):
            with contextlib.suppress(concurrent.futures.InvalidStateError):
                future.set_result(None)

        def entered(pool, limited=None):
            table = self.table(numbers=numbers)
            for n in numbers:
                table[("GET", pulls[n])] = dict(rate, body=None) if limited == pulls[n] else {"status": 200, "headers": {},
                                                                                             "body": {}}
            table[("GET", permission)] = dict(rate, body=None) if limited == permission else {
                "status": 200, "headers": {}, "body": {"permission": "read", "user": {"login": login, "id": 1001,
                                                                                    "type": "User"}}}
            hub, live, ended, read = Hub(table), [], [], {}
            four, five, nine, rest = (concurrent.futures.Future() for _ in range(4))

            def snapshot(transport, repo, number, identities, who, runs_whole, clock, *, kept, with_head, opener, recorded,
                         opened):
                live.append(number)
                at, worker = live.index(number) + 1, not in_pass()     # how many live before it, and it
                read.setdefault(number, []).append((at, not worker))
                try:
                    once(five) if at >= 5 else None
                    if worker and not four.done():
                        once(four) if at >= 4 else None
                        four.result(timeout=10)
                        with contextlib.suppress(concurrent.futures.TimeoutError):
                            five.result(timeout=0.3)    # a fifth thread, were there one, begins
                    if worker and number != 9:
                        nine.result(timeout=10)         # the fourth listed reads first
                    if worker and number == 3 and limited is None:
                        rest.result(timeout=10)         # the first listed ends last
                    transport.send({"method": "GET", "path": pulls[number], "accept": "application/json", "body": None})
                    who.typed(login, 1001)              # reads on past a failed ask
                    return support.facts(item=dict(support.ITEM, number=number)), "A title", "a" * 40
                finally:
                    live.remove(number)
                    ended.append(number)
                    once(nine) if number == 9 else None
                    once(rest) if len(ended) == 5 else None
            minted = iter(range(10 ** 6))
            with unittest.mock.patch.object(entry.facts_, "snapshot", snapshot), \
                    unittest.mock.patch.object(entry, "mint_id", lambda prefix: "%s_%020d" % (prefix, next(minted))):
                code, _, files, _ = self.run_entry(hub, pool=pool)
            self.assertEqual(code, 0)
            asked = {path: [r["path"] for _, r in hub.sent].count(path) for path in (permission, pulls[9])}
            return files["pass.json"], read, asked
        one, read, asked = entered(1)
        self.assertEqual((read, asked[permission]), ({n: [(1, True)] for n in numbers}, 1))
        four, read, asked = entered(None)
        self.assertEqual((four, asked[permission]), (one, 1))
        self.assertEqual([e["facts"]["item"]["number"] for e in four["pull_requests"]], numbers)
        self.assertEqual((max(at for n in numbers for at, _ in read[n]), {here for n in numbers for _, here in read[n]}),
                         (4, {False}))
        # A rate limit to a snapshot's read or its account reader's, even read on, leaves that one alone out, sent once;
        # the two not begun then are read after, one at a time, in the pass's own thread.
        for limited in (pulls[9], permission):
            out, read, asked = entered(None, limited)
            self.assertEqual([e for e in out["left_out"] if e.get("code") == "facts_unanswered"],
                             [{"item": dict(support.ITEM, number=9), "code": "facts_unanswered"}], limited)
            self.assertEqual([e["facts"]["item"]["number"] for e in out["pull_requests"]], [3, 5, 7, 11, 13], limited)
            self.assertEqual(asked[limited], 1, limited)
            self.assertEqual(sorted(read[n][0][0] for n in (3, 5, 7, 9)), [1, 2, 3, 4], limited)
            self.assertEqual({n: read[n] for n in (11, 13)}, {11: [(1, True)], 13: [(1, True)]}, limited)

    def test_the_pull_requests_that_left_are_read_four_at_once_and_kept_in_the_listed_order(self):  # issue 1025
        # Three newly left, two gone: four at once, the first listed ending after three others; the open one first.
        config = entry.configuration(ROOT, "factory/v0.3.1")
        now = "2026-10-12T12:00:00Z"
        before = [{"pull_requests": [{"facts": {"item": {"number": n}}} for n in (3, 5, 6, 7)],
                   "reconciled": {"runs": [], "passes": [], "keys": [], "items": [], "dispatched": [], "owed": [],
                                  "left": [{"number": 9, "at": now}, {"number": 11, "at": now}]}}]
        rate = {"status": 403, "headers": {"x-ratelimit-remaining": "0"}, "body": None}

        def once(future):
            with contextlib.suppress(concurrent.futures.InvalidStateError):
                future.set_result(None)

        def entered(pool, limited=None, before_=None):
            live, ended, read, sent = [], [], {}, []
            four, rest, told = (concurrent.futures.Future() for _ in range(3))
            first = limited in ("/pulls/%d" % n for n in (3, 5, 6, 9))
            once(told) if not first else None

            class Answers:
                def send(self, req):
                    sent.append(req["path"])
                    return rate if req["path"] == limited else {"status": 200, "headers": {}, "body": {}}

            def seen_read(transport, item, held, *rest_):
                number, frame = item["number"], sys._getframe()
                while frame is not None and frame.f_code.co_name != "entered":
                    frame = frame.f_back
                worker, path = frame is None, "/pulls/%d" % item["number"]
                live.append(number)
                once(four) if len(live) == 4 else None
                read.setdefault(number, []).append((held, len(live), not worker))
                try:
                    if worker and number in (3, 5, 6, 9):
                        four.result(timeout=10)
                    if worker and number == 3:
                        rest.result(timeout=10)
                    try:
                        transport.send({"method": "GET", "path": path})
                    except github.Unanswered:
                        pass
                    if worker and path != limited:
                        told.result(timeout=10)     # the first four end only once the limited one has been answered
                    return [{"key": "w%d" % number}], [], True
                finally:
                    live.remove(number)
                    ended.append(number)
                    once(told) if path == limited else None
                    once(rest) if len(set(ended) & {5, 6, 9}) == 3 else None
            stages = entry.Stages(ticking(), io.StringIO())
            with unittest.mock.patch.object(entry.seen_, "read", seen_read), \
                    unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)):
                out = entry.writes_seen(Answers(), config, [7], {}, before, "2026-10-11T06:00:00Z", lambda: self.CLOCK,
                                        (), stages, pool=pool, limited=before_)
            said = [json.loads(line) for line in stages.out.getvalue().splitlines()]
            return out, read, sent, said
        one, read, sent, _ = entered(1)
        self.assertEqual({n: [(h, at) for h, at, _ in r] for n, r in read.items()},
                         {7: [(None, 1)], 3: [(entry.seen_.LEFT, 1)], 5: [(entry.seen_.LEFT, 1)],
                          6: [(entry.seen_.LEFT, 1)], 9: [(entry.seen_.GONE, 1)], 11: [(entry.seen_.GONE, 1)]})
        self.assertEqual([w["key"] for w in one[0]["writes"]], ["w7", "w3", "w5", "w6", "w9", "w11"])
        self.assertEqual((one[0]["whole"], one[1], one[2]), (True, [], [3, 5, 6]))
        four, read, sent, said = entered(4)
        self.assertEqual(four, one)
        self.assertEqual(read[7], [(None, 1, True)])
        self.assertEqual((max(at for n in (3, 5, 6, 9, 11) for _, at, _ in read[n]),
                          {here for n in (3, 5, 6, 9, 11) for _, _, here in read[n]}), (4, {False}))
        self.assertEqual({l["stage"]: l.get("count") for l in said if l["stage"].startswith("seen_")},
                         {"seen_open": 1, "seen_left": 3, "seen_gone": 2, "seen_pushes": None})
        # A rate limit leaves that one alone short and owed, though it read on; the one not begun is read after, here.
        for number in (5, 9):
            limited, read, sent, _ = entered(4, "/pulls/%d" % number)
            self.assertEqual((limited[0]["whole"], limited[1], limited[2]), (False, [number], [3, 5, 6]), number)
            self.assertEqual([w["key"] for w in limited[0]["writes"]],
                             [k for k in ("w7", "w3", "w5", "w6", "w9", "w11") if k != "w%d" % number])
            self.assertEqual((sent.count("/pulls/%d" % number), read[11]), (1, [(entry.seen_.GONE, 1, True)]), number)
        found = entry.reconcile.reconcile(limited[0], {"applied": [], "read": [], "at": {}, "whole": True}, [], before,
                                          config["controller"]["accounts"])
        self.assertIn("reconciliation_unreadable", entry.reconcile.alerts(found))
        # An open one's rate limit leaves its own read as it was, and those that left begin in no thread (issue 1747).
        limited, read, _, _ = entered(4, "/pulls/7")
        self.assertEqual((limited, {here for n in (3, 5, 6, 9, 11) for _, _, here in read[n]}), (one, {True}))
        # So does one the pass met before, by any read.
        _, read, _, _ = entered(4, limited=None, before_=[True])
        self.assertEqual({here for n in (3, 5, 6, 9, 11) for _, _, here in read[n]}, {True})
        # The pass hands its own pool on.
        pools, real = [], entry.writes_seen
        with unittest.mock.patch.object(entry, "writes_seen", lambda *a, **k: pools.append(k.get("pool")) or real(*a, **k)):
            self.run_entry(Hub(self.table(numbers=[7])), pool=None)
        self.assertEqual(pools, [entry.POOL])

    def test_a_rate_limit_any_read_of_the_pass_meets_keeps_its_later_reads_out_of_threads(self):  # issue 1747
        # One met before the snapshots, by the issue list or the opening Runs' read, holds back both pools.
        path = "/repos/%s/limited" % self.HOME
        opened, listing = entry.applied.opened, entry.items.open_issues

        def asking(where, real):
            def ask(transport, *a, **k):
                transport.send({"method": "GET", "path": path + where, "accept": "application/json", "body": None})
                return real(transport, *a, **k)
            return ask
        for status, told in ((200, [[], []]), (429, [[True], [True]])):
            for where in ("/opened", "/issues"):
                table, handed, real = self.table(numbers=[7]), [], entry.snapshots
                for at in ("/opened", "/issues"):
                    table[("GET", path + at)] = {"status": status if at == where else 200, "headers": {}, "body": []}
                with unittest.mock.patch.object(entry.applied, "opened", asking("/opened", opened)), \
                        unittest.mock.patch.object(entry.items, "open_issues", asking("/issues", listing)), \
                        unittest.mock.patch.object(entry, "snapshots",
                                                   lambda n, one, pool, seen: handed.append(list(seen)) or real(n, one, pool, seen)):
                    code, _, _, _ = self.run_entry(Hub(table), pool=None)
                self.assertEqual((code, handed), (0, told), (status, where))
        # One an open pull request's snapshot met holds back the reads that left.
        table, handed, real = self.table(numbers=[7]), [], entry.snapshots
        table[("GET", "/repos/%s/pulls/7" % self.HOME)] = {"status": 429, "headers": {}, "body": None}
        with unittest.mock.patch.object(entry, "snapshots",
                                        lambda n, one, pool, seen: handed.append(list(seen)) or real(n, one, pool, seen)):
            code, _, _, _ = self.run_entry(Hub(table), pool=None)
        self.assertEqual((code, handed), (0, [[], [True]]))

    def test_a_rate_limit_is_a_429_or_a_403_with_no_request_left_or_a_time_to_wait(self):  # decision 1138
        def answer(status, **headers):
            return {"status": status, "headers": headers, "body": None}
        for limited in (answer(429), answer(403, **{"x-ratelimit-remaining": "0"}), answer(403, **{"retry-after": "60"})):
            self.assertTrue(entry.rate_limited(limited), limited)
        for other in (answer(403), answer(403, **{"x-ratelimit-remaining": "1"}), answer(200, **{"retry-after": "60"}),
                      answer(404, **{"x-ratelimit-remaining": "0"}), {"status": 403, "headers": None}, None, "403"):
            self.assertFalse(entry.rate_limited(other), other)

    def test_the_writes_seen_and_the_recorded_effects_are_timed_by_what_they_read(self):  # issue 1025
        # Open, newly left and gone pull requests, each apart; each port's list apart from its artifacts, and each port
        # whole, its wait included, said as it ends.
        config = entry.configuration(ROOT, "factory/v0.3.1")
        now = "2026-10-12T12:00:00Z"
        before = [{"pull_requests": [{"facts": {"item": {"number": 5}}}, {"facts": {"item": {"number": 7}}}],
                   "reconciled": {"runs": [], "passes": [], "keys": [], "items": [], "dispatched": [], "owed": [],
                                  "left": [{"number": 9, "at": now}, {"number": 11, "at": now}]}}]
        said = io.StringIO()
        stages = entry.Stages(ticking(), said)
        with unittest.mock.patch.object(entry.seen_, "read", lambda *a: ([], [], True)), \
                unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)):
            entry.writes_seen(None, config, [7, 8], {}, before, "2026-10-11T06:00:00Z", lambda: self.CLOCK, (), stages,
                              [3])
        lines = [json.loads(line) for line in said.getvalue().splitlines()]
        # Each read is a second, by the ticking timer: two open, one newly left, two gone, one served issue (issue 837).
        self.assertEqual([(l["stage"], l.get("count"), l["seconds"]) for l in lines],
                         [("seen_open", 2, 2.0), ("seen_left", 1, 1.0), ("seen_gone", 2, 2.0), ("seen_issues", 1, 1.0),
                          ("seen_pushes", None, 1.0)])

        listed = "/repos/o/r/actions/workflows/poller.yml/runs?per_page=100"
        artifact = "/repos/o/r/actions/runs/1/artifacts"

        class Answers:
            def send(self, req):
                return {"status": 200, "headers": {}, "body": {}}

        def effects(transport, *args, **kwargs):
            for path in (listed, artifact, artifact):
                transport.send({"method": "GET", "path": path})
            return {"applied": [{"run": "r_01JA7Q"}], "read": ["r_01JA7Q"], "at": {"r_01JA7Q": "2026-10-11T05:00:00Z"},
                    "items": {"r_01JA7Q": {"repo": "o/r", "type": "pull_request", "number": 42}}, "whole": True}

        def written(transport, *args, **kwargs):
            for path in (listed, listed, artifact):
                transport.send({"method": "GET", "path": path})
            return {"written": [], "read": [], "at": {}, "whole": True}
        said = io.StringIO()
        with unittest.mock.patch.object(entry.applied, "effects", effects), \
                unittest.mock.patch.object(entry.passes, "written", written):
            # The passes' records are read before the issues are listed, the Runs' after the writes are seen (issue 837).
            from_passes = entry.recorded_passes(Answers(), config, 777, [], "2026-10-11T06:00:00Z", lambda s: None,
                                                entry.Stages(ticking(), said))
            both = entry.recorded_effects(Answers(), config, None, [], "2026-10-11T06:00:00Z", from_passes, lambda s: None,
                                          entry.Stages(ticking(), said))
        # Each Run's item reaches reconciliation beside its record (issue 381).
        self.assertEqual(both["items"], {"r_01JA7Q": {"repo": "o/r", "type": "pull_request", "number": 42}})
        self.assertEqual((both["applied"], both["read"]["runs"]), ([{"run": "r_01JA7Q"}], ["r_01JA7Q"]))
        lines = [json.loads(line) for line in said.getvalue().splitlines()]
        self.assertEqual([(l["stage"], l.get("count")) for l in lines],
                         [("poller", None), ("poller_list", 2), ("poller_artifacts", 1),
                          ("applied", None), ("applied_list", 1), ("applied_artifacts", 2)])

    def test_a_pull_request_left_out_and_closed_before_the_next_pass_is_read_as_left(self):  # issue 1194
        # The last pass left out 42, its facts unanswered, 43, moved twice, and 46, not facts, and owed none: closed
        # before this pass, each is read as left and stamped, by its type whatever its code. One still listed is read
        # open; an issue of a number, or an entry naming no item, is no pull request that left; nor is one an older
        # record alone left out (Astra, Muse).
        config = entry.configuration(ROOT, "factory/v0.3.1")
        home = config["controller"]["home"]["repo"]
        pull = lambda n: {"repo": home, "type": "pull_request", "number": n}
        reconciled = {"runs": [], "passes": [], "keys": [], "items": [], "dispatched": [], "owed": []}
        older = {"pull_requests": [], "left_out": [{"item": pull(41), "code": "facts_unanswered"}], "reconciled": reconciled}
        before = [older, {"pull_requests": [{"facts": {"item": pull(7)}}],
                          "left_out": [{"item": pull(42), "code": "facts_unanswered"},
                                       {"item": pull(43), "code": "pull_moved"},
                                       {"item": pull(45), "code": "facts_unanswered"},
                                       {"item": {"repo": home, "type": "issue", "number": 44}, "code": "facts_unanswered"},
                                       {"item": pull(46), "code": "not_facts"}, {"item": None, "code": "not_facts"}],
                          "reconciled": reconciled}]
        spied = []

        def read(transport, item, held, *rest, **told):
            spied.append((item["type"], item["number"], held))
            return [], [], True
        with unittest.mock.patch.object(entry.seen_, "read", read), \
                unittest.mock.patch.object(entry.seen_, "repo_read", lambda *a: True), \
                unittest.mock.patch.object(entry.seen_, "pushes", lambda *a, **k: ([], True)):
            seen, unread, newly, _, _, _ = entry.writes_seen(None, config, [7, 45], {}, before, "2026-10-11T06:00:00Z",
                                                          lambda: self.CLOCK)
        self.assertEqual([s for s in spied if s[0] == "pull_request"],
                         [("pull_request", 7, None), ("pull_request", 45, None),
                          ("pull_request", 42, entry.seen_.LEFT), ("pull_request", 43, entry.seen_.LEFT),
                          ("pull_request", 46, entry.seen_.LEFT)])
        self.assertEqual((newly, unread), ([42, 43, 46], []))
        self.assertIn(("issue", 44, entry.seen_.LEFT), spied)
        now = "2026-10-12T12:00:00Z"
        self.assertEqual(entry.reconcile.carried(before, None, seen, now, unread, newly)["left"],
                         [{"number": n, "at": now} for n in (42, 43, 46)])

    def test_only_the_entry_reads_the_clock_or_the_environment(self):
        # Every other module of controller/ is a function of what it is given (the test above it); the entry takes the
        # clock, the environment, the sleep and the transport as arguments, so that a test gives each.
        reaching = {"os", "time", "random", "sys"}
        for module in sorted(m for m in (ROOT / "controller").glob("*.py") if m.name != "__main__.py"):
            tree = ast.parse(module.read_text())
            imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | \
                {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            self.assertFalse(imported & reaching, module.name)
            self.assertFalse([n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr in ("now", "utcnow")],
                             module.name)
        main = ast.parse((ROOT / "controller" / "__main__.py").read_text())
        self.assertLessEqual({"os", "time"}, {a.name for n in ast.walk(main) if isinstance(n, ast.Import)
                                                         for a in n.names})
        hub = Hub(self.table())
        _, _, files, _ = self.run_entry(hub)
        self.assertEqual(files["pass.json"]["now"], "2026-10-12T12:00:00Z")
        self.assertRegex(files["pass.json"]["pass"], r"^p_[0-9A-Z]{20}$")
        minted = {entry.mint_id("r") for _ in range(100)}
        self.assertEqual(len(minted), 100)


class Floor(unittest.TestCase):
    NOW = "2026-10-12T12:00:00Z"

    def test_the_floor_is_the_oldest_creation_or_now_less_behind(self):  # issue 1742
        self.assertEqual(records.floor(["2026-10-01T00:00:00Z", "2026-08-01T09:00:00Z"], self.NOW), "2026-06-27T09:00:00Z")
        self.assertEqual(records.floor(["2026-10-10T00:00:00Z"], self.NOW), "2026-08-28T12:00:00Z")
        self.assertEqual(records.floor([], self.NOW), "2026-08-28T12:00:00Z")

    def test_an_opening_run_made_its_life_before_its_pull_request_is_at_the_floor(self):  # issue 1792
        # A Run made at the floor is kept, one a second before it is below (`_list`'s own test holds the second).
        made = datetime.datetime(2026, 9, 20) - datetime.timedelta(seconds=records.LIFE)
        self.assertEqual(records.floor(["2026-09-20T00:00:00Z"], self.NOW), made.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.assertGreater(records.floor(["2026-09-20T00:00:00Z"], self.NOW),
                           (made - datetime.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def test_a_runs_own_creation_is_the_floor_as_it_is(self):  # issue 1819
        item = "2026-09-20T00:00:00Z"
        runs = ["2026-09-01T00:00:00Z", "2026-06-01T00:00:00Z", "2026-08-01T00:00:00Z"]
        self.assertEqual(records.floor([item], self.NOW, runs), "2026-06-01T00:00:00Z")
        # A Run made after the item's creation less `LIFE` leaves the floor there.
        self.assertEqual(records.floor([item], self.NOW, ["2026-09-01T00:00:00Z"]), records.floor([item], self.NOW))
        self.assertEqual(records.floor([], self.NOW, iter(["2026-08-01T00:00:00Z"])), "2026-08-01T00:00:00Z")
        self.assertEqual(records.floor(["2026-10-10T00:00:00Z"], self.NOW, ["2026-10-01T00:00:00Z"]), "2026-08-28T12:00:00Z")
        for odd in (None, "2026-06-01", 7):
            self.assertIsNone(records.floor([item], self.NOW, [odd, "2026-06-01T00:00:00Z"]), odd)

    def test_a_creation_too_early_to_stand_a_runs_life_behind_gives_no_floor(self):  # issue 1792
        self.assertIsNone(records.floor(["0001-01-01T00:00:00Z"], self.NOW))

    def test_a_now_too_early_to_look_back_from_gives_no_floor(self):  # issue 1792
        self.assertIsNone(records.floor([], "0001-02-01T00:00:00Z"))

    def test_a_floor_before_the_year_1000_keeps_four_digits(self):  # issue 1792: glibc's `%Y` drops them
        self.assertEqual(records.floor(["1000-01-15T00:00:00Z"], self.NOW), "0999-12-11T00:00:00Z")

    def test_the_creations_may_be_read_once(self):  # issue 1792
        self.assertEqual(records.floor(iter(["2026-06-01T00:00:00Z"]), self.NOW),
                         records.floor(["2026-06-01T00:00:00Z"], self.NOW))

    def test_a_runs_life_is_githubs_ceiling_on_one_run(self):  # issue 1792
        # GitHub ends a workflow run 35 days on, every job's queue and approval included.
        self.assertGreaterEqual(records.LIFE, 35 * 24 * 60 * 60)

    def test_a_creation_or_a_now_that_is_no_time_gives_no_floor(self):  # issue 1742
        for odd in (None, "2026-10-01", 7, "2026-10-01T00:00:00Z "):
            self.assertIsNone(records.floor(["2026-10-01T00:00:00Z", odd], self.NOW), odd)
        self.assertIsNone(records.floor([], "now"))

    def test_no_configured_window_over_runs_reaches_past_behind(self):  # issue 1742
        # A re-run, up to 30 days on, keeps its creation and moves its start.
        rerun = 30 * 24 * 60 * 60
        defaults = json.loads((ROOT / "config" / "defaults.json").read_text())

        def windows(found):
            for key, value in found.items():
                if isinstance(value, dict):
                    yield from windows(value)
                elif key.endswith("_seconds"):
                    yield key, value
        found = dict(windows(CONTROLLER), **dict(windows(defaults["limits"])),
                     reconciliation=entry.WINDOW + CONTROLLER["not_run_seconds"])
        self.assertGreaterEqual(len(found), 9)
        self.assertEqual({k: v for k, v in found.items() if not 0 < v <= records.BEHIND - rerun}, {})

    def test_runs_that_never_started_below_the_floor_are_forgotten_until_an_open_item_predates_them(self):  # issue 1793
        from tests.test_adapters import nth_run, older_than, slice_of
        now = "2026-12-08T00:00:00Z"
        below = records.floor([], now)

        def never_started(third, floor):
            # Seconds past the floor now less `BEHIND`: two Runs above it, the third as given, on two items.
            rows = [nth_run(n, second=records.BEHIND - ahead, conclusion="startup_failure", status="completed",
                            run_attempt=1, name=NAME.replace("#264", "#%d" % (264 + n % 2)).replace(
                                "r_01JA6Z", "r_%07dA" % n)) for n, ahead in ((1, 2), (2, 1), (3, third))]
            kept = {(records.named(r["name"])["run"], r["run_started_at"]): None for r in rows}
            older = [older_than(floor, 1)] if rows[2]["created_at"] < floor else []
            got = records.runs(github.Replay(slice_of(rows, 3) + older), canary(), "main", [WORKFLOW], DISPATCHER,
                               per_page=100, sleep=lambda s: None, kept=kept, floor=floor)
            return got["complete"], pass_.never_started(got["runs"], now, {"faults": 3, "items": 2})
        self.assertEqual(never_started(-1, below), (True, False))
        self.assertEqual(never_started(0, below), (True, True))
        self.assertEqual(never_started(-1, records.floor(["2026-10-01T00:00:00Z"], now)), (True, True))

class Advisory(unittest.TestCase):
    """`controller/advisory.py`: whether the day's ceiling admits one more advisory read (decision 0224)."""

    NOW = "2026-11-18T13:00:00Z"
    HARNESS = {"readers": {"astra": {}}, "advisory_ceiling_usd_per_day": 30, "advisory_worst_case_usd": 2}

    @staticmethod
    def ran(started: str = "2026-11-18T09:00:00Z", intent: str = "review-change", **advice) -> dict:
        return dict({"run": "r_01JA7Q", "intent": intent, "started_at": started, "status": "completed"}, **advice)  # finished

    def test_the_days_advisory_spend_counts_an_unknown_cost_at_the_worst_case_and_never_at_nought(self):
        from controller import advisory
        ran = self.ran
        # What one review Run of the day counts: its cost, where it finished, asked and gives one above nought; nothing
        # where it finished and asked no reader; and the worst case for every other.
        for record, counts in ((ran(advisory_asks=1, advisory_cost_usd=0.93), 0.93), (ran(advisory_asks=2, advisory_cost_usd=100000), 100000),
                               (ran(advisory_asks=0, advisory_cost_usd=None), 0), (ran(advisory_asks=0, advisory_cost_usd=0), 0),
                               (ran(advisory_asks=0), 0),
                               # It asked and gives no cost, or nought, which no read costs.
                               (ran(advisory_asks=1, advisory_cost_usd=None), 2), (ran(advisory_asks=1), 2),
                               (ran(advisory_asks=2, advisory_cost_usd=0), 2), (ran(advisory_asks=1, advisory_cost_usd=-0.0), 2),
                               (ran(advisory_asks=2, advisory_cost_usd=5e-324), 2), (ran(advisory_asks=2, advisory_cost_usd=4e-7), 2),
                               (ran(advisory_asks=2, advisory_cost_usd=0.000001), 0.000001),
                               (ran(advisory_asks=100, advisory_cost_usd=29), 29),
                               # Its advice was not read, or it is still running, whatever it says.
                               (ran(), 2), (ran(advisory_cost_usd=0.5), 2),
                               (ran(status="in_progress", advisory_asks=1, advisory_cost_usd=0.01), 2),
                               (ran(status="queued", advisory_asks=0, advisory_cost_usd=None), 2),
                               (ran(status=None, advisory_asks=1, advisory_cost_usd=0.01), 2),
                               # Its fields do not agree, or hold what no record may: a cost above the most a record holds
                               # counts that most, never the worst case alone, and one that is no number the worst case.
                               (ran(advisory_asks=0, advisory_cost_usd=5), 2), (ran(advisory_asks=1, advisory_cost_usd=-1), 2),
                               (ran(advisory_asks=1, advisory_cost_usd=float("nan")), 2),
                               (ran(advisory_asks=1, advisory_cost_usd=float("inf")), 100000),
                               (ran(advisory_asks=1, advisory_cost_usd=10 ** 400), 100000), (ran(advisory_asks=1, advisory_cost_usd=100000.01), 100000),
                               (ran(advisory_asks=1, advisory_cost_usd="0.93"), 2), (ran(advisory_asks=1, advisory_cost_usd=True), 2),
                               (ran(advisory_asks=True, advisory_cost_usd=0.5), 2), (ran(advisory_asks=-1, advisory_cost_usd=0.5), 2),
                               (ran(advisory_asks="1", advisory_cost_usd=0.5), 2), (ran(advisory_asks=101, advisory_cost_usd=0.5), 2),
                               (ran(advisory_asks=0, advisory_cost_usd=float("nan")), 2), (None, 2), ("a run", 2), ([], 2),
                               (ran(advisory_asks=0, advisory_cost_usd=True), 2), (ran(advisory_asks=0, advisory_cost_usd=False), 2),
                               (ran(advisory_asks=0, advisory_cost_usd=-1), 2), (ran(advisory_asks=0, advisory_cost_usd="0"), 2)):
            self.assertEqual(advisory.counted(record, 2), counts, record)
        # A re-run's record is of its latest attempt: each attempt before it counts the worst case, and one whose attempt
        # cannot be read counts as many as a Run may have, a hundred (the Solution Architect, 2026-11-27).
        for record, counts in ((ran(advisory_asks=1, advisory_cost_usd=0.5, advisory_attempt=2), 2.5),
                               (ran(advisory_asks=1, advisory_cost_usd=0.5, advisory_attempt=3), 4.5),
                               (ran(advisory_asks=0, advisory_attempt=100), 198), (ran(status="in_progress", advisory_attempt=2), 4),
                               (ran(advisory_asks=1, advisory_cost_usd=0.5, advisory_attempt=None), 198.5),
                               (ran(status="in_progress", advisory_attempt=None), 200)):
            self.assertEqual(advisory.counted(record, 2), counts, record)
        for attempt in (1, 0, -2, 101, True, "2", 2.0, [2]):
            self.assertEqual(advisory.counted(ran(advisory_asks=1, advisory_cost_usd=0.5, advisory_attempt=attempt), 2), 198.5, attempt)
        # A record that names who re-ran it is a re-run's: with no attempt named, it cannot show it is a first.
        for rerun in (True, False, None):
            self.assertEqual(advisory.counted(ran(advisory_asks=1, advisory_cost_usd=0.5, rerun_by_dispatcher=rerun), 2), 198.5, rerun)
        self.assertEqual(advisory.counted(ran(advisory_asks=1, advisory_cost_usd=0.5, rerun_by_dispatcher=False, advisory_attempt=2), 2), 2.5)
        # The day is the UTC date of the pass's now. A review Run that started on another day counts nothing, and so does
        # a Run of another Intent; one whose start cannot be read is not shown to be another day's, and counts.
        records = [ran(advisory_asks=1, advisory_cost_usd=1.5), ran("2026-11-18T00:00:00Z", advisory_asks=1, advisory_cost_usd=0.25),
                   ran("2026-11-17T23:59:59Z", advisory_asks=1, advisory_cost_usd=100, ended_at="2026-11-17T23:59:59Z"),
                   ran("2026-11-19T00:00:00Z", advisory_asks=1, advisory_cost_usd=100),
                   ran(intent="fix-findings", advisory_asks=1, advisory_cost_usd=100), ran("2026-11-18T23:59:59Z")]
        self.assertEqual(advisory.spent(records, self.NOW, 2), 3.75)
        # A finished Run counts on every day it touched, from its start to its end, read as its start where it gives none
        # that can be read: one that ran across midnight counts on both days (the Solution Architect, 2026-11-27).
        for start, end, counts in (("2026-11-17T23:00:00Z", "2026-11-18T00:30:00Z", 7), ("2026-11-18T23:00:00Z", "2026-11-19T00:30:00Z", 7),
                                   ("2026-11-16T23:00:00Z", "2026-11-19T00:30:00Z", 7), ("2026-11-16T23:00:00Z", "2026-11-17T23:59:59Z", 0),
                                   ("2026-11-19T00:00:00Z", "2026-11-19T00:30:00Z", 0), ("2026-11-18T09:00:00Z", "2026-11-17T00:00:00Z", 7),
                                   ("2026-11-19T09:00:00Z", "2026-11-17T00:00:00Z", 0),
                                   # One whose end cannot be read may have ended on any day since its start, today among them.
                                   ("2026-11-17T23:00:00Z", None, 7), ("2026-11-16T23:00:00Z", "2026-11-17", 7),
                                   ("2026-11-17T23:00:00Z", "2026-11-18T00:30:00Zx", 7), ("2026-11-16T23:00:00Z", "2026-11-31T00:30:00Z", 7),
                                   ("2026-11-19T09:00:00Z", None, 0), ("2026-11-17T23:00:00Z", "2026-11-17T01:00:00Z", 7)):
            self.assertEqual(advisory.spent([ran(start, advisory_asks=1, advisory_cost_usd=7, ended_at=end)], self.NOW, 2), counts, (start, end))
        record = ran("2026-11-17T23:00:00Z", advisory_asks=1, advisory_cost_usd=7)
        self.assertEqual([advisory.spent([dict(record, ended_at=None)], d, 2) for d in ("2026-11-16T12:00:00Z", "2026-11-20T00:00:00Z")], [0, 7])
        # Across a month's end and a year's, a day is its whole date.
        record = ran("2026-12-31T23:59:59Z", advisory_asks=1, advisory_cost_usd=7, ended_at="2027-01-01T00:00:01Z")
        for day, counts in (("2026-12-31T12:00:00Z", 7), ("2027-01-01T12:00:00Z", 7), ("2027-01-02T00:00:00Z", 0),
                            ("2026-12-30T23:59:59Z", 0), ("2026-11-30T12:00:00Z", 0)):
            self.assertEqual(advisory.spent([record], day, 2), counts, day)
        # A `now` that names no day shows no Run another day's: each counts.
        for when in ("", "2026-13-45T00:00:00Z", None, 7, "2026-11-19"):
            self.assertEqual(advisory.spent([ran("2026-11-01T09:00:00Z", advisory_asks=1, advisory_cost_usd=7)], when, 2), 7, when)
        # The worst case counted is the one handed, whatever it is.
        for worst in (0.01, 1.5, 9.99):
            self.assertEqual(advisory.spent([ran(status="in_progress"), ran(advisory_asks=1)], self.NOW, worst), 2 * worst, worst)
        self.assertEqual(advisory.spent([ran("2026-11-17T23:00:00Z", advisory_asks=1, advisory_cost_usd=7, advisory_attempt=2,
                                             ended_at="2026-11-18T00:30:00Z")], self.NOW, 2), 9)
        # A Run still in flight counts on today's sum whatever day it started: what runs across midnight is carried.
        for start in ("2026-11-17T23:59:59Z", "2026-11-10T00:00:00Z", "2026-11-19T00:00:00Z"):
            for status in ("in_progress", "queued", None):
                self.assertEqual(advisory.spent([ran(start, status=status, advisory_asks=1, advisory_cost_usd=0.01)], self.NOW, 2), 2,
                                 (start, status))
        self.assertEqual(advisory.spent([ran("2026-11-17T23:59:59Z", intent="fix-findings", status="in_progress")], self.NOW, 2), 0)
        for start in (None, "", 1795000000, "20261118T090000Z", " 2026-11-18T09:00:00Z", "2026-11-17", "2026-11-17T23:59:59+00:00",
                      "2026-99-99T00:00:00Z", "2026-02-30T12:00:00Z", "2026-11-17T25:00:00Z", "2026-11-17T23:60:00Z",
                      "2026-11-17T23:59:59Zx", "2026-11-17T23:59:59Z\n", "2026-1-1T00:00:00Z", "2026-11-1T09:00:00Z"):
            self.assertEqual(advisory.spent([ran(start, advisory_asks=1, advisory_cost_usd=7)], self.NOW, 2), 7, start)
        self.assertEqual(advisory.spent([{"intent": "review-change"}, None, "x"], self.NOW, 2), 6)
        # One whose Intent cannot be read is not shown to be another Intent's either, and counts: an empty or ill-formed
        # name among them.
        for intent in (None, 7, ["review-change"], "", "-", "Review-change", "fix-findings ", "a"):
            self.assertEqual(advisory.spent([ran(intent=intent, advisory_asks=1, advisory_cost_usd=7)], self.NOW, 2), 7, intent)
            self.assertEqual(advisory.spent([ran(intent=intent, status="in_progress")], self.NOW, 2), 2, intent)
        self.assertEqual(advisory.spent([{"status": "in_progress"}], self.NOW, 2), 2)
        self.assertEqual(advisory.spent([], self.NOW, 2), 0)
        # Two records of one Run are two counts: nothing here says which is the Run's, and more is the safe way.
        self.assertEqual(advisory.spent([ran(advisory_asks=1, advisory_cost_usd=10)] * 2, self.NOW, 2), 20)

    def test_a_run_is_reserved_no_more_than_its_own_ceiling(self):
        from controller import advisory
        ran, now = self.ran, self.NOW
        capped = dict(self.HARNESS, advisory_worst_case_usd=12, advisory_ceiling_usd_per_run=9)
        flying = ran(status="in_progress")
        # The issue's case: $12 of readers, a $9 Run cap and a $30 day admit a third Run, since three cost $27 at most.
        self.assertIs(advisory.admits([flying] * 2, True, now, capped), True)
        self.assertIs(advisory.admits([flying] * 3, True, now, capped), False)
        self.assertIs(advisory.admits([], True, now, dict(capped, advisory_ceiling_usd_per_day=9)), True)
        self.assertIs(advisory.admits([ran(advisory_asks=1, advisory_cost_usd=1, advisory_attempt=3)], True, now, capped), True)
        self.assertIs(advisory.admits([ran(advisory_asks=1)] * 2, True, now, capped), True)
        self.assertIs(advisory.admits([], True, now, dict(capped, advisory_ceiling_usd_per_day=8.99)), False)
        for run, day in ((0.5, 1), (0.01, 0.01)):
            self.assertIs(advisory.admits([flying] * int(day / run - 1), True, now,
                                          dict(capped, advisory_ceiling_usd_per_day=day, advisory_ceiling_usd_per_run=run)), True, run)
        # A cost that was read counts as itself, above the Run's ceiling or not.
        self.assertIs(advisory.admits([ran(advisory_asks=1, advisory_cost_usd=11)] * 2, True, now, capped), False)
        # A Run's ceiling above the worst case, or one no schema would hold, leaves the worst case.
        self.assertIs(advisory.admits([flying] * 2, True, now, dict(capped, advisory_ceiling_usd_per_day=36,
                                                                        advisory_ceiling_usd_per_run=20)), True)
        for odd in (None, 20, 0, 0.009, -9, True, "9", float("nan"), float("-inf"), 10001):
            self.assertIs(advisory.admits([flying] * 2, True, now, dict(capped, advisory_ceiling_usd_per_run=odd)), False, odd)
            self.assertIs(advisory.admits([flying], True, now, dict(capped, advisory_ceiling_usd_per_run=odd)), True, odd)
        self.assertIs(advisory.admits([flying] * 2, True, now, {k: v for k, v in capped.items()
                                                                  if k != "advisory_ceiling_usd_per_run"}), False)

    def test_the_off_variable_names_only_configured_readers_once_each(self):  # issue 2504
        from controller import advisory
        readers = {"kimi": {}, "astra": {}, "kimiazure": {}}
        self.assertEqual(advisory.switched_off(readers, None), {"variable": None, "off": []})
        self.assertEqual(advisory.switched_off(readers, "kimi"), {"variable": ["kimi"], "off": ["kimi"]})
        self.assertEqual(advisory.switched_off(readers, "kimiazure,astra,kimi"),
                         {"variable": ["kimiazure", "astra", "kimi"], "off": ["astra", "kimi", "kimiazure"]})
        every = {"variable": None, "off": ["astra", "kimi", "kimiazure"], "code": "advisory_off_unreadable"}
        for odd in ("", "carbon", "astra,carbon", "astra,astra", "astra, kimi", "astra,", ",astra", " astra", "Astra",
                    "astra\n", "kimi;astra", ",".join(["astra"] * 17), {"unreadable": True}, ["astra"], 1, None.__class__):
            self.assertEqual(advisory.switched_off(readers, odd), every, odd)
        # Sixteen names may be switched off, and no more, however many readers are configured.
        many = {"reader" + chr(ord("a") + n): {} for n in range(17)}
        sixteen = sorted(many)[:16]
        self.assertEqual(advisory.switched_off(many, ",".join(sixteen)), {"variable": sixteen, "off": sixteen})
        self.assertEqual(advisory.switched_off(many, ",".join(sorted(many)))["code"], "advisory_off_unreadable")
        # With no readers configured, every name is unknown, and none is left to switch off.
        self.assertEqual(advisory.switched_off(None, "astra"), {"variable": None, "off": [],
                                                                "code": "advisory_off_unreadable"})
        self.assertEqual(advisory.switched_off(None, None), {"variable": None, "off": []})

    def test_the_ceiling_variable_only_lowers_the_configured_ceiling(self):  # issue 2381
        from controller import advisory
        ran, now, harness = self.ran, self.NOW, self.HARNESS
        # Not set, the configured figure holds, as with no variable at all.
        self.assertEqual(advisory.day_ceiling(30, None), {"configured": 30, "variable": None, "applied": 30})
        at = [ran(advisory_asks=1, advisory_cost_usd=28)]
        self.assertIs(advisory.admits(at, True, now, harness, None), True)
        self.assertIs(advisory.admits(at + [ran(advisory_asks=1, advisory_cost_usd=0.000001)], True, now, harness, None), False)
        # Under the configured figure, the variable's holds: the sum and this Run's own may reach it, not a millionth more.
        under = [ran(advisory_asks=1, advisory_cost_usd=8.5)]
        self.assertEqual(advisory.day_ceiling(30, "10.5"), {"configured": 30, "variable": 10.5, "applied": 10.5})
        self.assertIs(advisory.admits(under, True, now, harness, "10.5"), True)
        self.assertIs(advisory.admits(under + [ran(advisory_asks=1, advisory_cost_usd=0.000001)], True, now, harness, "10.5"), False)
        self.assertIs(advisory.admits([ran(advisory_asks=1, advisory_cost_usd=8)], True, now, harness, "10"), True)
        self.assertIs(advisory.admits([ran(advisory_asks=1, advisory_cost_usd=8.01)], True, now, harness, "10"), False)
        # Above it, the configured figure holds, and both are shown.
        for above in ("45", "30.01", "10000"):
            self.assertEqual(advisory.day_ceiling(30, above)["applied"], 30, above)
            self.assertIs(advisory.admits(at, True, now, harness, above), True, above)
            self.assertIs(advisory.admits(at + [ran(advisory_asks=1, advisory_cost_usd=0.000001)], True, now, harness, above),
                          False, above)
        self.assertEqual(advisory.day_ceiling(30, "45"), {"configured": 30, "variable": 45, "applied": 30})
        # Nought asks no reader, and is no fault.
        for nought in ("0", "0.0", "0.00"):
            self.assertEqual(advisory.day_ceiling(30, nought), {"configured": 30, "variable": 0, "applied": 0}, nought)
            self.assertIs(advisory.admits([], True, now, harness, nought), False, nought)
        self.assertIs(advisory.admits([], True, now, harness, "0.01"), False)
        self.assertIs(advisory.admits([], True, now, dict(harness, advisory_worst_case_usd=0.01), "0.01"), True)
        # Any other text, or a read that failed, asks no reader and is never the configured figure.
        for odd in ("", " 10", "10 ", "10\n", "010", "00", "1e3", "10.123", "10.", ".5", "-5", "+5", "10000.01", "100000",
                    "NaN", "inf", "1,000", "١٠", "$10", 10, 10.0, True, {"unreadable": True}, ["10"], object()):
            self.assertEqual(advisory.day_ceiling(30, odd), {"configured": 30, "variable": None, "applied": None,
                                                         "code": "advisory_ceiling_unreadable"}, odd)
            self.assertIs(advisory.admits([], True, now, harness, odd), False, odd)
        # The same inputs give the same answer.
        unreadable = {"configured": 30, "variable": None, "applied": None, "code": "advisory_ceiling_unreadable"}
        for value, admitted, shown in ((None, True, {"configured": 30, "variable": None, "applied": 30}),
                                       ("10.5", True, {"configured": 30, "variable": 10.5, "applied": 10.5}),
                                       ("45", True, {"configured": 30, "variable": 45, "applied": 30}),
                                       ("0", False, {"configured": 30, "variable": 0, "applied": 0}),
                                       ("x", False, unreadable)):
            self.assertEqual([advisory.admits(under, True, now, dict(harness), value) for _ in range(2)], [admitted] * 2, value)
            self.assertEqual([advisory.day_ceiling(30, value) for _ in range(2)], [shown] * 2, value)

    def test_a_review_run_is_told_yes_only_under_a_ceiling_and_a_worst_case_that_are_configured(self):
        from controller import advisory
        ran, now, harness = self.ran, self.NOW, self.HARNESS
        self.assertIs(advisory.admits([], True, now, harness), True)
        # The day's sum and this Run's own worst case together may reach the ceiling and not pass it, to a millionth.
        at = [ran(advisory_asks=1, advisory_cost_usd=28)]
        self.assertIs(advisory.admits(at, True, now, harness), True)
        self.assertIs(advisory.admits(at + [ran(advisory_asks=1, advisory_cost_usd=0.000001)], True, now, harness), False)
        self.assertIs(advisory.admits([ran(advisory_asks=1, advisory_cost_usd=0.07)] * 400, True, now, harness), True)
        self.assertIs(advisory.admits([ran(advisory_asks=1, advisory_cost_usd=0.1)] * 2, True, now,
                                      dict(harness, advisory_ceiling_usd_per_day=0.3, advisory_worst_case_usd=0.1)), True)
        # A Run in flight does not refuse the next one: each counts the worst case, fourteen of them and this one.
        flying = ran(status="in_progress")
        self.assertIs(advisory.admits([flying] * 14, True, now, harness), True)
        self.assertIs(advisory.admits([flying] * 15, True, now, harness), False)
        # One in flight since yesterday counts on today's sum, and the day's sum is rounded to a millionth, not cut.
        self.assertIs(advisory.admits([ran("2026-11-17T22:00:00Z", status="in_progress")], True, now,
                                      dict(harness, advisory_ceiling_usd_per_day=2, advisory_worst_case_usd=2)), False)
        self.assertIs(advisory.admits([flying], True, now,
                                      dict(harness, advisory_ceiling_usd_per_day=2.000001, advisory_worst_case_usd=1.0000006)), False)
        self.assertIs(advisory.admits([flying], True, now,
                                      dict(harness, advisory_ceiling_usd_per_day=2.000002, advisory_worst_case_usd=1.0000006)), True)
        self.assertIs(advisory.admits([ran(status="in_progress", advisory_asks=1, advisory_cost_usd=0.01)] * 15, True, now, harness), False)
        # Neither figure has a default: with no ceiling, no worst case, or one that is no figure its schema would hold,
        # the answer is no; and with no reader, or readers that are no object of them.
        for change in ({"advisory_ceiling_usd_per_day": None}, {"advisory_worst_case_usd": None}, {"advisory_ceiling_usd_per_day": 0},
                       {"advisory_worst_case_usd": 0}, {"advisory_ceiling_usd_per_day": "30"}, {"advisory_worst_case_usd": True},
                       {"advisory_ceiling_usd_per_day": True}, {"advisory_ceiling_usd_per_day": float("inf")},
                       {"advisory_worst_case_usd": float("nan")}, {"advisory_ceiling_usd_per_day": float("nan")},
                       {"advisory_ceiling_usd_per_day": -30}, {"advisory_worst_case_usd": -2},
                       {"advisory_ceiling_usd_per_day": 10 ** 400}, {"advisory_ceiling_usd_per_day": 10001},
                       {"advisory_worst_case_usd": 5e-324}, {"advisory_worst_case_usd": 0.009},
                       {"advisory_ceiling_usd_per_day": 10000.0000004}, {"advisory_worst_case_usd": 0.0099999996},
                       {"advisory_worst_case_usd": float("inf")}, {"advisory_worst_case_usd": 10 ** 400},
                       {"readers": {}}, {"readers": None}, {"readers": True}, {"readers": ["astra"]}, {"readers": "astra"},
                       {"readers": {"astra": None}}, {"readers": {"astra": {}, "kimi": "kimi"}}):
            self.assertIs(advisory.admits([], True, now, dict(harness, **change)), False, change)
        self.assertIs(advisory.admits([], True, now, dict(harness, advisory_ceiling_usd_per_day=10000, advisory_worst_case_usd=0.01)), True)
        for figure in (10000, 0.01):
            self.assertIs(advisory.admits([], True, now, dict(harness, advisory_ceiling_usd_per_day=figure, advisory_worst_case_usd=figure)), True)
        for key in harness:
            self.assertIs(advisory.admits([], True, now, {k: v for k, v in harness.items() if k != key}), False, key)
        # A worst case above the ceiling admits nothing, and run records not read whole admit nothing.
        self.assertIs(advisory.admits([], True, now, dict(harness, advisory_worst_case_usd=31)), False)
        # A worst case above the ceiling by any amount is above it, and one equal to it is not: both as written.
        self.assertIs(advisory.admits([], True, now, dict(harness, advisory_ceiling_usd_per_day=2, advisory_worst_case_usd=2.0000000004)), False)
        self.assertIs(advisory.admits([], True, now, dict(harness, advisory_ceiling_usd_per_day=2.0000004, advisory_worst_case_usd=2.0000004)), True)
        self.assertIs(advisory.admits([], True, now, dict(harness, advisory_ceiling_usd_per_day=30, advisory_worst_case_usd=29.99)), True)
        self.assertIs(advisory.admits([], True, now, dict(harness, advisory_ceiling_usd_per_day=2.14, advisory_worst_case_usd=2.1400004)), False)
        self.assertIs(advisory.admits([], True, now, dict(harness, advisory_ceiling_usd_per_day=2.14, advisory_worst_case_usd=2.14)), True)
        self.assertIs(advisory.admits([], True, now, dict(harness, advisory_ceiling_usd_per_day=2.1399996, advisory_worst_case_usd=2.13)), True)
        self.assertIs(advisory.admits([ran(advisory_asks=1, advisory_cost_usd=0.01)], True, now,
                                      dict(harness, advisory_ceiling_usd_per_day=2.1399996, advisory_worst_case_usd=2.13)), False)
        for whole in (False, None, 1, "yes"):
            self.assertIs(advisory.admits([], whole, now, harness), False, whole)
        # Whatever it is handed it answers, and what it cannot read it answers no to: a time in another form, which
        # names no day, and a configuration or run records that are none.
        spent_ = [ran(advisory_asks=1, advisory_cost_usd=100)]
        for when in ("20261118T130000Z", "1795006800", " 2026-11-18T13:00:00Z", "2026-11-19T01:00:00+02:00", "", "2026-11",
                     "2026-02-30T12:00:00Z", "2026-11-18T24:00:00Z", "2026-13-01T00:00:00Z", "2026-11-18T13:00:00Zx",
                     "2026-11-18T13:00:00Z\n", "2026-11-18T13:00:00.5Z", "2026-11-1\uff18T13:00:00Z", "2026-11-18 13:00:00Z",
                     "2026-11- 8T13:00:00Z",
                     None, 1795006800, b"2026-11-18T13:00:00Z"):
            self.assertIs(advisory.admits([], True, when, harness), False, when)
            self.assertIs(advisory.admits(spent_, True, when, harness), False, when)
        for odd in (None, [], "x", 7):
            self.assertIs(advisory.admits([], True, now, odd), False, odd)
        for odd in (None, {}, "runs", 7):
            self.assertIs(advisory.admits(odd, True, now, harness), False, odd)
        self.assertIs(advisory.admits([None] * 15, True, now, harness), False)
        self.assertIs(advisory.admits([ran(advisory_asks=1, advisory_cost_usd=10 ** 400)] * 15, True, now, harness), False)
        self.assertIs(advisory.admits([ran(advisory_asks=1, advisory_cost_usd=10 ** 400)], True, now,
                                      dict(harness, advisory_ceiling_usd_per_day=10000, advisory_worst_case_usd=0.01)), False)
        # The schemas hold the three places the answer and its figures lie.
        from controller import shared as held
        from tools.jsonschema_lite import validate
        harness_schema, record, entry = (held.SCHEMAS["harness"]["properties"], held.SCHEMAS["run-record"],
                                         held.SCHEMAS["pass"]["properties"]["pull_requests"]["items"])
        self.assertNotIn("advisory_worst_case_usd", held.SCHEMAS["harness"]["required"])
        for figure, ok in ((1.91, True), (0, False), (-1, False), ("2", False), (None, False), (10001, False),
                           (0.01, True), (0.009, False), (10000, True)):
            self.assertEqual(validate(figure, harness_schema["advisory_worst_case_usd"]) == [], ok, figure)
        example = json.loads((ROOT / "examples" / "pass.json").read_text())["runs"][0]
        self.assertEqual(validate(dict(example, advisory_asks=2, advisory_cost_usd=1.42), record, schemas=held.SCHEMAS), [])
        self.assertEqual(validate(dict(example, advisory_asks=1, advisory_cost_usd=None), record, schemas=held.SCHEMAS), [])
        for change in ({"advisory_asks": -1}, {"advisory_asks": 1.5}, {"advisory_asks": None}, {"advisory_cost_usd": -1},
                       {"advisory_cost_usd": "1"}, {"advisory_cost_usd": float("inf")}, {"advisory_asks": 101},
                       {"advisory_cost_usd": 100000.01}, {"advisory_asks": "1"}, {"advisory_attempt": 1}, {"advisory_attempt": 101},
                       {"advisory_attempt": 2.5}, {"advisory_attempt": "2"}):
            self.assertTrue(validate(dict(example, **change), record, schemas=held.SCHEMAS), change)
        for attempt in (2, 100, None):
            self.assertEqual(validate(dict(example, advisory_attempt=attempt), record, schemas=held.SCHEMAS), [], attempt)
        for edge in ({"advisory_asks": 0}, {"advisory_asks": 100}, {"advisory_cost_usd": 0}, {"advisory_cost_usd": 100000}):
            self.assertEqual(validate(dict(example, **edge), record, schemas=held.SCHEMAS), [], edge)
        self.assertEqual(entry["properties"]["advisory_ask"], {"type": "boolean"})
        self.assertNotIn("advisory_ask", entry["required"])


class Outcomes(unittest.TestCase):
    """`controller/outcomes.py`: what the writer of the dated outcome files refuses (design section 8.7)."""

    @staticmethod
    def line(name: str, **change) -> dict:
        found = json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))
        return dict(found, **change)

    def reverted(self, **change) -> dict:
        """The later example, its merge reverted rather than fixed forward, so that no fix forward is in it."""
        line = self.line("finding-outcome.later.json", **change)
        if line["events"]:
            line["events"] = [dict(line["events"][0], code="reverted", issue=None)]
        line["findings"][1]["later"] = "changed"
        return line

    def refused(self, line: dict) -> list:
        self.assertEqual(shared.errors(line, "finding-outcome"), [])     # the schema alone takes it
        from controller import outcomes
        return outcomes.unsuited(line)

    def test_the_examples_are_lines_the_writer_writes(self):
        for name in ("finding-outcome.json", "finding-outcome.later.json", "finding-outcome.closed-not-merged.json"):
            self.assertEqual(self.refused(self.line(name)), [], name)

    def test_a_close_line_or_a_closed_items_carries_no_later_measure(self):
        for stage, ended in (("close", "merged"), ("close", "closed")):
            for change in ({"fix_forward": "measured"}, {"events": []}):
                line = dict(self.line("finding-outcome.json", stage=stage, ended=ended), **change)
                self.assertEqual(self.refused(line), ["$: a close line, or a closed item's, carries a later measure"])
            line = self.line("finding-outcome.json", stage=stage, ended=ended)
            line["findings"][0]["later"] = "fixed_forward"     # refused once, for the stage, and not as a fix forward
            self.assertEqual(self.refused(line),
                             ["$.findings[0].later: a close line, or a closed item's, carries a later code"])
        self.assertEqual(self.refused(dict(self.reverted(), stage="close", fix_forward=None, events=None)),
                         ["$.findings[%d].later: a close line, or a closed item's, carries a later code" % at for at in (0, 1)])

    def test_a_merged_items_later_line_leaves_no_later_measure_null(self):
        for change in ({"fix_forward": None}, {"events": None}):
            self.assertEqual(self.refused(self.reverted(**change)),
                             ["$: a merged item's later line leaves a later measure null"])
        line = self.line("finding-outcome.later.json")
        line["findings"][0]["later"] = None
        self.assertEqual(self.refused(line), ["$.findings[0].later: a merged item's later line leaves it null"])
        line["findings"][0]["later"] = "unmapped"       # null was the person's alone, and the rest may hold any code
        self.assertEqual(self.refused(line), [])
        self.assertEqual(self.refused(self.reverted(events=[])), [])      # no event in the window is a whole measure

    def test_a_later_line_is_written_for_a_merge_alone(self):
        line = self.line("finding-outcome.json", stage="later", ended="closed")
        self.assertEqual(self.refused(line), ["$.stage: a later line for an item that did not merge"])

    def test_a_fix_forward_is_given_only_where_it_is_measured(self):
        said = ["$.fix_forward: a fix forward is given where it is not measured"]
        line = self.reverted(fix_forward="not_measured")
        self.assertEqual(self.refused(line), [])        # no fix forward in it: none is measured
        line["findings"][1]["later"] = "fixed_forward"
        self.assertEqual(self.refused(line), said)
        line["findings"][1]["later"] = "changed"
        line["events"] = self.line("finding-outcome.later.json")["events"]
        self.assertEqual(self.refused(line), said)
        line["fix_forward"] = None          # refused once, for the measure left null
        self.assertEqual(self.refused(line), ["$: a merged item's later line leaves a later measure null"])
        line = self.line("finding-outcome.json", fix_forward="not_measured")
        line["findings"][0]["later"] = "fixed_forward"     # and on a close line, once each, for the stage alone
        self.assertEqual(self.refused(line), ["$: a close line, or a closed item's, carries a later measure",
                                              "$.findings[0].later: a close line, or a closed item's, carries a later code"])

    def test_a_fix_forward_is_said_not_measured_only_where_it_is_not(self):
        line = self.reverted(fix_forward="not_measured")
        line["findings"][0]["later"] = "not_measured"
        self.assertEqual(self.refused(line), [])
        line["fix_forward"] = "measured"
        self.assertEqual(self.refused(line), ["$.fix_forward: a fix forward is said not measured where it is measured"])

    def test_a_persons_finding_is_human_in_its_kind_its_lens_and_its_category_alike(self):
        said = "$.findings[%d]: its kind, Lens and category disagree on whether it is a person's"
        for at, field, value in ((2, "lens", "don-petry"), (2, "category", "functional"), (2, "kind", "advisory"),
                                 (0, "kind", "human"), (0, "lens", "human"), (0, "category", "human")):
            line = self.line("finding-outcome.json")
            line["findings"][at][field] = value
            if at == 0:         # one Finding that says human anywhere is a person's, and so is not scored
                line["findings"][0]["outcome"] = "not_scored"
            self.assertEqual(self.refused(line), [said % at], (field, value))
            line = self.line("finding-outcome.later.json")
            line["findings"][at][field] = value
            line["findings"][at].update(outcome="not_scored", later=None)
            self.assertEqual(self.refused(line), [said % at], (field, value))      # its later code null, as a person's

    def test_a_persons_finding_is_given_no_score(self):
        for outcome in ("acted", "declined", "standing", "unadopted"):
            line = self.line("finding-outcome.json")
            line["findings"][2]["outcome"] = outcome
            self.assertEqual(self.refused(line), ["$.findings[2].outcome: a person's Finding is given a score"], outcome)
        line["findings"][2]["outcome"] = "unreadable"
        self.assertEqual(self.refused(line), [])

    def test_a_persons_finding_carries_no_later_code_at_any_stage(self):
        for name in ("finding-outcome.later.json", "finding-outcome.json"):
            line = self.line(name)
            line["findings"][2]["later"] = "none"
            self.assertEqual(self.refused(line), ["$.findings[2].later: a person's Finding is given a later code"], name)
        line = self.reverted(fix_forward="not_measured")
        line["findings"][2]["later"] = "fixed_forward"      # refused once, as a person's, and never read as a fix forward
        self.assertEqual(self.refused(line), ["$.findings[2].later: a person's Finding is given a later code"])

    def test_a_fix_forward_names_its_issue_and_a_revert_none(self):
        event = self.line("finding-outcome.later.json")["events"][0]
        for code, issue in (("fixed_forward", None), ("reverted", 55)):
            line = self.line("finding-outcome.later.json", events=[dict(event, code=code, issue=issue)])
            self.assertEqual(self.refused(line), ["$.events[0].issue: a fix forward names no issue, or a revert names one"])
        self.assertEqual(self.refused(self.reverted()), [])

    def test_a_finding_is_given_once_in_a_line(self):
        line = self.line("finding-outcome.json")
        line["findings"].append(dict(line["findings"][0]))
        self.assertEqual(self.refused(line), ["$.findings[3].finding: a Finding is given twice"])

    def test_the_lens_human_is_given_no_verdict(self):
        event = self.line("finding-outcome.later.json")["events"][0]
        lenses = event["lenses"] + [{"lens": "human", "verdict": "raised", "unmapped": 0}]
        line = self.line("finding-outcome.later.json", events=[dict(event, lenses=lenses)])
        self.assertEqual(self.refused(line), ["$.events[0].lenses: the Lens human is given a verdict"])


class OutcomesAtClose(unittest.TestCase):
    """`controller/outcomes.at_close`: each Finding's outcome at close, as design section 8.7 and Amendment 4 of issue
    1676 say, from what the reads gave it."""

    ITEM, DATE, FINAL, EARLIER = {"repo": "combsmith/software-factory", "number": 42}, "2026-12-04", "sha256:f1a1", \
        "sha256:0e01"
    LENSES = ("pr-review", "coderabbit", "astra", "verify")
    RUN, LATER_RUN = "r_01JA6Z", "r_01JA7Q"

    @classmethod
    def seen(cls, lens="pr-review", kind="role", surface=("thread", "PRRT_a"), **change) -> dict:
        found = {"lens": lens, "kind": kind, "surface": {"type": surface[0], "key": surface[1]},
                 "category": "functional", "severity": "major", "criterion": "PR-3", "content_id": cls.EARLIER,
                 "run": cls.RUN, "location": {"path": "a.py", "start_line": 3, "end_line": 5}, "adopted_from": None,
                 "reported_later": None, "lines_changed": None}
        return dict(found, **change)

    def line(self, findings, runs=(), ended="merged", overridden=False, final=FINAL, every_run_read=True) -> dict:
        from controller import outcomes
        line = outcomes.at_close(self.ITEM, self.DATE, ended, final, overridden, findings, list(runs), self.LENSES,
                                 every_run_read=every_run_read)
        self.assertEqual(shared.errors(line, "finding-outcome"), [])
        self.assertEqual(outcomes.unsuited(line), [])     # every line derived is one the writer writes
        return line

    def outcomes(self, findings, **given) -> list:
        return [f["outcome"] for f in self.line(findings, **given)["findings"]]

    def ruled(self, *said, fid=None) -> list:
        """The owner's Runs, the raising one first, each ruling as `said` gives it: a code, None for no ruling, or
        "unread" for a Run that could not be read."""
        from harness.apply import finding_id
        fid = fid or finding_id("pr-review", {"type": "thread", "key": "PRRT_a"})
        runs = [(self.RUN, [])]
        for at, ruling in enumerate(said):
            name = "r_01JA8%s" % "ABCDEFGH"[at]
            runs.append((name, None if ruling == "unread" else
                         [] if ruling is None else [{"finding": fid, "thread": "PRRT_a", "result": ruling}]))
        return runs

    def test_a_gating_finding_is_acted_on_by_the_owners_latest_accepted_ruling(self):
        for said, outcome in ((("accepted",), "acted"), (("rejected", "accepted"), "acted"),
                              (("accepted", None), "acted"), (("accepted", "rejected"), "standing"),
                              (("rejected",), "standing"), ((), "standing"), ((None,), "standing")):
            self.assertEqual(self.outcomes([self.seen()], runs=self.ruled(*said)), [outcome], said)
        self.assertEqual(self.outcomes([self.seen()], runs=self.ruled("accepted"), ended="closed"), ["acted"])

    def test_a_gating_finding_left_standing_is_overridden_where_the_merge_was_an_override(self):
        for said, outcome in ((("rejected",), "overridden"), ((), "overridden"), (("accepted",), "acted"),
                              (("accepted", "rejected"), "overridden")):
            self.assertEqual(self.outcomes([self.seen()], runs=self.ruled(*said), overridden=True), [outcome], said)
        for said, outcome in ((("rejected",), "unreadable"), ((), "unreadable"), (("accepted",), "acted")):
            self.assertEqual(self.outcomes([self.seen()], runs=self.ruled(*said), overridden=None), [outcome], said)
        # An Override of an item that closed unmerged is no reading.
        for overridden, outcome in ((True, "unreadable"), (None, "unreadable"), (False, "standing")):
            self.assertEqual(self.outcomes([self.seen()], runs=self.ruled(), ended="closed", overridden=overridden),
                             [outcome], overridden)

    def test_a_gating_finding_is_unreadable_where_a_run_of_its_rulings_is_unread_or_rules_twice(self):
        self.assertEqual(self.outcomes([self.seen()], runs=self.ruled("accepted", "unread")), ["unreadable"])
        self.assertEqual(self.outcomes([self.seen()], runs=self.ruled("unread", "accepted")), ["unreadable"])
        self.assertEqual(self.outcomes([self.seen()], runs=self.ruled()[1:]), ["unreadable"])     # its own Run unread
        # A Run unread before the one that raised it held no ruling on it.
        self.assertEqual(self.outcomes([self.seen()], runs=[("r_01JA5A", None)] + self.ruled("accepted")), ["acted"])
        runs = self.ruled("accepted")
        runs[1] = (runs[1][0], runs[1][1] * 2)
        self.assertEqual(self.outcomes([self.seen()], runs=runs), ["unreadable"])
        from harness.apply import finding_id
        self.assertEqual(self.outcomes([self.seen()], runs=self.ruled("withdrawn")), ["unreadable"])
        fid = finding_id("pr-review", {"type": "thread", "key": "PRRT_a"})
        accepted = {"finding": fid, "thread": "PRRT_a", "result": "accepted"}
        self.assertEqual(self.outcomes([self.seen()], runs=[(self.RUN, None)]), ["unreadable"])
        self.assertEqual(self.outcomes([self.seen()], runs=[(self.RUN, [accepted])]), ["acted"])
        self.assertEqual(self.outcomes([self.seen()], runs=[(self.RUN, [dict(accepted, thread="PRRT_b")])]),
                         ["unreadable"])     # the ruling names another thread
        b = {"finding": finding_id("pr-review", {"type": "thread", "key": "PRRT_b"}), "thread": "PRRT_b",
             "result": "rejected"}
        self.assertEqual(self.outcomes([self.seen()], runs=[(self.RUN, [accepted, b])]), ["acted"])
        other = finding_id("pr-review", {"type": "thread", "key": "PRRT_b"})
        self.assertEqual(self.outcomes([self.seen()], runs=self.ruled("accepted", fid=other)), ["standing"])

    def test_no_outcome_that_needs_an_authors_proposal_is_ever_given(self):
        given = set()
        for said in ((), ("accepted",), ("rejected",), ("unread",)):
            for answers in ((None, None), (True, False), (False, True), (False, False), (False, None)):
                for overridden, ended in ((False, "merged"), (True, "merged"), (False, "closed")):
                    findings = [self.seen(), self.seen("astra", "advisory", ("annotation", "c:1"), run=None,
                                                       reported_later=answers[0], lines_changed=answers[1]),
                                self.seen("coderabbit", "advisory", ("thread", "PRRT_c"), run=None,
                                          lines_changed=answers[1])]
                    given |= set(self.outcomes(findings, runs=self.ruled(*said), ended=ended, overridden=overridden))
        self.assertFalse(given & {"declined", "deferred", "not_applicable"}, given)
        self.assertEqual(given, {"acted", "standing", "overridden", "unreadable", "dropped", "unadopted"})

    def test_an_annotation_on_the_final_content_is_standing_and_any_other_is_read_from_its_two_answers(self):
        def annotation(at=self.EARLIER, **answers):
            return self.seen("pr-review", "role", ("annotation", "c:1"), severity="minor", content_id=at, **answers)

        self.assertEqual(self.outcomes([annotation(self.FINAL)]), ["standing"])
        self.assertEqual(self.outcomes([annotation(self.FINAL)], ended="closed"), ["standing"])
        self.assertEqual(self.outcomes([annotation(self.FINAL)], overridden=True), ["standing"])     # gating alone
        self.assertEqual(self.outcomes([annotation(self.FINAL)], final=None), ["unreadable"])
        self.assertEqual(self.outcomes([annotation(reported_later=False, lines_changed=False)], final=None),
                         ["unreadable"])
        for later, changed, outcome in ((None, None, "unreadable"), (None, True, "unreadable"),
                                        (True, None, "standing"), (True, True, "standing"),
                                        (True, False, "standing"), (False, True, "acted"),
                                        (False, False, "dropped"), (False, None, "unreadable"),
                                        (False, 1, "unreadable"), ("no", True, "unreadable")):
            self.assertEqual(self.outcomes([annotation(reported_later=later, lines_changed=changed)]), [outcome],
                             (later, changed))

    def test_a_third_party_thread_is_acted_on_where_its_adopter_is_or_its_lines_changed(self):
        thread = {"lens": "coderabbit", "kind": "advisory", "surface": ("thread", "PRRT_c"), "run": None,
                  "category": None, "severity": None, "criterion": None}
        adopter = self.seen(adopted_from={"lens": "coderabbit", "surface": {"type": "thread", "key": "PRRT_c"}})
        for changed, said, outcome in ((False, ("accepted",), "acted"), (True, ("rejected",), "acted"),
                                       (False, ("rejected",), "unadopted"), (None, ("rejected",), "unreadable"),
                                       (False, ("unread",), "unreadable"), (True, ("unread",), "acted"),
                                       (None, ("accepted",), "acted")):
            line = self.line([self.seen(lines_changed=changed, **thread), adopter], runs=self.ruled(*said))
            self.assertEqual(line["findings"][0]["outcome"], outcome, (changed, said))
            self.assertEqual(line["findings"][0]["category"], "uncategorised")
        for changed, outcome in ((False, "unadopted"), (True, "acted"), (None, "unreadable"), (0, "unreadable")):
            self.assertEqual(self.outcomes([self.seen(lines_changed=changed, **thread)]), [outcome], changed)
        other = dict(thread, surface=("thread", "PRRT_d"))
        line = self.line([self.seen(lines_changed=False, **thread), self.seen(lines_changed=False, **other), adopter],
                         runs=self.ruled("accepted"))
        self.assertEqual([f["outcome"] for f in line["findings"]], ["acted", "unadopted", "acted"])
        # Only the Role adopts: an advisory thread claiming to adopt one gives it nothing.
        claim = self.seen("astra", "advisory", ("thread", "PRRT_e"), run=None, lines_changed=True,
                          adopted_from=adopter["adopted_from"])
        self.assertEqual(self.outcomes([self.seen(lines_changed=False, **thread), claim]), ["unadopted", "acted"])
        lost = dict(adopter, run="r_01JA9Z")     # its own Run not among the owner's read
        self.assertEqual(self.line([self.seen(lines_changed=False, **thread), lost])["findings"][0]["outcome"],
                         "unreadable")
        # An owner's Run unread may hold the adoption: no thread is unadopted then.
        self.assertEqual(self.outcomes([self.seen(lines_changed=False, **thread)], runs=[("r_01JA5A", None)]),
                         ["unreadable"])

    def test_every_finding_id_is_applys_from_its_lens_and_surface(self):
        from harness.apply import finding_id
        findings = [self.seen(), self.seen("coderabbit", "advisory", ("thread", "PRRT_c"), run=None),
                    self.seen("octocat", "human", ("thread", "PRRT_h"), run=None)]
        self.assertEqual([f["finding"] for f in self.line(findings, runs=self.ruled("accepted"))["findings"]],
                         [finding_id("pr-review", {"type": "thread", "key": "PRRT_a"}),
                          finding_id("coderabbit", {"type": "thread", "key": "PRRT_c"}),
                          finding_id("human", {"type": "thread", "key": "PRRT_h"})])

    def test_a_lenss_finding_carries_its_own_fields(self):
        from harness.apply import finding_id
        line = self.line([self.seen(), self.seen("astra", "advisory", ("annotation", "c:1"), category="security",
                                                 severity="minor", criterion=None, content_id=self.FINAL,
                                                 run=self.LATER_RUN, location=None)], runs=self.ruled("accepted"))
        self.assertEqual(line["findings"], [
            {"finding": finding_id("pr-review", {"type": "thread", "key": "PRRT_a"}), "lens": "pr-review",
             "kind": "role", "category": "functional", "severity": "major", "criterion": "PR-3",
             "content_id": self.EARLIER, "run": self.RUN, "outcome": "acted", "raised_elsewhere": False, "later": None},
            {"finding": finding_id("astra", {"type": "annotation", "key": "c:1"}), "lens": "astra", "kind": "advisory",
             "category": "security", "severity": "minor", "criterion": None, "content_id": self.FINAL,
             "run": self.LATER_RUN, "outcome": "standing", "raised_elsewhere": None, "later": None}])

    def test_a_persons_finding_is_the_lens_human_unscored_and_names_no_one(self):
        line = self.line([self.seen("octocat", "human", ("thread", "PRRT_h"), lines_changed=True)])
        self.assertEqual({k: line["findings"][0][k] for k in ("lens", "kind", "category", "severity", "criterion", "run",
                                                             "outcome", "raised_elsewhere", "later")},
                         {"lens": "human", "kind": "human", "category": "human", "severity": None, "criterion": None,
                          "run": None, "outcome": "not_scored", "raised_elsewhere": None, "later": None})
        self.assertNotIn("octocat", json.dumps(line))

    def test_a_deterministic_check_is_not_scored(self):
        self.assertEqual(self.outcomes([self.seen("verify", "tool", ("check", "verify"), run=None)]), ["not_scored"])
        for kind, lens in (("tool", "verify"), ("human", "octocat")):
            self.assertEqual(self.outcomes([self.seen(lens, kind, ("annotation", "c:9"), run=None,
                                                      reported_later=False, lines_changed=True)]), ["not_scored"])

    def test_a_finding_of_no_configured_lens_is_left_out(self):
        line = self.line([self.seen("somebot", "advisory", ("thread", "PRRT_s"), run=None), self.seen()])
        self.assertEqual([(f["lens"], f["raised_elsewhere"]) for f in line["findings"]], [("pr-review", False)])

    def test_a_finding_of_a_role_on_no_thread_or_annotation_is_unreadable(self):
        self.assertEqual(self.outcomes([self.seen(surface=("alert", "1"))], runs=self.ruled()), ["unreadable"])
        self.assertEqual(self.outcomes([self.seen("coderabbit", "advisory", ("role", "x"), run=None,
                                                  lines_changed=True)]), ["unreadable"])

    def test_a_close_line_carries_no_later_measure_and_the_item_by_its_repo_and_number_alone(self):
        from controller import outcomes
        self.assertEqual(outcomes.at_close(dict(self.ITEM, title="t"), self.DATE, "merged", None, False, [], [],
                                           self.LENSES, every_run_read=True)["item"], self.ITEM)
        line = self.line([self.seen()], runs=self.ruled("accepted"), ended="closed")
        self.assertEqual((line["stage"], line["date"], line["item"], line["ended"], line["fix_forward"], line["events"],
                          line["findings"][0]["later"]), ("close", self.DATE, self.ITEM, "closed", None, None, None))

    def test_raised_elsewhere_is_another_lens_at_overlapping_lines_on_one_content(self):
        def other(lens="coderabbit", **change):
            return self.seen(lens, "advisory", ("thread", "PRRT_c"), run=None, **change)

        def elsewhere(*findings):
            return [f["raised_elsewhere"] for f in self.line(list(findings))["findings"]]

        at = {"path": "a.py", "start_line": 5, "end_line": 9}
        self.assertEqual(elsewhere(self.seen(), other(location=at)), [True, True])     # touching at line 5
        self.assertEqual(elsewhere(self.seen(), other(location=dict(at, start_line=6))), [False, False])
        self.assertEqual(elsewhere(self.seen(), other(location=dict(at, path="b.py"))), [False, False])
        self.assertEqual(elsewhere(self.seen(), other(location=at, content_id=self.FINAL)), [False, False])
        self.assertEqual(elsewhere(self.seen(), other("pr-review", location=at)), [False, False])     # same Lens
        self.assertEqual(elsewhere(self.seen(), other(location=None)), [False, None])
        self.assertEqual(elsewhere(self.seen(), other(location={"path": "a.py"})), [False, None])
        self.assertEqual(elsewhere(self.seen(), other(location={"path": "a.py", "start_line": None})), [False, None])
        self.assertEqual(elsewhere(self.seen(), other(location={"path": "a.py", "start_line": 5, "end_line": None})),
                         [True, True])
        self.assertEqual(elsewhere(self.seen(location={"path": "a.py", "start_line": 9}), other(location=at)),
                         [True, True])     # one line, no end
        adopter = self.seen(adopted_from={"lens": "coderabbit", "surface": {"type": "thread", "key": "PRRT_c"}})
        self.assertEqual(elsewhere(adopter, other(location=at)), [False, False])
        self.assertEqual(elsewhere(adopter, other(location=at), self.seen("astra", "advisory", ("annotation", "c:1"),
                                                                         run=None)), [True, True, True])
        # A person is not another Lens, so that no line hints a person spoke there.
        self.assertEqual(elsewhere(self.seen(), self.seen("octocat", "human", ("thread", "PRRT_h"))), [False, None])

    def test_raised_elsewhere_is_unknown_where_an_owners_run_is_unread(self):
        at = {"path": "a.py", "start_line": 5, "end_line": 9}
        for where, said in ((dict(at, start_line=6), [None, None]), (at, [True, True])):
            line = self.line([self.seen(), self.seen("coderabbit", "advisory", ("thread", "PRRT_c"), run=None,
                                                     location=where)], runs=self.ruled("unread"), every_run_read=False)
            self.assertEqual([f["raised_elsewhere"] for f in line["findings"]], said)

    def test_raised_elsewhere_is_unknown_where_any_lens_run_is_unread(self):
        at = {"path": "a.py", "start_line": 5, "end_line": 9}
        for where, said in ((dict(at, start_line=6), [None, None]), (at, [True, True])):
            line = self.line([self.seen(), self.seen("coderabbit", "advisory", ("thread", "PRRT_c"), run=None,
                                                     location=where)], runs=self.ruled(), every_run_read=False)
            self.assertEqual([f["raised_elsewhere"] for f in line["findings"]], said)
        # Only the owner adopts, so another Lens's unread Run leaves an outcome as it was.
        third = self.seen("coderabbit", "advisory", ("thread", "PRRT_c"), run=None, lines_changed=False)
        self.assertEqual([self.outcomes([third], runs=self.ruled(), every_run_read=every) for every in (True, False)],
                         [["unadopted"], ["unadopted"]])


class OutcomesFound(unittest.TestCase):
    """`controller/outcomes.found`: a closed item's Lens-Run Findings, assembled for `at_close` from
    `adapters/closed.item`'s reads (issue 2003)."""

    A, B, FINAL = "sha256:0e01", "sha256:0e02", "sha256:f1a1"
    LENSES = ("pr-review", "astra", "verify")

    @staticmethod
    def report(lens="pr-review", kind="role", surface=("thread", "PRRT_a"), **change) -> dict:
        from harness.apply import finding_id
        place = {"type": surface[0], "key": surface[1]}
        said = {"schema": "finding/1", "id": finding_id(lens, place), "source": {"lens": lens, "kind": kind, "actor": "a"},
                "surface": place, "category": "functional", "severity": "major", "criterion": "PR-3",
                "content_id": OutcomesFound.A, "location": {"path": "a.py", "start_line": 3, "end_line": 5}}
        return dict(said, **change)

    @staticmethod
    def ran(name, *findings, lens="pr-review", content="sha256:0e01", unread=False) -> dict:
        return {"lens": lens, "run": name, "content_id": content,
                "applied": None if unread else {"findings": list(findings), "rulings": []}}

    def read(self, runs, later=None, places=None, rulings=(), opened=None) -> dict:
        return {"runs": runs, "rulings": list(rulings), "later": later or {}, "places": places or {},
                "opened": opened or {}, "overridden": False}

    def found(self, read) -> list:
        from controller import outcomes
        return outcomes.found(read)

    def test_each_lens_runs_finding_gives_one_finding_of_its_fields(self):
        from controller import outcomes
        thread, note, check = self.report(), self.report("astra", "advisory", ("annotation", "c:1"), criterion=None), \
            self.report("verify", "tool", ("check", "verify"), location=None)
        adopter = self.report(surface=("thread", "PRRT_b"),
                              adopted_from={"lens": "coderabbit", "surface": {"type": "thread", "key": "PRRT_c"}})
        runs = [self.ran("r_01JA61", thread, adopter), self.ran("r_01JA62", note, lens="astra"), self.ran("r_01JA63", check, lens="verify")]
        later = {note["id"]: {"reported_later": False, "lines_changed": True}}
        places = {"PRRT_a": {"outdated": False, "path": "a.py", "line": 4, "start": None, "side": "RIGHT",
                             "opened_on": None, "opened_by": None},
                  "verify": {"outdated": True, "path": "a.py", "line": None, "start": None, "side": "RIGHT",
                             "opened_on": None, "opened_by": None}}
        ruling = {"finding": thread["id"], "thread": "PRRT_a", "result": "rejected"}
        findings, owner, _ = self.found(self.read(runs, later, places, [("r_01JA61", [ruling])]))
        self.assertEqual(owner, [("r_01JA61", [ruling])])
        self.assertEqual(findings[0], {"lens": "pr-review", "kind": "role", "surface": thread["surface"],
                                       "category": "functional", "severity": "major", "criterion": "PR-3",
                                       "content_id": self.A, "run": "r_01JA61", "location": thread["location"],
                                       "adopted_from": None, "reported_later": None, "lines_changed": False})
        self.assertEqual(findings[1]["adopted_from"], adopter["adopted_from"])
        self.assertEqual([(f["lens"], f["kind"], f["run"], f["criterion"]) for f in findings[2:]],
                         [("astra", "advisory", "r_01JA62", None), ("verify", "tool", "r_01JA63", "PR-3")])
        self.assertEqual((findings[2]["reported_later"], findings[2]["lines_changed"]), (False, True))
        self.assertEqual((findings[3]["location"], findings[3]["reported_later"], findings[3]["lines_changed"]),
                         (None, None, None))
        line = outcomes.at_close({"repo": "combsmith/software-factory", "number": 42}, "2026-12-04", "merged",
                                 self.FINAL, False, findings, owner, self.LENSES, every_run_read=True)
        self.assertEqual((shared.errors(line, "finding-outcome"), outcomes.unsuited(line)), ([], []))
        self.assertEqual([f["outcome"] for f in line["findings"]], ["standing", "standing", "acted", "not_scored"])

    def test_a_finding_reported_again_takes_its_run_from_the_first_report_and_all_else_from_the_last(self):
        again = self.report(content_id=self.B, category="security", severity="minor", criterion="PR-5",
                            location={"path": "b.py", "start_line": 8})
        findings, _, _ = self.found(self.read([self.ran("r_01JA61", self.report()),
                                               self.ran("r_01JA62", again, content=self.B),
                                               self.ran("r_01JA63", self.report("astra", "advisory"), lens="astra")]))
        self.assertEqual([(f["lens"], f["run"]) for f in findings], [("pr-review", "r_01JA61"), ("astra", "r_01JA63")])
        self.assertEqual({k: findings[0][k] for k in ("run", "content_id", "category", "severity", "criterion",
                                                      "location")},
                         {"run": "r_01JA61", "content_id": self.B, "category": "security", "severity": "minor",
                          "criterion": "PR-5", "location": {"path": "b.py", "start_line": 8}})

    def test_an_annotation_is_given_its_answers_from_later(self):
        notes = [self.report("astra", "advisory", ("annotation", "c:%d" % n)) for n in (1, 2)]
        said = [{"reported_later": True, "lines_changed": None}, {"reported_later": False, "lines_changed": True}]
        findings, _, _ = self.found(self.read([self.ran("r_01JA61", *notes, lens="astra")],
                                              {note["id"]: answer for note, answer in zip(notes, said)}))
        self.assertEqual([{k: f[k] for k in ("reported_later", "lines_changed")} for f in findings], said)

    def test_a_thread_is_given_lines_changed_by_its_place_and_keeps_its_last_reports_location(self):
        place = {"outdated": True, "path": "z.py", "line": None, "start": None, "side": "RIGHT", "opened_on": None,
                 "opened_by": None}
        for places, changed in (({"PRRT_a": place}, True), ({"PRRT_a": dict(place, outdated=False, line=9)}, False),
                                ({"PRRT_b": place}, None), (None, None)):
            read = self.read([self.ran("r_01JA61", self.report())], places=places)
            read["places"] = places     # None where more threads were held than are read
            findings, _, _ = self.found(read)
            self.assertEqual((findings[0]["lines_changed"], findings[0]["reported_later"], findings[0]["location"]),
                             (changed, None, {"path": "a.py", "start_line": 3, "end_line": 5}), places)

    def test_an_unread_run_gives_no_finding(self):
        runs = [self.ran("r_01JA61", unread=True), self.ran("r_01JA62", lens="astra", unread=True),
                self.ran("r_01JA63", self.report(), content=self.B)]
        findings, owner, every = self.found(self.read(runs, rulings=[("r_01JA61", None), ("r_01JA63", [])]))
        self.assertEqual([f["run"] for f in findings], ["r_01JA63"])
        self.assertFalse(every)
        self.assertEqual(owner, [("r_01JA61", None), ("r_01JA63", [])])

    def test_a_persons_finding_in_a_runs_record_is_left_out(self):
        person = self.report("pr-review", "human", ("thread", "PRRT_h"))
        findings, _, _ = self.found(self.read([self.ran("r_01JA61", person, self.report())]))
        self.assertEqual([f["kind"] for f in findings], ["role"])

    def test_a_findings_id_is_derived_from_its_lens_and_surface_never_taken_from_its_record(self):
        from harness.apply import finding_id
        mine = self.report("astra", "advisory", ("annotation", "c:1"))
        forged = dict(self.report("astra", "advisory", ("annotation", "c:2")), id=mine["id"])
        later = {mine["id"]: {"reported_later": False, "lines_changed": True}}
        findings, _, _ = self.found(self.read([self.ran("r_01JA61", mine, lens="astra"),
                                               self.ran("r_01JA62", forged, lens="astra", content=self.B)], later))
        self.assertEqual([(finding_id(f["lens"], f["surface"]), f["run"], f["reported_later"], f["lines_changed"])
                          for f in findings],
                         [(mine["id"], "r_01JA61", False, True), (finding_id("astra", forged["surface"]), "r_01JA62",
                                                                  None, None)])

    def test_a_criterion_outside_the_outcomes_form_is_unknown(self):
        for said, kept in (("PR-3", "PR-3"), ("free text", None), ("PR-3 and more", None), (None, None)):
            findings, _, _ = self.found(self.read([self.ran("r_01JA61", self.report(criterion=said))]))
            self.assertEqual(findings[0]["criterion"], kept, said)

    def test_a_finding_of_another_lens_in_a_runs_record_is_left_out(self):
        theirs = self.report("coderabbit", "advisory", ("thread", "PRRT_c"))
        findings, _, _ = self.found(self.read([self.ran("r_01JA61", theirs, self.report())]))
        self.assertEqual([f["lens"] for f in findings], ["pr-review"])

    def test_a_thread_a_person_opened_that_no_run_records_gives_one_unscored_line_on_its_opening_content(self):
        # decision 2240: by its opener and opening commit alone; a Run's own, a Lens's or no opener kept gives none.
        from controller import outcomes
        from harness.apply import finding_id
        person, head, early, gone = {"kind": "human"}, "c" * 40, "e" * 40, "d" * 40

        def place(by, on):
            return {"outdated": False, "path": "a.py", "line": 4, "start": None, "side": "RIGHT", "opened_on": on,
                    "opened_by": by}
        places = {"PRRT_h": place(person, early), "PRRT_t": place(person, head), "PRRT_a": place(person, early),
                  "PRRT_l": place({"kind": "lens", "name": "astra"}, early), "PRRT_n": place(None, early),
                  "PRRT_u": place(person, gone), "PRRT_z": place(person, None)}
        opened = {early: self.A, head: self.FINAL, gone: None}     # adapters/closed.contents: the head's is final
        findings, owner, every = self.found(self.read([self.ran("r_01JA61", self.report())], places=places,
                                                      opened=opened, rulings=[("r_01JA61", [])]))
        self.assertEqual([(f["kind"], f["surface"]["key"], f["content_id"]) for f in findings],
                         [("role", "PRRT_a", self.A), ("human", "PRRT_h", self.A), ("human", "PRRT_t", self.FINAL),
                          ("human", "PRRT_u", None), ("human", "PRRT_z", None)])
        line = outcomes.at_close({"repo": "combsmith/software-factory", "number": 42}, "2026-12-04", "merged",
                                 self.FINAL, False, findings, owner, self.LENSES, every_run_read=every)
        self.assertEqual((shared.errors(line, "finding-outcome"), outcomes.unsuited(line)), ([], []))
        people = line["findings"][1:]
        self.assertEqual([(f["finding"], f["outcome"], f["content_id"]) for f in people],
                         [(finding_id("human", {"type": "thread", "key": "PRRT_h"}), "not_scored", self.A),
                          (finding_id("human", {"type": "thread", "key": "PRRT_t"}), "not_scored", self.FINAL),
                          (finding_id("human", {"type": "thread", "key": "PRRT_u"}), "unreadable", None),
                          (finding_id("human", {"type": "thread", "key": "PRRT_z"}), "unreadable", None)])
        self.assertEqual({(f["lens"], f["kind"], f["category"], f["severity"], f["criterion"], f["run"],
                           f["raised_elsewhere"], f["later"]) for f in people},
                         {("human", "human", "human", None, None, None, None, None)})
        self.assertNotIn('"a"', json.dumps(line))     # no line holds a login: the Run's actor is "a"
        # Past the bound of opening commits, contents are none: every person's line is unreadable (decision 2240).
        past = self.found(dict(self.read([self.ran("r_01JA61", self.report())], places=places), opened=None))[0]
        self.assertEqual([f["content_id"] for f in past if f["kind"] == "human"], [None] * 4)
        # No place read: no person's line.
        self.assertEqual(len(self.found(dict(self.read([]), places=None, opened=None))[0]), 0)

    def test_a_finding_of_no_content_is_refused_any_outcome_but_unreadable(self):  # decision 2240
        from controller import outcomes
        line = OutcomesAtClose().line([OutcomesAtClose.seen("human", "human", ("thread", "PRRT_h"), content_id=None)])
        self.assertEqual(([f["outcome"] for f in line["findings"]], line["findings"][0]["content_id"]),
                         (["unreadable"], None))
        for outcome in ("not_scored", "standing"):
            told = dict(line, findings=[dict(line["findings"][0], outcome=outcome)])
            self.assertIn("$.findings[0].content_id: a Finding of no content is given an outcome", outcomes.unsuited(told))
        lens = dict(line["findings"][0], lens="pr-review", kind="role", category="functional")     # a person's alone
        self.assertIn("$.findings[0].content_id: a Lens's Finding is given no content",
                      outcomes.unsuited(dict(line, findings=[lens])))

    def test_runs_not_read_whole_give_no_findings(self):
        self.assertEqual(self.found(self.read([])), ([], [], True))     # read whole, and none ran
        self.assertIsNone(self.found({"runs": None, "rulings": None, "later": None, "places": {}, "overridden": None}))

    def test_an_unread_run_of_any_lens_leaves_raised_elsewhere_unknown(self):
        from controller import outcomes
        owner = self.ran("r_01JA61", self.report())
        theirs = self.report("astra", "advisory", ("thread", "PRRT_c"), location={"path": "z.py", "start_line": 1})
        unread = self.ran("r_01JA63", lens="astra", unread=True)
        # An unread Run of the Finding's own Lens counts too: it may hold that Finding's last report.
        read = self.ran("r_01JA62", theirs, lens="astra")
        for runs, said in (([owner], [False]), ([owner, read], [False, False]), ([owner, unread], [None]),
                           ([unread, owner], [None]), ([owner, self.ran("r_01JA64", unread=True)], [None]),
                           ([owner, read, unread], [None, None])):
            findings, rulings, every_run_read = self.found(self.read(runs, rulings=[("r_01JA61", [])]))
            self.assertEqual(every_run_read, said[0] is False)
            line = outcomes.at_close({"repo": "combsmith/software-factory", "number": 42}, "2026-12-04", "merged",
                                     self.FINAL, False, findings, rulings, self.LENSES, every_run_read=every_run_read)
            self.assertEqual([f["raised_elsewhere"] for f in line["findings"]], said)


if __name__ == "__main__":
    unittest.main()
