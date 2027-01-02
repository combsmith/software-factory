"""The boundary cases of the design, one test each. Add the case here before the code."""
from __future__ import annotations

import ast
import copy
import datetime
import json
import os
import random
import re
import subprocess
import sys
import unittest

from controller import feed
from kernel import brakes, derive
from kernel.decide import _decision, decide, left_alone, still_wanted, stuck_runs, unnamed_scope
from tests.support import (COMMIT, CONFIG, DIGEST, GREEN, LENS_OF, MAINTAINER, NOW, OTHER_APP, OTHER_WORKFLOW, QUEUE_APP,
                           REPORTER, ROOT,
                           changed, config, context, contract, evidence, facts, labelled, review, run, thread,
                           unlabelled)
from tools import walk
from tools.jsonschema_lite import validate

DECISION_SCHEMA = json.loads((ROOT / "schemas" / "decision.schema.json").read_text())
REVIEWED = [run()]
# A dependency bot's pull request, whose head that bot pushed itself.
DEPENDENCY = {"class": "dependency", "author": "dependabot[bot]", "last_pusher": "dependabot[bot]"}
APPROVED = [review()]
LIMITS = CONFIG["limits"]
# An agent's pull request, which the Maintainer reviews as they would a colleague's (UJ-4).
AGENT = {"class": "agent", "author": "combsmith-sf-dev-lead[bot]", "last_pusher": "combsmith-sf-dev-lead[bot]",
         "opened_for": 7, "issue_stands": "open"}
# A pull request the Factory opened, for issue 7: the only kind the author Role's fix is admitted on (decision 0216).
OURS = {"opened_for": 7, "issue_stands": "open"}
COLLEAGUE = {"kind": "human", "name": "a-colleague", "can_write": True}
STRANGER = {"kind": "human", "name": "stranger", "can_write": False}
# The reviewer's App: GitHub cannot grant it less than pull_requests: write, so it can dismiss a review.
REVIEWER_APP = {"kind": "lens", "name": "pr-review", "can_write": True}
ADVISORY = {"kind": "lens", "name": "coderabbit", "can_write": False}
# The author's App, whose push dismisses a stale approval: the bot that opens an agent's pull request.
AUTHOR_APP = {"kind": "app", "name": "combsmith-sf-dev-lead[bot]", "can_write": True}
# The machine user, which only approves: the approver the configuration names.
MACHINE = {"kind": "machine_user", "name": CONFIG["approver"], "can_write": True}
# Everyone who is not a person: an App, a Lens's App, a third-party reviewer, the machine user and a stranger.
NOT_PEOPLE = (AUTHOR_APP, REVIEWER_APP, ADVISORY, MACHINE, STRANGER)
# Kinds the Kernel cannot read: missing, null, a word GitHub uses for an account type, or one in another case.
NO_KIND = ("missing", None, "bot", "Bot", "User", "HUMAN", "", 1)
# The author's Run after the Maintainer asked for changes at minute 15.
ANSWERED = REVIEWED + [run(role="dev-lead", intent="fix-findings", at="2026-10-11T12:20:00Z", name="r2")]
# Every list the facts are read from, each with its flag in `complete`.
PARTS = ("acceptance", "reviews", "threads", "checks", "diff", "changed_paths", "runs", "timeline")
# What the session hooks are told, config/hooks.json: its protected paths and Lenses' inputs are the Kernel's list.
HOOKS = json.loads((ROOT / "config" / "hooks.json").read_text())
# A dependency update's pin of an Action, in the workflow file the verify Lens is read from (decision 0018).
PIN = ".github/workflows/verify.yml"
# What a review of a dependency update asks for, on its head.
REVIEW_IT = {"role": "pr-review", "intent": "review-change", "content_id": "sha256:aaaa"}


def at(minute: int) -> str:
    return "2026-10-11T12:%02d:00Z" % minute


def approvals(count, conclusion="failure", outcome="item", start=20):
    """Approval Runs. An approval is a Run with no Engine: only its `apply` holds the machine user's token."""
    return [run(intent="issue-approval", conclusion=conclusion, outcome=outcome, at=at(start + i), name="a%d" % i)
            for i in range(count)]


def dismissed(rv: dict, by, was: str = "changes_requested") -> dict:
    """`rv` once `by` has dismissed it. GitHub holds its state as dismissed; the timeline says what it was."""
    return dict(rv, state="dismissed", dismissed_by=dict(by) if isinstance(by, dict) else by, dismissed_from=was)


# The one form in which a Decision's evidence shows a workflow file's path: the configuration's own, and no longer than
# its limit. Any other text is shown as `unreadable`, so a path cannot carry a look-alike or a control character into it.
WORKFLOW_FORM = re.compile(r"^\.github/workflows/[A-Za-z0-9._-]+\.ya?ml$")


def shown(path) -> str:
    """How a Decision's evidence shows the workflow file a check names."""
    ok = isinstance(path, str) and WORKFLOW_FORM.match(path) and not path.endswith("\n")
    return path if ok and len(path) <= LIMITS["max_path_length"] else "unreadable"


def with_check(i: int, conclusion: str) -> list:
    """Every required check passing but the i-th, which concludes as GitHub says, or is not there ("absent")."""
    if conclusion == "absent":
        return GREEN[:i] + GREEN[i + 1:]
    return GREEN[:i] + [dict(GREEN[i], conclusion=conclusion)] + GREEN[i + 1:]


def example(pattern: str) -> str:
    """A path that a pattern of config/hooks.json names: each `*` as one letter, and a file below a directory."""
    return pattern.replace("*", "x") + ("a.txt" if pattern.endswith("/") else "")


def changing(**over) -> dict:
    """Facts for a pull request that changes `changed_paths`, given as paths, a rename or a copy as (path, previous):
    one file of the diff for each. Anything that is no list is given as it is, with one file in the diff."""
    paths = over.pop("changed_paths")
    if isinstance(paths, list):
        paths = [changed(*p) if isinstance(p, tuple) else changed(p) for p in paths]
    files = len(paths) if isinstance(paths, list) and paths else 1
    return facts(changed_paths=paths, diff={"files": files, "lines": 40, "truncated": False, "characters": 1600}, **over)


def later(time: str, minutes: int) -> str:
    """`time`, `minutes` later, as the calendar counts."""
    shape = "%Y-%m-%dT%H:%M:%SZ"
    return (datetime.datetime.strptime(time, shape) + datetime.timedelta(minutes=minutes)).strftime(shape)


def go(f, runs=(), ctx=None, cfg=None, now=NOW):
    d = decide(f, list(runs), context() if ctx is None else ctx, CONFIG if cfg is None else cfg, now)
    errors = validate(d, DECISION_SCHEMA)
    assert not errors, errors  # every Decision the Kernel emits is a valid one
    return d


class Readability(unittest.TestCase):
    def test_incomplete_facts_never_converge_or_admit(self):  # I-20
        # A list of Runs read short can hide a Run in progress or one that counts toward a ceiling (I-13).
        # A timeline read short undercounts the acts, and would let one past the act ceiling.
        for runs, whole in ((REVIEWED, "act"), ((), "admit")):
            self.assertEqual(go(facts(), runs)["outcome"], whole)
            for part in PARTS:
                f = facts()
                f["complete"][part] = False
                d = go(f, runs)
                self.assertEqual((d["outcome"], d["reason"], d["state"], d["evidence"]),
                                 ("defer", "facts_incomplete", None, [part]), part)

    def test_a_timeline_cut_at_its_bound_defers_on_its_own_code_and_calls_a_person(self):  # issue 1009, record 0234
        # Anyone can comment on a pull request, so its timeline is read to the port's bound; past it more comments never
        # bring it back. The pull request defers on its own code, before any list read short and whatever
        # `complete.timeline` claims, and calls a person; queued, it is taken out, as for any read short.
        cut = dict(facts()["complete"], timeline=False)
        for reviews in ([], [review()]):
            for short in ((), ("threads",), ("reviews",)):
                d = go(facts(timeline_bounded=True, reviews=reviews, complete=dict(cut, **{s: False for s in short})),
                       REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 (None, "timeline_bounded", ["reviews", "timeline"] if "reviews" in short else ["timeline"],
                                  "defer", "needs_you"), (reviews, short))
        self.assertEqual(go(facts(timeline_bounded=True), REVIEWED)["reason"], "timeline_bounded")
        d = go(facts(timeline_bounded=True, queue=True, reviews=[review()], complete=cut), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"], d.get("action"), d["attention"]),
                         ("timeline_bounded", "act", "dequeue", "needs_you"))
        # An acceptance read short beside it, not cut, is any read short: the cut timeline is said (Astra).
        d = go(facts(timeline_bounded=True, acceptance_bounded=False, complete=dict(cut, acceptance=False)), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("timeline_bounded", ["timeline"]))
        # A cut acceptance read beside it is said first: the issue it names is what a person can mend.
        both = go(facts(timeline_bounded=True, acceptance_bounded=True, complete=dict(cut, acceptance=False)), REVIEWED)
        self.assertEqual(both["reason"], "acceptance_bounded")
        # The other side: not cut, its read short defers as facts_incomplete, needing no person, and read whole it
        # converges; absent, as in facts read before the field, it is not cut.
        self.assertEqual(go(facts(timeline_bounded=False, complete=cut), REVIEWED)["reason"], "facts_incomplete")
        self.assertEqual(go(facts(timeline_bounded=False), REVIEWED)["reason"], "approval_due")
        for complete, reason in ((facts()["complete"], "approval_due"), (cut, "facts_incomplete")):
            f = facts(complete=complete)
            del f["timeline_bounded"]
            self.assertEqual(go(f, REVIEWED)["reason"], reason, complete)
        # Present but no truth value, it cannot be read: a gap in the timeline, never a convergence.
        for bounded in (None, "true", 1, 0, [], {}):
            for complete in (facts()["complete"], cut):
                d = go(facts(timeline_bounded=bounded, complete=complete, reviews=[review()]), REVIEWED)
                self.assertEqual((d["reason"], d["attention"]), ("facts_incomplete", "none"), (bounded, complete))
                self.assertEqual(d["evidence"], ["timeline"] if complete is cut else ["reviews", "timeline"],
                                 (bounded, complete))        # once (Carbon); both reads where each claims whole (1150)
        # Beside another list read short, the gap is added to it, in the lists' order (Astra), whichever list (Carbon).
        for other in [name for name in facts()["complete"] if name != "timeline"]:
            d = go(facts(timeline_bounded=None, complete=dict(facts()["complete"], **{other: False})), REVIEWED)
            gap = ("reviews",) if other == "reviews" else (other, "reviews", "timeline")
            self.assertEqual(d["evidence"], [name for name in derive.t.READ_IN_FULL if name in gap], other)
        # Both flags no truth value in one snapshot: both are gaps, the acceptance read's first (Astra).
        d = go(facts(acceptance_bounded=None, timeline_bounded=None), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("facts_incomplete", ["acceptance", "reviews", "timeline"]))
        # A merged or closed pull request is what it is, cut or not.
        for state in ("merged", "closed"):
            self.assertEqual(go(facts(timeline_bounded=True, complete=cut, state=state), REVIEWED)["reason"], state)

    def test_a_reviews_list_cut_at_its_bound_defers_as_a_cut_timeline_and_names_the_reviews(self):  # record 1150
        # The port cuts the reviews at the bound too, in the one flag: the cut defers on that code and calls a person,
        # naming the reads not whole, or both where each claims to be (the Solution Architect, 2026-11-24).
        whole = facts()["complete"]
        for short, evidence in (({"reviews": False}, ["reviews"]), ({"timeline": False}, ["timeline"]),
                                ({"reviews": False, "timeline": False}, ["reviews", "timeline"]),
                                ({}, ["reviews", "timeline"]), ({"reviews": False, "threads": False}, ["reviews"])):
            d = go(facts(timeline_bounded=True, reviews=[review()], complete=dict(whole, **short)), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                             (None, "timeline_bounded", evidence, "defer", "needs_you"), short)
        d = go(facts(timeline_bounded=True, queue=True, reviews=[review()], complete=dict(whole, reviews=False)), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"], d.get("action")), ("timeline_bounded", ["reviews"], "dequeue"))
        # The other side: reviews read short and not cut are any read short, calling no one.
        d = go(facts(timeline_bounded=False, reviews=[review()], complete=dict(whole, reviews=False)), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"], d["attention"]), ("facts_incomplete", ["reviews"], "none"))

    def test_a_flag_that_is_not_exactly_true_is_incomplete(self):  # I-13, I-20
        # A fact read from outside is never given a default: a missing or malformed flag is not a whole list.
        approved = [review()]
        for runs in (REVIEWED, ()):
            for part in PARTS:
                for value in ("missing", "false", "no", "true", 1, 0, None):
                    f = facts(reviews=approved)
                    if value == "missing":
                        del f["complete"][part]
                    else:
                        f["complete"][part] = value
                    d = go(f, runs)
                    self.assertEqual((d["outcome"], d["reason"], d["evidence"]),
                                     ("defer", "facts_incomplete", [part]), (part, value))
        for flags in ("missing", True, None, ["runs"]):
            f = facts()
            if flags == "missing":
                del f["complete"]
            else:
                f["complete"] = flags
            d = go(f, REVIEWED)
            self.assertEqual((d["outcome"], d["reason"]), ("defer", "facts_incomplete"), flags)

    def test_the_kernel_reads_every_flag_the_facts_schema_requires(self):
        schema = json.loads((ROOT / "schemas" / "facts.schema.json").read_text())
        self.assertEqual(sorted(schema["properties"]["complete"]["required"]), sorted(facts()["complete"]))
        for part in schema["properties"]["complete"]["required"]:
            f = facts()
            del f["complete"][part]
            self.assertEqual(go(f, REVIEWED)["evidence"], [part], part)

    def test_incomplete_facts_are_read_after_a_merged_or_closed_item(self):  # I-20
        # The list of Runs is read once a pass for every item; cut short, it must not hide a merge or a close.
        for state in ("merged", "closed"):
            for part in PARTS:
                f = facts(state=state)
                f["complete"][part] = False
                d = go(f, REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["outcome"]), (state, state, "nothing"), part)

    def test_unreadable_pause_defers(self):  # I-13
        d = go(facts(), ctx={"active_runs": 0, "model_deferred_until": None})
        self.assertEqual((d["outcome"], d["reason"]), ("defer", "pause_unreadable"))

    def test_an_unreadable_pause_stops_approvals_and_merges(self):  # I-7, I-13
        approved = [review()]
        for reviews in ([], approved):
            unread = {"active_runs": 0, "model_deferred_until": None}
            for ctx in (unread, dict(unread, paused=None)):
                d = go(facts(reviews=reviews), REVIEWED, ctx=ctx)
                self.assertEqual((d["outcome"], d["reason"]), ("defer", "pause_unreadable"), ctx)

    def test_an_unknown_mergeable_never_converges(self):  # I-13, I-20
        approved = [review()]
        for reviews in ([], approved):
            d = go(facts(mergeable=None, reviews=reviews), REVIEWED)
            self.assertEqual((d["outcome"], d["reason"], d["state"]), ("defer", "mergeable_unreadable", None))
            d = go(facts(reviews=reviews), REVIEWED)
            self.assertEqual((d["outcome"], d["action"]), ("act", "enqueue" if reviews else "issue_approval"))

    def test_an_unknown_mergeable_is_read_after_what_needs_no_merge(self):  # I-13
        # GitHub reports a null merge state on merged and closed pull requests; read first, they would defer for ever.
        cases = [({"state": "merged"}, "merged", "merged"), ({"state": "closed"}, "closed", "closed"),
                 ({"label_events": [labelled("factory:hold")]}, "held", "human_hold"), ({"is_draft": True}, "draft", "draft")]
        for over, state, reason in cases:
            d = go(facts(mergeable=None, **over), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), (state, reason), over)

    def test_an_unknown_mergeable_admits_nothing(self):  # I-13
        d = go(facts(mergeable=None))
        self.assertEqual((d["outcome"], d["reason"]), ("defer", "mergeable_unreadable"))
        self.assertEqual(go(facts())["outcome"], "admit")

    def test_only_true_or_false_is_a_known_merge_state(self):  # I-13
        absent = facts()
        del absent["mergeable"]
        for f in (absent, facts(mergeable="UNKNOWN"), facts(mergeable="true"), facts(mergeable=1)):
            d = go(f, REVIEWED)
            self.assertEqual((d["outcome"], d["reason"]), ("defer", "mergeable_unreadable"), f.get("mergeable"))

    def test_unreadable_capacity_defers(self):
        d = go(facts(), ctx={"paused": False, "model_deferred_until": None})
        self.assertEqual((d["outcome"], d["reason"]), ("defer", "capacity_unreadable"))

    def test_a_deferral_on_facts_read_short_calls_a_person_once_it_lasts(self):  # issue 1313
        # A deferral on facts read short calls no one while GitHub may complete the read by the next pass. Past the
        # Lifecycle's bound, counted from when the pass records say it began, and over at least its count of passes in
        # a row, it is a person's: same deferral, a reason of its own, which needs them (SA 4b, 2026-12-02).
        minutes = CONFIG["lifecycle"]["deferred_after_minutes"]
        least = CONFIG["lifecycle"]["deferred_after_passes"]
        self.assertEqual((minutes, least), (30, 3))
        chain = context(passes_since="2026-10-11T10:00:00Z")

        def short(part="acceptance", **over):
            f = facts(**over)
            f["complete"][part] = False
            return f

        def reads(f, ctx=chain, cfg=None):
            d = go(f, ctx=ctx, cfg=cfg)
            return d["outcome"], d["reason"], d["state"], d["attention"]
        waiting = ("defer", "facts_incomplete", None, "none")
        lasting = ("defer", "facts_incomplete_lasting", None, "needs_you")
        began = later(NOW, -minutes)
        for part in PARTS:
            # Past the bound, over its passes, a person is called; the deferral and its evidence are as they were.
            d = go(short(part, deferred_since=later(began, -1), deferred_passes=least), ctx=chain)
            self.assertEqual((d["outcome"], d["reason"], d["state"], d["attention"], d["evidence"]),
                             lasting + ([part],), part)
            # At the bound it is not yet past it.
            self.assertEqual(reads(short(part, deferred_since=began, deferred_passes=least)), waiting, part)
        # Fewer passes in a row than the bound calls no one, however long; more still calls.
        old = "2026-10-11T11:00:00Z"
        self.assertEqual(reads(short(deferred_since=old, deferred_passes=least - 1)), waiting)
        self.assertEqual(reads(short(deferred_since=old, deferred_passes=least + 5)), lasting)
        # A count of passes that cannot be read calls no one.
        for count in (None, True, "3", 3.0, [3]):
            self.assertEqual(reads(short(deferred_since=old, deferred_passes=count)), waiting, count)
        missing = short(deferred_since=old)
        del missing["deferred_passes"]
        self.assertEqual(reads(missing), waiting)
        # Where the record before could not be read, the deferral counts from the last push: older, so it calls sooner.
        for since in (None, "yesterday", later(NOW, 1)):
            self.assertEqual(reads(short(deferred_since=since, deferred_passes=least, last_push_at=later(began, -1))),
                             lasting, since)
            self.assertEqual(reads(short(deferred_since=since, deferred_passes=least, last_push_at=began)), waiting, since)
        absent = short(deferred_passes=least, last_push_at=later(began, -1))
        del absent["deferred_since"]
        self.assertEqual(reads(absent), lasting)
        # A push after the start the records give restarts the wait (Astra); one second past the bound is past it.
        self.assertEqual(reads(short(deferred_since=old, deferred_passes=least, last_push_at=later(NOW, -2))), waiting)
        # A push time the port could not read is given as the read's own time: it restarts nothing (codex, cubic).
        unread_push = later(NOW, -1)
        self.assertEqual(reads(short(deferred_since=old, deferred_passes=least, last_push_at=unread_push, read_at=unread_push)),
                         lasting)
        self.assertEqual(reads(short(deferred_since="2026-10-11T12:29:59Z", deferred_passes=least)), lasting)
        # A start the records give is read before an older push, one at `now` too (the Claude review).
        self.assertEqual(reads(short(deferred_since=began, deferred_passes=least, last_push_at=old)), waiting)
        self.assertEqual(reads(short(deferred_since=NOW, deferred_passes=least, last_push_at=old)), waiting)
        # It counts only while passes ran, as a stale wait does: an outage of the poller is one health alert.
        self.assertEqual(reads(short(deferred_since=old, deferred_passes=least), ctx=context(passes_since=began)),
                         waiting)
        self.assertEqual(reads(short(deferred_since=old, deferred_passes=least),
                               ctx=context(passes_since=later(began, -1))), lasting)
        self.assertEqual(reads(short(deferred_since=old, deferred_passes=least), ctx=context(passes_since=NOW)), waiting)
        # The bounds are the Lifecycle's, the Builder's to tune.
        longer = config(lifecycle=dict(CONFIG["lifecycle"], deferred_after_minutes=minutes + 1))
        self.assertEqual(reads(short(deferred_since=later(began, -1), deferred_passes=least), cfg=longer), waiting)
        more = config(lifecycle=dict(CONFIG["lifecycle"], deferred_after_passes=least + 1))
        self.assertEqual(reads(short(deferred_since=old, deferred_passes=least), cfg=more), waiting)
        self.assertEqual(reads(short(deferred_since=old, deferred_passes=least + 1), cfg=more), lasting)
        # A Lifecycle or a pass bound that cannot be read shows the deferral as lasting: that shows more, never less.
        for life in (None, dict(CONFIG["lifecycle"], work_item="issue"),
                     dict(CONFIG["lifecycle"], deferred_after_passes=None),
                     dict(CONFIG["lifecycle"], deferred_after_passes=True)):
            self.assertEqual(reads(short(deferred_since=NOW, deferred_passes=1), cfg=config(lifecycle=life)), lasting,
                             life)
        # So does a minute bound that cannot be read, once the passes reach theirs; before, no one is called (Astra).
        for minutes in (None, float("inf"), True):
            life = config(lifecycle=dict(CONFIG["lifecycle"], deferred_after_minutes=minutes))
            self.assertEqual(reads(short(deferred_since=NOW, deferred_passes=least), cfg=life), lasting, minutes)
            self.assertEqual(reads(short(deferred_since=old, deferred_passes=least - 1), cfg=life), waiting, minutes)
        # A count of no passes, or a truth value, is no count, whatever the Lifecycle (Astra).
        for life in (CONFIG["lifecycle"], None):
            for count in (0, True):
                self.assertEqual(reads(short(deferred_since=old, deferred_passes=count), cfg=config(lifecycle=life)), waiting,
                                 (life, count))
        # The Lifecycle's schema holds the pass bound at three at least (Astra).
        schema = json.loads((ROOT / "schemas" / "lifecycle.schema.json").read_text())
        self.assertEqual(validate(CONFIG["lifecycle"], schema), [])
        self.assertNotEqual(validate(dict(CONFIG["lifecycle"], deferred_after_passes=least - 1), schema), [])
        # The facts' schema refuses a count of no passes, and nothing else of the facts (cubic).
        schema = json.loads((ROOT / "schemas" / "facts.schema.json").read_text())
        self.assertEqual(validate(facts(deferred_passes=least), schema), [])
        self.assertEqual(validate(facts(deferred_passes=0), schema), ["$.deferred_passes: below 1"])
        # So does a start that cannot be read, from the records, the push or the chain (Kimi).
        d = go(short(deferred_since=None, deferred_passes=least, last_push_at=None), ctx=context(passes_since=None))
        self.assertEqual((d["reason"], d["attention"]), ("facts_incomplete_lasting", "needs_you"))
        # So does a `now` that is no moment.
        d = go(short(deferred_since=NOW, deferred_passes=least), ctx=chain, now="2026-10-12")
        self.assertEqual((d["reason"], d["attention"]), ("facts_incomplete_lasting", "needs_you"))
        # Only a deferral on facts read short: whole facts, another deferral, or a queued item taken out, are as ever.
        self.assertEqual(go(facts(deferred_since=old, deferred_passes=least), ctx=chain)["outcome"], "admit")
        self.assertEqual(reads(short(acceptance_bounded=True, deferred_since=old, deferred_passes=least)),
                         ("defer", "acceptance_bounded", None, "needs_you"))
        capacity = dict(chain, model_deferred_until=later(NOW, 5))
        self.assertEqual(reads(facts(deferred_since=old, deferred_passes=least), ctx=capacity)[:2], ("defer", "capacity"))
        queued = short("checks", queue=True, reviews=APPROVED, deferred_since=old, deferred_passes=least)
        d = go(queued, REVIEWED, ctx=chain)
        self.assertEqual((d["outcome"], d["reason"], d["action"]), ("act", "facts_incomplete", "dequeue"))


class Derived(unittest.TestCase):
    def test_the_same_inputs_give_the_same_decision(self):  # I-19: nothing is kept between calls
        f, runs = facts(threads=[thread()]), REVIEWED + [run(role="dev-lead", intent="fix-findings", name="r2")]
        before = json.dumps([f, runs], sort_keys=True)
        first = go(f, runs)
        go(facts(label_events=[labelled("factory:hold")]))
        self.assertEqual(go(f, runs), first)
        self.assertEqual(json.dumps([f, runs], sort_keys=True), before)

    def test_the_same_inputs_give_the_same_decision_under_another_hash_seed(self):  # issue 1137
        # A replay runs under another hash seed, where a set iterates otherwise. So both worlds' fixed seeds run
        # in four processes, each under its own seed, and every Kernel call, its digest and decision must match.
        # Each child is isolated as -I would make it, with no site, but for -E, as it drops PYTHONHASHSEED (issue 1641).
        child = ("import os, sys\nassert not sys.flags.ignore_environment and sys.flags.no_site and sys.path[0] == ''\n"
                 "assert [key for key in os.environ if key.startswith('PYTHON')] == ['PYTHONHASHSEED']\ndel sys.path[0]\n"
                 "sys.path.append(sys.argv[1])\nimport hashlib, json\nimport kernel.issue\nfrom sim import issues, world\n"
                 "made = [str(hash('seed'))]\n\n\n"
                 "def kept(decide, world):\n    def call(*args):\n"
                 "        given = hashlib.sha256(json.dumps(args).encode()).hexdigest()\n        decision = decide(*args)\n"
                 "        made.append(json.dumps([world, given, decision]))\n        return decision\n    return call\n\n\n"
                 "world.decide = kept(world.decide, 'pull request')\nkernel.issue.decide = kept(kernel.issue.decide, 'issue')\n"
                 "for make in (world.World, issues.IssueWorld):\n    for seed in range(1, 21):\n"
                 "        w = make(seed)\n        for _ in range(250):\n            w.step()\n"
                 "sys.stdout.write('\\n'.join(made))\n")
        env = {key: value for key, value in os.environ.items() if not key.startswith(("PYTHON", "__PYVENV"))}
        children = [subprocess.Popen([sys.executable, "-B", "-S", "-s", "-c", child, str(ROOT)], cwd=str(ROOT),
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                     env=dict(env, PYTHONHASHSEED=seed))
                    for seed in ("1", "2", "3", "4")]
        made, hashes = [], set()
        try:
            for process in children:
                out, err = process.communicate()
                self.assertEqual(process.returncode, 0, err[-2000:])
                seeded, *calls = out.split("\n")
                hashes.add(seeded)
                made.append(calls)
        finally:
            for process in children:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
        self.assertEqual(len(hashes), 4)
        # Each world's calls are read, the issue's among them.
        self.assertEqual({json.loads(line)[0] for line in made[0]}, {"pull request", "issue"})
        for other in made[1:]:
            apart = next((i for i, (one, two) in enumerate(zip(made[0], other)) if one != two), None)
            self.assertEqual((len(other), apart), (len(made[0]), None), apart is not None and other[apart][:400])

    def test_admission_is_given_facts_and_never_an_event(self):
        code = decide.__code__
        self.assertEqual(code.co_varnames[:code.co_argcount], ("facts", "runs", "context", "config", "now"))


class HumanControl(unittest.TestCase):
    def test_an_item_is_left_alone_for_a_persons_hands_off_or_labels_that_cannot_be_read(self):
        person = labelled("factory:hands-off")
        whole = facts()["complete"]
        # A person's hands-off, whatever else stands before it in the Kernel's reading.
        for over in ({}, {"is_draft": True}, {"targets_protected": False}, {"complete": dict(whole, checks=False)}):
            self.assertTrue(left_alone(facts(label_events=[person], **over), CONFIG), over)
        # Labels that cannot be read: nothing says a person did not.
        self.assertTrue(left_alone(facts(complete=dict(whole, timeline=False)), CONFIG))
        # So is a timeline the port cut, or says it cut in a form that is no truth value, whatever `complete.timeline`
        # claims (decision 1149; Muse); not cut, it is read.
        for bounded in (True, None, "true", 0):
            self.assertTrue(left_alone(facts(timeline_bounded=bounded), CONFIG), bounded)
        self.assertFalse(left_alone(facts(timeline_bounded=False), CONFIG))
        # Absent, as in facts read before it, it is not cut: a person's hands-off is read, and none leaves it (Astra).
        legacy, placed = facts(), facts(label_events=[person])
        del legacy["timeline_bounded"], placed["timeline_bounded"]
        self.assertFalse(left_alone(legacy, CONFIG))
        self.assertTrue(derive.hands_off(placed, CONFIG))
        self.assertTrue(left_alone(facts(label_events=[dict(person, by=None)]), CONFIG))
        # The other side: none, a person's removal, one no person placed, another label, another list not read.
        for events in ([], [person, unlabelled("factory:hands-off", at="2026-10-11T12:05:00Z")],
                       [labelled("factory:hands-off", QUEUE_APP)], [labelled("factory:hold")]):
            self.assertFalse(left_alone(facts(label_events=events), CONFIG), events)
        self.assertFalse(left_alone(facts(complete=dict(whole, checks=False)), CONFIG))
        self.assertFalse(left_alone(facts(is_draft=True), CONFIG))

    def test_hold_label_binds(self):  # I-6
        d = go(facts(label_events=[labelled("factory:hold")]))
        self.assertEqual((d["outcome"], d["reason"], d["attention"]), ("hold", "human_hold", "needs_you"))

    def test_hands_off_is_left_alone(self):
        d = go(facts(label_events=[labelled("factory:hands-off")]))
        self.assertEqual((d["outcome"], d["reason"], d["attention"]), ("hold", "hands_off", "none"))

    def test_human_pause_admits_nothing(self):  # I-7
        d = go(facts(), ctx=context(paused=True))
        self.assertEqual((d["outcome"], d["reason"]), ("defer", "paused"))

    def test_a_pause_stops_approvals_and_merges_too(self):  # I-7
        approved = [review()]
        for reviews in ([], approved):
            d = go(facts(reviews=reviews), REVIEWED, ctx=context(paused=True))
            self.assertEqual((d["outcome"], d["reason"]), ("defer", "paused"))
            self.assertEqual(go(facts(reviews=reviews), REVIEWED)["outcome"], "act")

    def test_under_a_pause_a_hold_the_facts_establish_shows_first(self):  # I-7, I-26
        for paused in (True, None):
            d = go(facts(author="donpetry-bot"), REVIEWED, ctx=context(paused=paused))
            self.assertEqual((d["outcome"], d["reason"]), ("hold", "approver_is_author_or_last_pusher"))

    def test_draft_is_watched_only(self):
        self.assertEqual(go(facts(is_draft=True))["outcome"], "nothing")

    def test_a_writer_thread_gates_whatever_its_severity(self):
        f = facts(threads=[thread(kind="human", name="don-petry", severity=None)])
        self.assertEqual(go(f, REVIEWED)["reason"], "human_finding")

    def test_a_strangers_thread_does_not_gate(self):
        f = facts(threads=[thread(kind="human", name="stranger", can_write=False, severity=None)])
        self.assertEqual(go(f, REVIEWED)["state"], "converged")

    def test_a_writers_request_for_changes_does_not_converge(self):  # UJ-4, L-14
        # It gates as that person's thread does: no fix answers it, so it waits for that person.
        asked = [review(state="changes_requested", **MAINTAINER)]
        d = go(facts(**AGENT, reviews=asked), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                         ("addressing", "human_finding", ["don-petry"], "nothing", "needs_you"))
        self.assertNotIn("admit", d)
        d = go(facts(**AGENT, reviews=asked), ANSWERED)
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                         ("addressing", "awaiting_human", ["don-petry"], "nothing", "needs_you"))
        # The other side: with no request, the same item converges.
        d = go(facts(**AGENT), ANSWERED)
        self.assertEqual((d["state"], d["action"]), ("converged", "issue_approval"))

    def test_a_request_for_changes_stands_until_that_person_reviews_again(self):  # L-17
        asked = review(state="changes_requested", **MAINTAINER)
        # The author's answer is new content, and pr-review has reviewed it.
        f = dict(AGENT, content_id="sha256:bbbb")
        runs = ANSWERED + [run(content="sha256:bbbb", at=at(25), name="r3")]

        def after(*reviews):
            d = go(facts(**f, reviews=list(reviews)), runs)
            return d["state"], d["reason"]

        waits = ("addressing", "awaiting_human")
        # New content does not clear it: GitHub keeps it standing across pushes.
        self.assertEqual(after(asked), waits)
        # A later review that only comments does not clear it.
        self.assertEqual(after(asked, review(state="commented", **MAINTAINER, at=at(30))), waits)
        # Nor does an approval by anyone else: the approver's, or another writer's.
        self.assertEqual(after(asked, review(content="sha256:bbbb", at=at(30))), waits)
        self.assertEqual(after(asked, review(**COLLEAGUE, content="sha256:bbbb", at=at(30))), waits)
        # A dismissal clears it only if a person with write access made it. An App's does not (L-17).
        for who in (REVIEWER_APP, AUTHOR_APP, STRANGER, ADVISORY):
            self.assertEqual(after(dismissed(asked, who)), waits, who)
        # That person's approval clears it, whatever content it was given on, and wherever it is listed.
        approved = review(**MAINTAINER, content="sha256:bbbb", at=at(30))
        self.assertEqual(after(asked, approved), ("converged", "approval_due"))
        self.assertEqual(after(approved, asked), ("converged", "approval_due"))
        # So does a dismissal by a person with write access: that person, or another writer.
        for who in (MAINTAINER, COLLEAGUE):
            self.assertEqual(after(dismissed(asked, who)), ("converged", "approval_due"), who)
        # A request after the approval stands again, and is the author's to answer first.
        again = dict(asked, submitted_at=at(35))
        self.assertEqual(after(asked, approved, again), ("addressing", "human_finding"))

    def test_a_strangers_request_for_changes_does_not_gate(self):  # §4.6
        # A request from someone without write access, or from a Lens, gates nothing.
        for who in (STRANGER, REVIEWER_APP, ADVISORY):
            d = go(facts(**AGENT, reviews=[review(state="changes_requested", **who)]), REVIEWED)
            self.assertEqual((d["state"], d["outcome"], d["action"]), ("converged", "act", "issue_approval"), who)
        d = go(facts(**AGENT, reviews=[review(state="changes_requested", **MAINTAINER)]), REVIEWED)
        self.assertEqual((d["state"], d["reason"]), ("addressing", "human_finding"))

    def test_a_request_for_changes_is_read_after_the_checks_and_before_the_approval(self):
        asked = review(state="changes_requested", **MAINTAINER)
        # A failed check goes back to the author first, as it would with no request.
        d = go(facts(**AGENT, reviews=[asked], checks=with_check(0, "failure")), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("check_failed", [LENS_OF[GREEN[0]["name"]]]))
        # A standing approval does not pass over the request: nothing is enqueued.
        d = go(facts(**AGENT, reviews=[review(), asked]), ANSWERED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("addressing", "awaiting_human", "nothing"))
        self.assertEqual(go(facts(**AGENT, reviews=[review()]), ANSWERED)["action"], "enqueue")
        # One function says whose turn it is, for a thread and a request alike.
        f = facts(**AGENT, reviews=[asked], threads=[thread(kind="human", name="don-petry", severity=None)])
        d = go(f, REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("human_finding", ["T1", "don-petry"]))
        d = go(f, ANSWERED)
        self.assertEqual((d["reason"], d["evidence"]), ("awaiting_human", ["T1", "don-petry"]))

    def test_a_lens_thread_whose_id_is_a_persons_login_keeps_its_own_turn(self):  # issue 2150
        # A request gates under its person's login, so a Lens's thread with that id is another gate, with its own turn.
        asked = review(state="changes_requested", **MAINTAINER)
        f = facts(**AGENT, reviews=[asked], threads=[thread(tid="don-petry")])
        d = go(f, ANSWERED)
        self.assertEqual((d["reason"], d["evidence"]), ("adjudication_needs_person", ["don-petry"]))
        # A thread opened after the answer is the author's again, and a Lens's: no person's Finding is told.
        f = facts(**AGENT, reviews=[asked], threads=[thread(tid="don-petry", at="2026-10-11T12:25:00Z")])
        d = go(f, ANSWERED)
        self.assertEqual((d["reason"], d["evidence"]), ("findings_open", ["don-petry"]))
        # A request made after the answer is the author's, and a person's, while the Lens's thread awaits its owner.
        f = facts(**AGENT, reviews=[dict(asked, submitted_at="2026-10-11T12:25:00Z")], threads=[thread(tid="don-petry")])
        d = go(f, ANSWERED)
        self.assertEqual((d["reason"], d["evidence"]), ("human_finding", ["don-petry"]))

    def test_an_unreadable_review_never_converges(self):  # I-13
        # A fact read from outside is never given a default. A review whose author, write access, state or time
        # cannot be read defers: it is never counted as cleared, nor as a stranger's.
        asked = review(state="changes_requested", **MAINTAINER)
        unreadable = [{k: v for k, v in asked.items() if k != "by"}, dict(asked, by=None), dict(asked, by="don-petry"),
                      {k: v for k, v in asked.items() if k != "submitted_at"}, dict(asked, submitted_at=None),
                      dict(asked, state=None), dict(asked, state="CHANGES_REQUESTED"), dict(asked, state="pending"),
                      dismissed(asked, None), dismissed(asked, dict(COLLEAGUE, can_write=None)), "a review"]
        for value in ("missing", None, "true", 1, 0):
            by = dict(MAINTAINER)
            if value == "missing":
                del by["can_write"]
            else:
                by["can_write"] = value
            unreadable.append(dict(asked, by=by))
        for by in (dict(MAINTAINER, kind="bot"), dict(MAINTAINER, kind=None), dict(MAINTAINER, name=""),
                   dict(MAINTAINER, name=None), {"kind": "human", "can_write": True}):
            unreadable.append(dict(asked, by=by))
        for rv in unreadable:
            for runs, others in ((REVIEWED, []), (ANSWERED, []), (REVIEWED, [review()])):
                d = go(facts(**AGENT, reviews=others + [rv]), runs)
                # It needs the Maintainer, as a check with no verdict does: a port that misreads does not mend itself.
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                 (None, "review_unreadable", "defer", "needs_you"), rv)
                self.assertNotIn("admit", d)
                self.assertNotIn("action", d)
        # The other side: read whole, the same item is enqueued, or waits on the request.
        self.assertEqual(go(facts(**AGENT, reviews=[review()]), REVIEWED)["action"], "enqueue")
        self.assertEqual(go(facts(**AGENT, reviews=[asked]), ANSWERED)["reason"], "awaiting_human")

    def test_a_dismissed_approval_neither_gates_nor_approves(self):
        # An App's push dismisses the Maintainer's stale approval. That person has not objected, so the item
        # waits for the approver as usual; and an approval that is dismissed approves nothing.
        approval = review(state="approved", **MAINTAINER)
        for was, rv in (("approved", approval), ("commented", review(state="commented", **MAINTAINER))):
            for who in (AUTHOR_APP, REVIEWER_APP, MAINTAINER):
                d = go(facts(**AGENT, reviews=[dismissed(rv, who, was)]), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]),
                                 ("converged", "approval_due", "act", "issue_approval"), (was, who))
        # The approver's own approval, once dismissed, is not standing: it is issued again, not enqueued.
        d = go(facts(**AGENT, reviews=[dismissed(review(), AUTHOR_APP, "approved")]), REVIEWED)
        self.assertEqual((d["reason"], d["action"]), ("approval_due", "issue_approval"))
        self.assertEqual(go(facts(**AGENT, reviews=[review()]), REVIEWED)["action"], "enqueue")
        # The Maintainer asks for changes, approves the fix, and an App's push dismisses that approval as stale.
        # The objection was answered, so nothing revives: the item waits only for the approver.
        asked = review(state="changes_requested", **MAINTAINER, at=at(12))
        for who in (AUTHOR_APP, REVIEWER_APP, MAINTAINER):
            d = go(facts(**AGENT, reviews=[asked, dismissed(approval, who, "approved")]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approval_due", "issue_approval"), who)
        # A dismissed comment was never a verdict, and answers nothing: the request stands.
        d = go(facts(**AGENT, reviews=[asked, dismissed(review(state="commented", **MAINTAINER), AUTHOR_APP, "commented")]),
               REVIEWED)
        self.assertEqual((d["state"], d["reason"]), ("addressing", "human_finding"))

    def test_neither_the_machine_user_nor_an_author_bot_ends_a_request(self):  # L-17, I-28
        # The approver and the bot that opened an agent's or a dependency update's pull request are not people. Read
        # as the kinds they are, their dismissal ends no request. Read as a person, the facts say what the configuration
        # or the class denies: the review cannot be read, and the item is the Maintainer's to see.
        asked = review(state="changes_requested", **MAINTAINER)
        for cls, who in (("agent", MACHINE), ("agent", AUTHOR_APP), ("dependency", AUTHOR_APP), ("maintainer", MACHINE)):
            f = dict(AGENT, **{"class": cls})
            d = go(facts(**f, reviews=[dismissed(asked, who)]), ANSWERED)
            self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "awaiting_human", ["don-petry"]),
                             (cls, who))
            posing = dict(who, kind="human")
            for reviews in ([dismissed(asked, posing)], [asked, review(**posing, at=at(14))],
                            [review(state="changes_requested", **posing, at=at(12)), review(**posing, at=at(14))]):
                d = go(facts(**f, reviews=reviews), ANSWERED)
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                 (None, "review_unreadable", "defer", "needs_you"), (cls, who))
        # The other side: on a maintainer's pull request its author is a person, and their dismissal ends it.
        f = dict(AGENT, **{"class": "maintainer"}, author="a-colleague")
        d = go(facts(**f, reviews=[dismissed(asked, COLLEAGUE)]), ANSWERED)
        self.assertEqual((d["state"], d["action"]), ("converged", "issue_approval"))
        d = go(facts(**f, reviews=[review(state="changes_requested", **COLLEAGUE, at=at(12)),
                                   review(**COLLEAGUE, at=at(14))]), ANSWERED)
        self.assertEqual((d["state"], d["action"]), ("converged", "issue_approval"))

    def test_a_review_time_in_another_format_is_unreadable(self):  # I-13
        # Times compare as text, so the one format is the contract: "9" would sort after every real time.
        asked = review(state="changes_requested", **MAINTAINER)
        approval = review(**MAINTAINER, at=at(30))
        for when in ("9", "2026-10-11T12:15:00.123Z", "2026-10-11T12:15Z", "2026-10-11 12:15:00Z", "2026-10-11T12:15:0aZ"):
            for reviews in ([dict(asked, submitted_at=when)], [asked, dict(approval, submitted_at=when)]):
                d = go(facts(**AGENT, reviews=reviews), ANSWERED)
                self.assertEqual((d["state"], d["reason"], d["outcome"]), (None, "review_unreadable", "defer"), when)
        self.assertEqual(go(facts(**AGENT, reviews=[asked, approval]), ANSWERED)["action"], "issue_approval")

    def test_a_request_and_an_approval_in_the_same_second_leave_the_request_standing(self):
        # Which came first cannot be told, so the objection stands: fail closed.
        asked = review(state="changes_requested", **MAINTAINER)
        approval = review(**MAINTAINER)
        for reviews in ([asked, approval], [approval, asked],
                        [dismissed(asked, AUTHOR_APP), approval], [approval, dismissed(asked, AUTHOR_APP)]):
            d = go(facts(**AGENT, reviews=reviews), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), ("addressing", "human_finding"), [r["state"] for r in reviews])
        # The other side: an approval a second later answers it.
        d = go(facts(**AGENT, reviews=[review(**MAINTAINER, at="2026-10-11T12:15:01Z"), asked]), REVIEWED)
        self.assertEqual((d["state"], d["action"]), ("converged", "issue_approval"))

    def test_an_unreadable_review_admits_nothing(self):  # I-13
        # An unreadable fact never yields an action: not a model review, nor a fix for a conflict or a failed check.
        rv = dict(review(state="changes_requested", **MAINTAINER), by=None)
        for over in ({}, {"mergeable": False}, {"checks": with_check(0, "failure")}):
            for runs in ((), REVIEWED):
                d = go(facts(**AGENT, reviews=[rv], **over), runs)
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                 (None, "review_unreadable", "defer", "needs_you"), (over, len(runs)))
                self.assertNotIn("admit", d)
        # The other side: read whole, the same item admits pr-review, or a fix.
        asked = review(state="changes_requested", **MAINTAINER)
        self.assertEqual(go(facts(**AGENT, reviews=[asked]))["admit"]["intent"], "review-change")
        self.assertEqual(go(facts(**AGENT, reviews=[asked], checks=with_check(0, "failure")))["admit"]["intent"],
                         "fix-findings")
        d = go(facts(**AGENT, reviews=[asked], mergeable=False), REVIEWED)      # a conflict is read, and admits none
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("addressing", "conflict", "nothing"))

    def test_an_unreadable_review_is_read_after_what_needs_no_review(self):  # I-13
        # A merged, closed, unserved, draft or held item is shown as it is, whatever its reviews say. A queued one is
        # not: whether it stays in the queue turns on its reviews.
        rv = dict(review(state="changes_requested", **MAINTAINER), by=None)
        cases = [({"state": "merged"}, "merged"), ({"state": "closed"}, "closed"), ({"targets_protected": False},
                 "base_not_protected"), ({"is_draft": True}, "draft"), ({"label_events": [labelled("factory:hold")]}, "human_hold"),
                 ({"diff": {"files": 0, "lines": 0, "truncated": False}}, "empty_diff")]
        for over, reason in cases:
            d = go(facts(**dict(AGENT, **over), reviews=[rv]), REVIEWED)
            self.assertEqual(d["reason"], reason, over)

    def test_a_review_not_dismissed_that_carries_dismissal_fields_is_unreadable(self):  # I-13
        # The schema cannot say "null unless dismissed", so the Kernel holds it. Read as given, an approval tagged
        # as dismissed from a request would sort as a request in the same second, replace it, and drop the gate.
        asked = review(state="changes_requested", **MAINTAINER)
        approval = review(**MAINTAINER)
        tagged = [dict(approval, dismissed_from="changes_requested"), dict(approval, dismissed_by=dict(COLLEAGUE)),
                  dict(approval, dismissed_from="approved", dismissed_by=dict(AUTHOR_APP)),
                  dict(asked, dismissed_from="approved"), dict(asked, dismissed_by=dict(MAINTAINER)),
                  dict(review(state="commented", **MAINTAINER), dismissed_from="commented")]
        for rv in tagged:
            for reviews in ([asked, rv], [rv, asked], [rv]):
                d = go(facts(**AGENT, reviews=reviews), ANSWERED)
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                 (None, "review_unreadable", "defer", "needs_you"), rv)
                self.assertNotIn("action", d)
        # The other side: with both fields null, the request in the same second stands, and waits for that person.
        d = go(facts(**AGENT, reviews=[asked, approval]), ANSWERED)
        self.assertEqual((d["state"], d["reason"], d["attention"]), ("addressing", "awaiting_human", "needs_you"))

    def test_a_request_for_changes_an_app_dismissed_still_stands(self):  # L-17
        asked = review(state="changes_requested", **MAINTAINER)
        for who in (AUTHOR_APP, REVIEWER_APP):
            d = go(facts(**AGENT, reviews=[dismissed(asked, who)]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "human_finding", ["don-petry"]), who)
            d = go(facts(**AGENT, reviews=[dismissed(asked, who)]), ANSWERED)
            self.assertEqual((d["state"], d["reason"], d["attention"]), ("addressing", "awaiting_human", "needs_you"), who)
        # The other side: dismissed by a person with write access, it is gone.
        d = go(facts(**AGENT, reviews=[dismissed(asked, MAINTAINER)]), ANSWERED)
        self.assertEqual((d["state"], d["action"]), ("converged", "issue_approval"))

    def test_an_unreadable_dismissed_from_defers(self):  # I-13
        # What a dismissal took away decides whether anything stands. Unread, it is never read as cleared.
        asked = review(state="changes_requested", **MAINTAINER)
        for who in (AUTHOR_APP, MAINTAINER):
            for was in ("missing", None, "dismissed", "APPROVED", "", 0, True):
                rv = dismissed(asked, who, was)
                if was == "missing":
                    del rv["dismissed_from"]
                for runs, others in ((REVIEWED, []), (ANSWERED, []), (REVIEWED, [review()])):
                    d = go(facts(**AGENT, reviews=others + [rv]), runs)
                    self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                     (None, "review_unreadable", "defer", "needs_you"), (who, was))
                    self.assertNotIn("action", d)
        # The other side: each readable earlier state is read.
        self.assertEqual(go(facts(**AGENT, reviews=[dismissed(asked, MAINTAINER, "approved")]), REVIEWED)["action"],
                         "issue_approval")
        self.assertEqual(go(facts(**AGENT, reviews=[dismissed(asked, AUTHOR_APP)]), REVIEWED)["reason"], "human_finding")


def without(actor: dict, kind) -> dict:
    """`actor` with a kind the Kernel cannot read: `kind`, or none at all if it is "missing"."""
    if kind == "missing":
        return {k: v for k, v in actor.items() if k != "kind"}
    return dict(actor, kind=kind)


class OnlyAPersonEnds(unittest.TestCase):
    """What a person placed, only a person ends. A person is an actor of kind `human` with write access; nobody else is.

    The port tells a person, an App, a Lens's App and the machine user apart from GitHub's account type and the
    configuration, never from a name's spelling (I-28, L-57).
    """

    def test_an_actor_whose_kind_cannot_be_read_defers(self):  # I-13, I-28
        # Whoever reviewed, dismissed, opened or resolved a thread, or added or removed a label: a kind the Kernel does
        # not know could be a person's, so nothing is decided on it. The item is the Maintainer's to see, and a queued
        # one leaves the queue.
        asked = review(state="changes_requested", **MAINTAINER)
        person = thread(kind="human", name="don-petry", severity=None)
        for kind in NO_KIND:
            posing = without(MAINTAINER, kind)
            cases = [({"reviews": [dict(asked, by=posing)]}, "review_unreadable", []),
                     ({"reviews": [dismissed(asked, posing)]}, "review_unreadable", []),
                     ({"threads": [dict(person, opened_by=posing)]}, "thread_unreadable", ["T1"]),
                     ({"threads": [dict(person, resolved=True, resolved_by=posing)]}, "thread_unreadable", ["T1"]),
                     ({"label_events": [labelled("factory:hold", posing)]}, "label_unreadable", []),
                     ({"label_events": [labelled("factory:hold"), unlabelled("factory:hold", posing)]},
                      "label_unreadable", [])]
            for over, reason, evidence in cases:
                for runs in ((), REVIEWED):
                    d = go(facts(**dict(AGENT, **over)), runs)
                    self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                     (None, reason, evidence, "defer", "needs_you"), (kind, over))
                    self.assertNotIn("admit", d)
                    self.assertNotIn("action", d)
                d = go(facts(**dict(AGENT, queue=True, **dict({"reviews": APPROVED}, **over))), ANSWERED)
                self.assertEqual((d["reason"], d["outcome"], d.get("action")), (reason, "act", "dequeue"), (kind, over))
        # The other side: read whole, the same actors are read.
        self.assertEqual(go(facts(**AGENT, reviews=[asked]), ANSWERED)["reason"], "awaiting_human")
        self.assertEqual(go(facts(**AGENT, threads=[person]), ANSWERED)["reason"], "awaiting_human")
        self.assertEqual(go(facts(**AGENT, label_events=[labelled("factory:hold")]), ANSWERED)["reason"], "human_hold")

    def test_the_approver_or_an_author_bot_read_as_another_kind_cannot_be_read(self):  # I-13, I-28
        # The machine user is the approver the configuration names, and nobody else; an agent's or a dependency update's
        # pull request was opened by an App. Facts that say otherwise contradict the configuration or the class.
        for cls, who, kinds in (("maintainer", MACHINE, ("human", "lens", "app")),
                                ("agent", AUTHOR_APP, ("human", "lens", "machine_user")),
                                ("dependency", AUTHOR_APP, ("human", "lens", "machine_user")),
                                ("maintainer", dict(MAINTAINER, kind="machine_user"), ("machine_user",))):
            f = dict(AGENT, **{"class": cls})
            for kind in kinds:
                posing = dict(who, kind=kind)
                cases = [({"reviews": [review(state="commented", **posing)]}, "review_unreadable"),
                         ({"threads": [thread(kind="human", name="don-petry", severity=None, resolved=True,
                                              resolved_by=posing)]}, "thread_unreadable"),
                         ({"label_events": [labelled("factory:admit", posing)]}, "label_unreadable")]
                for over, reason in cases:
                    d = go(facts(**dict(f, **over)), REVIEWED)
                    self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                     (None, reason, "defer", "needs_you"), (cls, posing, reason))
        # The other side: each read as the kind it is, nothing defers.
        for cls, who in (("maintainer", MACHINE), ("agent", AUTHOR_APP), ("dependency", AUTHOR_APP),
                         ("maintainer", MAINTAINER), ("maintainer", AUTHOR_APP)):
            for over in ({"reviews": [review(state="commented", **who)]},
                         {"label_events": [labelled("factory:admit", who)]}):
                d = go(facts(**dict(AGENT, **{"class": cls}, **over)), REVIEWED)
                self.assertEqual((d["state"], d["action"]), ("converged", "issue_approval"), (cls, who, over))

    def test_a_pull_request_whose_issue_a_person_held_or_closed_is_held_and_leaves_the_queue(self):  # decision 0232
        # Held or closed, its issue holds it and takes a queued one out; open, it stops nothing.
        for stands in ("held", "closed"):
            d = go(facts(**dict(OURS, issue_stands=stands)), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                             ("held", "issue_stopped", [stands], "hold", "needs_you"), stands)
            d = go(facts(queue=True, reviews=APPROVED, **dict(OURS, issue_stands=stands)), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("action")),
                             ("held", "issue_stopped", "act", "dequeue"), stands)
            # It admits nothing: no review of new content, no fix of an open Finding.
            self.assertNotIn("admit", go(facts(**dict(OURS, issue_stands=stands))))
            self.assertNotIn("admit", go(facts(threads=[thread()], **dict(OURS, issue_stands=stands)), REVIEWED))
        d = go(facts(queue=True, reviews=APPROVED, **OURS), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"))
        d = go(facts(reviews=APPROVED, **OURS), REVIEWED)
        self.assertEqual((d["state"], d["reason"]), ("converged", "approved"))
        # Not read, absent, null or any other word: deferred, nothing admitted, a queued one taken out.
        absent = facts(opened_for=7)
        del absent["issue_stands"]
        for unread in (absent, facts(opened_for=7, issue_stands=None), facts(opened_for=7, issue_stands="Held"),
                       facts(opened_for=7, issue_stands=""), facts(opened_for=7, issue_stands=True),
                       facts(opened_for=7, issue_stands=["open"]), facts(opened_for=7, issue_stands=0)):
            d = go(unread, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             (None, "issue_stands_unreadable", "defer", "needs_you"), unread.get("issue_stands", "absent"))
            self.assertNotIn("admit", go(dict(unread, threads=[thread()]), REVIEWED))
            self.assertNotIn("admit", go(unread))
            d = go(dict(unread, queue=True, reviews=APPROVED), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"], d.get("action")), ("issue_stands_unreadable", "act", "dequeue"))
        self.assertNotIn("issue_stands", absent)
        # On a pull request opened for no issue the fact is not read, so older facts read as they did.
        for other in ({}, {"issue_stands": "held"}, {"issue_stands": "closed"}, {"issue_stands": None},
                      {"opened_for": None, "issue_stands": "closed"}, {"opened_for": 0, "issue_stands": "held"},
                      {"opened_for": True, "issue_stands": "held"}, {"opened_for": "7", "issue_stands": "held"}):
            d = go(facts(reviews=APPROVED, **other), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), ("converged", "approved"), other)
        # A person's own Hold on the pull request, and hands-off, are read before its issue.
        d = go(facts(label_events=[labelled("factory:hold")], **dict(OURS, issue_stands="closed")), REVIEWED)
        self.assertEqual(d["reason"], "human_hold")
        d = go(facts(label_events=[labelled("factory:hold")], opened_for=7), REVIEWED)
        self.assertEqual(d["reason"], "human_hold")
        # Under a person's hands-off, a queued pull request stays queued.
        for stands in ("held", "closed", None):
            d = go(facts(label_events=[labelled("factory:hands-off")], **dict(OURS, issue_stands=stands)), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), ("held", "hands_off"), stands)
            d = go(facts(queue=True, reviews=APPROVED, label_events=[labelled("factory:hands-off")],
                         **dict(OURS, issue_stands=stands)), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"], d.get("action")), ("hands_off", "hold", None), stands)
        # A merged or closed pull request is ended, however its issue stands.
        for ended in ("merged", "closed"):
            self.assertEqual(go(facts(state=ended, **dict(OURS, issue_stands="held")), REVIEWED)["state"], ended)

    def test_a_hold_that_anyone_but_a_person_removed_still_binds(self):  # I-6, I-21, L-02
        # A Hold is a stop, so anyone may place one, and an App's binds as a person's does. Only a person ends it.
        for placed_by in (MAINTAINER, AUTHOR_APP):
            for who in NOT_PEOPLE:
                events = [labelled("factory:hold", placed_by), unlabelled("factory:hold", who)]
                d = go(facts(label_events=events), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 ("held", "human_hold", ["factory:hold"], "hold", "needs_you"), (placed_by, who))
                d = go(facts(queue=True, reviews=APPROVED, label_events=events), REVIEWED)
                self.assertEqual((d["reason"], d["outcome"], d.get("action")), ("human_hold", "act", "dequeue"), who)
            # The other side: a person with write access removes it, the Maintainer or another writer, and work resumes.
            for who in (MAINTAINER, COLLEAGUE):
                d = go(facts(label_events=[labelled("factory:hold", placed_by), unlabelled("factory:hold", who)]),
                       REVIEWED)
                self.assertEqual((d["state"], d["action"]), ("converged", "issue_approval"), (placed_by, who))
        # A Hold an App removed binds until a person ends it: placed again and removed by a person, it is gone.
        events = [labelled("factory:hold"), unlabelled("factory:hold", AUTHOR_APP), labelled("factory:hold", at=at(3)),
                  unlabelled("factory:hold", at=at(4))]
        self.assertEqual(go(facts(label_events=events), REVIEWED)["action"], "issue_approval")

    def test_hands_off_binds_only_when_a_person_placed_it(self):
        hands_off = "factory:hands-off"
        for who in (MAINTAINER, COLLEAGUE):
            for queue in (False, True):
                d = go(facts(queue=queue, reviews=APPROVED, label_events=[labelled(hands_off, who)]), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 ("held", "hands_off", [hands_off], "hold", "none"), (who, queue))
                self.assertNotIn("action", d)
        # Placed by anyone else it is read as a Hold: it stops, it is the Maintainer's to see, and it takes a queued
        # item out. An App adding hands-off can no longer freeze an item in the merge queue.
        for who in NOT_PEOPLE:
            d = go(facts(label_events=[labelled(hands_off, who)]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                             ("held", "human_hold", [hands_off], "hold", "needs_you"), who)
            d = go(facts(queue=True, reviews=APPROVED, label_events=[labelled(hands_off, who)]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("action")),
                             ("held", "human_hold", "act", "dequeue"), who)
            # A person's hands-off that anyone else removed still binds, as it was placed.
            d = go(facts(queue=True, reviews=APPROVED, label_events=[labelled(hands_off), unlabelled(hands_off, who)]),
                   REVIEWED)
            self.assertEqual((d["reason"], d["outcome"]), ("hands_off", "hold"), who)
            self.assertNotIn("action", d)
            # An App's that anyone else removed still binds as a Hold.
            d = go(facts(label_events=[labelled(hands_off, AUTHOR_APP), unlabelled(hands_off, who)]), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"]), ("human_hold", "hold"), who)
        # Who placed it last is who placed it: a person's, removed, then added again by an App, is a Hold.
        events = [labelled(hands_off), unlabelled(hands_off), labelled(hands_off, AUTHOR_APP, at=at(3))]
        self.assertEqual(go(facts(label_events=events), REVIEWED)["reason"], "human_hold")
        # The other side: a person removes it, whoever placed it, and the item is served.
        for placed_by in (MAINTAINER, AUTHOR_APP):
            d = go(facts(label_events=[labelled(hands_off, placed_by), unlabelled(hands_off, COLLEAGUE)]), REVIEWED)
            self.assertEqual((d["state"], d["action"]), ("converged", "issue_approval"), placed_by)

    def test_admit_admits_only_when_a_person_placed_it(self):  # I-25, I-36
        outside = {"class": "outside", "author": "stranger", "last_pusher": "stranger"}
        admit = "factory:admit"
        for who in NOT_PEOPLE:
            d = go(facts(**outside, label_events=[labelled(admit, who)]))
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "outside_not_admitted", "hold"), who)
            d = go(facts(**outside, queue=True, reviews=APPROVED, label_events=[labelled(admit, who)]), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"], d.get("action")), ("outside_not_admitted", "act", "dequeue"))
            # A person's admission that anyone else removed stands, as it was placed.
            d = go(facts(**outside, label_events=[labelled(admit), unlabelled(admit, who)]))
            self.assertEqual(d["admit"]["intent"], "review-change", who)
        # Who placed it last is who placed it: a person's, removed, then added again by an App, admits nothing.
        events = [labelled(admit), unlabelled(admit), labelled(admit, AUTHOR_APP, at=at(3))]
        self.assertEqual(go(facts(**outside, label_events=events))["reason"], "outside_not_admitted")
        # The other side: placed by a person with write access after the latest push, it admits; removed by a person,
        # it no longer does.
        for who in (MAINTAINER, COLLEAGUE):
            self.assertEqual(go(facts(**outside, label_events=[labelled(admit, who)]))["admit"]["intent"],
                             "review-change", who)
            d = go(facts(**outside, label_events=[labelled(admit), unlabelled(admit, who)]))
            self.assertEqual(d["reason"], "outside_not_admitted", who)

    def test_label_events_are_read_in_the_order_they_happened(self):
        # The port lists them as the timeline does, and the Kernel reads them by their time, in either order.
        added, removed = labelled("factory:hold", at=at(3)), unlabelled("factory:hold", at=at(4))
        for events in ([added, removed], [removed, added]):
            self.assertEqual(go(facts(label_events=events), REVIEWED)["action"], "issue_approval")
        added, removed = labelled("factory:hold", at=at(4)), unlabelled("factory:hold", at=at(3))
        for events in ([added, removed], [removed, added]):
            self.assertEqual(go(facts(label_events=events), REVIEWED)["reason"], "human_hold")

    def test_in_the_same_second_each_label_fails_closed(self):  # I-6, I-13, I-25
        # Which came first cannot be told, so each label is read the way that stops work, as a request for changes
        # stands beside an approval in the same second. A Hold stands. An admission does not. Hands-off is read as a
        # Hold, since either reading of it fails open somewhere: standing, it would leave a queued item to merge; ended,
        # it would let the Factory act on an item a person marked.
        outside = {"class": "outside", "author": "stranger", "last_pusher": "stranger", "last_push_at": at(0)}
        for order in ((0, 1), (1, 0)):
            def tie(label):
                pair = [labelled(label, at=at(3)), unlabelled(label, at=at(3))]
                return [pair[i] for i in order]
            d = go(facts(label_events=tie("factory:hold")), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"]), ("held", "human_hold", ["factory:hold"]), order)
            d = go(facts(**outside, label_events=tie("factory:admit")))
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "outside_not_admitted", "hold"), order)
            d = go(facts(label_events=tie("factory:hands-off")), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["attention"]),
                             ("held", "human_hold", ["factory:hands-off"], "needs_you"), order)
            d = go(facts(queue=True, reviews=APPROVED, checks=with_check(0, "failure"),
                         label_events=tie("factory:hands-off")), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"], d.get("action")), ("human_hold", "act", "dequeue"), order)
        # An admission an App removed in the same second still stands: an App's removal ends nothing.
        d = go(facts(**outside, label_events=[unlabelled("factory:admit", AUTHOR_APP, at=at(3)),
                                              labelled("factory:admit", at=at(3))]))
        self.assertEqual(d["admit"]["intent"], "review-change")
        # The other side: a second apart, the later event decides.
        later_ = "2026-10-11T12:03:01Z"
        events = [labelled("factory:hold", at=at(3)), unlabelled("factory:hold", at=later_)]
        self.assertEqual(go(facts(label_events=events), REVIEWED)["action"], "issue_approval")
        events = [unlabelled("factory:admit", at=at(3)), labelled("factory:admit", at=later_)]
        self.assertEqual(go(facts(**outside, label_events=events))["admit"]["intent"], "review-change")
        events = [unlabelled("factory:hands-off", at=at(3)), labelled("factory:hands-off", at=later_)]
        d = go(facts(queue=True, reviews=APPROVED, checks=with_check(0, "failure"), label_events=events), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"]), ("hands_off", "hold"))
        self.assertNotIn("action", d)

    def test_only_a_persons_removal_in_the_same_second_is_a_tie(self):  # L-17, I-6
        # A removal by anyone but a person ends nothing, so in the same second it changes nothing either: a person's
        # hands-off stays theirs, a Hold stands, and an admission stands.
        outside = {"class": "outside", "author": "stranger", "last_pusher": "stranger", "last_push_at": at(0)}
        for who in NOT_PEOPLE:
            for order in ((0, 1), (1, 0)):
                def tie(label):
                    pair = [labelled(label, MAINTAINER, at=at(3)), unlabelled(label, who, at=at(3))]
                    return [pair[i] for i in order]
                d = go(facts(queue=True, reviews=[review()], label_events=tie("factory:hands-off")), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "hands_off", "hold"), (who, order))
                self.assertNotIn("action", d)
                d = go(facts(label_events=tie("factory:hold")), REVIEWED)
                self.assertEqual(d["reason"], "human_hold", (who, order))
                self.assertEqual(go(facts(**outside, label_events=tie("factory:admit")))["admit"]["intent"],
                                 "review-change", (who, order))
        # The other side: a person's removal in the same second is a tie, and hands-off is read as a Hold.
        events = [labelled("factory:hands-off", at=at(3)), unlabelled("factory:hands-off", COLLEAGUE, at=at(3))]
        self.assertEqual(go(facts(label_events=events), REVIEWED)["reason"], "human_hold")

    def test_hands_off_ties_only_with_its_own_removal_in_that_second(self):  # I-6
        # Another label removed in the same second, or hands-off removed at another time, is no tie.
        events = [labelled("factory:hold"), unlabelled("factory:hold", at=at(3)), labelled("factory:hands-off", at=at(3))]
        d = go(facts(queue=True, reviews=APPROVED, label_events=events), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"], d["outcome"]), ("hands_off", ["factory:hands-off"], "hold"))
        self.assertNotIn("action", d)
        events = [labelled("factory:hands-off"), unlabelled("factory:hands-off"), labelled("factory:hands-off", at=at(3))]
        d = go(facts(queue=True, reviews=APPROVED, label_events=events), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"]), ("hands_off", "hold"))
        self.assertNotIn("action", d)

    def test_a_resolver_with_the_openers_name_who_is_not_a_person_closes_nothing(self):  # L-17, L-57
        # A thread is closed by who resolved it, as the kind and access say, never by the name alone.
        for who in ({"kind": "app", "name": "don-petry", "can_write": True},
                    {"kind": "human", "name": "don-petry", "can_write": False},
                    {"kind": "lens", "name": "don-petry", "can_write": True}):
            th = thread(kind="human", name="don-petry", severity=None, resolved=True, resolved_by=who)
            self.assertEqual(go(facts(threads=[th]), REVIEWED)["reason"], "human_finding", who)
        for who in ({"kind": "app", "name": "pr-review", "can_write": True},
                    {"kind": "human", "name": "pr-review", "can_write": False}):
            th = thread(resolved=True, resolved_by=who)
            self.assertEqual(go(facts(threads=[th]), REVIEWED)["reason"], "findings_open", who)
        # The other side: the opener itself, read as what it is, closes it.
        for th in (thread(kind="human", name="don-petry", severity=None, resolved=True), thread(resolved=True)):
            self.assertEqual(go(facts(threads=[th]), REVIEWED)["action"], "issue_approval")

    def test_what_a_person_placed_is_not_replaced_by_anyone_else_placing_it(self):  # L-17, I-36
        # An App that takes a person's label off and puts it back has not placed it: it stands as the person placed it.
        outside = {"class": "outside", "author": "stranger", "last_pusher": "stranger"}
        for who in NOT_PEOPLE:
            again = [unlabelled("factory:hands-off", who), labelled("factory:hands-off", who, at=at(3))]
            d = go(facts(queue=True, reviews=APPROVED, label_events=[labelled("factory:hands-off")] + again), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"]), ("hands_off", "hold"), who)
            self.assertNotIn("action", d)
            again = [unlabelled("factory:admit", who), labelled("factory:admit", who, at=at(3))]
            d = go(facts(**outside, label_events=[labelled("factory:admit")] + again))
            self.assertEqual(d["admit"]["intent"], "review-change", who)
            # Nor does it renew an admission the author's push has lapsed.
            d = go(facts(**outside, last_push_at=at(2), label_events=[labelled("factory:admit")] + again))
            self.assertEqual(d["reason"], "outside_not_admitted", who)
        # The other side: a person who places it again places it anew, and after a person's removal anyone's counts.
        d = go(facts(**outside, last_push_at=at(2), label_events=[labelled("factory:admit"),
                                                                  labelled("factory:admit", COLLEAGUE, at=at(3))]))
        self.assertEqual(d["admit"]["intent"], "review-change")
        events = [labelled("factory:hands-off"), unlabelled("factory:hands-off"),
                  labelled("factory:hands-off", AUTHOR_APP, at=at(3))]
        self.assertEqual(go(facts(label_events=events), REVIEWED)["reason"], "human_hold")

    def test_hands_off_is_not_read_from_a_timeline_read_short(self):  # I-13, I-20
        # GitHub pages the timeline oldest first, so a read cut short can drop a person's later removal. Hands-off read
        # from it would leave a queued item in the queue, to merge over whatever else the read missed.
        for who in (MAINTAINER, COLLEAGUE):
            f = facts(queue=True, reviews=APPROVED, label_events=[labelled("factory:hands-off", who)])
            f["complete"]["timeline"] = False
            d = go(f, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("action")),
                             (None, "facts_incomplete", "act", "dequeue"), who)
        # Nor from a timeline the port cut at its bound, or says it cut in a form that is no truth value, whatever
        # `complete.timeline` claims (decision 1149; Muse).
        for bounded, reason in ((True, "timeline_bounded"), (None, "facts_incomplete"), ("true", "facts_incomplete"),
                                (0, "facts_incomplete")):
            f = facts(queue=True, reviews=APPROVED, label_events=[labelled("factory:hands-off")], timeline_bounded=bounded)
            d = go(f, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("action")),
                             (None, reason, "act", "dequeue"), bounded)
        # A malformed flag beside reviews read short, the timeline whole, is the deferral the Decision gives, before
        # hands-off or anything else can act (the Solution Architect, 2026-11-25; Astra).
        for bounded in (None, "true", 0, 1):
            f = facts(reviews=APPROVED, label_events=[labelled("factory:hands-off")], timeline_bounded=bounded)
            f["complete"]["reviews"] = False
            d = go(f, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                             (None, "facts_incomplete", ["reviews"], "defer", "none"), bounded)
            self.assertNotIn("action", d)
        # The other side: read in full, a person's hands-off leaves it where it is, whatever else was read short.
        f = facts(queue=True, reviews=APPROVED, label_events=[labelled("factory:hands-off")])
        f["complete"]["threads"] = False
        d = go(f, REVIEWED)
        self.assertEqual((d["reason"], d["outcome"]), ("facts_incomplete", "defer"))
        self.assertNotIn("action", d)
        # Nor is the flag absent, as in facts read before it, any cut: hands-off is read, and nothing dequeues (security).
        f = facts(queue=True, reviews=APPROVED, label_events=[labelled("factory:hands-off")])
        del f["timeline_bounded"]
        d = go(f, REVIEWED)
        self.assertEqual((d["reason"], d["outcome"]), ("hands_off", "hold"))
        self.assertNotIn("action", d)

    def test_a_person_whose_login_is_a_bots_is_unreadable(self):  # I-13, L-57
        # GitHub gives no person a login with a bracket, so a human that ends in [bot] was misread. A name's spelling
        # only ever refuses an actor: it never makes one a person, nor anything else.
        posing = {"kind": "human", "name": "some-app[bot]", "can_write": True}
        cases = [({"reviews": [review(state="commented", **posing)]}, "review_unreadable"),
                 ({"threads": [thread(kind="human", name="don-petry", severity=None, resolved=True,
                                      resolved_by=posing)]}, "thread_unreadable"),
                 ({"label_events": [labelled("factory:hold"), unlabelled("factory:hold", posing)]}, "label_unreadable")]
        for over, reason in cases:
            d = go(facts(**over), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             (None, reason, "defer", "needs_you"), reason)
        # The other side: an App of that name, read as one, is read.
        app = dict(posing, kind="app")
        self.assertEqual(go(facts(reviews=[review(state="commented", **app)]), REVIEWED)["action"], "issue_approval")

    def test_a_label_event_that_cannot_be_read_defers(self):  # I-13
        # Who added or removed a control label, what was done and when decide whether it binds. A fact read from outside
        # is never given a default.
        broken = []
        for label in ("factory:hold", "factory:hands-off", "factory:admit"):
            for ev in (labelled(label), unlabelled(label)):
                broken += [dict(ev, by=None), dict(ev, by="don-petry"), dict(ev, by=dict(MAINTAINER, can_write=None)),
                           dict(ev, by=dict(MAINTAINER, can_write="true")), dict(ev, by=dict(MAINTAINER, name="")),
                           dict(ev, at=None), dict(ev, at="2026-10-11 12:01:00Z"), dict(ev, at="2026-02-30T12:01:00Z"),
                           dict(ev, action=None), dict(ev, action="added"), dict(ev, action="LABELED")]
                for field in ("by", "at", "action"):
                    broken.append({k: v for k, v in ev.items() if k != field})
        broken += [dict(labelled("factory:hold"), label=None), {"action": "labeled", "by": dict(MAINTAINER), "at": at(1)},
                   "factory:hold"]
        outside = {"class": "outside", "author": "stranger", "last_pusher": "stranger"}
        for ev in broken:
            for over in ({}, outside):
                for runs in ((), REVIEWED):
                    d = go(facts(**over, label_events=[labelled("factory:admit"), ev]), runs)
                    self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                     (None, "label_unreadable", "defer", "needs_you"), ev)
                    self.assertNotIn("admit", d)
            # It is read before a Hold, and before hands-off: on a queued item it is a stop.
            for placed in ("factory:hold", "factory:hands-off"):
                d = go(facts(queue=True, reviews=APPROVED, label_events=[labelled(placed), ev]), REVIEWED)
                self.assertEqual((d["reason"], d["outcome"], d.get("action")), ("label_unreadable", "act", "dequeue"), ev)
            # It is read after what needs no label.
            for over, reason in (({"state": "merged"}, "merged"), ({"is_draft": True}, "draft"),
                                 ({"targets_protected": False}, "base_not_protected")):
                self.assertEqual(go(facts(**over, label_events=[ev]), REVIEWED)["reason"], reason, (over, ev))
        # The other side: an event of a label the Factory does not read is not read, whoever made it.
        other = {"label": "bug", "action": "labeled", "by": dict(MAINTAINER, kind="bot"), "at": "yesterday"}
        self.assertEqual(go(facts(label_events=[other]), REVIEWED)["action"], "issue_approval")

    def test_a_persons_thread_resolved_by_anyone_but_that_person_stays_open(self):  # L-17
        for who in NOT_PEOPLE + (COLLEAGUE,):
            th = thread(kind="human", name="don-petry", severity=None, resolved=True, resolved_by=who)
            d = go(facts(threads=[th]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "human_finding", ["T1"]), who)
            d = go(facts(threads=[th]), ANSWERED)
            self.assertEqual((d["reason"], d["outcome"], d["attention"]), ("awaiting_human", "nothing", "needs_you"), who)
            d = go(facts(queue=True, reviews=APPROVED, threads=[th]), REVIEWED)
            self.assertEqual((d["reason"], d["evidence"], d.get("action")), ("gate_open", ["T1"], "dequeue"), who)
        # The other side: resolved by that person, it is closed.
        th = thread(kind="human", name="don-petry", severity=None, resolved=True)
        self.assertEqual(go(facts(threads=[th]), REVIEWED)["action"], "issue_approval")
        self.assertEqual(go(facts(queue=True, reviews=APPROVED, threads=[th]), REVIEWED)["reason"], "in_merge_queue")

    def test_a_lens_thread_resolved_by_anyone_but_a_writer_or_the_queue_on_its_ruling_stays_open(self):  # issue 389
        # The Lens judges, and resolving its thread is the Kernel's act, which the queue App carries out: no Role closes
        # a Finding by resolving it, the author agent among them, and nor does the Lens's own App. The queue App closes
        # it only on the Lens's accepted ruling: none, or a rejected one, leaves it open.
        another_lens = dict(REVIEWER_APP, name="security-review")
        for who, ruling in ((AUTHOR_APP, "accepted"), (ADVISORY, "accepted"), (another_lens, "accepted"),
                            (MACHINE, "accepted"), (STRANGER, "accepted"), (REVIEWER_APP, "accepted"),
                            (REVIEWER_APP, None), (QUEUE_APP, None), (QUEUE_APP, "rejected")):
            for category in ("functional", "security"):
                th = thread(category=category, resolved=True, resolved_by=who, ruling=ruling)
                d = go(facts(threads=[th]), REVIEWED)
                # A security thread the queue App resolved is a person's to resolve again (issue 2078).
                reason = "security_thread_needs_person" if (who, category) == (QUEUE_APP, "security") else "findings_open"
                self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", reason, ["T1"]),
                                 (who, ruling))
                d = go(facts(queue=True, reviews=APPROVED, threads=[th]), REVIEWED)
                self.assertEqual((d["reason"], d.get("action")), ("gate_open", "dequeue"), (who, ruling))
            # Still open, it is read: a category or severity it cannot be read is unreadable.
            th = thread(severity=None, category=None, resolved=True, resolved_by=who, ruling=ruling)
            self.assertEqual(go(facts(threads=[th]), REVIEWED)["reason"], "thread_unreadable", (who, ruling))
        # The other side: the queue App on the accepted ruling, or a person with write access whatever the ruling,
        # closes it.
        for who, ruling in ((QUEUE_APP, "accepted"), (MAINTAINER, None), (COLLEAGUE, "rejected")):
            th = thread(resolved=True, resolved_by=who, ruling=ruling)
            self.assertEqual(go(facts(threads=[th]), REVIEWED)["action"], "issue_approval", (who, ruling))
        # A person's resolution closes a thread whatever it says; the queue App's turns on its category (issue 1972).
        for who, ruling in ((MAINTAINER, None), (COLLEAGUE, "rejected")):
            th = thread(severity=None, category=None, resolved=True, resolved_by=who, ruling=ruling)
            self.assertEqual(go(facts(threads=[th]), REVIEWED)["action"], "issue_approval", (who, ruling))

    def test_a_security_findings_thread_the_queue_app_resolved_stays_open(self):  # issue 1972
        # No security Finding's thread is the Kernel's to resolve (decision 1954), so the queue App's resolution of one
        # closes nothing, whatever ruling the facts carry; a person's still closes it. Before, an accepted ruling closed it.
        for ruling, severity in (("accepted", "blocking"), ("accepted", "major"), ("accepted", "minor"), ("accepted", "info"),
                                 (None, "minor"), ("rejected", "minor")):
            th = thread(category="security", severity=severity, resolved=True, resolved_by=QUEUE_APP, ruling=ruling)
            d = go(facts(reviews=APPROVED, threads=[th]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "security_thread_needs_person", ["T1"]), th)
            d = go(facts(queue=True, reviews=APPROVED, threads=[th]), REVIEWED)
            self.assertEqual((d["reason"], d.get("action")), ("gate_open", "dequeue"), th)
        # Still open, its severity is read too, null or missing.
        th = thread(category="security", severity=None, resolved=True, resolved_by=QUEUE_APP, ruling="accepted")
        for th in (th, {k: v for k, v in th.items() if k != "severity"}):
            for queue in (False, True):
                d = go(facts(queue=queue, reviews=APPROVED, threads=[th]), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d.get("action")),
                                 (None, "thread_unreadable", ["T1"], "dequeue" if queue else None), th)
        # Whether the queue App's resolution closes a thread turns on its category, so one it cannot read defers.
        for category in ("Security", " security", "SECURITY", None, 1, "bogus"):
            th = thread(category=category, resolved=True, resolved_by=QUEUE_APP, ruling="accepted")
            d = go(facts(reviews=APPROVED, threads=[th]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"]), (None, "thread_unreadable", ["T1"]), category)
        th = thread(resolved=True, resolved_by=QUEUE_APP, ruling="accepted")
        d = go(facts(reviews=APPROVED, threads=[{k: v for k, v in th.items() if k != "category"}]), REVIEWED)
        self.assertEqual(d["reason"], "thread_unreadable")
        # So does one its category or severity leaves unread, approved, queued or neither.
        for th in (dict(th, category=None, severity=None), dict(th, category="functional", severity=None, ruling="rejected")):
            for given, action in (({}, None), ({"reviews": APPROVED}, None), ({"queue": True, "reviews": APPROVED}, "dequeue")):
                d = go(facts(threads=[th], **given), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d.get("action")), (None, "thread_unreadable", action), th)
        # An advisory Lens's thread gates nothing, so its category is not read.
        th = thread(kind="lens", name="coderabbit", category=None, severity=None, resolved=True, resolved_by=QUEUE_APP)
        self.assertEqual(go(facts(reviews=APPROVED, threads=[th]), REVIEWED)["action"], "enqueue")
        # The other side: another category's thread the queue App resolved on its accepted ruling, or a security one a
        # person resolved, is closed.
        for th in (thread(category="functional", resolved=True, resolved_by=QUEUE_APP, ruling="accepted"),
                   thread(category="security", resolved=True, resolved_by=MAINTAINER, ruling=None),
                   thread(category="security", resolved=True, resolved_by=MAINTAINER, ruling="accepted"),
                   thread(category="security", resolved=True, resolved_by=COLLEAGUE, ruling="rejected")):
            d = go(facts(reviews=APPROVED, threads=[th]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d.get("action")), ("converged", "approved", "enqueue"), th)

    def test_a_security_thread_the_queue_app_resolved_waits_on_a_person_who_resolves_it_again(self):  # issue 2078
        # No Role can close it, so it is no Role's turn: once no other gate is, a person is told to resolve it again.
        table = json.loads((ROOT / "config" / "feed.json").read_text())
        stuck = [thread(tid=tid, category="security", resolved=True, resolved_by=QUEUE_APP, ruling="accepted")
                 for tid in ("T3", "T2")]
        fixed = REVIEWED + [run(role="dev-lead", intent="fix-findings", at="2026-10-11T12:20:00Z", name="r2")]
        ruled = fixed + [run(intent="adjudicate-findings", at="2026-10-11T12:25:00Z", name="r3")]
        for runs in (REVIEWED, fixed, ruled):
            for threads in (stuck[:1], stuck):
                d = go(facts(**OURS, threads=threads), runs)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 ("addressing", "security_thread_needs_person", sorted(th["id"] for th in threads),
                                  "nothing", "needs_you"), (runs, threads))
                self.assertEqual(feed.next_actor(d, table), "maintainer")
                self.assertEqual(feed.asked(d, table)["choices"], ["resolve_thread", "close"])
        d = go(facts(**OURS, queue=True, reviews=APPROVED, threads=stuck), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"], d.get("action")), ("gate_open", ["T3", "T2"], "dequeue"))
        # Beside it, the author's turn or the owner's is told first, alone, and a person's answered thread is named with it.
        lens = thread(tid="T1")
        for runs, reason in ((REVIEWED, "findings_open"), (fixed, "adjudication_needs_person")):
            d = go(facts(**OURS, threads=stuck + [lens]), runs)
            self.assertEqual((d["reason"], d["evidence"]), (reason, ["T1"]))
        person = thread(tid="T1", kind="human", name="don-petry", severity=None)
        d = go(facts(**OURS, threads=stuck + [dict(person, id="T4"), person]), fixed)
        self.assertEqual((d["reason"], d["evidence"]), ("security_thread_needs_person", ["T2", "T3", "T1", "T4"]))
        # A person's request for changes is that person's own, even under a login that is a stuck thread's id.
        asked = [review("changes_requested", kind="human", name="T3")]
        d = go(facts(**OURS, reviews=asked, threads=stuck[:1]), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("human_finding", ["T3"]))
        # A Lens that is not required gates nothing, so its thread is no person's wait either.
        advisory = dict(stuck[0], opened_by=dict(ADVISORY))
        d = go(facts(**OURS, threads=[advisory, person]), fixed)
        self.assertEqual((d["reason"], d["evidence"]), ("awaiting_human", ["T1"]))
        # The other side: unresolved, or resolved by the queue App on another category, it is the author's as before.
        for th in (thread(category="security"), thread(category="security", resolved=True, resolved_by=REVIEWER_APP),
                   thread(resolved=True, resolved_by=QUEUE_APP, ruling="rejected")):
            d = go(facts(**OURS, threads=[th]), REVIEWED)
            self.assertEqual((d["reason"], d["admit"]["intent"]), ("findings_open", "fix-findings"), th)
        # A person's thread the queue App resolved is that person's, whatever its category.
        for category in ("security", "human"):
            human = dict(stuck[0], opened_by=dict(MAINTAINER), category=category)
            d = go(facts(**OURS, threads=[human]), REVIEWED)
            self.assertEqual((d["reason"], d["evidence"]), ("human_finding", ["T3"]), category)
            self.assertEqual(go(facts(**OURS, threads=[human]), fixed)["reason"], "awaiting_human", category)

    def test_a_thread_whose_ruling_cannot_be_read_defers(self):  # issue 389
        # A ruling decides whether the queue App's resolution closes a Lens's thread, so one missing, or a word the
        # Kernel does not know, could hide a gate: nothing converges on it. One that is null is read, and closes nothing.
        resolved = thread(resolved=True)
        for th in ({k: v for k, v in resolved.items() if k != "ruling"}, dict(resolved, ruling="approved"),
                   dict(resolved, ruling=True), dict(thread(kind="human", name="don-petry", severity=None),
                                                     ruling="yes")):
            for queue in (False, True):
                d = go(facts(queue=queue, reviews=APPROVED, threads=[th]), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"]), (None, "thread_unreadable", ["T1"]), th)
        self.assertEqual(go(facts(threads=[dict(resolved, ruling=None)]), REVIEWED)["reason"], "findings_open")

    def test_a_thread_whose_rulings_time_cannot_be_read_defers(self):  # issue 2756
        # The time decides whose turn it is, so one that is no moment admits nothing. None, or no field, says no time.
        for at in ("yesterday", "", "2026-02-30T00:00:00Z", 12345, False, []):
            d = go(facts(**OURS, threads=[thread(ruling="rejected", ruled_at=at)]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"]), (None, "thread_unreadable", ["T1"]), at)
        undated = thread(ruling="rejected")
        for th in (undated, {k: v for k, v in undated.items() if k != "ruled_at"}):
            self.assertEqual(go(facts(**OURS, threads=[th]), REVIEWED)["reason"], "findings_open")

    def test_two_threads_with_one_id_defer_as_unreadable(self):  # issue 2150
        # A gate is matched to its thread by id, so a second thread of that id could hide it: neither is read.
        stuck = thread(tid="T3", category="security", resolved=True, resolved_by=QUEUE_APP, ruling="accepted")
        for threads in ([stuck, thread(tid="T3")], [thread(tid="T3"), thread(tid="T3", severity="minor")],
                        [thread(tid="T3"), thread(tid="T2"), thread(tid="T3", resolved=True)], [thread(tid="T3")] * 3):
            for queue in (False, True):
                d = go(facts(queue=queue, reviews=APPROVED, threads=threads), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d.get("action")),
                                 (None, "thread_unreadable", ["T3"], "dequeue" if queue else None), threads)
        # Each id is named once, in the order its first thread comes.
        unread = dict(thread(tid="T1"), ruling="approved")
        for threads in ([thread(tid="T3"), unread, thread(tid="T3"), dict(unread)],
                        [thread(tid="T3"), unread, dict(unread), thread(tid="T3")]):
            d = go(facts(threads=threads), REVIEWED)
            self.assertEqual((d["reason"], d["evidence"]), ("thread_unreadable", ["T3", "T1"]), threads)
        # A thread whose id is no string, or that has none, or that is no object, defers too, and is named by none.
        nameless = {k: v for k, v in thread(tid="T2").items() if k != "id"}
        for threads in ([dict(thread(), id=7)], [dict(thread(), id=None), thread(tid="T3"), thread(tid="T3")],
                        [dict(thread(), id={"a": 1}), dict(thread(), id={"a": 1})],
                        [dict(thread(), id=["T3"]), thread(tid="T3")],
                        [nameless], [thread(tid="T3"), nameless], [None], ["T3", thread(tid="T3")]):
            for queue in (False, True):
                d = go(facts(queue=queue, reviews=APPROVED, threads=threads), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d.get("action")),
                                 (None, "thread_unreadable", [], "dequeue" if queue else None), threads)
        # The other side: threads of different ids are read, each its own gate.
        d = go(facts(reviews=APPROVED, threads=[thread(tid="T3"), thread(tid="T2")]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "findings_open", ["T3", "T2"]))

    def test_a_thread_its_lens_accepted_is_resolved_by_the_kernels_act(self):  # issue 389
        # The Lens judges; the Kernel resolves, as an act the queue App carries out, every Lens thread whose Lens accepted
        # it that GitHub shows open, before the author is sent back. The act names the threads.
        minor = thread(tid="T2", severity="minor", ruling="accepted")
        for threads, due in (([thread(ruling="accepted")], ["T1"]), ([thread(ruling="accepted"), minor], ["T1", "T2"]),
                             ([minor], ["T2"]), ([thread(ruling="accepted", kind="lens", name="coderabbit")], ["T1"])):
            d = go(facts(threads=threads), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                             ("adjudicating", "resolve_due", due, "act", "resolve_thread"), threads)
        # The other side: a ruling of none or rejected is no act, nor is a person's thread, nor one GitHub shows resolved,
        # by anyone; nor is anything while a Run is seen to wait.
        for th, reason in ((thread(ruling=None), "findings_open"), (thread(ruling="rejected"), "findings_open"),
                           (thread(kind="human", name="don-petry", severity=None, ruling="accepted"), "human_finding"),
                           # A stranger's thread gates nothing, and is no Lens's to rule on, whatever it says.
                           (thread(kind="human", name="stranger", can_write=False, severity=None, ruling="accepted"),
                            "approval_due"),
                           (thread(resolved=True, resolved_by=AUTHOR_APP, ruling="accepted"), "findings_open")):
            d = go(facts(threads=[th]), REVIEWED)
            self.assertEqual(d["reason"], reason, th)
            self.assertNotEqual(d.get("action"), "resolve_thread", th)
        d = go(facts(threads=[thread(ruling="accepted")]), [run(), run(status="in_progress", name="r9")])
        self.assertEqual((d["reason"], d["outcome"]), ("resolve_due", "nothing"))
        # A person's gate comes first: their open thread, or their request for changes, holds the merge whatever the
        # Lens's threads do, and is never hidden behind the act.
        person = thread(tid="T9", kind="human", name="don-petry", severity=None)
        d = go(facts(threads=[thread(ruling="accepted"), person]), REVIEWED)
        self.assertEqual((d["reason"], "T9" in d["evidence"]), ("human_finding", True))
        asked = review("changes_requested", kind="human", name="a-colleague")
        d = go(facts(threads=[thread(ruling="accepted")], reviews=[asked]), REVIEWED)
        self.assertNotEqual(d["reason"], "resolve_due")
        # The act is no Run: the Run ceiling, spent, holds no resolution while a Run waits, as it holds no enqueue.
        spent = [run()] + [run(conclusion="failure", outcome="capacity", at=at(10 + i), name="e%d" % i)
                           for i in range(LIMITS["max_runs_per_item"] - 1)]
        d = go(facts(threads=[thread(ruling="accepted")]), spent + [run(status="in_progress", at=at(40), name="w")])
        self.assertEqual((d["reason"], d["outcome"]), ("resolve_due", "nothing"))
        self.assertEqual(go(facts(**OURS, threads=[thread(ruling=None)]),
                            spent + [run(status="in_progress", at=at(40), name="w")])["reason"], "run_ceiling")
        # A queued item with a gating thread open, accepted or not, leaves the queue before anything else: the queue
        # checks threads only as an item enters it, and merged canary PR 70 with a thread opened after (window 3). One
        # whose accepted thread gates nothing stays queued.
        for th in (thread(ruling="accepted"), thread(ruling=None)):
            d = go(facts(queue=True, reviews=APPROVED, threads=[th]), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"], d.get("action")), ("gate_open", "act", "dequeue"), th)
        d = go(facts(queue=True, reviews=APPROVED, threads=[minor]), REVIEWED)
        self.assertEqual((d["state"], d["outcome"]), ("queued", "nothing"))

    def test_with_two_model_lenses_the_one_awaited_is_the_one_admitted(self):  # issue 855
        # With two model Lenses required, the review admitted is the one the evidence names: once the first has reviewed
        # this content, the second, never the first again, which would run the item to its Run ceiling.
        cfg = config(required_lenses=dict(CONFIG["required_lenses"], model=["pr-review", "pr-review-second"]))
        d = go(facts(), [], cfg=cfg)
        self.assertEqual((d["reason"], d["evidence"][:1], d["admit"]["role"]), ("awaiting_review", ["pr-review"], "pr-review"))
        d = go(facts(), REVIEWED, cfg=cfg)
        self.assertEqual((d["state"], d["reason"], d["evidence"][:1], d["outcome"], d["admit"]["role"], d["admit"]["intent"]),
                         ("verifying", "awaiting_review", ["pr-review-second"], "admit", "pr-review-second", "review-change"))

    def test_a_lens_review_past_retention_is_asked_for_again(self):  # issue 346, decision 0069
        # A Lens Run whose applied/1 is past the artifact retention recorded what can no longer be read, so its threads
        # cannot be joined to their Findings. Its Lens's review of the current content is asked for again, after it,
        # and the expired record is never read as a whole one.
        old = run(name="r_0OLD01", at=at(10))
        expired = facts(expired_reviews=["r_0OLD01"])
        d = go(expired, [old])
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["admit"]["intent"]),
                         ("verifying", "awaiting_review", ["pr-review"], "admit", "review-change"))
        # A review of the current content that succeeded after it answers it; with no record expired, the expired
        # Run's own review stands as before.
        fresh = run(name="r_0NEW01", at=at(20))
        self.assertEqual(go(expired, [old, fresh])["action"], "issue_approval")
        self.assertEqual(go(facts(), [old])["action"], "issue_approval")
        # Of two Runs past retention, the later is the one a fresh review must follow.
        later_gone = run(name="r_0OLD02", at=at(30))
        d = go(facts(expired_reviews=["r_0OLD01", "r_0OLD02"]), [old, fresh, later_gone])
        self.assertEqual((d["reason"], d["outcome"]), ("awaiting_review", "admit"))
        # While a thread of the expired Run is open, its category can no longer be joined, and it asks its Lens's review
        # all the same (issue 420): decision 0096's limit, which deferred on it, is gone.
        open_old = thread(category=None, severity=None)
        d = go(dict(expired, threads=[open_old]), [old])
        self.assertEqual((d["reason"], d["outcome"]), ("awaiting_review", "admit"))
        # Another Lens's Run past retention asks that Lens's review again, never this one's.
        other = run(name="r_0OTH01", role="security-review", at=at(15))
        self.assertEqual(go(facts(expired_reviews=["r_0OTH01"]), [old, other])["action"], "issue_approval")
        # The other side: a later review that failed, or of other content, or one that started before the expired Run,
        # answers nothing; nor does another Lens's.
        for later in (dict(fresh, conclusion="failure", outcome="environment"), dict(fresh, content_id="sha256:bbbb"),
                      dict(fresh, started_at=at(5)), dict(fresh, role="security-review"),
                      dict(fresh, intent="adjudicate-findings")):
            d = go(expired, [old, later])
            self.assertEqual((d["reason"], d["outcome"]), ("awaiting_review", "admit"), later)
        # A review of the current content still running answers nothing yet: the item waits on it.
        d = go(expired, [old, dict(fresh, status="in_progress", conclusion=None)])
        self.assertEqual((d["reason"], d["outcome"]), ("awaiting_review", "nothing"))
        # A Run named as past retention that is no Run of this item contradicts the records: nothing is read from it,
        # a Run of another pull request among them.
        elsewhere = dict(fresh, run="r_0ELSE1", item=dict(fresh["item"], number=fresh["item"]["number"] + 1))
        for named in (["r_0GONE1"], ["r_0OLD01", "r_0GONE1"], [""], ["r_0ELSE1"]):
            d = go(facts(expired_reviews=named), [old, fresh, elsewhere])
            self.assertEqual((d["state"], d["reason"]), (None, "run_unreadable"), named)
        # Nor is a fix Run admitted past it: a conflict and a Lens's failure each admit one, so it is read before them.
        for odd in ({"mergeable": False}, {"checks": with_check(0, "failure")}):
            d = go(facts(expired_reviews=["r_0GONE1"], **odd), [old, fresh])
            self.assertEqual((d["state"], d["reason"], d["outcome"]), (None, "run_unreadable", "defer"), odd)
        # A review of another pull request answers nothing of this one's.
        d = go(expired, [old, dict(elsewhere, run="r_0ELSE2")])
        self.assertEqual((d["reason"], d["outcome"]), ("awaiting_review", "admit"))
        # A fact that cannot be read is no list of runs: nothing converges on it.
        for odd in (None, "r_0OLD01", [7], [None]):
            d = go(dict(expired, expired_reviews=odd), [old, fresh])
            self.assertEqual((d["state"], d["reason"], d["evidence"]), (None, "facts_incomplete", ["expired_reviews"]),
                             odd)
        missing = {k: v for k, v in expired.items() if k != "expired_reviews"}
        self.assertEqual(go(missing, [old, fresh])["reason"], "facts_incomplete")

    def test_an_expired_runs_open_thread_asks_its_review_and_is_resolved_after_it(self):  # issue 420
        # A required Lens's open thread whose Run's record is past retention has no category or severity to join. It
        # gates, as a security Finding would, and asks its Lens's review of the current content again. Once that review
        # has succeeded, it is the Lens's judgement of what still stands, raised again on threads of its own (decision
        # 0075), so the old thread is the Kernel's to resolve: an act the queue App carries out (decision 0086).
        old = run(name="r_0OLD01", at=at(10))
        gone = thread(tid="T7", category=None, severity=None, at=at(11))
        expired = facts(expired_reviews=["r_0OLD01"], threads=[gone])
        d = go(expired, [old])
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["admit"]["intent"]),
                         ("verifying", "awaiting_review", ["pr-review"], "admit", "review-change"))
        fresh = run(name="r_0NEW01", at=at(20))
        d = go(expired, [old, fresh])
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                         ("adjudicating", "resolve_due", ["T7"], "act", "resolve_thread"))
        # Resolved by the queue App, it is closed; by the Lens's own App, the author's, or another's, it stays open, and
        # gates as a security Finding does, whatever it once was.
        done = dict(gone, resolved=True, resolved_by=dict(QUEUE_APP))
        self.assertEqual(go(dict(expired, threads=[done]), [old, fresh])["action"], "issue_approval")
        # Resolved by anyone else, it is no longer the queue App's to resolve, and defers as an unreadable thread does,
        # so no fix Run is admitted on a Finding no one can read.
        for by in (dict(gone["opened_by"]), dict(AUTHOR_APP)):
            d = go(dict(expired, threads=[dict(gone, resolved=True, resolved_by=by)]), [old, fresh])
            self.assertEqual((d["state"], d["reason"], d["outcome"]), (None, "thread_unreadable", "defer"), by)
        # A person's resolution closes it as it closes any Lens's thread, before the review too.
        person = dict(gone, resolved=True, resolved_by=dict(MAINTAINER))
        self.assertEqual(go(dict(expired, threads=[person]), [old, fresh])["action"], "issue_approval")
        d = go(dict(expired, threads=[person], queue=True, reviews=APPROVED), [old])
        self.assertNotEqual(d["reason"], "gate_open")
        # Its queue App's resolution before the fresh review closes nothing: the Lens has not judged yet. A queued item,
        # which reads past the wait for a review, leaves the queue on it.
        d = go(dict(expired, threads=[done]), [old])
        self.assertEqual((d["reason"], d["outcome"]), ("awaiting_review", "admit"))
        d = go(dict(expired, threads=[done], queue=True, reviews=APPROVED), [old])
        self.assertEqual((d["reason"], d["evidence"], d.get("action")), ("gate_open", ["T7"], "dequeue"))
        # It closes on no ruling, and on a review of any content: a push after that review does not reopen it, though the
        # re-ask then waits on a review of the new content.
        pushed = dict(expired, threads=[done], content_id="sha256:bbbb")
        self.assertEqual(go(pushed, [old, fresh])["reason"], "awaiting_review")
        d = go(dict(pushed, queue=True, reviews=APPROVED), [old, fresh])
        self.assertNotEqual(d["reason"], "gate_open")
        self.assertEqual(go(dict(expired, threads=[done]), [old, fresh])["action"], "issue_approval")
        # Superseded only by its own Lens's review that succeeded and started after the Run that opened it.
        for later in (dict(fresh, conclusion="failure", outcome="item"), dict(fresh, started_at=at(10)),
                      dict(fresh, role="security-review"), dict(fresh, intent="adjudicate-findings"),
                      dict(fresh, item=dict(fresh["item"], number=fresh["item"]["number"] + 1))):
            d = go(dict(expired, threads=[done], queue=True, reviews=APPROVED), [old, later])
            self.assertEqual((d["reason"], d.get("action")), ("gate_open", "dequeue"), later)
        # A person's gate comes first, as for any act.
        human = thread(tid="T9", kind="human", name="don-petry", severity=None, at=at(25))
        self.assertEqual(go(dict(expired, threads=[gone, human]), [old, fresh])["reason"], "human_finding")
        # A queued item with it open leaves the queue, as one with any gating thread does.
        d = go(dict(expired, queue=True), [old, fresh])
        self.assertEqual((d["reason"], d["evidence"], d.get("action")), ("gate_open", ["T7"], "dequeue"))
        # The other side: a thread with no category is unreadable, and defers, unless it is an expired Run's. One opened
        # after a later Run of its Lens whose record can be read; one opened before any Run of its Lens; one whose Lens's
        # expired Run is another Lens's; one with a ruling the port could join; one not a required Lens's.
        later = run(name="r_0MID01", at="2026-10-11T12:10:30Z")
        sec = run(name="r_0SEC01", role="security-review", at=at(10))
        for case, runs, named in ((dict(gone, opened_at=at(9)), [old, fresh], ["r_0OLD01"]),
                                  (gone, [old, later, fresh], ["r_0OLD01"]),
                                  (gone, [sec, old, fresh], ["r_0SEC01"]),
                                  (dict(gone, ruling="accepted"), [old, fresh], ["r_0OLD01"]),
                                  (dict(gone, ruling="rejected"), [old, fresh], ["r_0OLD01"]),
                                  (dict(gone, severity="major"), [old], []),
                                  (dict(gone, category="functional"), [old], []),
                                  (dict(gone, severity="major"), [old, fresh], ["r_0OLD01"]),
                                  (dict(gone, category="functional"), [old, fresh], ["r_0OLD01"])):
            d = go(facts(expired_reviews=named, threads=[case]), runs)
            self.assertEqual((d["state"], d["reason"], d["evidence"]), (None, "thread_unreadable", ["T7"]), (case, named))
        # An opening time that cannot be read joins no Run, and another item's Run is no opener of this one's thread.
        for bad in ("2026-10-11T12:11:60Z", "2026-10-11T12:11:00", None, 7):
            d = go(dict(expired, threads=[dict(gone, opened_at=bad)]), [old, fresh])
            self.assertEqual((d["state"], d["reason"]), (None, "thread_unreadable"), bad)
        elsewhere = run(name="r_0ELS01", at="2026-10-11T12:10:30Z")
        elsewhere["item"] = dict(elsewhere["item"], number=elsewhere["item"]["number"] + 1)
        self.assertEqual(go(expired, [old, elsewhere])["reason"], "awaiting_review")
        # A re-run's start is its last attempt's: a thread its first attempt may have opened is read past no Run, whether
        # it was dispatched before the thread or when cannot be read; one dispatched after the thread opened is no opener.
        rerun = dict(fresh, run="r_0NEW02", started_at=at(30), rerun_by_dispatcher=False)
        late = dict(gone, opened_at=at(20))
        for when in (at(15), None):
            r = dict(rerun, dispatched_at=when) if when else rerun
            d = go(facts(expired_reviews=["r_0OLD01"], threads=[late]), [old, r])
            self.assertEqual((d["state"], d["reason"]), (None, "thread_unreadable"), when)
        d = go(facts(expired_reviews=["r_0OLD01"], threads=[late]), [old, dict(rerun, dispatched_at=at(25))])
        self.assertEqual(d["reason"], "resolve_due")
        # A Lens that is not required gates nothing, so nothing waits on its expired thread, nor is it resolved.
        other = dict(gone, opened_by={"kind": "lens", "name": "coderabbit", "can_write": False})
        theirs = [run(name="r_0CR001", role="coderabbit", at=at(10)), run(name="r_0CR002", role="coderabbit", at=at(20))]
        for named in (["r_0OLD01"], ["r_0OLD01", "r_0CR001"]):
            self.assertEqual(go(facts(expired_reviews=named, threads=[other]), [old, fresh] + theirs)["action"],
                             "issue_approval", named)
        # A thread opened at the very start of the expired Run is that Run's; one opened as a later Run starts is the
        # later one's, whose record can be read.
        self.assertEqual(go(dict(expired, threads=[dict(gone, opened_at=at(10))]), [old, fresh])["reason"], "resolve_due")
        self.assertEqual(go(facts(expired_reviews=["r_0OLD01"], threads=[dict(gone, opened_at=at(20))]),
                            [old, fresh])["reason"], "thread_unreadable")
        # A list of expired Runs that cannot be read says nothing of any thread: the facts are incomplete.
        for odd in (None, "r_0OLD01", [7]):
            d = go(dict(expired, expired_reviews=odd), [old, fresh])
            self.assertEqual((d["state"], d["reason"]), (None, "facts_incomplete"), odd)
        # A mark the facts arrive with is no fact: only the Kernel's reading makes one, of each thread by its place, so a
        # thread that shares an expired one's id takes none of its marks.
        rejected = thread(tid="T8", category="functional", severity="major", ruling="rejected", resolved=True,
                          resolved_by=dict(QUEUE_APP))
        for marks in ({"superseded": True}, {"expired": True, "superseded": True}):
            d = go(facts(threads=[dict(rejected, **marks)]), [old, fresh])
            self.assertEqual(d["reason"], "findings_open", marks)
            d = go(facts(threads=[dict(gone, **marks)]), [old, fresh])
            self.assertEqual(d["reason"], "thread_unreadable", marks)
        # A thread that shares an expired one's id is no longer read beside it at all: the id is read as unreadable
        # (issue 2150).
        for first in (gone, dict(gone, resolved=True, resolved_by=dict(QUEUE_APP))):
            d = go(dict(expired, threads=[first, dict(rejected, id="T7")]), [old, fresh])
            self.assertEqual((d["reason"], d["evidence"]), ("thread_unreadable", ["T7"]), first)
            # Nor does an id that is no string make the reading of marks raise: beside an expired thread, it defers as it
            # does alone.
            for odd in (["T7"], {"a": 1}):
                d = go(dict(expired, threads=[first, dict(rejected, id=odd)]), [old, fresh])
                self.assertEqual((d["reason"], d["evidence"]), ("thread_unreadable", []), odd)
        # What the Kernel was given is not changed by its reading.
        before = repr(expired)
        go(expired, [old, fresh])
        self.assertEqual(repr(expired), before)

    def test_a_push_after_a_lenss_review_while_its_thread_gates_asks_that_review_again(self):  # issue 833
        # A push that leaves the diff as it was, a merge of the base, is content the Lens has reviewed: while that
        # Lens's own thread gates, its review is asked for again. As pull request 847 stood: the review started at
        # minute 16, its thread opened at minute 20, and the base was merged in at minute 45.
        held = facts(threads=[thread(at=at(20))], last_push_at=at(45))
        first = run(at=at(16))
        d = go(held, [first])
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["admit"]),
                         ("verifying", "awaiting_review", ["pr-review"], "admit", REVIEW_IT))
        # A review of this content that started after the push answers it: what it raised again gates, on its own thread.
        again = run(name="r2", at=at(50))
        raised = thread(tid="T2", at=at(52))
        d = go(dict(held, threads=held["threads"] + [raised]), [first, again])
        self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "findings_open", ["T1", "T2"]))
        # The other side: with no push since its review began, the thread is the author's as before.
        self.assertEqual(go(dict(held, last_push_at=at(15)), [first])["reason"], "findings_open")
        # A review that began in the push's own second may have read the head before it: it is asked for again.
        self.assertEqual(go(dict(held, last_push_at=at(16)), [first])["reason"], "awaiting_review")
        self.assertEqual(go(dict(held, last_push_at=at(50)), [first, again])["reason"], "awaiting_review")
        # Only that Lens's review of this content that succeeded answers the push; one still running is waited on.
        for later_run in (dict(again, conclusion="failure", outcome="environment"), dict(again, content_id="sha256:bbbb"),
                          dict(again, started_at="yesterday"),
                          dict(again, role="security-review"), dict(again, intent="adjudicate-findings"),
                          dict(again, item=dict(again["item"], number=again["item"]["number"] + 1))):
            d = go(held, [first, later_run])
            self.assertEqual((d["reason"], d["outcome"]), ("awaiting_review", "admit"), later_run)
        d = go(held, [first, dict(again, status="in_progress", conclusion=None)])
        self.assertEqual((d["reason"], d["outcome"]), ("awaiting_review", "nothing"))
        # Only a thread of that Lens that gates and still stands asks.
        other_lens = thread(kind="lens", name="coderabbit", at=at(20))
        for th, reason in ((thread(severity="minor", at=at(20)), "approval_due"),
                           (thread(resolved=True, resolved_by=dict(MAINTAINER), at=at(20)), "approval_due"),
                           (thread(kind="human", name="don-petry", severity=None, at=at(20)), "human_finding"),
                           (other_lens, "approval_due"),
                           (thread(ruling="accepted", at=at(20)), "resolve_due")):
            self.assertEqual(go(dict(held, threads=[th]), [first])["reason"], reason, th)
        # A push at no time that can be read asks nothing.
        for undated in ("yesterday", "2026-10-11T12:45:60Z"):
            self.assertEqual(go(dict(held, last_push_at=undated), [first])["reason"], "findings_open", undated)
        # A security Finding's thread asks as any gating thread does, at any severity.
        d = go(dict(held, threads=[thread(category="security", severity="info", at=at(20))]), [first])
        self.assertEqual(d["reason"], "awaiting_review")
        # A queued item is never read past its gate for the review: it leaves the queue.
        d = go(dict(held, queue=True, reviews=APPROVED), [first])
        self.assertEqual((d["reason"], d.get("action")), ("gate_open", "dequeue"))
        # The Run ceiling bounds it.
        spent = [first] + [run(conclusion="failure", outcome="capacity", at=at(17 + i), name="e%d" % i)
                           for i in range(LIMITS["max_runs_per_item"] - 1)]
        self.assertEqual(go(held, spent)["reason"], "run_ceiling")

    def test_a_later_reviews_silence_closes_no_thread(self):  # issue 856
        # A Lens's thread its Lens's later review said nothing of stays the author's to answer: a re-review is shown
        # its Lens's open Findings and rules on each, so only its accepted ruling makes a thread the Kernel's to resolve
        # (decision 0086). Silence is no ruling.
        old, fresh = run(at=at(10)), run(name="r2", at=at(30))
        silent = thread(at=at(15))
        held = facts(threads=[silent], last_push_at=at(25))
        d = go(held, [old, fresh])
        self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "findings_open", ["T1"]))
        # The other side: the ruling alone decides.
        for th, reason in ((dict(silent, ruling="rejected"), "findings_open"),
                           (dict(silent, ruling="accepted"), "resolve_due")):
            self.assertEqual(go(dict(held, threads=[th]), [old, fresh])["reason"], reason, th)
        d = go(dict(held, threads=[dict(silent, ruling="accepted")]), [old, fresh])
        self.assertEqual((d["state"], d["evidence"], d["action"]), ("adjudicating", ["T1"], "resolve_thread"))
        # Resolved by the Lens's own App, the machine user, the author's App or another Lens's, it stays open: no
        # Role closes a Finding by resolving it (L-17).
        another_lens = dict(REVIEWER_APP, name="security-review")
        for who in (REVIEWER_APP, MACHINE, AUTHOR_APP, another_lens, ADVISORY, STRANGER):
            d = go(dict(held, threads=[dict(silent, resolved=True, resolved_by=dict(who))]), [old, fresh])
            self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "findings_open", ["T1"]), who)
        # Resolved by a person with write access, it is closed; by the queue App, only once its Lens accepted it.
        done = dict(silent, resolved=True, resolved_by=dict(MAINTAINER))
        self.assertEqual(go(dict(held, threads=[done]), [old, fresh])["action"], "issue_approval")
        by_queue = dict(resolved=True, resolved_by=dict(QUEUE_APP))
        self.assertEqual(go(dict(held, threads=[dict(silent, **by_queue)]), [old, fresh])["reason"], "findings_open")
        ruled = dict(silent, ruling="accepted", **by_queue)
        self.assertEqual(go(dict(held, threads=[ruled]), [old, fresh])["action"], "issue_approval")
        # The word the port once wrote of that silence decides nothing, in any form, open or resolved by the queue App,
        # ruled or not, beside a mark or an expired Run (issue 1970): each decision is the one without it.
        queued = dict(resolved=True, resolved_by=dict(QUEUE_APP))
        lost = thread(tid="T0", at=at(12), category=None, severity=None, ruling=None)
        for th in (silent, dict(silent, ruling="accepted"), dict(silent, **queued),
                   dict(silent, ruling="accepted", **queued), dict(silent, superseded=True)):
            for before, expired in (([], []), ([lost], ["r1"])):
                given = dict(held, threads=before + [th], expired_reviews=expired)
                for word in (True, False, "yes", None):
                    said = dict(given, threads=before + [dict(th, dropped=word)])
                    self.assertEqual(go(said, [old, fresh]), go(given, [old, fresh]), (th, expired, word))
        # A mark the facts arrive with is no fact.
        marked = dict(silent, superseded=True)
        self.assertEqual(go(dict(held, threads=[marked]), [old, fresh])["reason"], "findings_open")
        # What the later review raised again gates beside it, on a thread of its own.
        again = thread(tid="T2", at=at(32))
        d = go(dict(held, threads=[silent, again]), [old, fresh])
        self.assertEqual((d["reason"], d["evidence"]), ("findings_open", ["T1", "T2"]))
        # A push past the Lens's last review still asks it again, and that review is shown the Finding (decision 0227).
        for pushed, runs, reason in ((at(5), [old, fresh], "findings_open"), (at(15), [old, fresh], "findings_open"),
                                     (at(25), [old], "awaiting_review"), (at(30), [old, fresh], "awaiting_review"),
                                     (at(25), [old, dict(fresh, status="in_progress")], "awaiting_review"),
                                     (at(25), [old, dict(fresh, started_at="yesterday")], "awaiting_review"),
                                     (at(40), [old, fresh], "awaiting_review")):
            self.assertEqual(go(dict(held, last_push_at=pushed), runs)["reason"], reason, (pushed, runs))
        # A thread whose category cannot be read is unreadable: it may be a security Finding's, and nothing closes it.
        for category in (None, "bogus"):
            unread = dict(silent, category=category, **by_queue)
            self.assertEqual(go(dict(held, threads=[unread]), [old, fresh])["reason"], "thread_unreadable", category)
        # An expired Run's thread waits as any does for its Lens's next review (decision 0125).
        past = dict(held, threads=[dict(silent, category=None, severity=None)], expired_reviews=["r1"])
        self.assertEqual([go(past, runs)["reason"] for runs in ([old], [old, fresh])], ["awaiting_review", "resolve_due"])
        # A security Finding's thread is never the Kernel's to resolve, whatever ruling the facts carry: the author's,
        # or a person's once the queue App resolved it (issue 2078).
        secure = dict(silent, category="security", severity="minor")
        d = go(dict(held, threads=[secure]), [old, fresh])
        self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "findings_open", ["T1"]))
        self.assertEqual(go(dict(held, threads=[dict(secure, **by_queue)]), [old, fresh])["reason"],
                         "security_thread_needs_person")
        accepted = dict(silent, category="security", ruling="accepted")
        self.assertEqual(go(dict(held, threads=[accepted]), [old, fresh])["reason"], "findings_open")
        # A person's thread gates first; and a queued item with the thread open leaves the queue.
        human = thread(tid="T9", kind="human", name="don-petry", severity=None, at=at(31))
        ruled = dict(silent, ruling="accepted")
        self.assertEqual(go(dict(held, threads=[ruled, human]), [old, fresh])["reason"], "human_finding")
        d = go(dict(held, queue=True, reviews=APPROVED), [old, fresh])
        self.assertEqual((d["reason"], d["evidence"], d.get("action")), ("gate_open", ["T1"], "dequeue"))
        # What the Kernel was given is not changed by its reading.
        before = repr(held)
        go(held, [old, fresh])
        self.assertEqual(repr(held), before)

    def test_resolve_thread_never_names_a_thread_still_raised_or_unreadable(self):  # L-17, issue 833
        # Until the queue App exists a hand carries out `resolve_thread`. Whatever the thread, the push and the
        # records, the act names only a Lens's open thread, never a security Finding's, with no person's gate open: one
        # its Lens accepted, or an expired Run's, which alone has no category. One a later review said nothing of is none.
        old, fresh = run(at=at(10)), run(name="r2", at=at(30))
        records = ([old], [old, fresh], [old, dict(fresh, conclusion="failure", outcome="environment")],
                   [old, dict(fresh, content_id="sha256:bbbb")], [old, dict(fresh, role="security-review")],
                   [old, dict(fresh, intent="adjudicate-findings")], [old, dict(fresh, started_at=at(15))],
                   [old, dict(fresh, started_at="yesterday")], [old, dict(fresh, status="in_progress", conclusion=None)],
                   [old, dict(fresh, item=dict(fresh["item"], number=fresh["item"]["number"] + 1))])

        named = set()
        for category, severity in (("functional", "major"), ("security", "minor"), ("functional", "minor"), (None, None)):
            for ruling in (None, "accepted", "rejected"):
                for by in (None, dict(MAINTAINER), dict(QUEUE_APP)):
                    th = thread(at=at(15), category=category, severity=severity, ruling=ruling,
                                resolved=by is not None, resolved_by=by)
                    for runs in records:
                        for others in ([], [thread(tid="T9", kind="human", name="don-petry", severity=None)]):
                            for pushed in (at(5), at(20), at(40)):
                                for gone in ([], ["r1"]) if category is None else ([],):
                                    d = go(facts(threads=[th] + others, last_push_at=pushed, expired_reviews=gone), runs)
                                    case = (category, ruling, by, runs, pushed, gone)
                                    if d["reason"] != "resolve_due":
                                        continue
                                    self.assertEqual((d["evidence"], d["state"], others, by),
                                                     (["T1"], "adjudicating", [], None), case)
                                    self.assertNotEqual(category, "security", case)
                                    self.assertTrue(ruling == "accepted" or (category is None and gone), case)
                                    named.add("accepted" if ruling == "accepted" else "expired")
        # The other side: the act is asked for, of each kind.
        self.assertEqual(named, {"accepted", "expired"})

    def test_a_thread_whose_resolution_cannot_be_read_defers(self):  # I-13
        # A thread says whether it is resolved, exactly, and a resolved one says who resolved it: without them, a
        # person's thread could be read as closed. One that is not resolved names nobody.
        person = thread(kind="human", name="don-petry", severity=None)
        broken = [dict(person, resolved=True, resolved_by=None), dict(person, resolved=True, resolved_by="don-petry"),
                  dict(person, resolved=False, resolved_by=dict(MAINTAINER)), dict(person, resolved="true"),
                  dict(person, resolved=None), {k: v for k, v in person.items() if k != "resolved"},
                  dict(thread(kind="human", name="don-petry", severity=None, resolved=True), resolved_by=None)]
        for th in broken:
            for queue in (False, True):
                d = go(facts(queue=queue, reviews=APPROVED, threads=[th]), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["attention"]),
                                 (None, "thread_unreadable", ["T1"], "needs_you"), th)
                self.assertEqual((d["outcome"], d.get("action")), ("act", "dequeue") if queue else ("defer", None), th)
        # The other side: open and naming nobody, or resolved and naming who, it is read.
        self.assertEqual(go(facts(threads=[person]), REVIEWED)["reason"], "human_finding")
        resolved = thread(kind="human", name="don-petry", severity=None, resolved=True)
        self.assertEqual(go(facts(threads=[resolved]), REVIEWED)["action"], "issue_approval")

    def test_only_the_approvers_approval_stands(self):  # I-9, decision 0005
        # A person's approval answers that person's request, and approves no content: the approver's alone stands.
        for who in (MAINTAINER, COLLEAGUE, REVIEWER_APP, AUTHOR_APP, ADVISORY):
            d = go(facts(reviews=[review(**who)]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approval_due", "issue_approval"), who)
            d = go(facts(queue=True, reviews=[review(**who)]), REVIEWED)
            self.assertEqual((d["reason"], d.get("action")), ("approval_lost", "dequeue"), who)
        # Nor does the machine user's without write access: GitHub would not count it.
        d = go(facts(reviews=[review(**dict(MACHINE, can_write=False))]), REVIEWED)
        self.assertEqual((d["reason"], d["action"]), ("approval_due", "issue_approval"))
        # The other side: the machine user's approval of this content stands.
        self.assertEqual(go(facts(reviews=[review(**MACHINE)]), REVIEWED)["action"], "enqueue")

    def test_an_external_lenss_approval_never_counts(self):  # issue 366
        # CodeRabbit approves once its threads are resolved, by whoever resolves them (P-25). Its approval, or that of
        # any App that is no Role's, with write access and of this content, neither stands, nor judges a change to a
        # model Lens's input, nor answers a person's request for changes.
        externals = (dict(ADVISORY, can_write=True), {"kind": "app", "name": "coderabbitai[bot]", "can_write": True},
                     {"kind": "lens", "name": "cubic", "can_write": True})
        own = changing(**AGENT, changed_paths=["roles/pr-review.json"])
        asked = review(state="changes_requested", **MAINTAINER)
        for who in externals:
            with self.subTest(who=who):
                self.assertIsNone(derive.standing_approval(facts(reviews=[review(**who)]), CONFIG))
                d = go(facts(reviews=[review(**who)]), REVIEWED)
                self.assertEqual((d["reason"], d["action"]), ("approval_due", "issue_approval"))
                self.assertFalse(derive.judged_by_a_person(dict(own, reviews=[review(**who)])))
                d = go(facts(**AGENT, reviews=[asked, review(**who, at=at(30))]), ANSWERED)
                self.assertEqual((d["reason"], d["evidence"]), ("awaiting_human", ["don-petry"]))
        # The other side: the machine user's approval stands, a person's judges, and that person's answers their own
        # request.
        self.assertIsNotNone(derive.standing_approval(facts(reviews=[review(**MACHINE)]), CONFIG))
        self.assertTrue(derive.judged_by_a_person(dict(own, reviews=[review(kind="human", name="a-colleague")])))
        d = go(facts(**AGENT, reviews=[asked, review(**MAINTAINER, at=at(30))]), ANSWERED)
        self.assertEqual((d["reason"], d["action"]), ("approval_due", "issue_approval"))

    def test_only_a_person_ends_a_request_for_changes(self):  # L-17
        asked = review(state="changes_requested", **MAINTAINER)
        for who in NOT_PEOPLE:
            d = go(facts(**AGENT, reviews=[dismissed(asked, who)]), ANSWERED)
            self.assertEqual((d["reason"], d["evidence"]), ("awaiting_human", ["don-petry"]), who)
            # Nor does an approval by anyone but that person.
            d = go(facts(**AGENT, reviews=[asked, review(**who, at=at(30))]), ANSWERED)
            self.assertEqual((d["reason"], d["evidence"]), ("awaiting_human", ["don-petry"]), who)
        # The other side: a person with write access dismisses it.
        for who in (MAINTAINER, COLLEAGUE):
            d = go(facts(**AGENT, reviews=[dismissed(asked, who)]), ANSWERED)
            self.assertEqual(d["action"], "issue_approval", who)


class Classes(unittest.TestCase):
    def test_outside_item_gets_no_run_until_admitted(self):  # I-25
        d = go(facts(**{"class": "outside"}))
        self.assertEqual((d["outcome"], d["reason"]), ("hold", "outside_not_admitted"))

    def test_admission_lapses_on_the_next_push(self):  # I-36
        f = facts(**{"class": "outside"}, label_events=[labelled("factory:admit", at="2026-10-11T11:00:00Z")],
                  last_push_at="2026-10-11T12:00:00Z")
        self.assertEqual(go(f)["reason"], "outside_not_admitted")
        f["label_events"] = [labelled("factory:admit", at="2026-10-11T12:30:00Z")]
        self.assertEqual(go(f)["outcome"], "admit")

    def test_stacked_pull_request_is_not_served(self):
        d = go(facts(targets_protected=False))
        self.assertEqual((d["state"], d["outcome"]), ("not_served", "nothing"))

    def test_a_state_that_admits_nothing_is_nobodys_to_see(self):
        # Merged, closed and not served admit nothing, and are shown as nothing, a Run still in progress or not. Not
        # served is no end of the Lifecycle: GitHub serves the item again when it retargets it.
        for over in ({"state": "merged"}, {"state": "closed"}, {"targets_protected": False}):
            for runs in ([], [run(status="in_progress")]):
                d = go(facts(**over), runs)
                self.assertEqual((d["outcome"], d["attention"]), ("nothing", "none"), (over, runs))
        # The other side: on an item that is served, a Run in progress is shown as working, and with none it waits.
        d = go(facts(), [run(status="in_progress")])
        self.assertEqual((d["state"], d["outcome"], d["attention"]), ("verifying", "nothing", "working"))
        d = go(facts(), [run()])
        self.assertEqual((d["state"], d["attention"]), ("converged", "ready"))

    def test_a_dependency_update_needs_no_model_review(self):  # §4.2
        self.assertEqual(go(facts(**{"class": "dependency"}))["state"], "converged")
        d = go(facts(**DEPENDENCY))
        self.assertEqual((d["state"], d["outcome"], d["action"]), ("converged", "act", "issue_approval"))
        d = go(facts(**dict(DEPENDENCY, **{"class": "maintainer"})))
        self.assertEqual(d["admit"], {"role": "pr-review", "intent": "review-change", "content_id": "sha256:aaaa"})

    def test_every_other_class_needs_a_model_review(self):
        admitted = {"label_events": [labelled("factory:admit", at="2026-10-11T12:30:00Z")]}
        for cls, over in (("agent", {}), ("maintainer", {}), ("outside", admitted)):
            d = go(facts(**dict(DEPENDENCY, **{"class": cls}, **over)))
            self.assertEqual((d["reason"], d["admit"]["intent"]), ("awaiting_review", "review-change"), cls)

    def test_a_dependency_update_someone_else_pushed_to_needs_a_model_review(self):
        # The class is worked out from who opened the pull request; whoever pushed its head put content in it.
        for pusher in ("dev-lead[bot]", "don-petry"):
            f = facts(**dict(DEPENDENCY, last_pusher=pusher))
            d = go(f)
            self.assertEqual((d["reason"], d["admit"]["intent"]), ("awaiting_review", "review-change"), pusher)
            self.assertEqual(go(f, REVIEWED)["action"], "issue_approval")

    def test_a_dependency_update_is_judged_by_every_deterministic_lens(self):  # I-27
        # secret-scan and code-scanning judge security; a dependency update meets them as any change does.
        for i, check in enumerate(GREEN):
            failed = GREEN[:i] + [dict(check, conclusion="failure")] + GREEN[i + 1:]
            d = go(facts(**DEPENDENCY, checks=failed))
            self.assertEqual((d["state"], d["reason"], d["evidence"]),
                             ("addressing", "check_failed", [LENS_OF[check["name"]]]))
            self.assertEqual((d["outcome"], d["attention"]), ("nothing", "failed"))     # its author's to mend (0216)
            waiting = GREEN[:i] + [dict(check, conclusion="pending")] + GREEN[i + 1:]
            d = go(facts(**DEPENDENCY, checks=waiting))
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("verifying", "awaiting_checks", "nothing"))

    def test_a_writers_thread_still_gates_a_dependency_update(self):
        d = go(facts(**DEPENDENCY, threads=[thread(kind="human", name="don-petry", severity=None)]))
        self.assertEqual((d["state"], d["reason"]), ("addressing", "human_finding"))
        f = facts(**DEPENDENCY, threads=[thread(kind="human", name="stranger", can_write=False, severity=None)])
        self.assertEqual(go(f)["state"], "converged")
        # So does a writer's request for changes; a stranger's does not.
        d = go(facts(**DEPENDENCY, reviews=[review(state="changes_requested", **MAINTAINER)]))
        self.assertEqual((d["state"], d["reason"]), ("addressing", "human_finding"))
        f = facts(**DEPENDENCY, reviews=[review(state="changes_requested", **STRANGER)])
        self.assertEqual(go(f)["state"], "converged")

    def test_a_model_lens_thread_gates_a_dependency_update(self):  # I-16: a Finding raised is never dropped
        d = go(facts(**DEPENDENCY, threads=[thread()]))
        self.assertEqual((d["state"], d["reason"]), ("addressing", "findings_open"))
        # Someone else pushes, pr-review reviews and opens a thread, then the bot recreates the branch.
        for content in ("sha256:aaaa", "sha256:bbbb"):
            d = go(facts(**DEPENDENCY, content_id=content, threads=[thread()]), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), ("addressing", "findings_open"), content)

    def test_a_neutral_check_does_not_pass_a_dependency_update(self):
        for i, check in enumerate(GREEN):
            neutral = GREEN[:i] + [dict(check, conclusion="neutral")] + GREEN[i + 1:]
            d = go(facts(**DEPENDENCY, checks=neutral))
            self.assertNotEqual(d["state"], "converged", LENS_OF[check["name"]])
            self.assertNotEqual(d["outcome"], "act", LENS_OF[check["name"]])

    def test_a_dependency_update_skips_the_model_review_and_nothing_else(self):
        approved = [review()]
        cases = [({"label_events": [labelled("factory:hold")]}, None, ("held", "human_hold", "hold")),
                 ({"mergeable": None}, None, (None, "mergeable_unreadable", "defer")),
                 ({"mergeable": False}, None, ("addressing", "conflict", "nothing")),
                 ({}, context(paused=True), ("converged", "paused", "defer")),
                 ({"reviews": approved}, None, ("converged", "approved", "act"))]
        for over, ctx, want in cases:
            d = go(facts(**DEPENDENCY, **over), ctx=ctx)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), want, over)

    def test_each_lap_of_a_dependency_rebase_spends_an_approval_act(self):  # decisions 0003, 0007; I-8
        # The dependency bot rebases an approved update: new content, which the approval does not cover. Once the
        # checks pass, the lap ends in an approval act, which the act ceiling counts. No Run is made, so the Run ceiling
        # never bounds the lap; the act ceiling does.
        limit = LIMITS["max_acts_per_item"]
        approved = facts(**DEPENDENCY, reviews=[review()], acts_since_writer=limit - 1)
        self.assertEqual((go(approved)["reason"], go(approved)["action"]), ("approved", "enqueue"))
        rebased = dict(approved, content_id="sha256:bbbb", checks=[dict(c, conclusion="queued") for c in GREEN])
        self.assertEqual((go(rebased)["state"], go(rebased)["outcome"]), ("verifying", "nothing"))
        passed = dict(rebased, checks=GREEN)
        d = go(passed)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]),
                         ("converged", "approval_due", "act", "issue_approval"))
        # At the ceiling the lap makes no act: the update is held, and what the bot does next is its own churn.
        d = go(dict(passed, acts_since_writer=limit))
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "act_ceiling", "hold"))
        self.assertEqual(go(dict(rebased, acts_since_writer=limit))["outcome"], "nothing")


class Content(unittest.TestCase):
    def test_empty_diff_never_converges(self):  # I-24
        f = facts(diff={"files": 0, "lines": 0, "truncated": False})
        self.assertEqual(go(f, REVIEWED)["reason"], "empty_diff")

    def test_truncated_or_oversized_diff_is_held_without_a_run(self):
        self.assertEqual(go(facts(diff={"files": 9, "lines": 10, "truncated": True}))["reason"], "too_large")
        self.assertEqual(go(facts(diff={"files": 9, "lines": 99999, "truncated": False}))["reason"], "too_large")

    def test_a_diff_no_task_can_carry_whole_is_held_and_one_at_the_bound_is_reviewed(self):  # issue 327
        # The Harness gives a review no more of the diff than max_diff_characters, counted as the Task carries it. A
        # pull request whose diff is longer, or whose length was not read, is held: never reviewed in part.
        bound = LIMITS["max_diff_characters"]
        d = go(facts(diff=dict(facts()["diff"], characters=bound)))
        self.assertEqual((d["outcome"], d["admit"]["intent"]), ("admit", "review-change"))
        d = go(facts(diff=dict(facts()["diff"], characters=bound)), REVIEWED)
        self.assertEqual(d["outcome"], "act")
        unread = {k: v for k, v in facts()["diff"].items() if k != "characters"}
        for diff in (dict(unread, characters=bound + 1), unread, dict(unread, characters=str(bound)), dict(unread, characters=-1),
                     dict(unread, characters=True), dict(unread, characters=float(bound))):
            for runs in ((), REVIEWED):
                d = go(facts(diff=diff), runs)
                self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "too_large", "hold"), diff)

    def test_no_model_review_before_deterministic_checks_pass(self):  # I-27
        pending = facts(checks=[dict(GREEN[0], conclusion="pending")])
        d = go(pending)
        self.assertEqual((d["outcome"], d["reason"]), ("nothing", "awaiting_checks"))
        d = go(facts())
        self.assertEqual(d["admit"], {"role": "pr-review", "intent": "review-change", "content_id": "sha256:aaaa"})

    def test_a_failed_required_check_goes_back_to_the_author(self):
        f = facts(**OURS, checks=[dict(GREEN[0], conclusion="failure")] + GREEN[1:])
        d = go(f, REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "check_failed", ["verify"]))
        self.assertEqual(d["admit"]["intent"], "fix-findings")

    def test_a_timed_out_required_check_goes_back_to_the_author(self):  # L-39
        # A hung test usually belongs to the content, and attempts bound the fixes.
        for i, check in enumerate(GREEN):
            d = go(facts(**OURS, checks=with_check(i, "timed_out")), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"]),
                             ("addressing", "check_failed", [LENS_OF[check["name"]]]))
            self.assertEqual(d["admit"]["intent"], "fix-findings")
        self.assertEqual(go(facts(), REVIEWED)["action"], "issue_approval")

    def test_a_neutral_required_check_defers(self):  # I-13, I-27, L-07
        # A required Lens that gave no verdict has not judged the content. It has not passed, and it has
        # not failed: there is nothing to fix. So does a conclusion the map does not name.
        no_verdict = ("neutral", "skipped", "cancelled", "stale", "action_required", "startup_failure", "error",
                      "a_value_github_adds_later")
        for value in no_verdict:
            for i, check in enumerate(GREEN):
                for runs, reviews in (((), []), (REVIEWED, []), (REVIEWED, APPROVED)):
                    d = go(facts(checks=with_check(i, value), reviews=reviews), runs)
                    self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                     ("verifying", "check_unreadable", [LENS_OF[check["name"]]], "defer", "needs_you"),
                                     (value, LENS_OF[check["name"]]))
                    self.assertNotIn("admit", d)
                    self.assertNotIn("action", d)
        # The other side: every required check passed, so the review is admitted, then the approval issued.
        self.assertEqual(go(facts())["admit"]["intent"], "review-change")
        self.assertEqual(go(facts(), REVIEWED)["action"], "issue_approval")
        self.assertEqual(go(facts(reviews=APPROVED), REVIEWED)["action"], "enqueue")

    def test_a_queued_running_or_absent_required_check_is_waited_for(self):  # I-27
        # A normal wait is pending, not unreadable: it ends on its own.
        for value in ("queued", "in_progress", "pending", "waiting", "requested", "expected", "absent"):
            for i, check in enumerate(GREEN):
                d = go(facts(checks=with_check(i, value)), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"]),
                                 ("verifying", "awaiting_checks", [LENS_OF[check["name"]]], "nothing"),
                                 (value, check["name"]))

    def test_a_failed_check_is_read_before_an_unreadable_or_waiting_one(self):  # I-13
        # A failure is readable and decisive: whatever the check with no verdict would say, the content
        # goes back to the author. Read the other way, an ordinary failure would wait for a person.
        failed, neutral, waiting = (dict(c, conclusion=v) for c, v in zip(GREEN, ("failure", "neutral", "queued")))
        d = go(facts(**OURS, checks=[failed, neutral, waiting]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"]),
                         ("addressing", "check_failed", [LENS_OF[failed["name"]]], "admit"))
        self.assertEqual(d["admit"]["intent"], "fix-findings")
        d = go(facts(checks=[neutral, waiting]), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"], d["outcome"]),
                         ("check_unreadable", [LENS_OF[neutral["name"]]], "defer"))
        d = go(facts(checks=[waiting]), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"]), ("awaiting_checks", "nothing"))

    def test_a_failure_with_cancelled_or_skipped_siblings_goes_back_to_the_author(self):  # I-13
        # GitHub's fail-fast cancels the jobs beside a failure, and a job that needs the failed one is skipped.
        for sibling in ("cancelled", "skipped"):
            for i, check in enumerate(GREEN):
                checks = [dict(c, conclusion="failure" if j == i else sibling) for j, c in enumerate(GREEN)]
                d = go(facts(**OURS, checks=checks), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"]),
                                 ("addressing", "check_failed", [LENS_OF[check["name"]]], "admit"),
                                 (sibling, check["name"]))
                self.assertEqual(d["admit"]["intent"], "fix-findings")

    def test_a_reading_the_kernel_does_not_know_is_unreadable(self):  # I-13
        # The configuration's schema refuses such a map. A Kernel given one anyway passes nothing on it.
        for reading in ("ignored", "", "PASSING", None, True):
            cfg = config(check_conclusions=dict(CONFIG["check_conclusions"], neutral=reading))
            d = go(facts(checks=with_check(0, "neutral")), REVIEWED, cfg=cfg)
            self.assertEqual((d["reason"], d["outcome"]), ("check_unreadable", "defer"), reading)

    def test_a_conflict_admits_no_fix_until_one_is_built(self):  # issue 2735
        for whose, attention in ((OURS, "needs_you"), ({}, "failed")):
            d = go(facts(**whose, mergeable=False), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("addressing", "conflict", "nothing", attention), whose)
            self.assertNotIn("admit", d)

    def test_a_conflict_calls_a_person_only_on_a_pull_request_the_factory_opened(self):  # issue 2766
        # Nobody watches the Factory's own pull request, so its conflict calls a person: at rest, where a Hold stood whose
        # own call the conflict ends, and beside a person's Finding, which is read after it.
        person = thread(kind="human", name=COLLEAGUE["name"], severity=None)
        many, rounds = LIMITS["max_runs_per_item"], list(REVIEWED)
        for i in range(LIMITS["max_rounds"]):
            rounds.append(run(role="dev-lead", intent="fix-findings", at=at(20 + 2 * i), name="d%d" % i))
            rounds.append(run(at=at(21 + 2 * i), name="o%d" % i))
        unstarted = [dict(run(conclusion="failure", outcome="environment", at=at(11 + i), name="e%d" % i), engine_started=False)
                     for i in range(LIMITS["max_environment_runs_per_item"])]
        edited = dict(reviews=[review(at=at(15))], description_edited_at=at(20))
        cases = [({}, REVIEWED, "approval_due"),
                 (dict(threads=[person]), REVIEWED, "human_finding"),
                 (dict(acts_since_writer=LIMITS["max_acts_per_item"]), REVIEWED, "act_ceiling"),
                 ({}, REVIEWED + approvals(LIMITS["max_attempts"]), "attempts_exhausted"),
                 ({}, approvals(many, outcome="capacity"), "run_ceiling"),
                 ({}, unstarted, "environment_ceiling"),
                 (dict(threads=[thread(ruling="rejected", ruled_at=at(50))]), rounds, "max_rounds"),
                 ({}, [run(conclusion="failure", outcome="person", at=at(10))], "run_needs_person"),
                 (dict(last_pusher=CONFIG["approver"]), REVIEWED, "approver_is_author_or_last_pusher"),
                 (edited, REVIEWED, "description_edited_after_approval")]
        for over, runs, before in cases:
            stood = go(facts(**dict(OURS, **over)), runs)
            self.assertEqual(stood["reason"], before)
            self.assertEqual(stood["attention"], "ready" if before == "approval_due" else "needs_you", before)
            # A person's and a builder's own, an App's bound to no issue, and one whose issue cannot be read: as before.
            for whose, attention in ((OURS, "needs_you"), (AGENT, "needs_you"), ({}, "failed"), (DEPENDENCY, "failed"),
                                     (dict(AGENT, opened_for=None), "failed"), ({"opened_for": True}, "failed")):
                for cfg in (CONFIG, config(author_role=None)):
                    d = go(facts(**dict(whose, **dict(over, mergeable=False))), runs, cfg=cfg)
                    self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                     ("addressing", "conflict", "nothing", attention), (before, whose))
                    self.assertNotIn("admit", d)
        # While a Run of the item's is in flight the Factory works on it, as on any other; the call comes as it ends.
        flight = run(status="in_progress", at=at(30), name="w")
        self.assertEqual(go(facts(**OURS, mergeable=False), REVIEWED + [flight])["attention"], "working")
        # Taken out of the queue, it calls the person in the same Decision.
        d = go(facts(**OURS, reviews=APPROVED, queue=True, mergeable=False), REVIEWED)
        self.assertEqual((d["reason"], d["action"], d["attention"]), ("conflict", "dequeue", "needs_you"))
        # What the person is asked.
        table = json.loads((ROOT / "config" / "feed.json").read_text())
        d = go(facts(**OURS, mergeable=False), REVIEWED)
        self.assertEqual((feed.next_actor(d, table), feed.asked(d, table)),
                         ("maintainer", {"question": "conflict_needs_you", "choices": ["fix_the_source", "close"], "evidence": []}))

    def test_a_failed_check_that_is_not_required_does_not_gate(self):
        f = facts(checks=GREEN + [{"name": "template-drift", "app_id": OTHER_APP, "conclusion": "failure",
                                   "completed_at": None}])
        self.assertEqual(go(f, REVIEWED)["state"], "converged")

    def test_a_check_no_lens_names_whose_app_is_not_shown_changes_no_decision(self):  # decision 0181
        # The Controller's own status, and a Role App's check, are no Lens: where the reading token is not shown their
        # private App, app_id null, the Decision is the one taken without that check, so nothing becomes admittable
        # that was not before. Under a required Lens's name a null App is a deferral, as the test after this holds.
        hidden = {"name": "factory", "app_id": None, "workflow": None, "conclusion": "neutral",
                  "completed_at": "2026-10-11T12:00:00Z"}
        for runs, reviews in (((), []), (REVIEWED, []), (REVIEWED, APPROVED)):
            for checks in (GREEN, [dict(GREEN[0], conclusion="failure")] + GREEN[1:]):
                plain, seen = go(facts(checks=checks, reviews=reviews), runs), go(facts(checks=checks + [hidden],
                                                                                         reviews=reviews), runs)
                self.assertEqual(seen, plain, (len(runs), len(reviews), checks[0]["conclusion"]))

    def test_a_check_from_another_app_is_unreadable_for_its_lens(self):  # I-13, I-27
        # Any App with checks: write can post a check under any name. The ruleset pins `verify` to its App, and the
        # Kernel pins every required Lens: a check with a required Lens's name from any other App, or with an App id
        # that is not a whole number, makes that Lens unreadable, whatever it concludes and whatever the Lens's own App
        # says beside it. The evidence names the Lens and the App, so it is not taken for a cancelled check.
        for i, check in enumerate(GREEN):
            lens = LENS_OF[check["name"]]
            # An App no Lens is read from, another required Lens's own App, and an App that cannot be read.
            others = [OTHER_APP] + sorted({c["app_id"] for c in GREEN} - {check["app_id"]})
            for app in others + [None, True, float(check["app_id"]), str(check["app_id"]), "absent"]:
                said = "%s:from_app:%s" % (lens, app if type(app) is int else "unreadable")
                for conclusion in ("success", "failure"):
                    impostor = dict(check, app_id=app, conclusion=conclusion)
                    if app == "absent":
                        del impostor["app_id"]
                    for entries in ([impostor], [check, impostor], [impostor, check],
                                    [dict(check, conclusion="failure"), impostor]):
                        checks = GREEN[:i] + entries + GREEN[i + 1:]
                        for runs, reviews in (((), []), (REVIEWED, []), (REVIEWED, APPROVED)):
                            d = go(facts(checks=checks, reviews=reviews), runs)
                            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                             ("verifying", "check_unreadable", [said], "defer", "needs_you"),
                                             (lens, app, conclusion, len(checks)))
                            self.assertNotIn("admit", d)
                            self.assertNotIn("action", d)
        # It is read before any Lens's failure, and before a conflict: a fix Run is an action, and an unreadable fact
        # never yields one (I-13). Where another App writes under a Lens's name, a person looks first.
        impostor = dict(GREEN[0], app_id=OTHER_APP)
        said = ["%s:from_app:%d" % (LENS_OF[GREEN[0]["name"]], OTHER_APP)]
        for f in (facts(checks=[impostor, dict(GREEN[1], conclusion="failure")] + GREEN[2:]),
                  facts(checks=[impostor, dict(GREEN[1], conclusion="failure")] + GREEN[1:]),
                  facts(checks=[impostor] + GREEN[1:], mergeable=False)):
            d = go(f, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                             ("verifying", "check_unreadable", said, "defer", "needs_you"))
        # A configuration whose App id is not a whole number reads no check as that Lens's: the schema refuses it.
        for app in (float(GREEN[0]["app_id"]), True, str(GREEN[0]["app_id"])):
            lenses = [dict(CONFIG["required_lenses"]["deterministic"][0], app_id=app)]
            cfg = config(required_lenses=dict(CONFIG["required_lenses"],
                                              deterministic=lenses + CONFIG["required_lenses"]["deterministic"][1:]))
            self.assertEqual(go(facts(), REVIEWED, cfg=cfg)["reason"], "check_unreadable", app)
        # The other side: from its own App, the Lens is read; a check from another App under a name no Lens has is
        # not read at all.
        self.assertEqual(go(facts(), REVIEWED)["action"], "issue_approval")
        other = {"name": "template-drift", "app_id": OTHER_APP, "conclusion": "failure", "completed_at": None}
        self.assertEqual(go(facts(checks=GREEN + [other]), REVIEWED)["action"], "issue_approval")

    def test_a_check_from_another_workflow_is_unreadable_for_its_lens(self):  # I-13, I-27
        # GitHub Actions is one App for every job in the repo, one a pull request adds on its own branch among them, so a
        # Lens it runs is read only from the workflow file the configuration names for it: a check under the Lens's
        # check name from another file of its own App, or with no file read, leaves it unreadable, as one from another
        # App does. A Lens no workflow runs names none, and so must its check. The evidence names the Lens and the file.
        for i, check in enumerate(GREEN):
            lens = CONFIG["required_lenses"]["deterministic"][i]
            self.assertEqual(lens["check"], check["name"])
            others = [OTHER_WORKFLOW] + sorted({c["workflow"] for c in GREEN if isinstance(c["workflow"], str)}
                                               - {check["workflow"]})
            if isinstance(check["workflow"], str):
                # The same file in another case, or from another directory, is another file; and null is no file read.
                others += [check["workflow"].upper(), "x/" + check["workflow"], None]
            for path in others + ["absent"]:
                said = "%s:from_workflow:%s" % (lens["lens"], shown(None if path == "absent" else path))
                for conclusion in ("success", "failure"):
                    impostor = dict(check, workflow=path, conclusion=conclusion)
                    if path == "absent":
                        del impostor["workflow"]
                    for entries in ([impostor], [check, impostor], [impostor, check],
                                    [dict(check, conclusion="failure"), impostor]):
                        checks = GREEN[:i] + entries + GREEN[i + 1:]
                        for runs, reviews in (((), []), (REVIEWED, []), (REVIEWED, APPROVED)):
                            d = go(facts(checks=checks, reviews=reviews), runs)
                            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                             ("verifying", "check_unreadable", [said], "defer", "needs_you"),
                                             (lens["lens"], path, conclusion, len(checks)))
                            self.assertNotIn("admit", d)
                            self.assertNotIn("action", d)
        # It is read before any Lens's failure, and before a conflict, as another App's check is.
        actions = next(c for c in GREEN if isinstance(c["workflow"], str))
        i = GREEN.index(actions)
        impostor = dict(actions, workflow=OTHER_WORKFLOW)
        said = ["%s:from_workflow:%s" % (LENS_OF[actions["name"]], OTHER_WORKFLOW)]
        rest = GREEN[:i] + GREEN[i + 1:]
        failing = [dict(rest[0], conclusion="failure")] + rest[1:]
        for f in (facts(checks=[impostor] + failing), facts(checks=[impostor, actions] + failing),
                  facts(checks=[impostor] + GREEN, mergeable=False)):
            d = go(f, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                             ("verifying", "check_unreadable", said, "defer", "needs_you"))
        # From another App, it is shown as another App's, whatever file it names.
        d = go(facts(checks=[dict(actions, app_id=OTHER_APP, workflow=OTHER_WORKFLOW)] + GREEN), REVIEWED)
        self.assertEqual(d["evidence"], ["%s:from_app:%d" % (LENS_OF[actions["name"]], OTHER_APP)])
        # A configuration that names another file reads none of these checks as its Lens's.
        lenses = [dict(lens, workflow=OTHER_WORKFLOW) if lens["check"] == actions["name"] else lens
                  for lens in CONFIG["required_lenses"]["deterministic"]]
        cfg = config(required_lenses=dict(CONFIG["required_lenses"], deterministic=lenses))
        d = go(facts(), REVIEWED, cfg=cfg)
        self.assertEqual((d["reason"], d["evidence"]),
                         ("check_unreadable", ["%s:from_workflow:%s" % (LENS_OF[actions["name"]], actions["workflow"])]))
        # The other side: from its own App and its own file, the Lens is read, every one of its checks; and a job under a
        # name no Lens has, from any file, is not read at all.
        self.assertEqual(go(facts(), REVIEWED)["action"], "issue_approval")
        self.assertEqual(go(facts(checks=[dict(actions)] + GREEN), REVIEWED)["action"], "issue_approval")
        other = dict(actions, name="template-drift", workflow=OTHER_WORKFLOW, conclusion="failure")
        self.assertEqual(go(facts(checks=GREEN + [other]), REVIEWED)["action"], "issue_approval")

    def test_a_workflow_path_is_shown_only_in_its_form(self):  # I-13
        # The evidence shows the path of another workflow file only in the form the configuration names one in, and no
        # longer than the configuration's limit: anything else could carry text from outside into a Decision, a
        # look-alike of a Lens's own file or a control character that turns the text round, and is shown `unreadable`.
        # Whatever it shows, the check is not the Lens's.
        actions = next(c for c in GREEN if isinstance(c["workflow"], str))
        lens = LENS_OF[actions["name"]]
        limit = LIMITS["max_path_length"]
        longest = ".github/workflows/" + "a" * (limit - len(".github/workflows/.yml")) + ".yml"
        self.assertEqual(len(longest), limit)
        for path in (OTHER_WORKFLOW, ".github/workflows/x.yaml", ".github/workflows/a_b-c.1.yml", longest):
            d = go(facts(checks=GREEN + [dict(actions, workflow=path)]), REVIEWED)
            self.assertEqual((d["reason"], d["evidence"]), ("check_unreadable", ["%s:from_workflow:%s" % (lens, path)]),
                             path)
        unshown = ["", " ", ".github/workflows/verify .yml", ".github/workflows/v\u0435rify.yml",
                   "\u202e.github/workflows/verify.yml", ".github/workflows/verify.yml\u200b",
                   ".github/workflows/" + "a" * 5000 + ".yml", longest[:-4] + "a.yml",
                   "dynamic/github-code-scanning/codeql", "dynamic/workflows/x.yml", ".github/workflows_a.yml",
                   ".github/workflows/sub/x.yml", "../.github/workflows/x.yml",
                   ".github/workflows/x.yml\n", ".github/workflows/.yml", ".github/workflows/x.YML",
                   ".github/workflows/x.json", "x/" + actions["workflow"], actions["workflow"].upper(), 1, [], {}]
        for path in unshown:
            self.assertEqual(shown(path), "unreadable", path)
            d = go(facts(checks=GREEN + [dict(actions, workflow=path)]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"]),
                             ("verifying", "check_unreadable", ["%s:from_workflow:unreadable" % lens], "defer"), path)

    def test_every_check_a_lens_reports_from_its_own_app_is_read(self):  # I-13, I-27
        # GitHub can hold several checks with one name from one App: two workflows with the same job name, say. Each
        # is read, never the last alone. Any that fails fails the Lens; failing none, any that gave no verdict leaves
        # it unreadable; then any still running is a wait. The Lens passes only when every one of them passes.
        for i, check in enumerate(GREEN):
            lens = LENS_OF[check["name"]]
            for other, reason in (("failure", "check_failed"), ("timed_out", "check_failed"),
                                  ("neutral", "check_unreadable"), ("skipped", "check_unreadable"),
                                  ("in_progress", "awaiting_checks"), ("queued", "awaiting_checks")):
                for pair in ((check, dict(check, conclusion=other)), (dict(check, conclusion=other), check)):
                    d = go(facts(checks=GREEN[:i] + list(pair) + GREEN[i + 1:]), REVIEWED)
                    self.assertEqual((d["reason"], d["evidence"]), (reason, [lens]),
                                     (lens, other, pair[0]["conclusion"]))
            # A failure beside an entry with no verdict, from the same App, is still a failure.
            for pair in ((dict(check, conclusion="failure"), dict(check, conclusion="cancelled")),
                         (dict(check, conclusion="cancelled"), dict(check, conclusion="failure"))):
                d = go(facts(checks=GREEN[:i] + list(pair) + GREEN[i + 1:]), REVIEWED)
                self.assertEqual((d["reason"], d["evidence"]), ("check_failed", [lens]), lens)
            # The other side: every one of them passing, the Lens passes.
            d = go(facts(checks=GREEN[:i] + [check, dict(check)] + GREEN[i + 1:]), REVIEWED)
            self.assertEqual(d["action"], "issue_approval", lens)

    def test_a_cancelled_runs_checks_are_superseded_by_another_run_of_the_lens_on_the_head(self):  # issue 681
        # trials/P-65.json: a run cancelled mid-way, or stopped at its timeout (P-42), leaves its judging check failed
        # and its suite cancelled. Its checks give no verdict where another run of the same Lens on the head has a suite
        # that did not conclude cancelled, finished or still running; never by which run is later, which no id tells.
        # Every run of the Lens stopped, the Lens is unreadable: a wait, never a pass or a failure. A failing check whose
        # suite has not concluded is a wait. Everything else reads as before.
        i, base = next((i, c) for i, c in enumerate(GREEN) if c["workflow"] is not None)
        lens = LENS_OF[base["name"]]

        def check(conclusion, run, suite):
            return dict(base, conclusion=conclusion, run_id=run, suite_conclusion=suite)

        def reading(*given):
            d = go(facts(checks=GREEN[:i] + list(given) + GREEN[i + 1:]), REVIEWED)
            return d.get("action") if d.get("action") == "issue_approval" else (d["reason"], d["evidence"])
        cancelled, timed_out = check("failure", 1, "cancelled"), check("failure", 1, "timed_out")
        for stopped in (cancelled, timed_out, check("cancelled", 1, "cancelled")):
            for later in (check("success", 3, "success"), check("success", 3, None)):
                for pair in ((stopped, later), (later, stopped)):
                    self.assertEqual(reading(*pair), "issue_approval", pair)
            self.assertEqual(reading(stopped, check("failure", 3, "failure")), ("check_failed", [lens]))
            self.assertEqual(reading(stopped, check("in_progress", 3, None)), ("awaiting_checks", [lens]))
            # A run of a lower id than the stopped one supersedes it too: an id orders no runs (trials/P-65.json).
            self.assertEqual(reading(dict(stopped, run_id=4), check("success", 3, "success")), "issue_approval")
        # Every run of the Lens stopped: unreadable, alone, beside another stopped run, or in one run with a passing check.
        for given in ((cancelled,), (cancelled, check("failure", 4, "cancelled")), (cancelled, check("cancelled", 1, "cancelled")),
                      (check("success", 1, "cancelled"),), (check("success", 1, "timed_out"),), (check("success", 1, "cancelled"), check("success", 4, "timed_out")),
                      (timed_out, check("failure", 4, "timed_out"))):
            self.assertEqual(reading(*given), ("check_unreadable", [lens]), given)
        # A run never passes itself over, and stopped runs never pass each other over: beside a check with no run, two
        # stopped runs read as before.
        self.assertEqual(reading(cancelled, check("success", 1, "success")), ("check_unreadable", [lens]))
        self.assertEqual(reading(cancelled, check("failure", 4, "cancelled"), dict(base)), ("check_failed", [lens]))
        # A failing check whose suite has not concluded is a wait, beside another run that passed too; concluded, it fails.
        self.assertEqual(reading(check("failure", 3, None)), ("awaiting_checks", [lens]))
        self.assertEqual(reading(check("failure", 1, None), check("success", 3, "success")), ("awaiting_checks", [lens]))
        self.assertEqual(reading(check("failure", 3, "failure")), ("check_failed", [lens]))
        # A queued item reads past waits, but never past that one: a suite that never concludes would leave the failure
        # unread in the queue. It leaves the queue as a failure does (decision 0026).
        queued = go(facts(checks=GREEN[:i] + [check("failure", 3, None)] + GREEN[i + 1:], queue=True, reviews=APPROVED), REVIEWED)
        self.assertEqual((queued["reason"], queued["evidence"], queued.get("action")), ("check_failed", [lens], "dequeue"))
        waiting = go(facts(checks=GREEN[:i] + [check("in_progress", 3, None)] + GREEN[i + 1:], queue=True, reviews=APPROVED), REVIEWED)
        self.assertEqual(waiting["reason"], "in_merge_queue")
        # A suite word GitHub does not give is no reading of a suite: the Lens is unreadable, never passed.
        self.assertEqual(reading(cancelled, check("success", 3, "banana")), ("check_unreadable", [lens]))
        for word in ("success", "failure", "neutral", "action_required", "stale", "skipped", "startup_failure"):
            self.assertEqual(reading(check("success", 3, word)), "issue_approval", word)
        # The other side: a completed failure in a run not cancelled still sticks, beside a later run that passed; and a
        # failing duplicate job in a run not cancelled fails the Lens beside its passing twin (decision 0104).
        self.assertEqual(reading(check("failure", 1, "failure"), check("success", 3, "success")), ("check_failed", [lens]))
        self.assertEqual(reading(check("failure", 3, "failure"), check("success", 3, "failure")), ("check_failed", [lens]))
        # A check that lacks either field is never superseded and never supersedes: it reads as before (the Factory
        # Builder's ruling (B)). Nor does a check no workflow ran, whose run is null.
        bare = dict(base, conclusion="failure")
        no_suite = {k: v for k, v in check("success", 3, "success").items() if k != "suite_conclusion"}
        no_run = {k: v for k, v in check("success", 3, "success").items() if k != "run_id"}
        for given in ((bare, check("success", 3, "success")), (cancelled, dict(base)), (cancelled, no_suite), (cancelled, no_run),
                      (cancelled, check("success", None, "success")), (check("failure", None, "cancelled"), check("success", 3, "success"))):
            self.assertEqual(reading(*given), ("check_failed", [lens]), given)
        # A run's suite is shared across Lenses: given two conclusions on the head, under another Lens's check too, it is
        # no reading of it (Astra).
        other = next(c for j, c in enumerate(GREEN) if j != i and c["workflow"] is not None)
        crossed = GREEN[:i] + [cancelled, check("success", 3, "success")] + GREEN[i + 1:]
        crossed = [dict(other, run_id=1, suite_conclusion="failure") if c is GREEN[GREEN.index(other)] else c for c in crossed]
        d = go(facts(checks=crossed), REVIEWED)
        self.assertEqual(d["reason"], "check_unreadable")
        # A run given two suite conclusions is no reading of it, so no check of it is passed over by another run (Muse).
        for twin in ("success", None):
            self.assertEqual(reading(cancelled, check("success", 1, twin), check("success", 5, "success")), ("check_unreadable", [lens]))
        # A check on the head whose run or suite is in another form, under a name no Lens reads, may be of the stopped
        # run: no run is passed over beside it (cubic, CodeAnt).
        work = dict(base, name="work", conclusion="cancelled")
        for wrong in (dict(work, run_id=1, suite_conclusion="banana"), dict(work, run_id="1", suite_conclusion="cancelled")):
            self.assertEqual(reading(cancelled, check("success", 3, "success"), wrong), ("check_unreadable", [lens]), wrong)
        # Only a failing check waits for its suite: one that gave no verdict, its suite not concluded, is unreadable.
        self.assertEqual(reading(check("neutral", 3, None)), ("check_unreadable", [lens]))
        # A field in its own form is read first, whatever the other says, a null run among them.
        for wrong in (dict(base, conclusion="success", run_id=None, suite_conclusion=""), dict(base, conclusion="success", run_id=None, suite_conclusion=1),
                      {k: v for k, v in check("success", 0, "success").items() if k != "suite_conclusion"},
                      {k: v for k, v in check("success", 3, "").items() if k != "run_id"}):
            self.assertEqual(reading(wrong), ("check_unreadable", [lens]), wrong)
        # Either field in any form but its own leaves the Lens unreadable, never read as none.
        for wrong in (check("success", 0, "success"), check("success", "3", "success"), check("success", True, "success"),
                      check("success", 3, ""), check("success", 3, 1)):
            self.assertEqual(reading(wrong), ("check_unreadable", [lens]), wrong)

    def test_a_check_is_matched_to_a_lens_by_its_check_name_alone(self):  # I-13, I-27
        # The facts carry each check run under the name GitHub gives it, and a Lens is the check the configuration
        # names for it, exactly. A job that its own App runs under the Lens's own name, or under the check's name in
        # another case or with space around it, is some other check: it neither passes the Lens nor makes it unreadable.
        for i, lens in enumerate(CONFIG["required_lenses"]["deterministic"]):
            others = [dict(GREEN[i], name=lens["lens"]), dict(GREEN[i], name=lens["check"].upper()),
                      dict(GREEN[i], name=" %s" % lens["check"])]
            for other in [o for o in others if o["name"] != lens["check"]]:
                for wrong_app in (False, True):
                    check = dict(other, app_id=OTHER_APP) if wrong_app else other
                    d = go(facts(checks=GREEN[:i] + [check] + GREEN[i + 1:]), REVIEWED)
                    self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"]),
                                     ("verifying", "awaiting_checks", [lens["lens"]], "nothing"), check)
                    d = go(facts(checks=GREEN[:i] + [check, dict(GREEN[i], conclusion="failure")] + GREEN[i + 1:]),
                           REVIEWED)
                    self.assertEqual((d["reason"], d["evidence"]), ("check_failed", [lens["lens"]]), check)
            # The other side: the check under its exact name passes the Lens.
            self.assertEqual(go(facts(checks=GREEN[:i] + [GREEN[i]] + GREEN[i + 1:]), REVIEWED)["action"],
                             "issue_approval", lens["lens"])

    def test_a_review_of_other_content_does_not_count(self):  # I-11, the other way round
        d = go(facts(content_id="sha256:bbbb"), REVIEWED)
        self.assertEqual(d["admit"]["intent"], "review-change")

    def test_unchanged_content_causes_no_new_review(self):  # I-11
        self.assertNotEqual(go(facts(), REVIEWED)["outcome"], "admit")


class Convergence(unittest.TestCase):
    def test_required_lens_major_finding_gates(self):
        d = go(facts(**OURS, threads=[thread()]), REVIEWED)
        self.assertEqual((d["state"], d["admit"]["role"]), ("addressing", "dev-lead"))

    def test_minor_finding_and_unrequired_lens_do_not_gate(self):
        f = facts(threads=[thread(severity="minor"), thread(tid="T2", name="coderabbit", can_write=False)])
        self.assertEqual(go(f, REVIEWED)["state"], "converged")

    def test_a_minor_security_finding_gates(self):  # FR-33, I-16: severity is never how a security defect is merged
        # A required Lens's `security` Finding gates at any severity, a dependency update's too. One with no severity
        # cannot be read at all (test_a_required_lens_thread_that_cannot_be_read_defers).
        for severity in ("minor", "info"):
            for over in (OURS, DEPENDENCY):
                f = facts(**over, threads=[thread(severity=severity, category="security")])
                d = go(f, REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "findings_open", ["T1"]),
                                 (severity, over))
                self.assertEqual(d.get("admit", {}).get("intent"), "fix-findings" if over is OURS else None, over)
        # The other side: a Finding of any other category gates by its severity alone.
        for category in ("functional", "architecture", "mechanical", "uncategorised"):
            f = facts(threads=[thread(severity="minor", category=category)])
            self.assertEqual(go(f, REVIEWED)["state"], "converged", category)

    def test_a_security_finding_from_a_lens_that_is_not_required_does_not_gate(self):  # FR-32
        # A Lens outside the required set gates only when a required Lens adopts its Finding, whatever the category.
        for severity in ("blocking", "minor"):
            f = facts(threads=[thread(name="coderabbit", can_write=False, severity=severity, category="security")])
            self.assertEqual(go(f, REVIEWED)["state"], "converged", severity)
        # Adopted, it is the required Lens's own, and gates.
        adopted = [thread(name="coderabbit", can_write=False, severity="minor", category="security"),
                   thread(tid="T2", severity="minor", category="security")]
        d = go(facts(threads=adopted), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["evidence"]), ("addressing", "findings_open", ["T2"]))

    def test_a_required_lens_thread_that_cannot_be_read_defers(self):  # I-13, FR-33
        # Whether a required Lens's thread gates is read from its category and severity, and a security Finding gates
        # at any severity. Either missing, null, or a word the Kernel does not know could hide one: nothing converges,
        # nothing is admitted, and the item is the Maintainer's to see, as for a review that cannot be read.
        unreadable = [{"category": None}, {"category": "Security"}, {"category": "security "}, {"category": "secret"},
                      {"severity": None}, {"severity": "Minor"}, {"severity": "critical"},
                      {"category": None, "severity": None}, "category", "severity"]
        for bad in unreadable:
            th = thread(severity="minor", category="security")
            if isinstance(bad, str):
                del th[bad]
            else:
                th.update(bad)
            for reviews in ([], APPROVED):
                d = go(facts(reviews=reviews, threads=[thread(tid="T0", severity="minor"), th]), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 (None, "thread_unreadable", ["T1"], "defer", "needs_you"), (bad, reviews))
            # It is read after what needs no thread, a Hold among them, and before a model review is admitted.
            self.assertEqual(go(facts(label_events=[labelled("factory:hold")], threads=[th]))["reason"], "human_hold", bad)
            self.assertEqual(go(facts(threads=[th]))["reason"], "thread_unreadable", bad)
            # A model Lens's thread is read whatever the class, as it gates whatever the class.
            self.assertEqual(go(facts(**DEPENDENCY, threads=[th]))["reason"], "thread_unreadable", bad)
        # The other side: every category and severity the schema names can be read, and one resolved is not read.
        for category in ("functional", "security", "architecture", "delivery", "reliability", "requirements",
                         "mechanical", "uncategorised", "human"):
            for severity in ("blocking", "major", "minor", "info"):
                d = go(facts(threads=[thread(severity=severity, category=category)]), REVIEWED)
                self.assertNotEqual(d["reason"], "thread_unreadable", (category, severity))
        # One resolved is not read, but for the category of one the queue App resolved, which decides whether it closes.
        for resolved in (thread(severity=None, category=None, resolved=True, resolved_by=MAINTAINER),
                         thread(severity=None, resolved=True)):
            self.assertEqual(go(facts(threads=[resolved]), REVIEWED)["state"], "converged", resolved)
        # A Lens that is not required gates nothing, and may write both only as prose; a person's thread has no
        # severity, and gates whatever it says.
        advisory = thread(name="coderabbit", can_write=False, severity=None, category=None)
        self.assertEqual(go(facts(threads=[advisory]), REVIEWED)["state"], "converged")
        person = thread(kind="human", name="don-petry", severity=None, category=None)
        self.assertEqual(go(facts(threads=[person]), REVIEWED)["reason"], "human_finding")

    def test_after_the_author_it_is_the_owners_turn(self):
        runs = REVIEWED + [run(role="dev-lead", intent="fix-findings", at="2026-10-11T12:20:00Z", name="r2")]
        d = go(facts(threads=[thread()]), runs)
        self.assertEqual((d["state"], d["reason"]), ("adjudicating", "adjudication_needs_person"))

    def test_the_owners_turn_calls_a_person_and_admits_no_run(self):  # issue 2771
        # Whoever opened the pull request, under a Pause or none, and at counts a Run would be held at.
        table = json.loads((ROOT / "config" / "feed.json").read_text())
        many = LIMITS["max_runs_per_item"]
        spent = [run(conclusion="failure", outcome="capacity", at=at(30 + i), name="e%d" % i) for i in range(many)]
        rounds = [r for i in range(LIMITS["max_rounds"]) for r in (
            run(intent="adjudicate-findings", at=at(21 + 2 * i), name="o%d" % i),
            run(role="dev-lead", intent="fix-findings", at=at(22 + 2 * i), name="a%d" % i))]
        threads = [thread(), thread(tid="T2", category="security")]
        for whose in (OURS, AGENT, {}):
            for runs in (ANSWERED, ANSWERED + spent, ANSWERED + rounds):
                for paused in (False, True, None):
                    d = go(facts(**whose, threads=threads), runs, ctx=context(paused=paused))
                    self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"], "admit" in d),
                                     ("adjudicating", "adjudication_needs_person", ["T1", "T2"], "nothing", "needs_you", False),
                                     (whose, runs, paused))
                    self.assertEqual(feed.next_actor(d, table), "maintainer")
                    self.assertEqual(feed.asked(d, table)["choices"], ["resolve_thread", "close"])
        # The author's turn comes first, a person's stuck thread after; and a queued item leaves the queue for it.
        d = go(facts(**OURS, threads=threads + [thread(tid="T3", at=at(25))]), ANSWERED)
        self.assertEqual((d["reason"], d["evidence"], d["outcome"]), ("findings_open", ["T3"], "admit"))
        d = go(facts(**OURS, queue=True, reviews=APPROVED, threads=threads), ANSWERED)
        self.assertEqual((d["reason"], d["evidence"], d.get("action")), ("gate_open", ["T1", "T2"], "dequeue"))
        # Each act offered ends it, on a thread of either kind.
        for th in threads:
            done = dict(th, resolved=True, resolved_by=MAINTAINER)
            self.assertEqual(go(facts(**OURS, threads=[done]), ANSWERED)["reason"], "approval_due", th)
            self.assertEqual(go(facts(**OURS, threads=[th], state="closed"), ANSWERED)["state"], "closed", th)
        # A ruling the Lens accepted is still the Kernel's to resolve.
        self.assertEqual(go(facts(**OURS, threads=[thread(ruling="accepted")]), ANSWERED)["reason"], "resolve_due")

    def test_an_answer_that_is_new_content_still_goes_to_the_owner(self):
        # Found by the simulator: the fix pushes new content, so "the last Run on this content"
        # is the re-review, and the thread was never judged.
        runs = [run(),
                run(role="dev-lead", intent="fix-findings", at="2026-10-11T12:20:00Z", name="r2"),
                run(content="sha256:bbbb", at="2026-10-11T12:30:00Z", name="r3")]
        d = go(facts(content_id="sha256:bbbb", threads=[thread()]), runs)
        self.assertEqual((d["state"], d["reason"]), ("adjudicating", "adjudication_needs_person"))

    def test_a_rejected_answer_returns_to_the_author(self):
        runs = REVIEWED + [run(role="dev-lead", intent="fix-findings", at="2026-10-11T12:20:00Z", name="r2"),
                           run(intent="adjudicate-findings", at="2026-10-11T12:25:00Z", name="r3")]
        d = go(facts(**OURS, threads=[thread()]), runs)
        self.assertEqual((d["state"], d["admit"]["role"]), ("addressing", "dev-lead"))

    def test_a_fix_its_lenss_own_review_rejects_returns_to_the_author(self):  # issue 2724
        # No adjudication follows a fix: the Lens's review of the new content rules on its thread, and one it rejected
        # is the author's again. The review must have succeeded after the answer, and be the thread's Lens's own.
        fixed = [run(), run(role="dev-lead", intent="fix-findings", at="2026-10-11T12:20:00Z", name="r2")]
        # Ruled after every answer, so the review alone decides.
        rejected = thread(ruling="rejected", ruled_at="2026-10-11T12:50:00Z")
        again = run(content="sha256:bbbb", at="2026-10-11T12:30:00Z", name="r3")
        d = go(facts(**OURS, content_id="sha256:bbbb", threads=[rejected]), fixed + [again])
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["admit"]["role"], d["admit"]["intent"]),
                         ("addressing", "findings_open", ["T1"], "dev-lead", "fix-findings"))
        # A review before the answer, though on its content, ruled on no answer; nor does another Lens's, or one that
        # failed, after it.
        before = dict(again, started_at="2026-10-11T12:19:00Z")
        for other in ([], [dict(again, started_at="2026-10-11T12:20:00Z")], [dict(again, role="other-lens")],
                      [dict(again, conclusion="failure")]):
            d = go(facts(**OURS, content_id="sha256:bbbb", threads=[rejected]), fixed + [before] + other)
            self.assertEqual((d["state"], d["reason"]), ("adjudicating", "adjudication_needs_person"), other)
        # A review between two answers ruled on the first alone.
        late = run(role="dev-lead", intent="fix-findings", content="sha256:bbbb", at="2026-10-11T12:40:00Z", name="r4")
        d = go(facts(**OURS, content_id="sha256:bbbb", threads=[rejected]), fixed + [again, late])
        self.assertEqual((d["state"], d["reason"]), ("adjudicating", "adjudication_needs_person"))
        # A ruling of none stays the owner's, and one accepted is the Kernel's to resolve. A review is never shown a
        # security Finding, so a ruling on one is no review's, whatever the facts carry.
        for th, reason in ((dict(rejected, ruling=None), "adjudication_needs_person"), (thread(ruling="accepted"), "resolve_due"),
                           (dict(rejected, category="security"), "adjudication_needs_person")):
            d = go(facts(**OURS, content_id="sha256:bbbb", threads=[th]), fixed + [again])
            self.assertEqual(d["reason"], reason, th)

    def test_a_ruling_from_before_the_last_answer_hands_no_thread_back(self):  # issue 2756
        # A thread resolved, then reopened before its Lens's next review, was not shown to it: its ruling is an older Run's.
        fixed = [run(), run(role="dev-lead", intent="fix-findings", at="2026-10-11T12:20:00Z", name="r2"),
                 run(content="sha256:bbbb", at="2026-10-11T12:30:00Z", name="r3")]
        twice = fixed[:2] + [run(role="dev-lead", intent="fix-findings", at="2026-10-11T12:25:00Z", name="r4"), fixed[2]]
        undated = thread(ruling="rejected")
        del undated["ruled_at"]

        def turn(runs, th):
            d = go(facts(**OURS, content_id="sha256:bbbb", threads=[th]), runs)
            return d["state"], d["reason"]
        for runs, at in ((fixed, "2026-10-11T12:20:01Z"), (fixed, "2026-10-11T12:30:00Z"), (twice, "2026-10-11T12:25:01Z")):
            self.assertEqual(turn(runs, thread(ruling="rejected", ruled_at=at)), ("addressing", "findings_open"), at)
        for runs, at in ((fixed, "2026-10-11T12:16:00Z"), (fixed, "2026-10-11T12:20:00Z"), (twice, "2026-10-11T12:22:00Z"),
                         (fixed, None)):
            self.assertEqual(turn(runs, thread(ruling="rejected", ruled_at=at)), ("adjudicating", "adjudication_needs_person"), at)
        self.assertEqual(turn(fixed, undated), ("adjudicating", "adjudication_needs_person"))

    def test_an_answered_human_thread_waits_for_that_person(self):
        runs = REVIEWED + [run(role="dev-lead", intent="fix-findings", at="2026-10-11T12:20:00Z", name="r2")]
        d = go(facts(threads=[thread(kind="human", name="don-petry", severity=None)]), runs)
        self.assertEqual((d["outcome"], d["reason"], d["attention"]), ("nothing", "awaiting_human", "needs_you"))

    def test_approval_is_issued_only_when_converged(self):  # I-9
        d = go(facts(), REVIEWED)
        self.assertEqual((d["outcome"], d["action"], d["content_id"]), ("act", "issue_approval", "sha256:aaaa"))

    def test_approved_content_is_enqueued(self):
        rv = [review()]
        self.assertEqual(go(facts(reviews=rv), REVIEWED)["action"], "enqueue")

    def test_an_approval_of_other_content_does_not_stand(self):
        rv = [review(commit="c0", content="sha256:0000")]
        self.assertEqual(go(facts(reviews=rv), REVIEWED)["action"], "issue_approval")

    def test_an_approval_from_before_a_reopening_never_stands(self):  # issue 378, trials/P-7.reopened.json
        # GitHub takes an approval of a closed pull request, and reads it approved again once the pull request is
        # reopened with no push. An approval submitted before the last reopening may have been given while it was
        # closed: it never stands, and the Kernel issues the approval again. One submitted after it stands.
        rv = [review(at="2026-10-11T12:15:00Z")]
        self.assertNotEqual(go(facts(reviews=rv), REVIEWED).get("action"), "issue_approval")
        for reopened, stands in (("2026-10-11T12:20:00Z", False), ("2026-10-11T12:15:00Z", False),
                                 ("2026-10-11T12:10:00Z", True), (None, True)):
            f = facts(reviews=rv, last_reopened_at=reopened)
            self.assertEqual(derive.standing_approval(f, CONFIG) is not None, stands, reopened)
            self.assertEqual(go(f, REVIEWED).get("action") == "issue_approval", not stands, reopened)
        # A reopening's time that cannot be read leaves the reviews unread: the Kernel defers, and approves nothing.
        for unreadable in ("", "yesterday", 12345, True, "missing"):
            f = facts(reviews=rv, last_reopened_at=unreadable)
            if unreadable == "missing":
                del f["last_reopened_at"]
            d = go(f, REVIEWED)
            self.assertNotIn(d.get("action"), ("issue_approval", "enqueue"), unreadable)
            self.assertTrue(derive.unreadable_reviews(f, CONFIG), unreadable)
        # Whether it was reopened is read from the timeline: on a timeline not read whole, no approval stands.
        f = facts(reviews=rv)
        f["complete"] = dict(f["complete"], timeline=False)
        self.assertIsNone(derive.standing_approval(f, CONFIG))
        # Nor on one cut at its bound, or said cut in a form that is no truth value, whatever the flag claims (Muse).
        for cut in (True, None, "true", 0):
            self.assertIsNone(derive.standing_approval(facts(reviews=rv, timeline_bounded=cut), CONFIG), cut)
        self.assertIsNotNone(derive.standing_approval(facts(reviews=rv, timeline_bounded=False), CONFIG))

    def test_a_description_edited_after_the_approval_holds_until_a_person_approves(self):  # issue 519, trials/P-58.json
        # P-58: every edit of the description moves its last editedAt, a reviewer App's too, and nothing else does. An
        # approval covers the diff alone, so an edit after it, whoever made it, holds the item and asks a person.
        rv = [review(at="2026-10-11T12:15:00Z")]
        d = go(facts(reviews=rv, description_edited_at="2026-10-11T12:20:00Z"), REVIEWED)
        self.assertEqual((d["outcome"], d["reason"], d["attention"], d["evidence"]),
                         ("hold", "description_edited_after_approval", "needs_you", ["2026-10-11T12:20:00Z"]))
        # An edit in the approval's second may have followed it: held. One before the approval, or none, holds nothing.
        d = go(facts(reviews=rv, description_edited_at="2026-10-11T12:15:00Z"), REVIEWED)
        self.assertEqual(d["reason"], "description_edited_after_approval")
        for edited in ("2026-10-11T12:10:00Z", None):
            self.assertEqual(go(facts(reviews=rv, description_edited_at=edited), REVIEWED)["action"], "enqueue", edited)
        # A person with write access who approves after the edit has read it: the approver's approval stands again.
        # One in the edit's second, or by someone without write access, is not that.
        for person, enqueued in ((review(kind="human", name="don-petry", at="2026-10-11T12:25:00Z"), True),
                                 (review(kind="human", name="don-petry", at="2026-10-11T12:20:00Z"), False),
                                 (review(kind="human", name="stranger", can_write=False, at="2026-10-11T12:25:00Z"), False),
                                 (review(kind="human", name="don-petry", state="commented", at="2026-10-11T12:25:00Z"), False)):
            d = go(facts(reviews=rv + [person], description_edited_at="2026-10-11T12:20:00Z"), REVIEWED)
            self.assertEqual(d.get("action") == "enqueue", enqueued, person)
        # The edit is measured against the first approval since a person last looked, never the latest: a push that
        # brings an approval of new content, or a dismissal and a fresh approval, clears nothing.
        pushed = [review(commit="c0", content="sha256:0000", at="2026-10-11T12:15:00Z"), review(at="2026-10-11T12:25:00Z")]
        dismissed = [review(state="dismissed", dismissed_from="approved", dismissed_by=dict(AUTHOR_APP),
                            at="2026-10-11T12:15:00Z"), review(at="2026-10-11T12:25:00Z")]
        for again in (pushed, dismissed):
            d = go(facts(reviews=again, description_edited_at="2026-10-11T12:20:00Z"), REVIEWED)
            self.assertEqual((d["outcome"], d["reason"]), ("hold", "description_edited_after_approval"), again)
        # A person's look, an approval or an outsider's admission, starts it again: an edit after the look and before
        # the next approval holds nothing; one after that approval holds.
        looked = rv + [review(kind="human", name="don-petry", at="2026-10-11T12:30:00Z"), review(at="2026-10-11T12:35:00Z")]
        for edited, held in (("2026-10-11T12:32:00Z", False), ("2026-10-11T12:40:00Z", True)):
            d = go(facts(reviews=looked, description_edited_at=edited), REVIEWED)
            self.assertEqual(d["reason"] == "description_edited_after_approval", held, edited)
        # With no machine approval at all, an edit after a person's look comes before the first approval: it holds
        # nothing, and the approval is issued.
        d = go(facts(reviews=[review(kind="human", name="don-petry", at="2026-10-11T12:05:00Z")],
                     description_edited_at="2026-10-11T12:10:00Z"), REVIEWED)
        self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"))
        # With no approval since the look, the one before it may still be merged on: an edit after the look holds.
        stale = rv + [review(kind="human", name="don-petry", at="2026-10-11T12:25:00Z")]
        d = go(facts(reviews=stale, description_edited_at="2026-10-11T12:30:00Z"), REVIEWED)
        self.assertEqual(d["reason"], "description_edited_after_approval")
        # An admission is a look on an outsider's pull request alone: on any other, a person's factory:admit clears
        # nothing.
        d = go(facts(reviews=rv, label_events=[labelled("factory:admit", at="2026-10-11T12:25:00Z")],
                     description_edited_at="2026-10-11T12:20:00Z"), REVIEWED)
        self.assertEqual(d["reason"], "description_edited_after_approval")
        # An approval in the second of the look came after it, as far as can be told: it anchors a later edit.
        same = [review(kind="human", name="don-petry", at="2026-10-11T12:05:00Z"), review(at="2026-10-11T12:05:00Z"),
                review(commit="c0", content="sha256:0000", at="2026-10-11T12:20:00Z")]
        d = go(facts(reviews=same, description_edited_at="2026-10-11T12:10:00Z"), [run(at="2026-10-11T12:00:00Z")])
        self.assertEqual(d["reason"], "description_edited_after_approval")
        # An outsider's admitted pull request, approved, then the outsider's own edit: held, as the Lifecycle declares a
        # stranger may hold it (I-28 as narrowed). On an outsider's the anchor is the person's look itself, so an edit
        # between the admission and the first approval holds too; one before the admission was what the person read.
        outside = {"class": "outside", "author": "stranger", "last_pusher": "stranger"}
        admitted = [labelled("factory:admit", at="2026-10-11T12:05:00Z")]
        for edited, held in (("2026-10-11T12:20:00Z", True), ("2026-10-11T12:10:00Z", True), ("2026-10-11T12:05:00Z", True),
                             ("2026-10-11T12:03:00Z", False)):
            d = go(facts(**outside, label_events=admitted, reviews=rv, description_edited_at=edited), REVIEWED)
            self.assertEqual((d["state"], d["reason"] == "description_edited_after_approval"), ("held" if held else "converged", held), edited)
        # Only a person's admission is a look: an App's, or a removal, after the edit clears nothing. A person's approval
        # after it, dismissed since, was a look all the same.
        for later in (labelled("factory:admit", AUTHOR_APP, at="2026-10-11T12:25:00Z"),
                      labelled("factory:admit", at="2026-10-11T12:25:00Z", action="unlabeled")):
            f = facts(**outside, label_events=admitted + [later], reviews=rv)
            self.assertEqual(derive.description_anchor(f, "2026-10-11T12:20:00Z", runs=[]), "2026-10-11T12:05:00Z", later)
        looked_then_dismissed = rv + [review(kind="human", name="don-petry", state="dismissed", dismissed_from="approved",
                                             dismissed_by=dict(AUTHOR_APP), at="2026-10-11T12:25:00Z")]
        d = go(facts(**outside, label_events=admitted, reviews=looked_then_dismissed, description_edited_at="2026-10-11T12:20:00Z"),
               REVIEWED)
        self.assertNotEqual(d["reason"], "description_edited_after_approval")
        # One a person dismissed was taken back: the edit holds still.
        taken_back = rv + [review(kind="human", name="don-petry", state="dismissed", dismissed_from="approved",
                                  dismissed_by={"kind": "human", "name": "colleague", "can_write": True}, at="2026-10-11T12:25:00Z")]
        d = go(facts(**outside, label_events=admitted, reviews=taken_back, description_edited_at="2026-10-11T12:20:00Z"),
               REVIEWED)
        self.assertEqual(d["reason"], "description_edited_after_approval")
        # Its twin, the Factory's own pull request: the same edit after a person's look and before the first approval
        # holds nothing, so reviewer Apps' early edits leave the Factory's work to go on.
        own = rv + [review(kind="human", name="don-petry", at="2026-10-11T12:05:00Z")]
        own[0] = review(at="2026-10-11T12:15:00Z")
        d = go(facts(**AGENT, reviews=own, description_edited_at="2026-10-11T12:10:00Z"), REVIEWED)
        self.assertEqual(d.get("action"), "enqueue")
        # A queued item leaves the queue on it.
        d = derive.derive(facts(reviews=rv, queue=True, description_edited_at="2026-10-11T12:20:00Z"), REVIEWED, CONFIG)
        self.assertEqual((d["state"], d["reason"], d.get("dequeue")), ("held", "description_edited_after_approval", True))
        # An edit time that cannot be read lets nothing through, and nor does none given: the port reads the edits, so a
        # snapshot that leaves the field out is short, never one with no edit (decision 0140).
        for unreadable in ("", "yesterday", 12345, True, "missing"):
            f = facts(reviews=rv, description_edited_at=unreadable)
            if unreadable == "missing":
                del f["description_edited_at"]
            d = go(f, REVIEWED)
            self.assertEqual((d["outcome"], d["reason"], d["attention"]), ("defer", "description_unreadable", "needs_you"), unreadable)

    def test_an_approval_is_anchored_at_the_act_that_read_the_description(self):  # issue 195, decision 0140
        # The approving act reads the description after its Run starts and before its approval lands: an edit between
        # the two is measured against the Run's start, so it holds. A machine user's approval with no act's Run is the
        # browser's where a record of the item began before it, anchored at its own time (decision 0046); one with no
        # record as old as it holds, as nothing shows when it read.
        approval = review(at="2026-10-11T12:15:00Z")
        act = run(intent="issue-approval", at="2026-10-11T12:14:00Z", name="r2")
        acted = REVIEWED + [act]
        self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:14:30Z", runs=acted),
                         "2026-10-11T12:14:00Z")
        for edited, held in (("2026-10-11T12:14:30Z", True), ("2026-10-11T12:14:00Z", True), ("2026-10-11T12:13:00Z", False)):
            d = go(facts(reviews=[approval], description_edited_at=edited), acted)
            self.assertEqual(d["reason"] == "description_edited_after_approval", held, edited)
        # Of two acts on its content, the latest made before the approval read last: an edit between them held nothing.
        twice = REVIEWED + [run(intent="issue-approval", at="2026-10-11T12:12:00Z", name="r2"), dict(act, run="r3")]
        self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:13:00Z", runs=twice),
                         "2026-10-11T12:14:00Z")
        self.assertEqual(go(facts(reviews=[approval], description_edited_at="2026-10-11T12:13:00Z"), twice).get("action"),
                         "enqueue")
        # A re-run keeps its dispatch and moves its start: the act is timed by when it was made, so a re-run after the
        # approval leaves the edit between its read and its approval held.
        rerun = dict(act, started_at="2026-10-11T12:30:00Z", dispatched_at="2026-10-11T12:14:00Z")
        self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:14:30Z", runs=REVIEWED + [rerun]),
                         "2026-10-11T12:14:00Z")
        d = go(facts(reviews=[approval], description_edited_at="2026-10-11T12:14:30Z"), REVIEWED + [rerun])
        self.assertEqual(d["reason"], "description_edited_after_approval")
        # A re-run whose dispatch was not read may be the act that read, made before it: nothing shows when, so it holds.
        unread = dict(act, started_at="2026-10-11T12:30:00Z", rerun_by_dispatcher=False)
        # The records are always given: with none, the anchor would be the approval's own time, which issue 608 ended.
        with self.assertRaisesRegex(TypeError, "runs"):
            derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:10:00Z")
        self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:10:00Z", runs=REVIEWED + [unread]), "")
        d = go(facts(reviews=[approval], description_edited_at="2026-10-11T12:10:00Z"), REVIEWED + [unread])
        self.assertEqual(d["reason"], "description_edited_after_approval")
        # A first attempt's start is its own: a later act with no dispatch read, not a re-run, is a later act.
        later_act = dict(act, run="r3", started_at="2026-10-11T12:30:00Z")
        self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:14:30Z", runs=acted + [later_act]),
                         "2026-10-11T12:14:00Z")
        # So too a re-run whose dispatch is no time, and a record whose time cannot be read at all, which never raises.
        for odd in (dict(act, started_at="2026-10-11T12:30:00Z", dispatched_at="2026-02-30T12:14:00Z", rerun_by_dispatcher=None),
                    dict(run(at="2026-02-30T12:00:00Z"), run="r9"),
                    dict(run(at="2026-02-30T12:00:00Z"), run="r9", dispatched_at="2026-10-11T12:20:00Z")):
            self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:10:00Z", runs=acted + [odd]), "", odd)
            d = go(facts(reviews=[approval], description_edited_at="2026-10-11T12:10:00Z"), acted + [odd])
            self.assertEqual(d["reason"], "description_edited_after_approval", odd)
        # A record reaches back by when its jobs began, which the item's lane holds after a running act's end: one
        # made while an act ran, whose record's start is when it was made (trials/P-44.json), and begun after the
        # approval (trials/P-64.json), shows nothing of when it read. Nor does one that has not begun, one that never
        # began, one whose jobs were not read or whose beginning is no time (decision 0204), and none of them raises.
        during = [dict(run(at="2026-10-11T12:16:00Z"), dispatched_at="2026-10-11T12:14:30Z")]
        self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:10:00Z", runs=during), "")
        made = run(at="2026-10-11T12:14:30Z")
        for waited in (dict(made, began_at="2026-10-11T12:15:01Z"), dict(made, began_at=None), dict(made, began_at="soon"),
                       dict(made, began_at=7), dict(made, began_at="2026-10-11T12:14:60Z"), dict(made, began_at="2026-10-11T12:14:00Z"),
                       {k: v for k, v in made.items() if k != "began_at"}):
            self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:10:00Z", runs=[waited]), "",
                             waited)
            d = go(facts(reviews=[approval], description_edited_at="2026-10-11T12:10:00Z"), [waited])
            self.assertEqual((d["outcome"], d["reason"]), ("hold", "description_edited_after_approval"), waited)
        # One said to have begun before it was made, as no run does, shows nothing either: a record made after the
        # approval is no record older than the act's. A re-run keeps its dispatch, so its first attempt's job, begun
        # before its last attempt started, is a beginning (decision 0193).
        odd = dict(run(at="2026-10-11T12:16:00Z"), began_at="2026-10-11T12:15:00Z")
        self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:10:00Z", runs=[odd]), "")
        d = go(facts(reviews=[approval], description_edited_at="2026-10-11T12:10:00Z"), [odd])
        self.assertEqual((d["outcome"], d["reason"]), ("hold", "description_edited_after_approval"))
        again = dict(odd, dispatched_at="2026-10-11T12:14:00Z", rerun_by_dispatcher=False)
        self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:10:00Z", runs=[again]),
                         "2026-10-11T12:15:00Z")
        # An act on other content, or one that began after the approval, is not the one that read it: the approval is
        # the browser's, anchored at its own time, so the same edit holds nothing.
        for other in (run(intent="issue-approval", content="sha256:0000", at="2026-10-11T12:14:00Z", name="r2"),
                      dict(run(intent="issue-approval", at="2026-10-11T12:20:00Z", name="r2"), dispatched_at="2026-10-11T12:20:00Z"),
                      run(intent="review-change", at="2026-10-11T12:14:00Z", name="r2")):
            d = go(facts(reviews=[approval], description_edited_at="2026-10-11T12:14:30Z"), REVIEWED + [other])
            self.assertEqual(d.get("action"), "enqueue", other)
            self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:14:30Z", runs=REVIEWED + [other]),
                             "2026-10-11T12:15:00Z", other)
        # The browser's approval, after a record of the item, is anchored at its own time, a record in its own second
        # among them; an edit before it holds nothing, one after it holds.
        for records in (REVIEWED, [run(at="2026-10-11T12:15:00Z")]):
            self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:14:30Z", runs=records),
                             "2026-10-11T12:15:00Z", records)
            d = go(facts(reviews=[approval], description_edited_at="2026-10-11T12:14:30Z"), records)
            self.assertEqual(d.get("action"), "enqueue", records)
        # With no record as old as the approval, an act's Run may be past retention: any edit holds, one before it too,
        # until a person approves after the edit.
        later = [run(at="2026-10-11T12:16:00Z")]
        self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:10:00Z", runs=later), "")
        d = go(facts(reviews=[approval], description_edited_at="2026-10-11T12:10:00Z"), later)
        self.assertEqual((d["outcome"], d["reason"]), ("hold", "description_edited_after_approval"))
        looked = [approval, review(kind="human", name="don-petry", at="2026-10-11T12:20:00Z")]
        self.assertEqual(go(facts(reviews=looked, description_edited_at="2026-10-11T12:10:00Z"), later).get("action"),
                         "enqueue")
        # Only this item's records count, as old as the approval or not.
        elsewhere = dict(run(at="2026-10-11T12:00:00Z"), item={"repo": "combsmith/other", "number": 9})
        self.assertEqual(derive.description_anchor(facts(reviews=[approval]), "2026-10-11T12:10:00Z", runs=later + [elsewhere]), "")
        # The Kernel always gives the records, none among them, so an approval with no record holds an edit there too;
        # and nothing but derive calls the anchor, always with the records, which have no default (issues 195 and 608).
        bare = copy.deepcopy(CONFIG)
        bare["required_lenses"]["model"] = []
        d = derive.derive(facts(reviews=[approval], description_edited_at="2026-10-11T12:10:00Z"), [], bare)
        self.assertEqual((d["state"], d["reason"]), ("held", "description_edited_after_approval"))
        calls = []
        for folder in ("kernel", "harness", "controller", "adapters", "tools"):
            for path in walk.files(ROOT, folder):
                if path.suffix == ".py":
                    calls += [(path.name, node) for node in ast.walk(ast.parse(path.read_text()))
                              if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", None))
                              == "description_anchor"]
        self.assertEqual([name for name, _ in calls], ["derive.py"])
        self.assertTrue(all(any(k.arg == "runs" for k in node.keywords) for _, node in calls))

    def test_approver_is_never_the_author_or_last_pusher(self):  # I-26
        for who in ("author", "last_pusher"):
            d = go(facts(**{who: "donpetry-bot"}), REVIEWED)
            self.assertEqual((d["outcome"], d["reason"]), ("hold", "approver_is_author_or_last_pusher"))

    def test_an_unreadable_last_pusher_lets_nothing_through(self):  # I-13, I-26, decision 0005
        # The last pusher is read from the head branch's activity (P-28). When its newest entry is not the head commit,
        # or there is none, the port gives null: nobody can be named, and an approval might be the pusher's own.
        for value in (None, "", "missing"):
            f = facts(last_pusher=value)
            if value == "missing":
                del f["last_pusher"]
            d = go(f, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                             (None, "last_pusher_unreadable", [], "defer", "needs_you"), value)
            self.assertNotIn("action", d)
            # A queued item leaves the queue, as it does on every other unreadable fact.
            d = go(dict(f, queue=True, reviews=APPROVED), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"], d["action"]), ("last_pusher_unreadable", "act", "dequeue"), value)
            # Read before the Lenses and before a conflict, which admit the author's fix Run: a push nobody can name
            # admits nothing either.
            for over in ({"checks": with_check(0, "failure")}, {"mergeable": False}):
                d = go(dict(f, **over), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["outcome"]), (None, "last_pusher_unreadable", "defer"),
                                 (value, over))
            # A dependency update is never excused the model review on a pusher nobody can name.
            f = facts(**dict(DEPENDENCY, last_pusher=value))
            if value == "missing":
                del f["last_pusher"]
            d = go(f)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), (None, "last_pusher_unreadable", "defer"), value)
        # The other side. A person pushed last (trials/P-28.json): the approver's own push holds, another's converges.
        d = go(facts(last_pusher=CONFIG["approver"]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "approver_is_author_or_last_pusher", "hold"))
        d = go(facts(last_pusher="a-colleague"), REVIEWED)
        self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"))
        # An App pushed last (trials/P-28.app.json, trials/P-7.json): its bot login is read as any name is, and the
        # machine user's approval of its push counts.
        d = go(facts(last_pusher="combsmith-sf-trial-author[bot]"), REVIEWED)
        self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"))
        d = go(facts(**dict(DEPENDENCY, last_pusher=DEPENDENCY["author"])))
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]),
                         ("converged", "approval_due", "act", "issue_approval"))


class Acceptance(unittest.TestCase):
    """Convergence's fourth condition (§4.2 item 4, §4.8, I-31): where the item has an acceptance contract, every
    criterion has passing evidence on this content. The facts carry the contract's criteria by id and each result read
    for one, with the content it was given on; an item with no contract carries none, and converges as it always did."""

    BOTH = [evidence("AC-1"), evidence("AC-2")]

    def test_with_a_contract_it_converges_only_when_every_criterion_has_passing_evidence(self):  # I-31
        # No evidence yet, or for one criterion of two: a wait for the evidence, like a Lens that has not reported. It
        # needs no Run, and is the Maintainer's to see only once it has waited past its limit.
        for given, lacking in (([], ["AC-1", "AC-2"]), ([evidence("AC-1")], ["AC-2"]), ([evidence("AC-2")], ["AC-1"])):
            d = go(facts(acceptance=contract(results=given)), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                             ("verifying", "acceptance_evidence_missing", lacking, "nothing", "review"), given)
            # An approval that already stands does not pass over it.
            d = go(facts(acceptance=contract(results=given), reviews=APPROVED), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"]), ("acceptance_evidence_missing", "nothing"), given)
        # The other side: every criterion passing on this content converges, and the approval is issued, then enqueued.
        d = go(facts(acceptance=contract(results=self.BOTH)), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]),
                         ("converged", "approval_due", "act", "issue_approval"))
        d = go(facts(acceptance=contract(results=self.BOTH), reviews=APPROVED), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approved", "enqueue"))
        # One criterion, passing, is a whole contract too.
        d = go(facts(acceptance=contract(["AC-7"], [evidence("AC-7")])), REVIEWED)
        self.assertEqual(d["reason"], "approval_due")

    def test_evidence_for_other_content_does_not_count(self):  # I-31
        # Evidence given on earlier content says nothing of this content, passing or failing.
        old = "sha256:0000"
        for given, lacking in (([evidence("AC-1", content=old), evidence("AC-2", content=old)], ["AC-1", "AC-2"]),
                               ([evidence("AC-1"), evidence("AC-2", content=old)], ["AC-2"]),
                               ([evidence("AC-1"), evidence("AC-2", "failing", old)], ["AC-2"])):
            d = go(facts(acceptance=contract(results=given), reviews=APPROVED), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"]),
                             ("verifying", "acceptance_evidence_missing", lacking, "nothing"), given)
        # The other side: a failure on earlier content does not hold content that passes now.
        given = self.BOTH + [evidence("AC-1", "failing", old)]
        self.assertEqual(go(facts(acceptance=contract(results=given)), REVIEWED)["reason"], "approval_due")

    def test_a_failing_criterion_goes_back_to_the_author(self):  # I-31
        # A failing result on this content is readable and decisive, as a failed check is: the author's fix Run.
        for given in ([evidence("AC-1", "failing"), evidence("AC-2")], [evidence("AC-1", "failing")],
                      # Two results for one criterion on this content that disagree: the failure is read.
                      self.BOTH + [evidence("AC-1", "failing")], [evidence("AC-1", "failing")] + self.BOTH):
            d = go(facts(**OURS, acceptance=contract(results=given)), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                             ("addressing", "acceptance_failed", ["AC-1"], "admit", "failed"), given)
            self.assertEqual(d["admit"], {"role": "dev-lead", "intent": "fix-findings", "content_id": "sha256:aaaa"})
        # A failure is read before a criterion still waiting for its evidence.
        d = go(facts(acceptance=contract(results=[evidence("AC-2", "failing")])), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("acceptance_failed", ["AC-2"]))
        # Every criterion that failed is named, in the contract's order.
        d = go(facts(acceptance=contract(["AC-1", "AC-2", "AC-3"], [evidence("AC-3", "failing"), evidence("AC-2"),
                                                                     evidence("AC-1", "failing")])), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("acceptance_failed", ["AC-1", "AC-3"]))
        # The fix Run is a Run like any other: a Run in progress holds the item.
        busy = [run(role="dev-lead", intent="fix-findings", status="in_progress", at=at(20), name="r2")]
        d = go(facts(acceptance=contract(results=[evidence("AC-1", "failing")])), REVIEWED + busy)
        self.assertEqual((d["reason"], d["outcome"], d["attention"]), ("acceptance_failed", "nothing", "working"))

    def test_an_item_with_no_contract_converges_as_it_did(self):  # I-31, the other way round
        # No contract, as the facts carry it: the fourth condition asks nothing, and every other reading is unchanged.
        for runs, reason in (((), "awaiting_review"), (REVIEWED, "approval_due")):
            self.assertEqual(go(facts(acceptance=None), runs)["reason"], reason)
        self.assertEqual(go(facts(acceptance=None, reviews=APPROVED), REVIEWED)["action"], "enqueue")

    def test_acceptance_is_read_after_every_other_condition_of_convergence(self):  # §4.2
        # The first three conditions are read first, whatever the evidence says: a failed check, a check or a review not
        # yet reported and an open gate each give their own reading. The contract's own identity, whether a person
        # approved it, unchanged, and whether it can be read, comes before them all, and admits nothing
        # (test_no_run_is_admitted_on_a_contract_not_approved, test_an_unreadable_contract_admits_nothing); its evidence
        # comes here.
        for acceptance in (contract(), contract(results=[evidence("AC-1", "failing")])):
            cases = [(facts(acceptance=acceptance, checks=with_check(0, "failure")), (), "check_failed"),
                     (facts(acceptance=acceptance, checks=with_check(0, "pending")), (), "awaiting_checks"),
                     (facts(acceptance=acceptance), (), "awaiting_review"),
                     (facts(acceptance=acceptance, threads=[thread()]), REVIEWED, "findings_open"),
                     (facts(acceptance=acceptance, label_events=[labelled("factory:hold")]), REVIEWED, "human_hold")]
            for f, runs, reason in cases:
                self.assertEqual(go(f, runs)["reason"], reason, (acceptance, reason))
        # And before the Hold for an approver who is the author: that Hold is about the approval, which is issued only
        # on what has converged.
        d = go(facts(acceptance=contract(), last_pusher=CONFIG["approver"]), REVIEWED)
        self.assertEqual(d["reason"], "acceptance_evidence_missing")
        d = go(facts(acceptance=contract(results=self.BOTH), last_pusher=CONFIG["approver"]), REVIEWED)
        self.assertEqual(d["reason"], "approver_is_author_or_last_pusher")

    def test_unreadable_acceptance_never_converges(self):  # I-13, I-31
        # A contract, an approval of one, or a result on this content, that the Kernel cannot read could hide a criterion
        # with no passing evidence, or a contract no person approved: it defers, for the Maintainer, since a port that
        # misreads does not mend itself. A fact read from outside is never given a default, so facts that say nothing of
        # a contract are not "no contract", and a contract that says nothing of its approval or its head is not one
        # unapproved or deleted.
        def bad(**over):
            return dict(contract(results=self.BOTH), **over)

        def without(name):
            return {k: v for k, v in bad().items() if k != name}

        def approval(results=None, **over):
            return dict(contract(results=self.BOTH if results is None else results),
                        approved=dict(contract()["approved"], **over))

        def criteria(*listed):
            # Each with AC-1 passing alone, so that nothing but the criteria is unreadable.
            return approval([evidence("AC-1")], criteria=[{"id": "AC-1", "kind": "test"}] + list(listed))

        def by(**over):
            return approval(by=dict(MAINTAINER, **over))

        unreadable = {
            "missing": "missing", "not an object": ["AC-1"], "an empty object": {},
            "with no results": without("results"), "with no head": without("head"),
            "with no approval": without("approved"),
            "an approval that is no object": bad(approved=["AC-1"]),
            "an approval with no criteria": approval([], criteria=[]),
            "an approval's criteria that are no list": approval(criteria="AC-1"),
            "an approval with no list of criteria": {"approved": {"digest": DIGEST, "by": dict(MAINTAINER)},
                                                     "head": DIGEST, "results": []},
            "a criterion named twice": criteria({"id": "AC-1", "kind": "test"}),
            "a criterion named twice, of another kind": criteria({"id": "AC-1", "kind": "human"}),
            "a criterion that is no object": criteria("AC-2"),
            "a criterion that is no name": criteria({"id": None, "kind": "test"}),
            "an empty name": criteria({"id": "", "kind": "test"}),
            "a criterion in another form": criteria({"id": "ac-2", "kind": "test"}),
            "a criterion with no number": criteria({"id": "AC-", "kind": "test"}),
            "a criterion's number in other digits": criteria({"id": "AC-2a", "kind": "test"}),
            "a criterion with no id": criteria({"kind": "test"}),
            "a criterion with no kind": criteria({"id": "AC-2"}),
            "a kind the Kernel does not know": criteria({"id": "AC-2", "kind": "manual"}),
            "a kind in capitals": criteria({"id": "AC-2", "kind": "Test"}),
            "a kind that is no word": criteria({"id": "AC-2", "kind": None}),
            "an approval with no digest": {"approved": {"by": dict(MAINTAINER), "criteria": [{"id": "AC-1",
                                                                                            "kind": "test"}]},
                                           "head": DIGEST, "results": []},
            "an empty digest": approval(digest=""), "a digest with no hash": approval(digest="sha256:"),
            "a digest in capitals": approval(digest=DIGEST.upper().replace("SHA256", "sha256")),
            "a digest of another kind": approval(digest="md5:" + DIGEST[len("sha256:"):]),
            "a digest cut short": approval(digest=DIGEST[:-1]), "a digest of a few digits": approval(digest="sha256:c0de"),
            "a digest padded": approval(digest=DIGEST + "0"),
            "an approval with no commit": bad(approved={k: v for k, v in contract()["approved"].items() if k != "commit"}),
            "an approval on an empty commit": approval(commit=""), "an approval on no commit": approval(commit=None),
            "a digest that is no text": approval(digest=None),
            "an approval by a name alone": approval(by=MAINTAINER["name"]),
            "an approval by nobody": approval(by=None),
            "an approval by a kind the Kernel does not know": by(kind="bot"),
            "an approval by a person named like an App's bot": by(name="don-petry[bot]"),
            "an approval by the machine user under another name": by(kind="machine_user"),
            "an approval whose access is not true or false": by(can_write="yes"),
            "an empty head": bad(head=""), "a head with no hash": bad(head="sha256:"),
            "a head in capitals": bad(head=DIGEST.upper().replace("SHA256", "sha256")),
            "a head that is no text": bad(head=1), "a head cut short": bad(head=DIGEST[:-1]),
            "a head of a few digits": bad(head="sha256:c0de"), "a head padded": bad(head=DIGEST + "0"),
            "results that are no list": bad(results=None),
            "a result that is no object": bad(results=self.BOTH + ["AC-1"]),
            "a result for a criterion the contract does not name": bad(results=self.BOTH + [evidence("AC-9")]),
            "a result naming no criterion": bad(results=self.BOTH + [evidence(None)]),
            "a result naming an empty criterion": bad(results=self.BOTH + [evidence("", content="sha256:0000")]),
            "a result naming a criterion that is no name": bad(results=self.BOTH + [evidence(["AC-1"])]),
            "a result in words": bad(results=self.BOTH + [evidence("AC-1", "skipped")]),
            "a result in capitals": bad(results=[evidence("AC-1", "PASSING"), evidence("AC-2")]),
            "no result": bad(results=self.BOTH + [{"criterion": "AC-1", "content_id": "sha256:aaaa",
                                                   "check": dict(REPORTER)}]),
            "no check": bad(results=self.BOTH + [{"criterion": "AC-1", "content_id": "sha256:aaaa",
                                                  "result": "passing"}]),
            "a check that is no object": bad(results=self.BOTH + [dict(evidence("AC-1"), check="verify")]),
            "no content": bad(results=self.BOTH + [{"criterion": "AC-1", "result": "passing", "check": dict(REPORTER)}]),
            "content that is no hash": bad(results=self.BOTH + [evidence("AC-1", content=None)]),
            # A content id in any other form than the schema's could be this content misread: it is no earlier one.
            "an empty content id": bad(results=self.BOTH + [evidence("AC-1", "failing", content="")]),
            "a content id with no hash": bad(results=self.BOTH + [evidence("AC-1", "failing", content="sha256:")]),
            "a content id in capitals": bad(results=self.BOTH + [evidence("AC-1", "failing", content="sha256:AAAA")]),
            "a content id of another kind": bad(results=self.BOTH + [evidence("AC-1", "failing", content="md5:aaaa")]),
        }
        for name, acceptance in unreadable.items():
            for reviews in ([], APPROVED):
                f = facts(acceptance=acceptance, reviews=reviews)
                if acceptance == "missing":
                    del f["acceptance"]
                d = go(f, REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 (None, "acceptance_unreadable", [], "defer", "needs_you"), name)
                self.assertNotIn("action", d)
        # The other side: the same contract read whole converges, and so does one whose approval is a colleague's.
        self.assertEqual(go(facts(acceptance=bad()), REVIEWED)["reason"], "approval_due")
        self.assertEqual(go(facts(acceptance=approval(by=COLLEAGUE)), REVIEWED)["reason"], "approval_due")

    def test_only_this_contents_results_are_judged(self):  # I-31, the ruling on #17
        # A result on earlier content is not read past its content and criterion ids: a criterion the contract no longer
        # lists, as after a waiver or a revision, or a word the Kernel does not know, there makes nothing unreadable.
        old = "sha256:0000"
        # Nor is who reported it: a result there from another App, or with no check at all, says nothing of this content.
        for earlier in ([evidence("AC-2", "failing", old)], [evidence("AC-9", "passing", old)],
                        [evidence("AC-1", "neutral", old)], [{"criterion": "AC-2", "content_id": old}],
                        [evidence("AC-1", content=old, check=dict(REPORTER, app_id=OTHER_APP))],
                        [{"criterion": "AC-1", "content_id": old, "result": "passing"}]):
            d = go(facts(acceptance=contract(["AC-1"], [evidence("AC-1")] + earlier)), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), ("converged", "approval_due"), earlier)
        # The other side: the same result on this content makes the contract unreadable.
        for now in ([evidence("AC-2", "failing")], [evidence("AC-9")], [evidence("AC-1", "neutral")]):
            d = go(facts(acceptance=contract(["AC-1"], [evidence("AC-1")] + now)), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), (None, "acceptance_unreadable"), now)

    def test_an_acceptance_read_cut_at_its_bound_defers_on_its_own_code_and_calls_a_person(self):  # issue 986, record 0234
        # The issue a pull request closes was commented past the port's bound: more comments never bring it back, and an
        # outsider can bring it about, so the pull request defers on its own code, before any list read short, and calls
        # a person; queued, it is taken out, as for any read short.
        cut = dict(facts()["complete"], acceptance=False)
        for reviews in ([], APPROVED):
            for short in ((), ("threads",), ("timeline",)):
                d = go(facts(acceptance_bounded=True, reviews=reviews, complete=dict(cut, **{s: False for s in short})),
                       REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 (None, "acceptance_bounded", ["acceptance"], "defer", "needs_you"), (reviews, short))
        d = go(facts(acceptance_bounded=True, queue=True, reviews=APPROVED, complete=cut), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"], d.get("action"), d["attention"]),
                         ("acceptance_bounded", "act", "dequeue", "needs_you"))
        # The cut decides, whatever the completeness flag claims beside it.
        self.assertEqual(go(facts(acceptance_bounded=True), REVIEWED)["reason"], "acceptance_bounded")
        # The other side: not cut, its read short defers as facts_incomplete, needing no person, and read whole it
        # converges.
        self.assertEqual(go(facts(acceptance_bounded=False, complete=cut), REVIEWED)["reason"], "facts_incomplete")
        self.assertEqual(go(facts(acceptance_bounded=False), REVIEWED)["reason"], "approval_due")
        # Absent, as in facts read before the field, an eval set's among them, it is not cut (the one default).
        for complete, reason in ((facts()["complete"], "approval_due"), (cut, "facts_incomplete")):
            f = facts(complete=complete)
            del f["acceptance_bounded"]
            self.assertEqual(go(f, REVIEWED)["reason"], reason, complete)
        # Present but no truth value, it cannot be read: a gap in acceptance, read short or whole, never a convergence.
        for bounded in (None, "true", 1, 0, [], {}):
            for complete in (facts()["complete"], cut):
                d = go(facts(acceptance_bounded=bounded, complete=complete, reviews=APPROVED), REVIEWED)
                self.assertEqual((d["reason"], d["evidence"], d["attention"]), ("facts_incomplete", ["acceptance"], "none"),
                                 (bounded, complete))
        # A merged or closed pull request is what it is, cut or not.
        for state in ("merged", "closed"):
            self.assertEqual(go(facts(acceptance_bounded=True, complete=cut, state=state), REVIEWED)["reason"], state)

    def test_a_bound_pull_request_whose_closing_references_name_another_issue_calls_a_person(self):  # issue 1185
        # Its author's description names an issue it is not bound to, and no pass mends that: it defers on its own code,
        # before any list read short and whatever complete.acceptance claims, and calls a person; queued, it is taken out.
        short = dict(facts()["complete"], acceptance=False)
        for reviews in ([], APPROVED):
            for read in (False, True):      # an acceptance read short or whole, beside another list read short
                for others in ((), ("reviews",), ("threads",), ("timeline",)):
                    d = go(facts(closes_another_issue=True, reviews=reviews,
                                 complete=dict(short, acceptance=read, **{s: False for s in others})), REVIEWED)
                    self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                     (None, "closes_another_issue", ["acceptance"], "defer", "needs_you"), (reviews, read, others))
        d = go(facts(closes_another_issue=True, queue=True, reviews=APPROVED, complete=short), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"], d.get("action"), d["attention"]),
                         ("closes_another_issue", "act", "dequeue", "needs_you"))
        self.assertEqual(go(facts(closes_another_issue=True), REVIEWED)["reason"], "closes_another_issue")
        # As it is for a pull request whose facts name the issue it was opened for (Astra).
        d = go(facts(closes_another_issue=True, opened_for=36, issue_stands="open", complete=short), REVIEWED)
        self.assertEqual((d["reason"], d["attention"]), ("closes_another_issue", "needs_you"))
        # A cut acceptance read beside it is said first; a cut timeline after it.
        self.assertEqual(go(facts(closes_another_issue=True, acceptance_bounded=True, complete=short),
                            REVIEWED)["reason"], "acceptance_bounded")
        self.assertEqual(go(facts(closes_another_issue=True, timeline_bounded=True,
                                  complete=dict(short, timeline=False)), REVIEWED)["reason"], "closes_another_issue")
        # The other side: false, its read short defers as facts_incomplete, needing no person, and read whole it
        # converges; absent, as in facts read before the field, it is false.
        self.assertEqual(go(facts(closes_another_issue=False, complete=short), REVIEWED)["reason"], "facts_incomplete")
        self.assertEqual(go(facts(closes_another_issue=False), REVIEWED)["reason"], "approval_due")
        for complete, reason in ((facts()["complete"], "approval_due"), (short, "facts_incomplete")):
            f = facts(complete=complete)
            del f["closes_another_issue"]
            self.assertEqual(go(f, REVIEWED)["reason"], reason, complete)
        # Present but no truth value, it cannot be read: a gap in acceptance, read short or whole, never a convergence.
        for named in (None, "true", 1, 0, [], {}):
            for complete in (facts()["complete"], short):
                d = go(facts(closes_another_issue=named, complete=complete, reviews=APPROVED), REVIEWED)
                self.assertEqual((d["reason"], d["evidence"], d["attention"]), ("facts_incomplete", ["acceptance"], "none"),
                                 (named, complete))
        # Beside another list read short, the gap is added to it (Astra).
        d = go(facts(closes_another_issue=None, complete=dict(facts()["complete"], threads=False)), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("facts_incomplete", ["acceptance", "threads"]))
        # A merged or closed pull request is what it is.
        for state in ("merged", "closed"):
            self.assertEqual(go(facts(closes_another_issue=True, complete=short, state=state), REVIEWED)["reason"], state)

    def test_a_contract_read_short_is_incomplete(self):  # I-13, I-20, the ruling on #17
        # Whether the contract, or that there is none, was read in full is `complete.acceptance`, read with the other
        # flags: a read short defers as facts_incomplete, a wait that needs no person. No contract read short is not
        # "no contract": it converges nothing. Only a full read confirms that there is none.
        short = dict(facts()["complete"], acceptance=False)
        for acceptance in (None, contract(), contract(results=self.BOTH)):
            for reviews in ([], APPROVED):
                d = go(facts(acceptance=acceptance, reviews=reviews, complete=short), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 (None, "facts_incomplete", ["acceptance"], "defer", "none"), acceptance)
        # The other side: read in full, no contract converges, and so does a contract with every criterion passing.
        for acceptance in (None, contract(results=self.BOTH)):
            self.assertEqual(go(facts(acceptance=acceptance), REVIEWED)["reason"], "approval_due")


    def test_a_contract_no_person_approved_is_a_hold(self):  # I-29, decision 0007
        # The head is the author's: the contract that counts is the one a person approved, at one commit. None approved,
        # or one approved by anyone who is not a person, is a Hold for the Maintainer, whatever its evidence says, and it
        # takes a queued item out. The machine user's approval, or an App's, approves no contract, as with an admission.
        for by in (None, MACHINE, AUTHOR_APP, REVIEWER_APP, ADVISORY, STRANGER):
            for given in ([], self.BOTH, [evidence("AC-1", "failing")]):
                d = go(facts(acceptance=contract(results=given, by=by)), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 ("held", "contract_not_approved", [], "hold", "needs_you"), (by, given))
            d = go(facts(acceptance=contract(results=self.BOTH, by=by), queue=True, reviews=APPROVED), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]),
                             ("held", "contract_not_approved", "act", "dequeue"), by)
        # Nor does a person's approving review of the content, or of the commit, where the facts name no approval at all.
        for reviews in ([review(kind="human", name=MAINTAINER["name"])],
                        [review(kind="human", name=MAINTAINER["name"], content="sha256:c0c0", commit=COMMIT)]):
            d = go(facts(acceptance=contract(results=self.BOTH, by=None), reviews=reviews, **AGENT), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), ("held", "contract_not_approved"), reviews)
        # Nor does a person's review under the same name: the approval is read as the approver's, of the kind it names.
        for by in (REVIEWER_APP, ADVISORY, STRANGER):
            namesake = review(kind="human", name=by["name"], content="sha256:c0c0", commit=COMMIT)
            d = go(facts(acceptance=contract(results=self.BOTH, by=by), reviews=[namesake], armed=False), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), ("held", "contract_not_approved"), by)
        # The other side: a person approved it, the Maintainer or a colleague, and it converges, then stays queued.
        for by in (MAINTAINER, COLLEAGUE):
            self.assertEqual(go(facts(acceptance=contract(results=self.BOTH, by=by)), REVIEWED)["reason"],
                             "approval_due", by)
            d = go(facts(acceptance=contract(results=self.BOTH, by=by), queue=True, reviews=APPROVED), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), ("queued", "in_merge_queue"), by)

    def test_a_contract_changed_since_its_approval_is_a_hold(self):  # I-29, I-30
        # A digest covers the contract and every path it protects, so a push that edits a test the contract names changes
        # it. A head whose digest differs from the one approved is a Hold until a person approves again, and so is a head
        # with no contract at all: a deleted contract is a change, never "no contract".
        for head in ("sha256:" + "0" * 64, DIGEST[:-1] + "f", None):
            for given in ([], self.BOTH, [evidence("AC-1", "failing")]):
                d = go(facts(acceptance=contract(results=given, head=head)), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 ("held", "contract_changed", [], "hold", "needs_you"), (head, given))
            d = go(facts(acceptance=contract(results=self.BOTH, head=head), queue=True, reviews=APPROVED), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]),
                             ("held", "contract_changed", "act", "dequeue"), head)
            # A contract no person approved is read first: nothing was approved for it to differ from.
            d = go(facts(acceptance=contract(results=self.BOTH, by=None, head=head)), REVIEWED)
            self.assertEqual(d["reason"], "contract_not_approved", head)
        # The other side: the head's contract is the one approved, and it converges.
        self.assertEqual(go(facts(acceptance=contract(results=self.BOTH, head=DIGEST)), REVIEWED)["reason"],
                         "approval_due")

    def test_a_criterion_no_lens_may_report_is_a_hold(self):  # issue 1699
        # Nothing can ever pass a criterion whose kind has no reporter, so it holds for a person, admitting no Run,
        # rather than waiting on a Lens that never comes. Read after a result from anyone, which defers.
        table = json.loads((ROOT / "config" / "feed.json").read_text())
        nobody = config(acceptance_reporters=dict(CONFIG["acceptance_reporters"], test="pr-review"))
        cases = [(contract([("AC-1", kind), "AC-2"], [evidence("AC-2")]), None, ["AC-1"])
                 for kind in ("scenario", "mutation", "static", "role")]
        cases += [(contract(), config(acceptance_reporters={}), ["AC-1", "AC-2"]),
                  (contract([("AC-1", "human"), "AC-2"]), nobody, ["AC-2"])]
        for acceptance, cfg, lacking in cases:
            for over, runs in (({}, REVIEWED), (dict(mergeable=False), REVIEWED), ({}, ())):
                d = go(facts(acceptance=acceptance, **over), runs, cfg=cfg)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 ("held", "acceptance_no_reporter", lacking, "hold", "needs_you"), (acceptance, over))
                self.assertNotIn("admit", d)
            self.assertEqual(feed.next_actor(d, table), "maintainer")
            d = go(facts(acceptance=acceptance, queue=True, reviews=APPROVED), REVIEWED, cfg=cfg)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]),
                             ("held", "acceptance_no_reporter", "act", "dequeue"), acceptance)
            # A contract no person approved, or one changed since, is read first.
            for unapproved, hold in ((dict(acceptance, approved=None), "contract_not_approved"),
                                     (dict(acceptance, head=None), "contract_changed")):
                self.assertEqual(go(facts(acceptance=unapproved), REVIEWED, cfg=cfg)["reason"], hold)
        # A reported criterion still lacking its result holds as well; a sibling's result from anyone but its reporter
        # still defers first.
        d = go(facts(acceptance=contract(["AC-1", ("AC-2", "scenario")])), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["evidence"]), ("held", "acceptance_no_reporter", ["AC-2"]))
        stranger = [evidence("AC-1", check=dict(REPORTER, app_id=OTHER_APP))]
        d = go(facts(acceptance=contract(["AC-1", ("AC-2", "scenario")], stranger)), REVIEWED)
        self.assertEqual((d["state"], d["reason"]), (None, "acceptance_unreadable"))
        asked = {row["reason"]: row for row in table["decision_required"]}
        self.assertEqual((asked["acceptance_no_reporter"]["question"], asked["acceptance_no_reporter"]["choices"]),
                         ("a_criterion_has_no_reporter", ["approve_contract", "fix_the_source", "close"]))
        # The other side: a human criterion has no reporter and waits for a person; a kind the configuration names a
        # required deterministic Lens for waits for its result.
        d = go(facts(acceptance=contract([("AC-1", "human"), "AC-2"], [evidence("AC-2")]), **AGENT), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("acceptance_needs_person", ["AC-1"]))
        named = config(acceptance_reporters=dict(CONFIG["acceptance_reporters"], scenario="verify"))
        d = go(facts(acceptance=contract([("AC-1", "scenario"), "AC-2"], [evidence("AC-2")])), REVIEWED, cfg=named)
        self.assertEqual((d["state"], d["reason"], d["evidence"]), ("verifying", "acceptance_evidence_missing", ["AC-1"]))

    def test_no_run_is_admitted_on_a_contract_not_approved(self):  # I-29
        # Every implementing Run is barred until a person has approved the contract, and while the head differs from it.
        # Each reason that admits a Run otherwise holds instead under either Hold; a conflict and a person's Finding admit
        # none. Read after a foreign check, which admits nothing either.
        person = thread(kind="human", name=COLLEAGUE["name"], severity=None)
        cases = [(dict(mergeable=False), REVIEWED, "conflict"),
                 (dict(checks=with_check(0, "failure")), (), "check_failed"),
                 (dict(threads=[thread()]), REVIEWED, "findings_open"),
                 (dict(threads=[person]), REVIEWED, "human_finding"),
                 ({}, (), "awaiting_review")]
        for over, runs, reason in cases:
            for given in ([], [evidence("AC-1", "failing")]):
                d = go(facts(**OURS, acceptance=contract(results=given), **over), runs)
                admits = "nothing" if reason in ("conflict", "human_finding") else "admit"    # issue 2735
                self.assertEqual((d["reason"], d["outcome"]), (reason, admits), (reason, given))
                for acceptance, hold in ((contract(results=given, by=None), "contract_not_approved"),
                                         (contract(results=given, head=None), "contract_changed"),
                                         (contract(["AC-1", ("AC-2", "scenario")], given), "acceptance_no_reporter")):
                    d = go(facts(acceptance=acceptance, **over), runs)
                    self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", hold, "hold"), (reason, given))
                    self.assertNotIn("admit", d)
        # A failing criterion itself: the author's fix Run only on the contract a person approved, unchanged.
        failing = [evidence("AC-1", "failing")]
        d = go(facts(**OURS, acceptance=contract(results=failing)), REVIEWED)
        self.assertEqual((d["reason"], d["admit"]["intent"]), ("acceptance_failed", "fix-findings"))
        for acceptance in (contract(results=failing, by=None), contract(results=failing, head="sha256:" + "0" * 64)):
            self.assertEqual(go(facts(acceptance=acceptance), REVIEWED)["outcome"], "hold")
        # A check another App posted under a Lens's name is read first: it admits nothing either, and only a push clears it.
        d = go(facts(acceptance=contract(by=None), checks=GREEN + [dict(GREEN[0], app_id=OTHER_APP)]))
        self.assertEqual((d["reason"], d["outcome"]), ("check_unreadable", "defer"))

    def test_a_result_counts_only_from_the_reporter_its_kind_names(self):  # I-10, FR-30
        # Any App with checks: write can report a result, the implementing Role's own among them, and GitHub Actions runs
        # any job a pull request adds. A result counts only from the check of the Lens the configuration names for its
        # criterion's kind, read as that Lens's check is: its name, from its App and its workflow file. Any other is
        # unreadable, read before any failure, and the Decision says which App or file it came from, as for a check.
        scan = next(lens for lens in CONFIG["required_lenses"]["deterministic"] if lens["lens"] == "secret-scan")
        codeql = next(lens for lens in CONFIG["required_lenses"]["deterministic"] if lens["workflow"] is None)
        cases = [("AC-1:from_app:%d" % OTHER_APP, dict(REPORTER, app_id=OTHER_APP)),
                 ("AC-1:from_app:%d" % codeql["app_id"],
                  {"name": codeql["check"], "app_id": codeql["app_id"], "workflow": None}),
                 ("AC-1:from_app:unreadable", dict(REPORTER, app_id=str(REPORTER["app_id"]))),
                 ("AC-1:from_app:unreadable", {"name": REPORTER["name"], "workflow": REPORTER["workflow"]}),
                 ("AC-1:from_workflow:%s" % OTHER_WORKFLOW, dict(REPORTER, workflow=OTHER_WORKFLOW)),
                 ("AC-1:from_workflow:%s" % scan["workflow"],
                  {"name": scan["check"], "app_id": scan["app_id"], "workflow": scan["workflow"]}),
                 ("AC-1:from_workflow:unreadable", dict(REPORTER, workflow=None)),
                 ("AC-1:from_workflow:unreadable", dict(REPORTER, workflow=REPORTER["workflow"] + "\n")),
                 ("AC-1:from_workflow:unreadable", {"name": REPORTER["name"], "app_id": REPORTER["app_id"]}),
                 ("AC-1:from_another_check", dict(REPORTER, name="mutants")),
                 ("AC-1:from_another_check", dict(REPORTER, name=REPORTER["name"].upper())),
                 ("AC-1:from_another_check", dict(REPORTER, name=REPORTER["name"] + " ")),
                 ("AC-1:from_another_check", {"app_id": REPORTER["app_id"], "workflow": REPORTER["workflow"]})]
        for shown, check in cases:
            for given in ([evidence("AC-1", check=check), evidence("AC-2")],
                          # beside a pass from its reporter
                          self.BOTH + [evidence("AC-1", check=check)],
                          # failing, and beside a failure from its reporter: read before any failure
                          [evidence("AC-1", "failing", check=check), evidence("AC-2")],
                          [evidence("AC-1", "failing"), evidence("AC-1", check=check), evidence("AC-2")]):
                for reviews in ([], APPROVED):
                    d = go(facts(acceptance=contract(results=given), reviews=reviews), REVIEWED)
                    self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                     (None, "acceptance_unreadable", [shown], "defer", "needs_you"), (check, given))
                    self.assertNotIn("action", d)
            # On a queued item it takes it out.
            d = go(facts(acceptance=contract(results=self.BOTH + [evidence("AC-1", check=check)]), queue=True,
                         reviews=APPROVED), REVIEWED)
            self.assertEqual((d["reason"], d["evidence"], d["action"]), ("acceptance_unreadable", [shown], "dequeue"))
        # Each such result is named once, in the order given, and so is each criterion's.
        other = dict(REPORTER, app_id=OTHER_APP)
        given = [evidence("AC-2", check=other), evidence("AC-1", check=dict(REPORTER, workflow=OTHER_WORKFLOW)),
                 evidence("AC-2", "failing", check=other)]
        d = go(facts(acceptance=contract(results=given)), REVIEWED)
        self.assertEqual(d["evidence"], ["AC-2:from_app:%d" % OTHER_APP, "AC-1:from_workflow:%s" % OTHER_WORKFLOW])
        # The other side: from its reporter a result counts, passing or failing.
        self.assertEqual(go(facts(acceptance=contract(results=self.BOTH)), REVIEWED)["reason"], "approval_due")
        d = go(facts(acceptance=contract(results=[evidence("AC-1", "failing"), evidence("AC-2")])), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("acceptance_failed", ["AC-1"]))

    def test_a_kind_with_no_reporter_cannot_pass(self):  # I-10
        # No Lens reports a criterion of kind scenario, mutation, static or role yet: a result for one, from any check,
        # is unreadable, so such a contract converges nothing until the configuration names its reporter.
        for kind in ("scenario", "mutation", "static", "role"):
            for check in (REPORTER, dict(REPORTER, app_id=OTHER_APP)):
                for result in ("passing", "failing"):
                    given = [evidence("AC-1", result, check=check), evidence("AC-2")]
                    d = go(facts(acceptance=contract([("AC-1", kind), "AC-2"], given)), REVIEWED)
                    self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                     (None, "acceptance_unreadable", ["AC-1:no_reporter"], "defer", "needs_you"),
                                     (kind, check, result))
            # With no result, nothing can ever pass it: a Hold (issue 1699).
            d = go(facts(acceptance=contract([("AC-1", kind), "AC-2"], [evidence("AC-2")])), REVIEWED)
            self.assertEqual((d["reason"], d["evidence"]), ("acceptance_no_reporter", ["AC-1"]), kind)
            # The other side: once the configuration names a Lens for the kind, a result from its check counts.
            given = [evidence("AC-1", check=REPORTER), evidence("AC-2")]
            named = config(acceptance_reporters=dict(CONFIG["acceptance_reporters"], **{kind: "verify"}))
            d = go(facts(acceptance=contract([("AC-1", kind), "AC-2"], given)), REVIEWED, cfg=named)
            self.assertEqual(d["reason"], "approval_due", kind)
            # A name that is no required deterministic Lens's reports nothing.
            nobody = config(acceptance_reporters=dict(CONFIG["acceptance_reporters"], **{kind: "pr-review"}))
            d = go(facts(acceptance=contract([("AC-1", kind), "AC-2"], given)), REVIEWED, cfg=nobody)
            self.assertEqual((d["reason"], d["evidence"]), ("acceptance_unreadable", ["AC-1:no_reporter"]), kind)

    def test_a_human_criterion_is_passed_only_by_a_persons_approval_of_this_content(self):  # §3.13, I-10
        # One approving review by a person, of this content, confirms every human criterion there (the Maintainer's ruling
        # of 2026-10-17). It stands until a person dismisses it: an App's dismissal ends nothing a person did (L-17), as
        # it ends no request for changes, and leaves the contract's approval standing too. The review approves no
        # content: the approver's approval still does.
        def f(reviews, given=(evidence("AC-2"),), **over):
            return facts(acceptance=contract([("AC-1", "human"), "AC-2", ("AC-3", "human")], given), reviews=reviews,
                         **dict(AGENT, **over))

        person = review(kind="human", name=MAINTAINER["name"])
        for who in (person, review(kind="human", name=COLLEAGUE["name"]), dismissed(person, REVIEWER_APP, "approved"),
                    dismissed(person, AUTHOR_APP, "approved"), dismissed(person, MACHINE, "approved")):
            d = go(f([who]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]),
                             ("converged", "approval_due", "act", "issue_approval"), who)
            self.assertEqual(go(f([who] + APPROVED), REVIEWED)["action"], "enqueue")
        # Not passed by the machine user's approval, an App's, a Lens's or a stranger's; by a person's of other content;
        # by a person's approval a person dismissed, or a request for changes or a comment an App dismissed.
        others = ([], APPROVED, [review(kind="app", name=AGENT["author"])], [review(kind="lens", name="pr-review")],
                  [review(kind="human", name="stranger", can_write=False)],
                  [review(kind="human", name=MAINTAINER["name"], content="sha256:0000")],
                  [dismissed(person, MAINTAINER, "approved")], [dismissed(person, COLLEAGUE, "approved")],
                  [dismissed(review("commented", kind="human", name=MAINTAINER["name"]), REVIEWER_APP, "commented")],
                  [review("commented", kind="human", name=MAINTAINER["name"])])
        for reviews in others:
            d = go(f(reviews), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                             ("verifying", "acceptance_needs_person", ["AC-1", "AC-3"], "nothing", "needs_you"), reviews)
        # A check's result for it is unreadable, from any check, even beside a person's approval; and whatever the
        # configuration names for the kind, only a person passes it.
        for check in (REPORTER, dict(REPORTER, app_id=OTHER_APP)):
            given = [evidence("AC-1", check=check), evidence("AC-2")]
            for cfg in (None, config(acceptance_reporters=dict(CONFIG["acceptance_reporters"], human="verify"))):
                d = go(f([person], given), REVIEWED, cfg=cfg)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"]),
                                 (None, "acceptance_unreadable", ["AC-1:no_reporter"], "defer"), check)
        # It never fails: a person objects with a request for changes, which gates as it always did.
        d = go(f([review("changes_requested", kind="human", name=MAINTAINER["name"])]), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"]), ("human_finding", "nothing"))

    def test_only_human_criteria_lacking_wait_for_a_person_and_a_reported_one_for_its_reporter(self):  # issue 1698
        # The person is asked last, once: a reported result still missing needs a push, which would end their approval.
        def f(given, reviews=(), **over):
            return facts(acceptance=contract([("AC-1", "human"), "AC-2", ("AC-3", "human")], given),
                         reviews=list(reviews), **dict(AGENT, **over))

        table = json.loads((ROOT / "config" / "feed.json").read_text())
        alone = go(f([evidence("AC-2")]), REVIEWED)
        self.assertEqual((alone["state"], alone["reason"], alone["evidence"], alone["outcome"], alone["attention"]),
                         ("verifying", "acceptance_needs_person", ["AC-1", "AC-3"], "nothing", "needs_you"))
        self.assertEqual(feed.next_actor(alone, table), "maintainer")
        beside = go(f([]), REVIEWED)
        self.assertEqual((beside["state"], beside["reason"], beside["evidence"], beside["outcome"], beside["attention"]),
                         ("verifying", "acceptance_evidence_missing", ["AC-1", "AC-2", "AC-3"], "nothing", "review"))
        self.assertEqual(feed.next_actor(beside, table), "lens")
        # A second reported criterion lacking keeps the reporter's wait though the first passed; a human one alone, the
        # person's. A failure is still read first, though only a human criterion lacks.
        def g(criteria, given):
            return facts(acceptance=contract(criteria, given), **AGENT)

        d = go(g([("AC-1", "human"), "AC-2", "AC-3"], [evidence("AC-2")]), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"], feed.next_actor(d, table)),
                         ("acceptance_evidence_missing", ["AC-1", "AC-3"], "lens"))
        d = go(g([("AC-1", "human")], []), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"], feed.next_actor(d, table)),
                         ("acceptance_needs_person", ["AC-1"], "maintainer"))
        d = go(g([("AC-1", "human"), "AC-2"], [evidence("AC-2"), evidence("AC-2", "failing")]), REVIEWED)
        self.assertEqual((d["reason"], d["evidence"]), ("acceptance_failed", ["AC-2"]))
        # A person's approval of this content passes them, and nothing waits on a person.
        person = review(kind="human", name=MAINTAINER["name"])
        d = go(f([evidence("AC-2")], [person]), REVIEWED)
        self.assertEqual((d["state"], d["reason"]), ("converged", "approval_due"))
        # Queued, a person's approval a person dismissed takes it out under the new code.
        d = go(f([evidence("AC-2")], [dismissed(person, MAINTAINER, "approved")] + APPROVED, queue=True), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"], d["action"]), ("acceptance_needs_person", "act", "dequeue"))
        asked = {row["reason"]: row for row in table["decision_required"]}
        self.assertEqual((asked["acceptance_needs_person"]["question"], asked["acceptance_needs_person"]["choices"]),
                         ("a_criterion_needs_you", ["approve", "close"]))

    def test_an_unreadable_contract_admits_nothing(self):  # I-13
        # A contract whose approval or criteria cannot be read is read early, as an unreadable fact is, so it admits no
        # Run, not even for a conflict, a failed check or an open Finding: it waits for the Maintainer.
        def approval(**over):
            return dict(contract(), approved=dict(contract()["approved"], **over))

        unread = {"an approval by the machine user under another name": approval(by=dict(MAINTAINER,
                                                                                          kind="machine_user")),
                  "an approval by someone named like an App's bot": approval(by=dict(COLLEAGUE, name="x[bot]")),
                  "an approval by an actor of no kind": approval(by={"name": "don-petry", "can_write": True}),
                  "a kind the Kernel does not know": approval(criteria=[{"id": "AC-1", "kind": "manual"}]),
                  "a kind in capitals": approval(criteria=[{"id": "AC-1", "kind": "HUMAN"}]),
                  "a criterion named twice": approval(criteria=[{"id": "AC-1", "kind": "test"},
                                                                {"id": "AC-1", "kind": "human"}])}
        cases = [(dict(mergeable=False), REVIEWED), (dict(checks=with_check(0, "failure")), ()),
                 (dict(threads=[thread()]), REVIEWED), ({}, ()), ({}, REVIEWED)]
        for name, acceptance in unread.items():
            for over, runs in cases:
                d = go(facts(acceptance=acceptance, **over), runs)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 (None, "acceptance_unreadable", [], "defer", "needs_you"), (name, over))
        # Each Hold, too, is the Maintainer's to see, and never stale however long it waits.
        later_on = later(NOW, 10 * CONFIG["lifecycle"]["stale_after_minutes"]["held"])
        for acceptance, hold in ((contract(by=None), "contract_not_approved"), (contract(head=None),
                                                                                "contract_changed")):
            d = go(facts(acceptance=acceptance), REVIEWED, context(passes_since="2026-10-11T12:00:00Z"), now=later_on)
            self.assertEqual((d["reason"], d["attention"]), (hold, "needs_you"))
        # The other side: read whole, the same contract admits the Run each case asks for.
        for over, runs in cases[1:3]:
            self.assertEqual(go(facts(**OURS, acceptance=contract(), **over), runs)["outcome"], "admit", over)

    def test_an_approval_of_the_contract_is_a_review_github_holds(self):  # I-29, decision 0007
        # The facts' word that a person approved the contract is held to a review GitHub holds: by that person, with
        # write access, approving, on the commit the contract was approved at, and not dismissed by a person. Without
        # one, no person approved anything, and the contract is not approved.
        approval = review(kind="human", name=MAINTAINER["name"], content="sha256:c0c0", commit=COMMIT)
        unheld = {"no review at all": [],
                  "a review on another commit": [dict(approval, commit="c9")],
                  "a review by another person": [dict(approval, by=dict(COLLEAGUE))],
                  "a review that only comments": [dict(approval, state="commented")],
                  "a request for changes": [dict(approval, state="changes_requested")],
                  "a review a person dismissed": [dismissed(approval, MAINTAINER, "approved")],
                  "a review a colleague dismissed": [dismissed(approval, COLLEAGUE, "approved")],
                  "a review its author can no longer write as": [dict(approval, by=dict(MAINTAINER, can_write=False))],
                  "the machine user's approval on that commit": [review(commit=COMMIT)]}
        for name, reviews in unheld.items():
            for given in ([], self.BOTH):
                d = go(facts(acceptance=contract(results=given), reviews=reviews, armed=False), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                 ("held", "contract_not_approved", "hold", "needs_you"), name)
        # The other side: that review, standing or dismissed by an App, as GitHub dismisses one as stale on a push.
        for reviews in ([approval], [dismissed(approval, REVIEWER_APP, "approved")],
                        [dismissed(approval, AUTHOR_APP, "approved")], [dict(approval, state="commented"), approval]):
            d = go(facts(acceptance=contract(results=self.BOTH), reviews=reviews, armed=False), REVIEWED)
            self.assertEqual(d["reason"], "approval_due", reviews)

    def test_every_field_of_a_review_the_kernel_reads_is_read_whole(self):  # I-13
        # The commit and content a review was given on, and who dismissed it and what it was, are read for the gate, for
        # a person's approval of the contract and for a human criterion. A review missing any of them, a person's or
        # anyone's, dismissed or not, defers for the Maintainer: never a crash, and never read as absent.
        person = review(kind="human", name=COLLEAGUE["name"])
        for rv in (person, review("commented", kind="human", name=COLLEAGUE["name"]), review()):
            for field in ("commit", "content_id", "dismissed_by", "dismissed_from"):
                broken = {k: v for k, v in rv.items() if k != field}
                for acceptance in (None, contract(results=self.BOTH),
                                   contract([("AC-1", "human"), "AC-2"], [evidence("AC-2")])):
                    d = go(facts(acceptance=acceptance, reviews=[broken], **AGENT), REVIEWED)
                    self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                     (None, "review_unreadable", "defer", "needs_you"), (rv["state"], field))
            for field, value in (("commit", ""), ("commit", None), ("content_id", "sha256:"), ("content_id", None)):
                d = go(facts(reviews=[dict(rv, **{field: value})], **AGENT), REVIEWED)
                self.assertEqual(d["reason"], "review_unreadable", (field, value))
        # The other side: read whole, each is read as it always was.
        self.assertEqual(go(facts(reviews=[person], **AGENT), REVIEWED)["reason"], "approval_due")

    def test_a_contract_whose_reporters_cannot_be_read_defers(self):  # I-13
        # Which Lens reports each kind is read from the configuration: missing, or of another shape, it could make a
        # result count from anyone, so an item with a contract defers for the Maintainer. One with none needs none.
        for reporters in ("missing", None, [], "verify", {"test": 1}, {"test": ["verify"]}):
            cfg = config()
            if reporters == "missing":
                del cfg["acceptance_reporters"]
            else:
                cfg["acceptance_reporters"] = reporters
            for over, runs in ((dict(mergeable=False), REVIEWED), ({}, REVIEWED), ({}, ())):
                d = go(facts(acceptance=contract(results=self.BOTH), **over), runs, cfg=cfg)
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                 (None, "acceptance_reporters_unreadable", "defer", "needs_you"), reporters)
            # The other side: an item with no contract reads no reporter.
            self.assertEqual(go(facts(acceptance=None), REVIEWED, cfg=cfg)["reason"], "approval_due", reporters)
        # A kind the configuration leaves out has no reporter.
        cfg = config(acceptance_reporters={})
        d = go(facts(acceptance=contract(results=self.BOTH)), REVIEWED, cfg=cfg)
        self.assertEqual((d["reason"], d["evidence"]), ("acceptance_unreadable", ["AC-1:no_reporter", "AC-2:no_reporter"]))

    def test_a_digest_is_a_whole_sha256(self):  # I-29, I-30
        # A digest of the approved contract, or of the head's, is `sha256:` and 64 lower-case hexadecimal digits. Cut
        # short, padded or in capitals, either could pass for the one approved, so the contract cannot be read.
        for digest in (DIGEST[:-1], DIGEST + "c", "sha256:c0de", DIGEST.replace("c", "C"), DIGEST[:-1] + "g"):
            for acceptance in (contract(results=self.BOTH, head=digest),
                               dict(contract(results=self.BOTH, head=digest),
                                    approved=dict(contract()["approved"], digest=digest))):
                d = go(facts(acceptance=acceptance), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["outcome"]), (None, "acceptance_unreadable", "defer"),
                                 digest)
        # The other side: a whole one is read, and compared whole.
        self.assertEqual(go(facts(acceptance=contract(results=self.BOTH)), REVIEWED)["reason"], "approval_due")
        other = DIGEST[:-1] + "f"
        self.assertEqual(go(facts(acceptance=contract(results=self.BOTH, head=other)), REVIEWED)["reason"],
                         "contract_changed")


class AReviewThatReported(unittest.TestCase):
    """A required model Lens has reported on this content only through a Run of its review of it that succeeded
    (decision 0029). A Run whose Result left a criterion of its rubric uncovered failed, by a fault of the item."""

    def test_a_review_run_that_failed_has_not_reported(self):  # I-37
        for conclusion in ("failure", "timed_out", "cancelled"):
            failed = [run(conclusion=conclusion, outcome="item", name="u0")]
            d = go(facts(), failed)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("admit")),
                             ("verifying", "awaiting_review", "admit", REVIEW_IT), conclusion)
            # A later review of the same content that succeeded has reported.
            d = go(facts(), failed + [run(at=at(20), name="r2")])
            self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"), conclusion)
        # Each such Run is an attempt: at the limit since a writer acted, the item is held with their ids.
        failed = [run(conclusion="failure", outcome="item", at=at(10 + i), name="u%d" % i)
                  for i in range(LIMITS["max_attempts"])]
        d = go(facts(), failed)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"], d["evidence"]),
                         ("held", "attempts_exhausted", "hold", "needs_you", [r["run"] for r in failed]))
        self.assertEqual(go(facts(), failed[1:]).get("admit"), REVIEW_IT)
        # One that was cancelled with no outcome has not reported either. It is no attempt: its concurrency group cancels
        # the one waiting behind a newer one (P-44), or a person did; the Run ceiling bounds it (issue 286's ruling).
        unread = [run(conclusion="cancelled", outcome=None, at=at(10 + i), name="n%d" % i)
                  for i in range(LIMITS["max_runs_per_item"])]
        d = go(facts(), unread[:LIMITS["max_attempts"]])
        self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("admit")),
                         ("verifying", "awaiting_review", "admit", REVIEW_IT))
        d = go(facts(), unread)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "run_ceiling", "hold"))

    def test_a_run_that_ran_and_left_no_outcome_is_an_attempt(self):  # issue 286's ruling, I-23
        # A Run that failed or timed out with no outcome ran and did not report: killed, out of memory, or crashed in its
        # own step. It is the item's, as section 3.10 reads a killed Run, so three such are held at max_attempts and not
        # left to the Run ceiling. One cancelled with no outcome is no attempt; a job that never started is read as
        # cancelled by the records port (tests/test_adapters.py).
        top = LIMITS["max_attempts"]
        for conclusion in ("failure", "timed_out"):
            died = [run(conclusion=conclusion, outcome=None, at=at(10 + i), name="d%d" % i) for i in range(top)]
            d = go(facts(), died)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["evidence"]),
                             ("held", "attempts_exhausted", "hold", [r["run"] for r in died]), conclusion)
            self.assertEqual(go(facts(), died[1:]).get("admit"), REVIEW_IT, conclusion)
        gone = [run(conclusion="cancelled", outcome=None, at=at(10 + i), name="g%d" % i) for i in range(top)]
        d = go(facts(), gone)
        self.assertEqual((d["reason"], d.get("admit")), ("awaiting_review", REVIEW_IT))
        # An outcome the Run wrote is read as it says: a failure by the environment or capacity is no attempt.
        for outcome in ("environment", "capacity", "superseded"):
            other = [run(conclusion="failure", outcome=outcome, at=at(10 + i), name="o%d" % i) for i in range(top)]
            self.assertEqual(go(facts(), other)["reason"], "awaiting_review", outcome)
        # A Run still in flight has no outcome yet, and is no attempt: one attempt short, it does not hold the item.
        died = [run(conclusion="failure", outcome=None, at=at(10 + i), name="d%d" % i) for i in range(top - 1)]
        flying = run(conclusion=None, status="in_progress", outcome=None, at=at(20), name="f0")
        self.assertNotEqual(go(facts(), died + [flying])["reason"], "attempts_exhausted")

    def test_a_review_that_succeeded_with_a_fault_is_unreadable(self):  # I-13
        # A Run that succeeded and names whose fault its failure was contradicts itself: no report is read from it,
        # beside a review that reported or not, and it takes a queued item out.
        for outcome in ("item", "capacity", "environment", "superseded"):
            odd = run(outcome=outcome, at=at(20), name="r9")
            for runs in ([odd], REVIEWED + [odd]):
                d = go(facts(), runs)
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"], d["evidence"]),
                                 (None, "run_unreadable", "defer", "needs_you", ["r9"]), (outcome, len(runs)))
            d = go(facts(queue=True, reviews=APPROVED), REVIEWED + [odd])
            self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("action")),
                             (None, "run_unreadable", "act", "dequeue"), outcome)
            # One on other content, or another Intent's, is not this review's.
            for other in (dict(odd, content_id="sha256:bbbb"), dict(odd, intent="issue-approval")):
                d = go(facts(), REVIEWED + [other])
                self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"), (outcome, other["intent"]))
        # Nor is one by a Role no required Lens is, the author's among them, or on an update no model Lens reviews.
        for role in (CONFIG["author_role"], "someone-else"):
            d = go(facts(), REVIEWED + [run(role=role, outcome="item", at=at(20), name="r9")])
            self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"), role)
        d = go(facts(reviews=APPROVED, **DEPENDENCY), [run(outcome="item", at=at(20), name="r9")])
        self.assertEqual((d["outcome"], d.get("action")), ("act", "enqueue"))
        # Nor is one not yet completed, which holds the item as any Run does, nor one that failed by a fault.
        d = go(facts(), REVIEWED + [dict(run(outcome="item", at=at(20), name="r9"), status="queued")])
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("converged", "approval_due", "nothing", "working"))
        d = go(facts(), REVIEWED + [run(conclusion="failure", outcome="environment", at=at(20), name="r9")])
        self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"))
        # The other side: a review that succeeded with no fault named has reported.
        d = go(facts(), REVIEWED)
        self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"))


class Ceilings(unittest.TestCase):
    def test_one_writer_per_item(self):  # I-2
        for status in ("in_progress", "queued"):     # a Run waiting for a runner holds the item too
            d = go(facts(), [run(status=status, conclusion=None)])
            self.assertEqual((d["outcome"], d["attention"]), ("nothing", "working"), status)

    def test_item_faults_exhaust_attempts(self):
        failures = [run(conclusion="failure", outcome="item", at="2026-10-11T12:1%d:00Z" % i, name="f%d" % i) for i in range(3)]
        d = go(facts(), failures)
        self.assertEqual((d["outcome"], d["reason"]), ("hold", "attempts_exhausted"))

    def test_capacity_and_environment_faults_are_not_attempts(self):  # I-23
        for kind in ("capacity", "environment", "superseded"):
            failures = [run(conclusion="failure", outcome=kind, at="2026-10-11T12:1%d:00Z" % i, name="f%d" % i) for i in range(3)]
            self.assertEqual(go(facts(), failures)["outcome"], "admit", kind)

    def test_a_run_that_ended_person_holds_the_item_and_calls_a_person_and_spends_no_attempt(self):  # issue 838
        # A Run that ended on a person's code, its fault `person`, fails the same way again on the same commit: the item
        # is held for a person, with that Run as evidence, before any brake, a Pause among them, since a Hold is a reading.
        ended = run(conclusion="failure", outcome="person", at=at(10), name="p1")
        for ctx in (None, context(paused=True), context(paused=None)):
            d = go(facts(), [ended], ctx=ctx)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"], d["evidence"]),
                             ("held", "run_needs_person", "hold", "needs_you", ["p1"]), ctx)
        # The same Run ended for the item, the environment, capacity or as superseded, or with no outcome, raises no
        # such Hold: the next Run is admitted.
        for kind in ("item", "environment", "capacity", "superseded", None):
            self.assertEqual(go(facts(), [dict(ended, outcome=kind)])["admit"], REVIEW_IT, kind)
        # The Role's latest Run alone is read: one after it that ended otherwise lets the next through; one before, not.
        other = run(conclusion="failure", outcome="item", at=at(11), name="i1")
        self.assertEqual(go(facts(), [ended, other])["admit"], REVIEW_IT)
        d = go(facts(), [dict(other, started_at=at(9), began_at=at(9)), ended])
        self.assertEqual((d["reason"], d["evidence"]), ("run_needs_person", ["p1"]))
        d = go(facts(), [ended, dict(other, started_at=at(9), began_at=at(9))])
        self.assertEqual((d["reason"], d["evidence"]), ("run_needs_person", ["p1"]))
        # Another Role's Run that ended `person` holds no Run of this Role.
        fixer = run(role=CONFIG["author_role"], intent="fix-findings", conclusion="failure", outcome="person", at=at(5),
                    name="d1")
        self.assertEqual(go(facts(), [fixer])["admit"], REVIEW_IT)
        # A later Run of the Role superseded, or cancelled with no outcome, ran nothing on the commit: the Hold stands.
        for gone in ({"outcome": "superseded", "conclusion": "failure"}, {"outcome": None, "conclusion": "cancelled"}):
            d = go(facts(), [ended, dict(other, **gone)])
            self.assertEqual((d["reason"], d["evidence"]), ("run_needs_person", ["p1"]), gone)
        self.assertEqual(go(facts(), [ended, dict(other, outcome=None, conclusion="timed_out")])["reason"], "awaiting_review")
        # A Run that reported `person` and was cancelled after holds as any that ended `person`.
        self.assertEqual(go(facts(), [dict(ended, conclusion="cancelled")])["reason"], "run_needs_person")
        # Two tied that ended `person` name the least id, whatever their order.
        both = [dict(ended, run="p2"), ended]
        for tied in (both, both[::-1]):
            self.assertEqual(go(facts(), tied)["evidence"], ["p1"], [r["run"] for r in tied])
        # Nor does another Role's later Run lift this Role's Hold.
        d = go(facts(), [ended, dict(fixer, outcome="item", started_at=at(11), began_at=at(11))])
        self.assertEqual((d["reason"], d["evidence"]), ("run_needs_person", ["p1"]))
        # Two Runs of the Role started in one second are in no order: either that ended `person` holds the item.
        for tied in ([ended, dict(other, started_at=at(10), began_at=at(10))],
                     [dict(other, started_at=at(10), began_at=at(10)), ended]):
            d = go(facts(), tied)
            self.assertEqual((d["reason"], d["evidence"]), ("run_needs_person", ["p1"]), [r["run"] for r in tied])
        # A writer's action releases it, as it releases attempts_exhausted: the Runs before it are not read.
        self.assertEqual(go(facts(last_writer_action_at=at(10)), [ended])["admit"], REVIEW_IT)
        self.assertEqual(go(facts(last_writer_action_at=at(9)), [ended])["reason"], "run_needs_person")
        # The brakes count a Run that ended `person` as no attempt and, whatever it says of its Engine, no Run that spent
        # no model; it reached a model, so it counts toward the Run ceiling, the cost ceiling (FR-39).
        many = [dict(ended, run="p%d" % i, engine_started=False) for i in range(LIMITS["max_runs_per_item"])]
        self.assertEqual((brakes._attempts(many, "review-change"), brakes._outside(many), brakes._spent(many)),
                         ([], [], many))
        self.assertIsNone(brakes.run_ceilings(_decision, facts(), [], "review-change", many[1:], LIMITS))
        self.assertEqual(brakes.run_ceilings(_decision, facts(), [], "review-change", many, LIMITS)["reason"],
                         "run_ceiling")
        # A person is asked what attempts_exhausted asks.
        rows = {row["reason"]: row for row in json.loads((ROOT / "config" / "feed.json").read_text())["decision_required"]}
        self.assertEqual(dict(rows["run_needs_person"], reason=None), dict(rows["attempts_exhausted"], reason=None))
        # So a later Run that lifts the Hold refunds no Run of the ceiling: with a ceiling of two, the next is refused.
        two = config(limits=dict(LIMITS, max_runs_per_item=2))
        self.assertEqual(go(facts(), [ended, other], cfg=two)["reason"], "run_ceiling")
        self.assertEqual(go(facts(), [dict(ended, outcome="capacity"), other], cfg=two)["reason"], "run_ceiling")
        self.assertEqual(go(facts(), [other], cfg=two)["admit"], REVIEW_IT)

    def test_a_run_that_ended_person_holds_the_item_while_another_run_is_in_flight(self):  # issue 1223
        # A Run listed late is admitted again (P-22): the Hold stands while that Run waits or runs, as a spent count
        # does, so the item does not leave the Hold until a person acts.
        ended = run(conclusion="failure", outcome="person", at=at(10), name="p1")
        for status in ("queued", "in_progress"):
            flight = run(status=status, conclusion=None, outcome=None, at=at(12), name="q1")
            # Whatever Role the Run in flight is of: the wanted Role's latest Run is read, and a person is called.
            for other in (flight, dict(flight, role=CONFIG["author_role"], intent="fix-findings")):
                d = go(facts(), [ended, other])
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"], d["evidence"]),
                                 ("held", "run_needs_person", "hold", "needs_you", ["p1"]), (status, other["role"]))
            # Read before the ceilings, as with none in flight: spent attempts before it give no other Hold.
            spent = [run(conclusion="failure", outcome="item", at=at(i), name="f%d" % i) for i in (7, 8, 9)]
            self.assertEqual(go(facts(), spent + [ended, flight])["reason"], "run_needs_person", status)
            # Another fault, or another Role's Run that ended so, leaves the item working on the Run in flight; a
            # writer's action releases the Hold.
            self.assertEqual(go(facts(), [dict(ended, outcome="item"), flight])["outcome"], "nothing", status)
            later = run(conclusion="failure", outcome="item", at=at(11), name="i1")
            self.assertEqual(go(facts(), [ended, later, flight])["outcome"], "nothing", status)
            fixer = dict(ended, role=CONFIG["author_role"], intent="fix-findings")
            self.assertEqual(go(facts(), [fixer, flight])["outcome"], "nothing", status)
            d = go(facts(last_writer_action_at=at(11)), [ended, flight])
            self.assertEqual((d["outcome"], d["attention"]), ("nothing", "working"), status)

    def test_a_writers_action_grants_a_fresh_allowance(self):  # I-28
        failures = [run(conclusion="failure", outcome="item", at="2026-10-11T12:1%d:00Z" % i, name="f%d" % i) for i in range(3)]
        d = go(facts(last_writer_action_at="2026-10-11T12:30:00Z"), failures)
        self.assertEqual(d["outcome"], "admit")

    def test_with_no_writers_action_every_run_counts(self):  # I-8, I-28
        # No person with write access has acted on the item yet: no allowance was renewed, so every Run on it counts
        # toward its attempts and the Run ceiling, and none is passed over.
        none = facts(last_writer_action_at=None)
        d = go(none, REVIEWED + approvals(LIMITS["max_runs_per_item"] + 5, outcome="environment"))
        self.assertEqual((d["state"], d["outcome"], d["reason"]), ("held", "hold", "run_ceiling"))
        d = go(none, REVIEWED + approvals(LIMITS["max_attempts"]))
        self.assertEqual((d["outcome"], d["reason"]), ("hold", "attempts_exhausted"))
        failures = [run(conclusion="failure", outcome="item", at=at(10 + i), name="f%d" % i)
                    for i in range(LIMITS["max_attempts"])]
        d = go(none, failures)
        self.assertEqual((d["outcome"], d["reason"]), ("hold", "attempts_exhausted"))
        # Below each ceiling, the next Run or approval goes ahead.
        self.assertEqual(go(none, failures[1:])["outcome"], "admit")
        d = go(none, REVIEWED + approvals(LIMITS["max_attempts"] - 1))
        self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"))

    def test_spent_attempts_hold_the_item_while_a_run_waits(self):  # I-8, I-12, I-23
        # The simulator's seed 297: a review superseded, three that failed by a fault of the item, and a fourth admitted
        # on a list read one Run short. No Run in flight lowers a count, so the item is held while it waits, and a
        # superseded Run is no attempt.
        r0 = run(conclusion="failure", outcome="superseded", at=at(10), name="r0")
        failed = [run(conclusion="failure", outcome="item", at=at(11 + i), name="r%d" % (i + 1)) for i in range(3)]
        for status in ("queued", "in_progress"):
            r4 = dict(run(status="in_progress", at=at(14), name="r4"), status=status)
            d = go(facts(), [r0] + failed + [r4])
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"], d["evidence"]),
                             ("held", "attempts_exhausted", "hold", "needs_you", ["r1", "r2", "r3"]), status)
            # The other side: without r3 the attempts are not spent, and r0 is none of them. The Run waits.
            d = go(facts(), [r0] + failed[:2] + [r4])
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("verifying", "awaiting_review", "nothing", "working"), status)
        # When the lane supersedes r4, as `apply` does on a held item, the evidence is still r1 to r3, and it stays held.
        d = go(facts(), [r0] + failed + [run(conclusion="failure", outcome="superseded", at=at(14), name="r4")])
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["evidence"]),
                         ("held", "attempts_exhausted", "hold", ["r1", "r2", "r3"]))
        # A converged item's approval attempts hold it the same way, whatever Run waits.
        waiting = [dict(run(intent="issue-approval", status="in_progress", at=at(40), name="a9"), status="queued")]
        failed = approvals(LIMITS["max_attempts"])
        d = go(facts(), REVIEWED + failed + waiting)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["evidence"]),
                         ("held", "attempts_exhausted", "hold", [r["run"] for r in failed]))
        d = go(facts(), REVIEWED + failed[1:] + waiting)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("converged", "approval_due", "nothing", "working"))

    def test_a_spent_count_holds_whatever_would_defer_while_a_run_waits(self):  # I-8, I-12
        # A Pause, one that cannot be read, or an unreadable count of acts does not hide a count already spent while a
        # Run is in flight: the ceilings are asked alone.
        r0 = run(conclusion="failure", outcome="superseded", at=at(10), name="r0")
        failed = [run(conclusion="failure", outcome="item", at=at(11 + i), name="r%d" % (i + 1)) for i in range(3)]
        approvals_failed = approvals(LIMITS["max_attempts"])
        waiting = [dict(run(intent="issue-approval", status="in_progress", at=at(40), name="a9"), status="queued")]
        for status in ("queued", "in_progress"):
            r4 = dict(run(status="in_progress", at=at(14), name="r4"), status=status)
            for paused in (True, None):
                d = go(facts(), [r0] + failed + [r4], ctx=context(paused=paused))
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["evidence"]),
                                 ("held", "attempts_exhausted", "hold", ["r1", "r2", "r3"]), (status, paused))
                d = go(facts(), REVIEWED + approvals_failed + waiting, ctx=context(paused=paused))
                self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "attempts_exhausted", "hold"), paused)
                # The other side: with the count not spent, the Run in flight keeps the item working, as it did.
                d = go(facts(), [r0] + failed[:2] + [r4], ctx=context(paused=paused))
                self.assertEqual((d["state"], d["outcome"], d["attention"]), ("verifying", "nothing", "working"))
        d = go(facts(acts_since_writer=None), REVIEWED + approvals_failed + waiting)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "attempts_exhausted", "hold"))
        d = go(facts(acts_since_writer=None), REVIEWED + approvals_failed[1:] + waiting)
        self.assertEqual((d["state"], d["outcome"], d["attention"]), ("converged", "nothing", "working"))

    def test_an_act_waits_for_a_run_in_flight(self):  # I-12
        # The act ceiling counts acts, not Runs, and stops only an act: none is decided while a Run waits.
        ceiling = facts(acts_since_writer=LIMITS["max_acts_per_item"])
        waiting = dict(run(intent="adjudicate-findings", status="in_progress", at=at(40), name="o9"), status="queued")
        d = go(ceiling, REVIEWED + [waiting])
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("converged", "approval_due", "nothing", "working"))
        d = go(ceiling, REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "act_ceiling", "hold"))
        # An approval that landed is enqueued whatever failed before, so failed approvals do not hold it either.
        landed = facts(reviews=APPROVED)
        d = go(landed, REVIEWED + approvals(LIMITS["max_attempts"]) + [waiting])
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("converged", "approved", "nothing", "working"))

    def test_spent_rounds_hold_the_item_while_a_run_waits(self):  # I-14
        # A ruling Run whose rounds are at `max_rounds` is held, and one round short is not. decide.py wants none,
        # so with a Run in flight the spent rounds hold nothing: decision 2776 amends 0003's row, which names this test.
        rounds = LIMITS["max_rounds"]
        laps = [r for i in range(rounds) for r in (run(intent="adjudicate-findings", at=at(20 + 2 * i), name="o%d" % i),
                                                   run(role="dev-lead", intent="fix-findings", at=at(21 + 2 * i),
                                                       name="a%d" % i))]
        short = [r for r in laps if r["run"] not in ("o%d" % (rounds - 1), "a%d" % (rounds - 1))]
        f = facts(threads=[thread()])
        d = brakes.run_ceilings(_decision, f, ["T1"], "adjudicate-findings", REVIEWED + laps, LIMITS)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"], d["evidence"]),
                         ("held", "max_rounds", "hold", "needs_you", ["T1"]))
        self.assertIsNone(brakes.run_ceilings(_decision, f, ["T1"], "adjudicate-findings", REVIEWED + short, LIMITS))
        for status in ("queued", "in_progress"):
            waiting = dict(run(intent="adjudicate-findings", status="in_progress", at=at(40), name="o9"), status=status)
            for runs in (laps, short):
                d = go(f, REVIEWED + runs + [waiting])
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                 ("adjudicating", "adjudication_needs_person", "nothing", "working"), status)

    def test_a_run_in_flight_is_held_by_the_completed_runs_alone(self):  # I-8
        # The Run ceiling counts the Runs that completed: the tenth Run, admitted with nine completed, is not held at
        # the ceiling it was admitted under. Ten completed hold the item while another waits.
        ceiling = LIMITS["max_runs_per_item"]
        spent = [run(conclusion="failure", outcome="capacity", at=at(10 + i), name="e%d" % i) for i in range(ceiling)]
        waiting = dict(run(status="in_progress", at=at(40), name="w"), status="queued")
        d = go(facts(), spent[1:] + [waiting])
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("verifying", "awaiting_review", "nothing", "working"))
        d = go(facts(), spent + [waiting])
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("held", "run_ceiling", "hold", "needs_you"))

    def test_under_a_pause_spent_attempts_hold_the_item_with_no_run_in_flight(self):  # I-8, I-23, decision 0003
        # Seed 297's Runs with none in flight. A Hold of the brakes is a reading, not an act, and a Pause leaves each
        # item where it is: the count already spent holds it under a Pause, or one that cannot be read, as without one.
        r0 = run(conclusion="failure", outcome="superseded", at=at(10), name="r0")
        failed = [run(conclusion="failure", outcome="item", at=at(11 + i), name="r%d" % (i + 1)) for i in range(3)]
        for paused, why in ((True, "paused"), (None, "pause_unreadable")):
            d = go(facts(), [r0] + failed, ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"], d["evidence"]),
                             ("held", "attempts_exhausted", "hold", "needs_you", ["r1", "r2", "r3"]), paused)
            # The other side: without r3 nothing is spent, and the Pause defers the review.
            d = go(facts(), [r0] + failed[:2], ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("verifying", why, "defer"), paused)

    def test_under_a_pause_spent_rounds_hold_the_item(self):  # I-14, decision 0003
        rounds = LIMITS["max_rounds"]
        laps = [r for i in range(rounds) for r in (run(intent="adjudicate-findings", at=at(20 + 2 * i), name="o%d" % i),
                                                   run(role="dev-lead", intent="fix-findings", at=at(21 + 2 * i),
                                                       name="a%d" % i))]
        short = [r for r in laps if r["run"] not in ("o%d" % (rounds - 1), "a%d" % (rounds - 1))]
        for paused, why in ((True, "paused"), (None, "pause_unreadable")):
            def ruling(runs):    # the brakes on a ruling Run, asked directly
                return brakes.on_run(_decision, facts(threads=[thread()]), "adjudicating", ["T1"], context(paused=paused),
                                     "adjudicate-findings", REVIEWED + runs, LIMITS)
            d = ruling(laps)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("held", "max_rounds", "hold", "needs_you"), paused)
            d = ruling(short)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("adjudicating", why, "defer"), paused)

    def test_under_a_pause_a_spent_run_ceiling_holds_the_item(self):  # I-8, FR-39, decision 0003
        ceiling = LIMITS["max_runs_per_item"]
        fixes = [run(role="dev-lead", intent="fix-findings", at=at(10 + i), name="f%d" % i) for i in range(ceiling)]
        for paused, why in ((True, "paused"), (None, "pause_unreadable")):
            d = go(facts(), fixes, ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("held", "run_ceiling", "hold", "needs_you"), paused)
            d = go(facts(), fixes[1:], ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("verifying", why, "defer"), paused)

    def test_under_a_pause_spent_approvals_hold_the_item(self):  # I-8, I-28, decision 0003
        failed = approvals(LIMITS["max_attempts"])
        for paused, why in ((True, "paused"), (None, "pause_unreadable")):
            d = go(facts(), REVIEWED + failed, ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"], d["evidence"]),
                             ("held", "attempts_exhausted", "hold", "needs_you", [r["run"] for r in failed]), paused)
            d = go(facts(), REVIEWED + failed[1:], ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("converged", why, "defer"), paused)

    def test_under_a_pause_the_act_ceiling_holds_the_item(self):  # I-8, FR-17, decision 0003
        limit = LIMITS["max_acts_per_item"]
        for paused, why in ((True, "paused"), (None, "pause_unreadable")):
            d = go(facts(acts_since_writer=limit), REVIEWED, ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("held", "act_ceiling", "hold", "needs_you"), paused)
            d = go(facts(acts_since_writer=limit - 1), REVIEWED, ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("converged", why, "defer"), paused)
            # A count of acts that cannot be read holds nothing: the Pause defers first, and without one the count does.
            d = go(facts(acts_since_writer=None), REVIEWED, ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("converged", why, "defer"), paused)
        d = go(facts(acts_since_writer=None), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("converged", "acts_unreadable", "defer"))

    def test_the_run_ceiling_holds_no_item_that_wants_no_run(self):  # FR-39, I-13, I-23
        # The Run ceiling bounds model spend. A required check that gave no verdict wants no Run: the item defers for a
        # person, who is called for that cause alone. Once a Run is wanted again, the ceiling holds before any is
        # admitted. An approved item's enqueue spends no model, and goes ahead.
        ceiling = LIMITS["max_runs_per_item"]
        spent = [run(conclusion="failure", outcome="capacity", at=at(10 + i), name="e%d" % i) for i in range(ceiling)]
        neutral, failing = with_check(1, "neutral"), with_check(1, "failure")
        for paused in (False, True, None):
            d = go(facts(checks=neutral), spent, ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("verifying", "check_unreadable", "defer", "needs_you"), paused)
            d = go(facts(**OURS, checks=failing), spent, ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "run_ceiling", "hold"), paused)
        d = go(facts(reviews=APPROVED), REVIEWED + spent)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("action")),
                         ("converged", "approved", "act", "enqueue"))

    def test_the_run_ceiling_holds_no_item_that_wants_no_run_while_a_run_waits(self):  # FR-39, I-2
        ceiling = LIMITS["max_runs_per_item"]
        spent = [run(conclusion="failure", outcome="capacity", at=at(10 + i), name="e%d" % i) for i in range(ceiling)]
        waiting = dict(run(status="in_progress", at=at(40), name="w"), status="queued")
        neutral, failing = with_check(1, "neutral"), with_check(1, "failure")
        for paused in (False, True, None):
            d = go(facts(checks=neutral), spent + [waiting], ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("verifying", "check_unreadable", "nothing", "working"), paused)
            d = go(facts(**OURS, checks=failing), spent + [waiting], ctx=context(paused=paused))
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "run_ceiling", "hold"), paused)
        d = go(facts(reviews=APPROVED), REVIEWED + spent + [waiting])
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("converged", "approved", "nothing", "working"))

    def test_an_approval_that_does_not_land_is_bounded(self):  # I-8, I-28
        failed = approvals(LIMITS["max_attempts"])
        d = go(facts(), REVIEWED + failed)
        self.assertEqual((d["state"], d["outcome"], d["reason"], d["attention"], d["evidence"]),
                         ("held", "hold", "attempts_exhausted", "needs_you", [r["run"] for r in failed]))
        d = go(facts(), REVIEWED + failed[1:])
        self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"))
        # A writer's action grants a fresh allowance.
        d = go(facts(last_writer_action_at=at(40)), REVIEWED + failed)
        self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"))
        # An approval Run in progress holds the item, as any Run does (I-2).
        d = go(facts(), REVIEWED + [run(intent="issue-approval", status="in_progress", at=at(20), name="a0")])
        self.assertEqual((d["outcome"], d["attention"]), ("nothing", "working"))

    def test_an_approval_that_fails_for_capacity_or_environment_is_not_an_attempt(self):  # I-23
        for kind in ("capacity", "environment", "superseded"):
            d = go(facts(), REVIEWED + approvals(LIMITS["max_attempts"], outcome=kind))
            self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"), kind)

    def test_an_approval_that_keeps_failing_for_the_environment_is_bounded(self):  # I-8
        # Not an attempt, and never landed, so not an act: only the Run ceiling can bound it.
        ceiling = LIMITS["max_runs_per_item"]
        # An approval that ran and left no outcome is an attempt (issue 286's ruling): held at max_attempts, below.
        for kind in ("environment", "capacity", "superseded"):
            d = go(facts(), REVIEWED + approvals(ceiling - 1, outcome=kind))
            self.assertEqual((d["state"], d["outcome"], d["reason"], d["attention"]),
                             ("held", "hold", "run_ceiling", "needs_you"), kind)
            d = go(facts(), REVIEWED + approvals(ceiling - 2, outcome=kind))
            self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"), kind)
            # A writer's action renews the allowance, as for any Run.
            d = go(facts(last_writer_action_at=at(40)), REVIEWED + approvals(ceiling - 1, outcome=kind))
            self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"), kind)

    def test_an_approval_that_ran_and_left_no_outcome_is_an_attempt(self):  # issue 286's ruling
        top = LIMITS["max_attempts"]
        d = go(facts(), REVIEWED + approvals(top, outcome=None))
        self.assertEqual((d["state"], d["outcome"], d["reason"]), ("held", "hold", "attempts_exhausted"))
        d = go(facts(), REVIEWED + approvals(top - 1, outcome=None))
        self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"))
        # Cancelled with no outcome, it is none, and the Run ceiling bounds it.
        cancelled = [dict(r, conclusion="cancelled") for r in approvals(LIMITS["max_runs_per_item"] - 1, outcome=None)]
        d = go(facts(), REVIEWED + cancelled)
        self.assertEqual((d["state"], d["outcome"], d["reason"]), ("held", "hold", "run_ceiling"))

    def test_a_failed_model_run_is_not_an_approval_attempt(self):
        fixes = [run(role="dev-lead", intent="fix-findings", conclusion="failure", outcome="item",
                     at=at(20 + i), name="f%d" % i) for i in range(LIMITS["max_attempts"])]
        d = go(facts(), REVIEWED + fixes)
        self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"))

    def test_an_approval_that_landed_is_enqueued_whatever_failed_before(self):
        d = go(facts(reviews=APPROVED), REVIEWED + approvals(LIMITS["max_attempts"]))
        self.assertEqual((d["outcome"], d["action"]), ("act", "enqueue"))

    def test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling(self):  # FR-39, issue 757
        # A Role's Run that ended `environment` before its Engine step started (decision 0201), or one GitHub started no
        # job of (decision 0116), spent no model: it counts toward a bound of its own, and not toward the Run ceiling. A
        # writer's action renews both.
        ceiling, apart = LIMITS["max_runs_per_item"], LIMITS["max_environment_runs_per_item"]
        self.assertGreater(apart, ceiling)
        env = [dict(run(conclusion="failure", outcome="environment", at=at(10 + i), name="e%d" % i), engine_started=False)
               for i in range(apart)]
        never = [dict(run(conclusion="cancelled", at=at(10 + i), name="n%d" % i), never_ran=word)
                 for i, word in zip(range(apart), ["startup_failure", "skipped"] * apart)]
        counted = [run(conclusion="cancelled", at=at(40 + i), name="c%d" % i) for i in range(ceiling)]
        # Ten on one head leave the item admissible once the automatic pause has lapsed, and wait while it holds.
        for faults in (env, never):
            d = go(facts(), faults[:ceiling])
            self.assertEqual((d["state"], d["outcome"], d.get("admit")), ("verifying", "admit", REVIEW_IT))
            d = go(facts(), faults[:ceiling], context(model_deferred_until="2026-10-11T13:30:00Z"))
            self.assertEqual((d["outcome"], d["reason"]), ("defer", "capacity"))
            # Ten Runs that count still hold it at the ceiling, with as many such faults beside them as their bound allows.
            d = go(facts(), faults[:apart - 1] + counted)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("held", "run_ceiling", "hold", "needs_you"))
            self.assertEqual(go(facts(), faults[:apart - 1] + counted[1:])["admit"], REVIEW_IT)
            # Their own bound holds the item, so that one cause that never ends, on an item the automatic pause cannot
            # see alone, is not sent for ever; one fewer does not, and a writer's action renews the count.
            d = go(facts(), faults + counted[1:])
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"], d["evidence"]),
                             ("held", "environment_ceiling", "hold", "needs_you", []))
            self.assertEqual(go(facts(), faults[1:] + counted[1:])["admit"], REVIEW_IT)
            self.assertEqual(go(facts(last_writer_action_at=at(39)), faults + counted[1:])["admit"], REVIEW_IT)
        # The two kinds count together toward the bound.
        mixed = env[:apart // 2] + never[apart // 2:]
        self.assertEqual(go(facts(), mixed)["reason"], "environment_ceiling")
        self.assertEqual(go(facts(), mixed[1:])["admit"], REVIEW_IT)
        # Any other outcome is counted toward the ceiling: the item's, capacity's, a Run superseded, or none; and so is a
        # word GitHub gave beside an outcome, which is the outcome's (decision 0116). So is a Run that ended
        # `environment` after its Engine step started, or that does not say: the item may have slowed it to a timeout,
        # and it may have spent on the model.
        # Each of these keeps `engine_started` false from `env`, so only `environment` beside it moves a Run apart.
        for other in ({"outcome": "item", "intent": "fix-findings"}, {"outcome": "capacity"}, {"outcome": "superseded"},
                      {"outcome": None, "conclusion": "cancelled"},
                      {"outcome": "item", "never_ran": "skipped", "intent": "fix-findings"}, {"engine_started": True},
                      {"engine_started": True, "never_ran": "skipped"}):
            spent = [dict(r, **other) for r in env[:ceiling]]
            d = go(facts(), spent)
            self.assertEqual((d["state"], d["reason"]), ("held", "run_ceiling"), other)
        unsaid = [{k: v for k, v in r.items() if k != "engine_started"} for r in env[:ceiling]]
        self.assertEqual(go(facts(), unsaid)["reason"], "run_ceiling")
        self.assertEqual(go(facts(), unsaid[1:])["admit"], REVIEW_IT)
        # Where both bounds are reached, the Run ceiling is the one named.
        d = go(facts(), env + counted)
        self.assertEqual((d["state"], d["reason"]), ("held", "run_ceiling"))
        # An act's job that did not land is bounded by the Run ceiling whatever its fault: the automatic pause stops no
        # act, so an approval failing for an expired token is not issued for ever (decision 0003).
        failed = [dict(run(intent="issue-approval", conclusion="failure", outcome="environment", at=at(20 + i),
                           name="a%d" % i), engine_started=False) for i in range(ceiling)]
        never_landed = [dict(r, conclusion="cancelled", outcome=None, never_ran="startup_failure") for r in failed]
        for jobs in (failed, never_landed):
            d = go(facts(), REVIEWED + jobs[:ceiling - 1])
            self.assertEqual((d["state"], d["reason"]), ("held", "run_ceiling"))
            self.assertEqual(go(facts(), REVIEWED + jobs[:ceiling - 2])["action"], "issue_approval")
        # So is an enqueue's or a dequeue's job, toward the Run ceiling a Role's Run is held to.
        for intent in ("enqueue-merge", "dequeue-merge"):
            queued = [dict(r, intent=intent, engine_started=False) for r in failed]
            self.assertEqual(go(facts(), queued)["reason"], "run_ceiling", intent)
            self.assertEqual(go(facts(), queued[1:])["admit"], REVIEW_IT, intent)
        # A resolution's job is an act's, as an approval's is.
        accepted = [thread(ruling="accepted")]
        unresolved = [dict(r, intent="resolve-thread", engine_started=False) for r in failed]
        d = go(facts(threads=accepted, acts_since_writer=0), REVIEWED + unresolved[:ceiling - 1])
        self.assertEqual((d["state"], d["reason"]), ("held", "run_ceiling"))
        self.assertEqual(go(facts(threads=accepted, acts_since_writer=0), REVIEWED + unresolved[:ceiling - 2])["action"],
                         "resolve_thread")
        # A person is asked at the bound apart what the Run ceiling asks.
        rows = {row["reason"]: row for row in json.loads((ROOT / "config" / "feed.json").read_text())["decision_required"]}
        self.assertEqual(dict(rows["environment_ceiling"], reason=None), dict(rows["run_ceiling"], reason=None))
        # A Role's Runs that spent no model before an approval do not hold the approval at the ceiling.
        self.assertEqual(go(facts(), REVIEWED + env[:ceiling])["action"], "issue_approval")

    def test_an_approval_run_does_not_count_toward_the_run_ceiling(self):  # FR-39: the Run ceiling is the cost ceiling
        ceiling = LIMITS["max_runs_per_item"]
        model = REVIEWED + [run(content="sha256:%04x" % i, at=at(20 + i), name="v%d" % i) for i in range(ceiling - 2)]
        landed = approvals(LIMITS["max_attempts"], conclusion="success", outcome=None, start=40)
        d = go(facts(**OURS, threads=[thread()]), model + landed)
        self.assertEqual((d["outcome"], d["admit"]["intent"]), ("admit", "fix-findings"))
        d = go(facts(**OURS, threads=[thread()]), model + [run(content="sha256:ffff", at=at(35), name="v")] + landed)
        self.assertEqual((d["outcome"], d["reason"]), ("hold", "run_ceiling"))

    def test_a_landed_mark_ready_spends_a_run_where_a_landed_approval_spends_none(self):  # issue 2685, decision 2646
        ceiling = LIMITS["max_runs_per_item"]
        landed = [run(intent="mark-ready", role="dev-lead", at=at(20 + i), name="m%d" % i) for i in range(ceiling)]
        self.assertEqual(brakes._spent(landed), landed)
        self.assertIsNone(brakes.run_ceilings(_decision, facts(), [], "mark-ready", landed[1:], LIMITS))
        held = brakes.run_ceilings(_decision, facts(), [], "mark-ready", landed, LIMITS)
        self.assertEqual((held["outcome"], held["reason"]), ("hold", "run_ceiling"))
        approved = [dict(r, intent="issue-approval") for r in landed]
        self.assertEqual(brakes._spent(approved), [])
        self.assertIsNone(brakes.run_ceilings(_decision, facts(), [], "mark-ready", approved, LIMITS))

    def test_acts_are_bounded(self):  # I-8, FR-17
        limit = LIMITS["max_acts_per_item"]
        # The resolution of a thread its Lens accepted is an act like any other (issue 389).
        accepted = [thread(ruling="accepted")]
        for reviews, threads, action in (([], [], "issue_approval"), (APPROVED, [], "enqueue"),
                                         ([], accepted, "resolve_thread")):
            d = go(facts(reviews=reviews, threads=threads, acts_since_writer=limit - 1), REVIEWED)
            self.assertEqual((d["outcome"], d["action"]), ("act", action))
            for acts in (limit, limit + 1):
                d = go(facts(reviews=reviews, threads=threads, acts_since_writer=acts), REVIEWED)
                self.assertEqual((d["state"], d["outcome"], d["reason"], d["attention"]),
                                 ("held", "hold", "act_ceiling", "needs_you"), (action, acts))

    def test_each_landed_resolution_counts_toward_the_act_ceiling(self):  # issue 381, decision 0086
        # A resolution is no timeline event, so the port's count of acts never sees one: each the queue App's job landed is
        # read from the run records instead, a Run of Intent resolve-thread that succeeded since a writer last acted.
        limit = LIMITS["max_acts_per_item"]
        accepted = [thread(ruling="accepted")]
        landed = run(intent="resolve-thread", role="pr-review", at=at(12), name="r_0RES001")
        for reviews, threads, action in (([], [], "issue_approval"), (APPROVED, [], "enqueue"), ([], accepted, "resolve_thread")):
            d = go(facts(reviews=reviews, threads=threads, acts_since_writer=limit - 2), REVIEWED + [landed])
            self.assertEqual((d["outcome"], d["action"]), ("act", action), action)
            d = go(facts(reviews=reviews, threads=threads, acts_since_writer=limit - 1), REVIEWED + [landed])
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "act_ceiling", "hold"), action)
            two = [landed, dict(landed, run="r_0RES002", started_at=at(13))]
            d = go(facts(reviews=reviews, threads=threads, acts_since_writer=limit - 2), REVIEWED + two)
            self.assertEqual(d["reason"], "act_ceiling", action)
        # One that did not land made no act; nor did one before a writer last acted, nor another Intent's that succeeded.
        for other in (dict(landed, conclusion="failure", outcome="environment"),
                      dict(landed, started_at="2026-10-11T11:59:00Z"), dict(landed, intent="review-change")):
            d = go(facts(acts_since_writer=limit - 1), REVIEWED + [other])
            self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"), other)
        # One that landed in the writer's own second may follow the writer's action, so it is counted, as the timeline
        # port counts an act in that second.
        d = go(facts(acts_since_writer=limit - 1), REVIEWED + [dict(landed, started_at="2026-10-11T12:00:00Z")])
        self.assertEqual((d["state"], d["reason"]), ("held", "act_ceiling"))
        # One still running holds the item, as any Run in flight does, and is counted once it has landed.
        d = go(facts(acts_since_writer=limit - 1), REVIEWED + [dict(landed, status="in_progress", conclusion=None)])
        self.assertEqual(d["outcome"], "nothing")
        # A landed resolution spends no model, so the Run ceiling counts it no more than a landed approval; one that did
        # not land is bounded by the Run ceiling, as an approval that did not land is.
        ceiling = LIMITS["max_runs_per_item"]
        failed = [dict(landed, run="r_0RES%03d" % i, started_at=at(13 + i), conclusion="failure", outcome="environment")
                  for i in range(ceiling)]
        for threads, action in (([], "issue_approval"), (accepted, "resolve_thread")):
            # REVIEWED is one Run spent: with ceiling - 2 failed and one landed beside it, the ceiling is not reached.
            d = go(facts(threads=threads, acts_since_writer=0), REVIEWED + failed[:ceiling - 2] + [landed])
            self.assertEqual((d["outcome"], d["action"]), ("act", action), action)
            d = go(facts(threads=threads, acts_since_writer=0), REVIEWED + failed[:ceiling - 1])
            self.assertEqual((d["state"], d["reason"]), ("held", "run_ceiling"), action)
            self.assertEqual(go(facts(threads=threads, acts_since_writer=0), REVIEWED + failed[:ceiling - 2])["action"], action)
        # A resolution that keeps failing for the item meets its attempts, as an approval does; an approval's failed
        # attempts are not a resolution's, nor the other way about.
        limit_attempts = LIMITS["max_attempts"]
        theirs = [dict(landed, run="r_0RF%03d" % i, started_at=at(13 + i), conclusion="failure", outcome="item")
                  for i in range(limit_attempts)]
        d = go(facts(threads=accepted, acts_since_writer=0), REVIEWED + theirs)
        self.assertEqual((d["state"], d["reason"], d["evidence"]), ("held", "attempts_exhausted", [r["run"] for r in theirs]))
        self.assertEqual(go(facts(threads=accepted, acts_since_writer=0), REVIEWED + theirs[1:])["action"], "resolve_thread")
        self.assertEqual(go(facts(acts_since_writer=0), REVIEWED + theirs)["action"], "issue_approval")

    def test_the_approval_and_queue_loops_are_held_at_max_attempts_never_at_the_rounds_key(self):  # decision 0242
        # max_attempts and an issue's max_implementing_rounds set apart, each way: an approval's and an enqueue's jobs
        # that failed by the item are held at max_attempts, and one fewer goes on, whatever the rounds' key says.
        landed = run(intent="resolve-thread", role="pr-review", at=at(12), name="r_0RES001")
        approved = facts(reviews=APPROVED, acts_since_writer=0)
        for attempts, rounds in ((2, 5), (5, 2)):
            cfg = copy.deepcopy(CONFIG)
            cfg["limits"].update(max_attempts=attempts, max_implementing_rounds=rounds)
            failed = approvals(attempts)
            d = go(facts(), REVIEWED + failed, cfg=cfg)
            self.assertEqual((d["outcome"], d["reason"]), ("hold", "attempts_exhausted"), (attempts, rounds))
            self.assertEqual(go(facts(), REVIEWED + failed[1:], cfg=cfg).get("action"), "issue_approval", (attempts, rounds))
            queue = [dict(landed, run="r_0EQ%03d" % i, intent="enqueue-merge", started_at=at(13 + i), conclusion="failure",
                          outcome="item") for i in range(attempts)]
            d = go(approved, REVIEWED + queue, cfg=cfg)
            self.assertEqual((d["outcome"], d["reason"]), ("hold", "attempts_exhausted"), (attempts, rounds))
            self.assertEqual(go(approved, REVIEWED + queue[1:], cfg=cfg).get("action"), "enqueue", (attempts, rounds))
        # Nor does a rounds' key that cannot be read hold either loop: it is the implementing rounds' alone.
        for bad in (None, "3", 0):
            cfg = copy.deepcopy(CONFIG)
            cfg["limits"].update(max_attempts=2, max_implementing_rounds=bad)
            self.assertEqual(go(facts(), REVIEWED + approvals(1), cfg=cfg).get("action"), "issue_approval", bad)
            queue = [dict(landed, run="r_0EQ001", intent="enqueue-merge", started_at=at(13), conclusion="failure", outcome="item")]
            self.assertEqual(go(approved, REVIEWED + queue, cfg=cfg).get("action"), "enqueue", bad)
            del cfg["limits"]["max_implementing_rounds"]
            self.assertEqual(go(facts(), REVIEWED + approvals(1), cfg=cfg).get("action"), "issue_approval", bad)
            self.assertEqual(go(approved, REVIEWED + queue, cfg=cfg).get("action"), "enqueue", bad)
        # And at max_attempts, with the rounds' key unreadable or missing, both loops are still held (issue 1140).
        missing = object()
        for bad in (None, "3", 0, missing):
            cfg = copy.deepcopy(CONFIG)
            cfg["limits"].update(max_attempts=2, max_implementing_rounds=bad)
            if bad is missing:
                del cfg["limits"]["max_implementing_rounds"]
            d = go(facts(), REVIEWED + approvals(2), cfg=cfg)
            self.assertEqual((d["outcome"], d["reason"]), ("hold", "attempts_exhausted"), bad)
            queue = [dict(landed, run="r_0EQ%03d" % i, intent="enqueue-merge", started_at=at(13 + i), conclusion="failure",
                          outcome="item") for i in range(2)]
            d = go(approved, REVIEWED + queue, cfg=cfg)
            self.assertEqual((d["outcome"], d["reason"]), ("hold", "attempts_exhausted"), bad)

    def test_the_rulings_are_held_at_max_rounds_never_at_the_rounds_key(self):  # decision 0242
        for rounds, other in ((2, 5), (5, 2)):  # the two keys set apart, each way
            cfg = copy.deepcopy(CONFIG)
            cfg["limits"].update(max_rounds=rounds, max_implementing_rounds=other, max_runs_per_item=20)
            laps = [r for i in range(rounds) for r in (run(intent="adjudicate-findings", at=at(20 + 2 * i), name="o%d" % i),
                                                       run(role="dev-lead", intent="fix-findings", at=at(21 + 2 * i), name="a%d" % i))]
            # The brake is asked itself.
            f, ask = facts(threads=[thread()]), (["T1"], "adjudicate-findings")
            self.assertEqual(brakes.run_ceilings(_decision, f, *ask, REVIEWED + laps, cfg["limits"])["reason"], "max_rounds", rounds)
            self.assertIsNone(brakes.run_ceilings(_decision, f, *ask, REVIEWED + laps[:-2], cfg["limits"]), rounds)

    def test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds(self):  # issue 2724, I-14
        # Each review of the owner Role after a fix is a round; the one before the first fix is none.
        rejected = thread(ruling="rejected", ruled_at=at(50))  # the last review's, after every answer
        for rounds, other in ((2, 5), (5, 2)):  # the rounds key set apart from the implementing rounds' key
            cfg = copy.deepcopy(CONFIG)
            cfg["limits"].update(max_rounds=rounds, max_implementing_rounds=other, max_runs_per_item=20)

            def laps(n):
                out = []
                for i in range(n):
                    out.append(run(role="dev-lead", intent="fix-findings", at=at(20 + 2 * i), name="a%d" % i))
                    out.append(run(content="sha256:%04d" % i, at=at(21 + 2 * i), name="o%d" % i))
                return out, "sha256:%04d" % (n - 1)
            runs, content = laps(rounds)
            d = go(facts(**OURS, content_id=content, threads=[rejected]), REVIEWED + runs, cfg=cfg)
            self.assertEqual((d["outcome"], d["reason"], d["evidence"]), ("hold", "max_rounds", ["T1"]), rounds)
            # A count spent holds under a Pause, or one unread, as without one: a Hold is a reading (issue 169).
            for paused in (True, None):
                d = go(facts(**OURS, content_id=content, threads=[rejected]), REVIEWED + runs,
                       ctx=context(paused=paused), cfg=cfg)
                self.assertEqual((d["outcome"], d["reason"]), ("hold", "max_rounds"), paused)
            runs, content = laps(rounds + 1)    # a count past the ceiling holds too
            d = go(facts(**OURS, content_id=content, threads=[rejected]), REVIEWED + runs, cfg=cfg)
            self.assertEqual((d["outcome"], d["reason"]), ("hold", "max_rounds"), rounds)
            runs, content = laps(rounds - 1)
            d = go(facts(**OURS, content_id=content, threads=[rejected]), REVIEWED + runs, cfg=cfg)
            self.assertEqual(d["admit"]["intent"], "fix-findings", rounds)
            # Only a successful fix starts them: the reviews after one that failed are none.
            failed = [run(role="dev-lead", intent="fix-findings", at=at(20), name="a0", conclusion="failure", outcome="item")]
            runs = failed + [run(content=content, at=at(21 + i), name="o%d" % i) for i in range(rounds)]
            d = go(facts(**OURS, content_id=content, threads=[rejected]), REVIEWED + runs, cfg=cfg)
            self.assertEqual((d["outcome"], d["reason"]), ("admit", "findings_open"), rounds)
        # Nor are they once a later fix succeeds: the laps start at the first that did (issue 2763).
        cfg = copy.deepcopy(CONFIG)
        cfg["limits"].update(max_rounds=2, max_implementing_rounds=5, max_runs_per_item=20)
        runs = failed + [run(content="sha256:0000", at=at(21), name="o0"),
                         run(role="dev-lead", intent="fix-findings", at=at(22), name="a1"),
                         run(content="sha256:0001", at=at(23), name="o1")]
        f = facts(**OURS, content_id="sha256:0001", threads=[rejected])
        d = go(f, REVIEWED + runs, cfg=cfg)
        self.assertEqual((d["outcome"], d["admit"]["intent"]), ("admit", "fix-findings"))
        # Another Lens's review, or one that failed, is no round of the owner's, and a fix for any other reason meets
        # none: it answers no ruling.
        limits, f = dict(LIMITS, max_rounds=1), facts(threads=[thread()])
        fixed = [run(role="dev-lead", intent="fix-findings", at=at(20), name="a0")]
        lap = run(at=at(21), name="o0")
        self.assertEqual(brakes.fix_rounds(_decision, f, "findings_open", ["T1"], REVIEWED + fixed + [lap], limits,
                                           "pr-review")["reason"], "max_rounds")
        for other in (dict(lap, role="other-lens"), dict(lap, conclusion="failure"), dict(lap, status="in_progress"),
                      dict(lap, intent="adjudicate-findings")):
            self.assertIsNone(brakes.fix_rounds(_decision, f, "findings_open", ["T1"], REVIEWED + fixed + [other],
                                                limits, "pr-review"), other)
        for reason in ("check_failed", "human_finding", "conflict", "acceptance_failed"):
            self.assertIsNone(brakes.fix_rounds(_decision, f, reason, ["T1"], REVIEWED + fixed + [lap], limits,
                                                "pr-review"), reason)
        # A fix before the Finding was opened answered another, so the review after it is no round of this one.
        for opened in (at(20), at(22)):
            later = facts(threads=[thread(at=opened)])
            self.assertIsNone(brakes.fix_rounds(_decision, later, "findings_open", ["T1"], REVIEWED + fixed + [lap],
                                                limits, "pr-review"), opened)
        # The laps are counted from the first of the threads, though another joins the evidence after the fix.
        two = facts(threads=[thread(), thread(tid="T2", at=at(50))])
        self.assertEqual(brakes.fix_rounds(_decision, two, "findings_open", ["T1", "T2"], REVIEWED + fixed + [lap],
                                           limits, "pr-review")["reason"], "max_rounds")
        # Nor does a thread its review accepted leave the laps: each review that accepts one and opens another is a lap.
        rolled = facts(threads=[thread(resolved=True), thread(tid="T2", at=at(22))])
        again = fixed + [lap, run(role="dev-lead", intent="fix-findings", at=at(23), name="a1"), run(at=at(24), name="o1")]
        self.assertEqual(brakes.fix_rounds(_decision, rolled, "findings_open", ["T2"], REVIEWED + again,
                                           dict(LIMITS, max_rounds=2), "pr-review")["reason"], "max_rounds")

    def test_a_queue_job_spends_no_run_when_it_lands_and_is_held_by_its_own_when_it_does_not(self):  # issue 381
        # The queue App's enqueue and dequeue are each a Run once the queue workflow is named. One that landed is on the
        # timeline among the acts, so it spends no Run; one that keeps failing is held by its own jobs alone.
        limit, ceiling = LIMITS["max_acts_per_item"], LIMITS["max_runs_per_item"]
        landed = run(intent="resolve-thread", role="pr-review", at=at(12), name="r_0RES001")
        failed = [dict(landed, run="r_0RES%03d" % i, started_at=at(13 + i), conclusion="failure", outcome="environment")
                  for i in range(ceiling)]
        # A landed enqueue or dequeue is counted on the timeline, and spends no Run either (issue 381).
        for intent in ("enqueue-merge", "dequeue-merge"):
            d = go(facts(acts_since_writer=0), REVIEWED + failed[:ceiling - 2] + [dict(landed, intent=intent)])
            self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"), intent)
            d = go(facts(acts_since_writer=limit - 1), REVIEWED + [dict(landed, intent=intent)])
            self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"), intent)
        # An enqueue that keeps failing is held as an approval is: its attempts, then the Run ceiling.
        queue_failed = [dict(landed, run="r_0EQ%03d" % i, intent="enqueue-merge", started_at=at(13 + i), conclusion="failure",
                             outcome="item") for i in range(LIMITS["max_attempts"])]
        d = go(facts(reviews=APPROVED, acts_since_writer=0), REVIEWED + queue_failed)
        self.assertEqual((d["state"], d["reason"]), ("held", "attempts_exhausted"))
        self.assertEqual(go(facts(reviews=APPROVED, acts_since_writer=0), REVIEWED + queue_failed[1:])["action"], "enqueue")
        # Failing for the environment, its own jobs alone reach the Run ceiling: an approved item's enqueue spends no
        # model, so the Runs other Intents spent never hold it (FR-39).
        env = [dict(q, run="r_0EV%03d" % i, outcome="environment", started_at=at(13 + i)) for i, q in
               enumerate(queue_failed * ceiling)][:ceiling]
        d = go(facts(reviews=APPROVED, acts_since_writer=0), REVIEWED + env)
        self.assertEqual((d["state"], d["reason"]), ("held", "run_ceiling"))
        self.assertEqual(go(facts(reviews=APPROVED, acts_since_writer=0), REVIEWED + env[1:])["action"], "enqueue")
        self.assertEqual(go(facts(reviews=APPROVED, acts_since_writer=0), REVIEWED + failed)["action"], "enqueue")
        # One that never started, or was cancelled, did not land either.
        cancelled = [dict(q, run="r_0CN%03d" % i, conclusion="cancelled", outcome=None, started_at=at(13 + i)) for i, q in
                     enumerate(queue_failed * ceiling)][:ceiling]
        d = go(facts(reviews=APPROVED, acts_since_writer=0), REVIEWED + cancelled)
        self.assertEqual((d["state"], d["reason"]), ("held", "run_ceiling"))
        # A dequeue's own job in flight is waited on, never sent again beside it; its jobs that keep failing hold the
        # item at the Run ceiling, for the Maintainer to stop the merge; another Intent's Runs spent never do.
        person = thread(tid="T9", kind="human", name="don-petry", severity=None)
        queued = facts(queue=True, reviews=APPROVED, threads=[person], acts_since_writer=0)
        self.assertEqual(go(queued, REVIEWED)["action"], "dequeue")
        flying = dict(landed, run="r_0DQ001", intent="dequeue-merge", status="in_progress", conclusion=None)
        self.assertEqual(go(queued, REVIEWED + [flying])["outcome"], "nothing")
        self.assertEqual(go(queued, REVIEWED + [dict(flying, intent="review-change")])["action"], "dequeue")
        dq = [dict(landed, run="r_0DF%03d" % i, intent="dequeue-merge", started_at=at(13 + i), conclusion="failure",
                   outcome="environment") for i in range(ceiling)]
        d = go(queued, REVIEWED + dq)
        self.assertEqual((d["state"], d["reason"]), ("held", "run_ceiling"))
        self.assertEqual(go(queued, REVIEWED + dq[1:])["action"], "dequeue")
        self.assertEqual(go(queued, REVIEWED + failed)["action"], "dequeue")

    def test_an_unreadable_count_of_acts_makes_no_act(self):  # I-13
        # A fact read from outside is never given a default: a count that is not a whole number is unreadable.
        for reviews in ([], APPROVED):
            for value in ("missing", None, "0", 0.0, True, False, -1):
                f = facts(reviews=reviews)
                if value == "missing":
                    del f["acts_since_writer"]
                else:
                    f["acts_since_writer"] = value
                d = go(f, REVIEWED)
                self.assertEqual((d["state"], d["outcome"], d["reason"]), ("converged", "defer", "acts_unreadable"),
                                 (reviews, value))

    def test_under_a_pause_an_unreadable_count_of_acts_defers_for_the_pause(self):  # I-13, decision 0003
        # A count of acts that cannot be read holds nothing, so it is read after the Pause: the item defers for the
        # Pause, or for one that cannot be read, and only with no Pause for the count.
        for reviews in ([], APPROVED):
            for value in (None, -1, True):
                for paused, why in ((True, "paused"), (None, "pause_unreadable"), (False, "acts_unreadable")):
                    d = go(facts(reviews=reviews, acts_since_writer=value), REVIEWED, ctx=context(paused=paused))
                    self.assertEqual((d["state"], d["outcome"], d["reason"]), ("converged", "defer", why),
                                     (reviews, value, paused))

    def test_the_act_ceiling_stops_acts_and_nothing_else(self):
        # A Run is bounded by the Run ceiling. A Hold is an act that stops work: counted, and never refused.
        over = LIMITS["max_acts_per_item"] + 1
        for value in (over, None):
            d = go(facts(acts_since_writer=value))
            self.assertEqual((d["outcome"], d["admit"]["intent"]), ("admit", "review-change"), value)
        failing = approvals(LIMITS["max_runs_per_item"] - 1, outcome="environment")
        cases = [({"last_pusher": "donpetry-bot"}, REVIEWED, "approver_is_author_or_last_pusher"),
                 ({}, REVIEWED + approvals(LIMITS["max_attempts"]), "attempts_exhausted"),
                 ({}, REVIEWED + failing, "run_ceiling")]
        for over_, runs, reason in cases:
            d = go(facts(acts_since_writer=over, **over_), runs)
            self.assertEqual((d["outcome"], d["reason"]), ("hold", reason), reason)

    def test_rounds_are_bounded(self):  # I-14
        runs = list(REVIEWED)
        for i in range(3):
            runs.append(run(role="dev-lead", intent="fix-findings", at="2026-10-11T12:2%d:00Z" % (2 * i), name="a%d" % i))
            runs.append(run(at="2026-10-11T12:2%d:00Z" % (2 * i + 1), name="o%d" % i))
        d = go(facts(**OURS, threads=[thread(ruling="rejected", ruled_at="2026-10-11T12:50:00Z")]), runs)
        self.assertEqual((d["outcome"], d["reason"]), ("hold", "max_rounds"))

    def test_org_concurrency_defers(self):  # I-3
        self.assertEqual(go(facts(), ctx=context(active_runs=4))["reason"], "concurrency")

    def test_an_active_runs_that_is_no_count_defers_and_raises_nothing(self):  # I-3, issue 218
        # The Controller writes the context, but the rule holds for every fact read from outside: a count that is no
        # whole number, a bool among them, or is below zero cannot be read, and the Run defers as on a capacity unread.
        for active in ("3", "", [], {}, 3.0, float("nan"), True, False, -1, "missing"):
            ctx = context(active_runs=active)
            if active == "missing":
                del ctx["active_runs"]
            try:
                d = go(facts(), ctx=ctx)
            except Exception as e:  # what is asserted is that it returns at all
                self.fail("an active_runs of %r raised %r" % (active, e))
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("verifying", "capacity_unreadable", "defer", "review"), active)
        # The other side: a whole number is read, at the limit and below it.
        limit = LIMITS["org_max_active_runs"]
        self.assertEqual(go(facts(), ctx=context(active_runs=limit))["reason"], "concurrency")
        d = go(facts(), ctx=context(active_runs=limit - 1))
        self.assertEqual((d["reason"], d["outcome"]), ("awaiting_review", "admit"))
        self.assertEqual(go(facts(), ctx=context(active_runs=0))["outcome"], "admit")

    def test_observed_capacity_fault_defers_model_runs(self):
        d = go(facts(), ctx=context(model_deferred_until="2026-10-11T14:00:00Z"))
        self.assertEqual((d["outcome"], d["reason"]), ("defer", "capacity"))
        self.assertEqual(go(facts(), ctx=context(model_deferred_until="2026-10-11T12:00:00Z"))["outcome"], "admit")

    def test_no_author_role_means_nobody_is_admitted_to_fix(self):
        # On a pull request the Factory opened, where a named Role's fix would be admitted (decision 0216).
        d = go(facts(**OURS, threads=[thread()]), REVIEWED, cfg=config(author_role=None))
        self.assertEqual((d["outcome"], d["attention"], "admit" in d), ("nothing", "failed", False))

    def test_the_authors_fix_is_admitted_only_on_a_pull_request_the_factory_opened(self):  # issue 823, decision 0216
        # The author Role's fix is its push to the head. On a pull request the Factory opened, for an issue, it is
        # admitted for each cause that goes back to the author. On any other, whose branch is its author's, the same
        # item waits for that author: no Run, and whoever the feed names for the cause.
        person = thread(kind="human", name=COLLEAGUE["name"], severity=None)
        failing = contract(results=[evidence("AC-1", "failing")])
        causes = [(dict(mergeable=False), "conflict"), (dict(checks=with_check(0, "failure")), "check_failed"),
                  (dict(threads=[thread()]), "findings_open"), (dict(threads=[person]), "human_finding"),
                  (dict(acceptance=failing), "acceptance_failed")]
        for over, reason in causes:
            d = go(facts(**OURS, **over), REVIEWED)
            # None for a conflict or a person's Finding (issue 2735).
            if reason in ("conflict", "human_finding"):
                self.assertEqual((d["state"], d["reason"], d["outcome"]), ("addressing", reason, "nothing"), reason)
                self.assertNotIn("admit", d)
            else:
                self.assertEqual((d["state"], d["reason"], d["outcome"]), ("addressing", reason, "admit"), reason)
                self.assertEqual(d["admit"], {"role": "dev-lead", "intent": "fix-findings", "content_id": "sha256:aaaa"})
            # The other side: the Maintainer's own, which a builder's session's is too, a dependency update, and an
            # App's that nothing binds to an issue.
            for whose in ({}, DEPENDENCY, dict(AGENT, opened_for=None)):
                d = go(facts(**dict(whose, **over)), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["outcome"]), ("addressing", reason, "nothing"), (reason, whose))
                self.assertEqual(d["attention"], "needs_you" if reason == "human_finding" else "failed", reason)
                self.assertNotIn("admit", d)
        # The number's boundary: issue 1 is an issue. Nothing else names one: 0, a number below it, a truth value, a
        # number in words or with a fraction, a list. The schema refuses each (tests/test_tools.py); a Kernel given
        # one all the same admits no fix on it.
        self.assertEqual(go(facts(opened_for=1, issue_stands="open", threads=[thread()]), REVIEWED)["admit"]["intent"],
                         "fix-findings")
        for other in (0, -1, True, False, "7", 7.0, [7], {"issue": 7}):
            d = go(facts(opened_for=other, threads=[thread()]), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"], "admit" in d), ("findings_open", "nothing", False), other)
        # Facts made before the fact was, an eval set's among them, do not hold it, and the schema does not require
        # it: no fix, as for null.
        before = facts(threads=[thread()])
        del before["opened_for"]
        self.assertEqual((go(before, REVIEWED)["reason"], go(before, REVIEWED)["outcome"]), ("findings_open", "nothing"))
        # It reaches the fix alone: anyone's pull request is reviewed, and an answer to its Findings awaits a person.
        self.assertEqual(go(facts())["admit"], {"role": "pr-review", "intent": "review-change", "content_id": "sha256:aaaa"})
        for whose in ({}, OURS):
            self.assertNotIn("admit", go(facts(**whose, threads=[thread()]), ANSWERED))
        # No Run is wanted, so the Run ceiling, spent, holds no such item, with a Run waiting or none: the ceiling
        # bounds model spend, and the author who mends it is a person.
        ceiling = LIMITS["max_runs_per_item"]
        spent = [run(conclusion="failure", outcome="capacity", at=at(10 + i), name="e%d" % i) for i in range(ceiling)]
        waiting = dict(run(status="in_progress", at=at(40), name="w"), status="queued")
        for runs in (spent, spent + [waiting]):
            d = go(facts(checks=with_check(1, "failure")), runs)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("addressing", "check_failed", "nothing"), len(runs))
            self.assertEqual(go(facts(**OURS, checks=with_check(1, "failure")), runs)["reason"], "run_ceiling")

    def test_the_configuration_names_no_author_role_until_its_manifest_exists(self):  # issue 675
        # config/defaults.json names no author Role while roles/ holds no manifest for one, so an item that needs a fix,
        # an open blocking Finding or a failed check, waits for a person, with no Run dispatched to a Role that would
        # fail at its read on every pass.
        named = json.loads((ROOT / "config" / "defaults.json").read_text())["author_role"]
        self.assertIsNone(named)        # until roles/dev-lead.json lands, when this test changes with the configuration
        failed = dict(GREEN[0], conclusion="failure")
        for f in (facts(**OURS, threads=[thread()]), facts(**OURS, checks=[failed] + list(GREEN[1:]))):
            d = go(f, REVIEWED, cfg=config(author_role=named))
            self.assertEqual((d["state"], d["outcome"]), ("addressing", "nothing"), d["reason"])
            self.assertNotIn("admit", d)


class Queue(unittest.TestCase):
    """What takes a pull request out of the merge queue: GitHub reads its reviews only on the way in (L-19).

    It stays only while, read as if it were not queued, it would be approved and ready to merge. Any other reading
    takes it out, with that reading's State and reason. Hands-off never acts, and under a Pause the dequeue defers.
    """

    def test_a_conflict_read_a_pass_late_is_the_authors_turn_at_the_next_pass_and_leaves_the_queue(self):  # decision 0214
        # In the second after its base moves a pull request still reads as merging (trials/P-40.at-once.json), and the
        # pass that reads so goes on as for any head that merges: here it enqueues an approved one. Nothing is kept of
        # that read. The next pass, which reads the conflict, sends the head back to its author, and takes it out of the
        # queue if it is there. A merge state not worked out between the two changes neither.
        late = go(facts(reviews=APPROVED), REVIEWED)
        self.assertEqual((late["state"], late["reason"], late["action"]), ("converged", "approved", "enqueue"))
        # No fix is built for a conflict yet (issue 2735), so the item waits in that State, whoever opened it.
        for whose in (OURS, {}):
            d = go(facts(reviews=APPROVED, mergeable=False, **whose), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("addressing", "conflict", "nothing"), whose)
        d = go(facts(reviews=APPROVED, queue=True, mergeable=False), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"], d["attention"]),
                         ("addressing", "conflict", "act", "dequeue", "failed"))
        d = go(facts(reviews=APPROVED, queue=True, mergeable=None), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"))

    def test_a_queued_pull_request_with_no_approval_leaves_the_queue(self):  # I-9, FR-31
        # Its approval no longer stands for its content: there is none, it is of other content, or it was dismissed.
        lost = ([], [review(commit="c0", content="sha256:0000")], [dismissed(review(), MAINTAINER, "approved")])
        for reviews in lost:
            d = go(facts(queue=True, reviews=reviews), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"], d["content_id"]),
                             ("converged", "approval_lost", "act", "dequeue", "sha256:aaaa"), reviews)
        # An open gate takes it out too, whatever approval stands: a writer's thread, or a required Lens's Finding.
        for th in (thread(kind="human", name="don-petry", severity=None), thread()):
            for reviews in (APPROVED, []):
                d = go(facts(queue=True, reviews=reviews, threads=[th]), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                                 ("addressing", "gate_open", ["T1"], "act", "dequeue"), (th["opened_by"], reviews))
        # The other side: a standing approval with no open gate stays in the queue, and so does one that a
        # stranger's thread or a minor Finding is open on.
        for threads in ([], [thread(kind="human", name="stranger", can_write=False, severity=None)],
                        [thread(severity="minor")]):
            d = go(facts(queue=True, reviews=APPROVED, threads=threads), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"), threads)
            self.assertNotIn("action", d)

    def test_a_minor_security_finding_opened_while_queued_takes_it_out_of_the_queue(self):  # FR-33, I-16
        # A required Lens's security Finding is a gate at any severity, so it is one in the merge queue too.
        for severity in ("minor", "info"):
            d = go(facts(queue=True, reviews=APPROVED, threads=[thread(severity=severity, category="security")]),
                   REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                             ("addressing", "gate_open", ["T1"], "act", "dequeue"), severity)
        # The other side: a minor Finding of another category, or from a Lens that is not required, leaves it there.
        for th in (thread(severity="minor"), thread(name="coderabbit", can_write=False, severity="minor",
                                                    category="security")):
            d = go(facts(queue=True, reviews=APPROVED, threads=[th]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"), th)

    def test_a_request_for_changes_made_while_queued_takes_it_out_of_the_queue(self):  # L-14
        # A writer's request gates as that person's thread does, made before the item entered the queue or after.
        asked = review(state="changes_requested", **MAINTAINER, at=at(30))
        d = go(facts(**AGENT, queue=True, reviews=[review(), asked]), ANSWERED)
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d.get("action")),
                         ("addressing", "gate_open", ["don-petry"], "act", "dequeue"))
        # The other side: that person's approval answers it, and the item stays in the queue.
        d = go(facts(**AGENT, queue=True, reviews=[review(), asked, review(**MAINTAINER, at=at(35))]), ANSWERED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"))
        # A stranger's or a Lens's request gates nothing here either.
        for who in (STRANGER, REVIEWER_APP):
            d = go(facts(**AGENT, queue=True, reviews=[review(), review(state="changes_requested", **who)]), ANSWERED)
            self.assertEqual((d["reason"], d["outcome"]), ("in_merge_queue", "nothing"), who)

    def test_a_hold_takes_a_queued_pull_request_out(self):  # FR-23, I-21
        # Taking it out of the queue is the one change the Factory makes to a held item: a merge is the last Effect.
        for reviews in (APPROVED, []):
            d = go(facts(queue=True, label_events=[labelled("factory:hold")], reviews=reviews), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"], d["attention"]),
                             ("held", "human_hold", "act", "dequeue", "needs_you"), reviews)
        # Hands-off means the Factory never acts: the item stays where the Maintainer left it, whatever else holds.
        incomplete = facts()["complete"]
        incomplete["threads"] = False
        for over in ({}, {"label_events": [labelled("factory:hold")]}, {"is_draft": True}, {"reviews": []}, {"complete": incomplete},
                     {"checks": with_check(0, "failure")}):
            f = facts(queue=True, **dict({"reviews": APPROVED}, **over))
            f["label_events"] = f["label_events"] + [labelled("factory:hands-off")]
            d = go(f, REVIEWED)
            self.assertNotEqual(d["outcome"], "act", over)
            self.assertNotIn("action", d)
        d = go(facts(queue=True, label_events=[labelled("factory:hands-off")], reviews=[]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "hands_off", "hold"))
        # A held item that is not queued is only held.
        d = go(facts(label_events=[labelled("factory:hold")], reviews=APPROVED), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "human_hold", "hold"))
        self.assertNotIn("action", d)

    def test_an_approver_who_is_the_author_or_last_pusher_takes_it_out_of_the_queue(self):  # I-26, L-18
        # GitHub does not count that approval, so the item may not merge on it: the Hold the facts establish on the
        # converged path takes a queued item out too.
        for who in ("author", "last_pusher"):
            d = go(facts(queue=True, reviews=APPROVED, **{who: "donpetry-bot"}), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("action"), d["attention"]),
                             ("held", "approver_is_author_or_last_pusher", "act", "dequeue", "needs_you"), who)
            # Under a Pause the dequeue defers, for the Maintainer to see.
            d = go(facts(queue=True, reviews=APPROVED, **{who: "donpetry-bot"}), REVIEWED, ctx=context(paused=True))
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("held", "paused", "defer", "needs_you"), who)
            # The other side: not queued, it is held, as it always was.
            d = go(facts(reviews=APPROVED, **{who: "donpetry-bot"}), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "approver_is_author_or_last_pusher", "hold"))
        # An item with a gate open goes back to its author first, queued or not, as on the converged path.
        for queue, outcome in ((True, "act"), (False, "admit")):
            d = go(facts(queue=queue, reviews=APPROVED, threads=[thread()], author="donpetry-bot", **OURS), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"]), ("gate_open" if queue else "findings_open", outcome), queue)

    def test_every_hold_takes_a_queued_pull_request_out(self):  # FR-23
        # A Hold the facts establish stops every Effect as a person's does: an outside item whose admission was taken
        # away, a diff too large or read short, an empty one.
        outside = {"class": "outside", "author": "stranger", "last_pusher": "stranger"}
        holds = [(outside, "outside_not_admitted"),
                 (dict(outside, label_events=[labelled("factory:admit", at=at(5))], last_push_at=at(10)), "outside_not_admitted"),
                 ({"diff": {"files": 2, "lines": 40, "truncated": True}}, "too_large"),
                 ({"diff": {"files": 2, "lines": LIMITS["max_diff_lines"] + 1, "truncated": False}}, "too_large"),
                 ({"diff": {"files": 2, "lines": 40, "truncated": False,
                            "characters": LIMITS["max_diff_characters"] + 1}}, "too_large"),
                 ({"diff": {"files": 0, "lines": 0, "truncated": False}}, "empty_diff")]
        for over, reason in holds:
            d = go(facts(queue=True, reviews=APPROVED, **over), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("action")),
                             ("held", reason, "act", "dequeue"), over)
            # The other side: not queued, it is only held.
            d = go(facts(reviews=APPROVED, **over), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", reason, "hold"), over)
        # An outside item admitted after its author's latest push stays in the queue.
        d = go(facts(queue=True, reviews=APPROVED, **dict(outside, label_events=[labelled("factory:admit", at=at(5))]),
                     last_push_at=at(1)), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"]), ("in_merge_queue", "nothing"))

    def test_a_read_that_fails_takes_a_pull_request_out_of_the_queue(self):  # I-13
        # A dequeue is a stop, not work: a fact that cannot be read takes the item out rather than leaving it to merge.
        rv = dict(review(state="changes_requested", **MAINTAINER), by=None)
        for part in PARTS:
            f = facts(queue=True, reviews=APPROVED)
            f["complete"][part] = False
            d = go(f, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                             (None, "facts_incomplete", [part], "act", "dequeue"), part)
        d = go(facts(**AGENT, queue=True, reviews=[review(), rv]), ANSWERED)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]), (None, "review_unreadable", "act", "dequeue"))
        # So does a required Lens's thread whose category or severity cannot be read.
        th = thread(severity="minor", category=None)
        d = go(facts(queue=True, reviews=APPROVED, threads=[th]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                         (None, "thread_unreadable", ["T1"], "act", "dequeue"))
        self.assertEqual(go(facts(reviews=APPROVED, threads=[th]), REVIEWED)["outcome"], "defer")
        # The other side: not queued, the same read defers and acts on nothing.
        d = go(facts(**AGENT, reviews=[review(), rv]), ANSWERED)
        self.assertEqual((d["reason"], d["outcome"]), ("review_unreadable", "defer"))
        self.assertNotIn("action", d)

    def test_a_check_that_no_longer_passes_takes_it_out_of_the_queue(self):  # I-9, I-27
        # Convergence must still hold on the content: a required check that now fails or gives no verdict, or a
        # conflict with the base. Each is a definite answer, and none ends on its own.
        lens = LENS_OF[GREEN[0]["name"]]
        cases = [({"checks": with_check(0, "failure")}, "addressing", "check_failed", [lens]),
                 ({"checks": with_check(0, "timed_out")}, "addressing", "check_failed", [lens]),
                 ({"checks": with_check(0, "neutral")}, "verifying", "check_unreadable", [lens]),
                 ({"mergeable": False}, "addressing", "conflict", [])]
        for over, state, reason, evidence in cases:
            d = go(facts(queue=True, reviews=APPROVED, **over), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                             (state, reason, evidence, "act", "dequeue"), reason)
        # The other side: every check passing and the review there, it stays.
        self.assertEqual(go(facts(queue=True, reviews=APPROVED), REVIEWED)["reason"], "in_merge_queue")

    def test_a_check_from_another_app_or_a_failure_beside_a_pass_takes_it_out_of_the_queue(self):  # I-9, I-27
        # A Lens is read from its own App alone, and from every check it reports there, on a queued item too.
        lens = LENS_OF[GREEN[0]["name"]]
        foreign = "%s:from_app:%d" % (lens, OTHER_APP)
        cases = [([dict(GREEN[0], app_id=OTHER_APP)], "verifying", "check_unreadable", foreign),
                 ([GREEN[0], dict(GREEN[0], app_id=OTHER_APP)], "verifying", "check_unreadable", foreign),
                 ([dict(GREEN[0], app_id=OTHER_APP), dict(GREEN[1], conclusion="failure")], "verifying",
                  "check_unreadable", foreign),
                 ([dict(GREEN[0], conclusion="failure"), GREEN[0]], "addressing", "check_failed", lens),
                 ([GREEN[0], dict(GREEN[0], conclusion="failure")], "addressing", "check_failed", lens),
                 ([GREEN[0], dict(GREEN[0], conclusion="neutral")], "verifying", "check_unreadable", lens)]
        for entries, state, reason, evidence in cases:
            d = go(facts(queue=True, reviews=APPROVED, checks=entries + GREEN[1:]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                             (state, reason, [evidence], "act", "dequeue"), entries)
        # The other side: one still running beside a pass is a wait, and a wait takes nothing out; nor do two passes.
        for entries in ([GREEN[0], dict(GREEN[0], conclusion="in_progress")], [GREEN[0], dict(GREEN[0])]):
            d = go(facts(queue=True, reviews=APPROVED, checks=entries + GREEN[1:]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"), entries)

    def test_a_check_from_another_workflow_takes_it_out_of_the_queue(self):  # I-9, I-27
        # A Lens GitHub Actions runs is read from its own workflow file alone, on a queued item too.
        actions = next(c for c in GREEN if isinstance(c["workflow"], str))
        lens = LENS_OF[actions["name"]]
        for path, shown in ((OTHER_WORKFLOW, OTHER_WORKFLOW), (None, "unreadable")):
            for entries in ([dict(actions, workflow=path)] + GREEN, GREEN + [dict(actions, workflow=path)]):
                d = go(facts(queue=True, reviews=APPROVED, checks=entries), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                                 ("verifying", "check_unreadable", ["%s:from_workflow:%s" % (lens, shown)], "act",
                                  "dequeue"), path)
        # The other side: two checks from its own file, both passing, take nothing out.
        d = go(facts(queue=True, reviews=APPROVED, checks=GREEN + [dict(actions)]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"))

    def test_a_lens_run_replaced_in_its_suite_by_a_created_one_admits_nothing(self):  # I-9, I-27, issue 496
        # Were a check a job created under a Lens's name to replace the Lens's own run in its suite, it would be all the
        # facts hold of it. GitHub has not been seen to do that: a created check replaced only one created before it
        # (trials/P-42.rollup.json), and stood beside a job's run, either first (trials/P-35.json). Read with no file
        # (decision 0104), it leaves the Lens unreadable all the same, whatever the replaced run concluded.
        actions = next(c for c in GREEN if isinstance(c["workflow"], str))
        lens = LENS_OF[actions["name"]]
        checks = [c for c in GREEN if c is not actions] + [dict(actions, workflow=None, conclusion="success")]
        unreadable = ["%s:from_workflow:unreadable" % lens]
        d = go(facts(queue=True, reviews=APPROVED, checks=checks), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                         ("verifying", "check_unreadable", unreadable, "act", "dequeue"))
        for f in (facts(reviews=APPROVED, checks=checks), facts(checks=checks)):
            d = go(f, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"]),
                             ("verifying", "check_unreadable", unreadable, "defer"))
        # The other side: the Lens's own run in its place, with the same verdict, converges and stays queued.
        self.assertEqual(go(facts(reviews=APPROVED), REVIEWED)["state"], "converged")
        self.assertEqual(go(facts(queue=True, reviews=APPROVED), REVIEWED)["reason"], "in_merge_queue")

    def test_a_queued_item_whose_evidence_goes_missing_or_unreadable_leaves_the_queue(self):  # I-31, I-13
        # GitHub's merge queue knows nothing of an acceptance contract, so a queued item stays only while every
        # criterion has passing evidence on its content. Evidence that is gone, as an artifact is after its retention,
        # or is for other content, takes it out, and so does a failure or evidence that cannot be read.
        both = [evidence("AC-1"), evidence("AC-2")]
        cases = [(contract(), "verifying", "acceptance_evidence_missing", ["AC-1", "AC-2"]),
                 (contract(results=[evidence("AC-1"), evidence("AC-2", content="sha256:0000")]), "verifying",
                  "acceptance_evidence_missing", ["AC-2"]),
                 (contract(results=[evidence("AC-1"), evidence("AC-2", "failing")]), "addressing",
                  "acceptance_failed", ["AC-2"]),
                 (contract(results=both + [evidence("AC-1", content="")]), None, "acceptance_unreadable", []),
                 (contract(results=both + [evidence("AC-3")]), None, "acceptance_unreadable", [])]
        for acceptance, state, reason, lacking in cases:
            d = go(facts(queue=True, reviews=APPROVED, acceptance=acceptance), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                             (state, reason, lacking, "act", "dequeue"), reason)
        # The other side: every criterion passing on this content, it stays; and so does an item with no contract.
        for acceptance in (contract(results=both), None):
            d = go(facts(queue=True, reviews=APPROVED, acceptance=acceptance), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"))

    def test_a_normal_wait_leaves_a_pull_request_in_the_queue(self):  # I-13
        # A wait ends on its own, so it takes nothing out. GitHub reports the merge state as unknown each time the base
        # moves, and the base moves each time the queue merges another item: a dequeue on it would empty the queue. A
        # required check that is pending or not there yet, and a required Lens that has not reported on this content,
        # are waits too. Each is read past, and what lies behind it still decides.
        waits = [({"mergeable": None}, REVIEWED, (None, "mergeable_unreadable")),
                 ({"mergeable": "UNKNOWN"}, REVIEWED, (None, "mergeable_unreadable")),
                 ({"checks": with_check(0, "pending")}, REVIEWED, ("verifying", "awaiting_checks")),
                 ({"checks": with_check(0, "absent")}, REVIEWED, ("verifying", "awaiting_checks")),
                 ({}, (), ("verifying", "awaiting_review")),
                 ({}, [run(conclusion="failure", outcome="environment")], ("verifying", "awaiting_review")),
                 ({"mergeable": None, "checks": with_check(0, "pending")}, (), (None, "mergeable_unreadable"))]
        for over, runs, unqueued in waits:
            d = go(facts(queue=True, reviews=APPROVED, **over), runs)
            self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"), over)
            self.assertNotIn("action", d)
            # The other side: not queued, the same item waits as it always did.
            d = go(facts(reviews=APPROVED, **over), runs)
            self.assertEqual((d["state"], d["reason"]), unqueued, over)
            self.assertNotEqual(d["outcome"], "act", over)
            # And behind the wait, a definite stop still takes the item out.
            behind = [({"reviews": []}, "approval_lost"), ({"threads": [thread()]}, "gate_open")]
            if "checks" not in over:
                behind.append(({"checks": with_check(1, "failure")}, "check_failed"))
            for more, reason in behind:
                d = go(facts(queue=True, **dict({"reviews": APPROVED}, **over, **more)), runs)
                self.assertEqual((d["reason"], d["outcome"], d.get("action")), (reason, "act", "dequeue"), (over, more))

    def test_a_draft_leaves_the_queue_and_an_unserved_item_is_left_alone(self):
        # A draft is not ready, so it cannot be ready to merge. An item whose base is not protected is not served at
        # all: the Factory makes no change to it, a dequeue among them.
        d = go(facts(queue=True, is_draft=True, reviews=APPROVED), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]), ("draft", "draft", "act", "dequeue"))
        d = go(facts(queue=True, targets_protected=False, reviews=[]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("not_served", "base_not_protected", "nothing"))
        self.assertNotIn("action", d)
        # Nor is a merged or closed item touched, whatever the queue says.
        for state in ("merged", "closed"):
            d = go(facts(state=state, queue=True, reviews=[]), REVIEWED)
            self.assertEqual((d["state"], d["outcome"]), (state, "nothing"))

    def test_under_a_pause_a_dequeue_defers_for_the_maintainer(self):  # I-7
        # A dequeue defers like every other act. Only the Maintainer can stop the merge now, so each one needs them.
        incomplete = facts()["complete"]
        incomplete["reviews"] = False
        stops = [({"label_events": [labelled("factory:hold")], "reviews": APPROVED}, "held"),
                 ({"reviews": []}, "converged"),
                 ({"reviews": APPROVED, "threads": [thread(kind="human", name="don-petry", severity=None)]}, "addressing"),
                 ({"reviews": APPROVED, "checks": with_check(0, "failure")}, "addressing"),
                 ({"reviews": APPROVED, "complete": incomplete}, None)]
        for over, state in stops:
            for paused, reason in ((True, "paused"), (None, "pause_unreadable")):
                d = go(facts(queue=True, **over), REVIEWED, ctx=context(paused=paused))
                self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                                 (state, reason, "defer", "needs_you"), (over, paused))
                self.assertNotIn("action", d)
            self.assertEqual(go(facts(queue=True, **over), REVIEWED)["action"], "dequeue", over)
        # The other side: an item that may stay is not the Maintainer's to see because of the Pause.
        d = go(facts(queue=True, reviews=APPROVED), REVIEWED, ctx=context(paused=True))
        self.assertEqual((d["reason"], d["outcome"], d["attention"]), ("in_merge_queue", "nothing", "ready"))

    def test_a_dequeue_is_never_refused_at_the_act_ceiling(self):  # I-8
        # An act that stops work is counted and never refused, so neither the count nor its reading stops it.
        stops = [({"label_events": [labelled("factory:hold")], "reviews": APPROVED}, "human_hold"), ({"reviews": []}, "approval_lost"),
                 ({"reviews": APPROVED, "threads": [thread()]}, "gate_open")]
        for over, reason in stops:
            for acts in (LIMITS["max_acts_per_item"], LIMITS["max_acts_per_item"] + 1, None, -1):
                d = go(facts(queue=True, acts_since_writer=acts, **over), REVIEWED)
                self.assertEqual((d["reason"], d["outcome"], d.get("action")), (reason, "act", "dequeue"), (reason, acts))
        # The other side: the same count refuses an enqueue.
        d = go(facts(reviews=APPROVED, acts_since_writer=LIMITS["max_acts_per_item"]), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"]), ("act_ceiling", "hold"))

    def test_a_run_in_progress_does_not_keep_a_pull_request_in_the_queue(self):  # I-2
        # A dequeue is the Controller's act, not a Run, and it stops work: one writer per item does not delay it.
        busy = REVIEWED + [run(role="dev-lead", intent="fix-findings", status="in_progress", at=at(20), name="r2")]
        for over, reason in (({"label_events": [labelled("factory:hold")], "reviews": APPROVED}, "human_hold"),
                             ({"reviews": []}, "approval_lost")):
            d = go(facts(queue=True, **over), busy)
            self.assertEqual((d["reason"], d["outcome"], d.get("action")), (reason, "act", "dequeue"), reason)
        # The other side: a Run in progress still holds an item that is not queued.
        d = go(facts(reviews=[]), busy)
        self.assertEqual((d["outcome"], d["attention"]), ("nothing", "working"))


# A run record of the Factory's own workflow, not completed, still listed under the workflow's name: GitHub's run id,
# from trials/P-17.json, and when its record was created, this second. Which item it is on cannot be read (decision 0036).
UNNAMED = {"run": "39086879694", "created_at": NOW, "status": "in_progress"}


def seconds_before(time: str, seconds: int) -> str:
    return (datetime.datetime.strptime(time, "%Y-%m-%dT%H:%M:%SZ")
            - datetime.timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


class UnidentifiedRuns(unittest.TestCase):
    """A Run listed before its run-name may be the Run in flight on any item: it defers every admission (I-46)."""

    def test_an_unidentified_run_defers_a_run_on_a_pull_request(self):  # I-46, I-13
        d = go(facts(), ctx=context(unidentified_runs=[UNNAMED]))
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("verifying", "run_unidentified", "defer", "review"))
        self.assertNotIn("admit", d)
        # The other side: once every Run listed is named, the review is admitted.
        d = go(facts(), ctx=context(unidentified_runs=[]))
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("verifying", "awaiting_review", "admit"))

    def test_a_list_of_unidentified_runs_that_cannot_be_read_defers(self):  # I-13
        # Nothing is defaulted: a list that is missing, or is not a list, may hold a Run, and defers as one would.
        missing = context()
        del missing["unidentified_runs"]
        for ctx in (missing, context(unidentified_runs=None), context(unidentified_runs=UNNAMED),
                    context(unidentified_runs={}), context(unidentified_runs=""), context(unidentified_runs=())):
            d = go(facts(), ctx=ctx)
            self.assertEqual((d["reason"], d["outcome"]), ("run_unidentified", "defer"), ctx.get("unidentified_runs"))

    def test_a_list_of_unidentified_runs_that_cannot_be_read_defers_an_approval(self):  # I-13, I-46
        # An approval is a Run: a list that is missing, or is not a list, defers it as a Run would be.
        missing = context()
        del missing["unidentified_runs"]
        for ctx in (missing, context(unidentified_runs=None), context(unidentified_runs={}),
                    context(unidentified_runs=""), context(unidentified_runs=())):
            d = go(facts(), REVIEWED, ctx=ctx)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("action")),
                             ("converged", "run_unidentified", "defer", None), ctx.get("unidentified_runs", "missing"))
        # The other side: an empty list lets the approval through.
        d = go(facts(), REVIEWED, ctx=context(unidentified_runs=[]))
        self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"))

    def test_an_unidentified_run_is_asked_after_the_brakes(self):  # I-8, I-7, decision 0003
        # At the Run ceiling the Hold shows, and under a Pause the Pause defers: each before an unidentified Run.
        ceiling = LIMITS["max_runs_per_item"]
        fixes = [run(role="dev-lead", intent="fix-findings", at=at(10 + i), name="f%d" % i) for i in range(ceiling)]
        unnamed = context(unidentified_runs=[UNNAMED])
        d = go(facts(), fixes, ctx=unnamed)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("held", "run_ceiling", "hold", "needs_you"))
        d = go(facts(), fixes[1:], ctx=unnamed)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("verifying", "run_unidentified", "defer"))
        d = go(facts(), ctx=context(paused=True, unidentified_runs=[UNNAMED]))
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("verifying", "paused", "defer"))

    def test_an_unidentified_run_defers_an_approval(self):  # I-46: an approval is a Run
        d = go(facts(), REVIEWED, ctx=context(unidentified_runs=[UNNAMED]))
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("converged", "run_unidentified", "defer", "ready"))
        self.assertNotIn("action", d)
        d = go(facts(), REVIEWED)
        self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"))
        # The brakes are asked first: spent approvals hold the item.
        d = go(facts(), REVIEWED + approvals(LIMITS["max_attempts"]), ctx=context(unidentified_runs=[UNNAMED]))
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "attempts_exhausted", "hold"))

    def test_an_unidentified_run_past_the_window_admits_and_is_one_alert(self):  # issue 270, trials/P-17.json
        # P-17 saw a Run's name listed within 3.7 s of its dispatch. A completed Run unnamed for max_unnamed_run_seconds
        # is no Run waiting for its name: it stops deferring admissions, and is one alert, named by its run id, which
        # the view shows until a person deletes the run. One second inside the window it still defers.
        limit = LIMITS["max_unnamed_run_seconds"]
        def unnamed(age: int, run: str = UNNAMED["run"], status: str = "completed") -> dict:
            return {"run": run, "created_at": seconds_before(NOW, age), "status": status}
        for age in (0, 1, limit - 1, -5):     # a record the clock reads as later than now waits too
            ctx = context(unidentified_runs=[unnamed(age)])
            d = go(facts(), ctx=ctx)
            self.assertEqual((d["reason"], d["outcome"]), ("run_unidentified", "defer"), age)
            self.assertEqual(go(facts(), REVIEWED, ctx=ctx)["reason"], "run_unidentified", age)
            self.assertEqual(stuck_runs(ctx, CONFIG, NOW), [], age)
        for age in (limit, limit + 1, 90 * 24 * 3600):
            ctx = context(unidentified_runs=[unnamed(age)])
            self.assertEqual(go(facts(), ctx=ctx)["outcome"], "admit", age)
            d = go(facts(), REVIEWED, ctx=ctx)
            self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"), age)
            self.assertEqual(stuck_runs(ctx, CONFIG, NOW), [{"alert": "run_unnamed", "run": UNNAMED["run"]}], age)
        # One not yet completed may be a Run running on an item now: it defers whatever its age, and past the window it
        # is an alert all the same.
        for status in ("queued", "in_progress"):
            ctx = context(unidentified_runs=[unnamed(limit + 1, status=status)])
            self.assertEqual(go(facts(), ctx=ctx)["reason"], "run_unidentified", status)
            self.assertEqual(go(facts(), REVIEWED, ctx=ctx)["reason"], "run_unidentified", status)
            self.assertEqual(stuck_runs(ctx, CONFIG, NOW), [{"alert": "run_unnamed", "run": UNNAMED["run"]}], status)
        # One alert to a run, however many passes or items read it; one inside the window beside it still defers.
        ctx = context(unidentified_runs=[unnamed(limit, "7"), unnamed(limit + 9, "7")])
        self.assertEqual(stuck_runs(ctx, CONFIG, NOW), [{"alert": "run_unnamed", "run": "7"}])
        self.assertEqual(go(facts(), ctx=ctx)["outcome"], "admit")
        ctx = context(unidentified_runs=[unnamed(limit, "7"), unnamed(limit - 1, "8")])
        self.assertEqual((go(facts(), ctx=ctx)["reason"], stuck_runs(ctx, CONFIG, NOW)),
                         ("run_unidentified", [{"alert": "run_unnamed", "run": "7"}]))
        # A window of one second: a Run created this second still waits, one a second old does not.
        cfg = json.loads(json.dumps(CONFIG))
        cfg["limits"]["max_unnamed_run_seconds"] = 1
        self.assertEqual(go(facts(), ctx=context(unidentified_runs=[unnamed(0)]), cfg=cfg)["reason"], "run_unidentified")
        self.assertEqual(go(facts(), ctx=context(unidentified_runs=[unnamed(1)]), cfg=cfg)["outcome"], "admit")

    def test_past_max_unnamed_runs_every_run_defers(self):  # issue 270, decision 0036
        # A Run on an item, unnamed past the window, is missing from that item's attempts and Run ceiling: a name the
        # port cannot read, from a Factory bug or a broken name expression, would admit on the item without bound. So
        # past max_unnamed_runs such Runs every Run and approval defers, runs_unnamed, until a person deletes them; an
        # act that admits no Run goes ahead.
        limit, most = LIMITS["max_unnamed_run_seconds"], LIMITS["max_unnamed_runs"]
        def past(n: int) -> list:
            return [{"run": str(7 + i), "created_at": seconds_before(NOW, limit + i), "status": "completed"}
                    for i in range(n)]
        self.assertEqual(go(facts(), ctx=context(unidentified_runs=past(most)))["outcome"], "admit")
        for n in (most + 1, most + 5):
            ctx = context(unidentified_runs=past(n))
            d = go(facts(), ctx=ctx)
            self.assertEqual((d["reason"], d["outcome"], d["attention"]), ("runs_unnamed", "defer", "review"), n)
            self.assertEqual(go(facts(), REVIEWED, ctx=ctx)["reason"], "runs_unnamed", n)
            self.assertEqual(len(stuck_runs(ctx, CONFIG, NOW)), n)
            d = go(facts(reviews=APPROVED), REVIEWED, ctx=ctx)
            self.assertEqual((d["outcome"], d.get("action")), ("act", "enqueue"), n)
        # The same run listed twice is one.
        twice = past(most) + past(most)
        self.assertEqual(go(facts(), ctx=context(unidentified_runs=twice))["outcome"], "admit")
        # The brakes come first: spent attempts hold an approval, and a Pause defers it, before the bound.
        ctx = context(unidentified_runs=past(most + 1))
        d = go(facts(), REVIEWED + approvals(LIMITS["max_attempts"]), ctx=ctx)
        self.assertEqual((d["outcome"], d["reason"]), ("hold", "attempts_exhausted"))
        d = go(facts(), REVIEWED, ctx=dict(ctx, paused=True))
        self.assertEqual(d["reason"], "paused")
        # With none past the window the bound is not read, as a limit of the list.
        for bad in (None, "1", 0, True):
            cfg = json.loads(json.dumps(CONFIG))
            if bad is None:
                del cfg["limits"]["max_unnamed_runs"]
            else:
                cfg["limits"]["max_unnamed_runs"] = bad
            self.assertEqual(go(facts(), ctx=context(unidentified_runs=[]), cfg=cfg)["outcome"], "admit", bad)
            d = go(facts(), REVIEWED, ctx=context(unidentified_runs=[]), cfg=cfg)
            self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"), bad)
        # At the bound exactly, an approval goes ahead; one more, and it waits.
        d = go(facts(), REVIEWED, ctx=context(unidentified_runs=past(most)))
        self.assertEqual((d["outcome"], d.get("action")), ("act", "issue_approval"))

    def test_the_scope_reads_the_unnamed_runs_as_each_decision_does(self):  # issue 270, issue 193's ruling 8 amended
        # A pass with no item to decide still raises what holds the whole scope: unnamed_scope says what every
        # Decision would of the unnamed Runs, the alerts among it.
        limit, most = LIMITS["max_unnamed_run_seconds"], LIMITS["max_unnamed_runs"]
        def runs(*ages, status="completed") -> list:
            return [{"run": str(7 + i), "created_at": seconds_before(NOW, a), "status": status} for i, a in enumerate(ages)]
        cases = [([], (False, [], False)), (runs(0), (True, [], False)), (runs(limit + 1, status="in_progress"),
                 (True, ["7"], False)), (runs(limit), (False, ["7"], False)),
                 (runs(*[limit + i for i in range(most + 1)]), (False, [str(7 + i) for i in range(most + 1)], True))]
        for listed, (defers, alerts, bounded) in cases:
            ctx = context(unidentified_runs=listed)
            got = unnamed_scope(ctx, CONFIG, NOW)
            self.assertEqual((got["defers"], [a["run"] for a in got["alerts"]], got["bounded"]), (defers, alerts, bounded))
            reason = go(facts(), ctx=ctx)["reason"]
            self.assertEqual(reason == "run_unidentified", defers, listed)
            self.assertEqual(reason == "runs_unnamed", bounded, listed)
        flight = runs(limit + 1, status="in_progress") + runs(*[limit + 5 + i for i in range(most + 1)])
        for i, entry in enumerate(flight):
            entry["run"] = str(100 + i)
        got = unnamed_scope(context(unidentified_runs=flight), CONFIG, NOW)
        self.assertEqual((got["defers"], got["bounded"], len(got["alerts"])), (True, False, most + 2))
        self.assertEqual(go(facts(), ctx=context(unidentified_runs=flight))["reason"], "run_unidentified")
        for bad in (None, "x", [None]):
            got = unnamed_scope(context(unidentified_runs=bad), CONFIG, NOW)
            self.assertEqual((got["defers"], got["alerts"], got["bounded"]), (True, [], False), bad)
        self.assertEqual(unnamed_scope(None, None, "now"), {"defers": True, "alerts": [], "bounded": False})

    def test_an_unidentified_run_that_cannot_be_read_defers_and_raises_no_alert(self):  # issue 270, I-13
        # A run id, a creation, a status or a limit that cannot be read is a list that cannot be read: every Run defers,
        # an approval too, and no alert names what cannot be read.
        limit = LIMITS["max_unnamed_run_seconds"]
        old = seconds_before(NOW, limit + 1)
        for entry in ("39086879694", {"run": "39086879694", "status": "completed"},
                      {"created_at": old, "status": "completed"}, {"run": "7", "created_at": old},
                      {"run": "7", "created_at": old, "status": "done"}, {"run": "7", "created_at": old, "status": None},
                      {"run": 39086879694, "created_at": old, "status": "completed"},
                      {"run": "run-7", "created_at": old, "status": "completed"},
                      {"run": "", "created_at": old, "status": "completed"},
                      {"run": "7", "created_at": "yesterday", "status": "completed"},
                      {"run": "7", "created_at": None, "status": "completed"}, None):
            ctx = context(unidentified_runs=[entry])
            self.assertEqual(go(facts(), ctx=ctx)["reason"], "run_unidentified", entry)
            self.assertEqual(go(facts(), REVIEWED, ctx=ctx)["reason"], "run_unidentified", entry)
            self.assertEqual(stuck_runs(ctx, CONFIG, NOW), [], entry)
        ctx = context(unidentified_runs=[{"run": "7", "created_at": old, "status": "completed"}])
        for name in ("max_unnamed_run_seconds", "max_unnamed_runs"):
            for bad in (None, 0, -1, True, 60.0, "60"):
                cfg = json.loads(json.dumps(CONFIG))
                if bad is None:
                    del cfg["limits"][name]
                else:
                    cfg["limits"][name] = bad
                self.assertEqual(go(facts(), ctx=ctx, cfg=cfg)["reason"], "run_unidentified", (name, bad))
                self.assertEqual(stuck_runs(ctx, cfg, NOW), [], (name, bad))
        self.assertEqual(stuck_runs(ctx, CONFIG, "now"), [])
        # A context or a configuration that is no object names nothing, and raises nothing.
        for bad in (None, [], "context"):
            self.assertEqual((stuck_runs(bad, CONFIG, NOW), stuck_runs(ctx, bad, NOW)), ([], []), bad)
        self.assertEqual(stuck_runs(ctx, dict(CONFIG, limits=None), NOW), [])
        self.assertEqual(go(facts(), ctx=context(unidentified_runs=[]))["outcome"], "admit")

    def test_an_unidentified_run_stops_no_enqueue_and_no_dequeue(self):  # I-46, FR-23
        # An enqueue admits no Run, and a dequeue stops work: neither waits for the name.
        unnamed = context(unidentified_runs=[UNNAMED])
        d = go(facts(reviews=APPROVED), REVIEWED, ctx=unnamed)
        self.assertEqual((d["state"], d["outcome"], d.get("action")), ("converged", "act", "enqueue"))
        d = go(facts(queue=True, label_events=[labelled("factory:hold")], reviews=APPROVED), REVIEWED, ctx=unnamed)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d.get("action")),
                         ("held", "human_hold", "act", "dequeue"))


class GitHubsLimit(unittest.TestCase):
    """A Role that pushes waits, in its App's installation alone, until GitHub's limit resets (issue 838)."""

    def test_a_pushing_roles_run_waits_in_its_installation_until_the_reset(self):  # issue 838
        pushing = dict(CONFIG, pushers=["pr-review"])
        def waits(*entries) -> dict:
            return context(github_deferred=list(entries))
        held = {"role": "pr-review", "owner": "combsmith", "until": "2026-10-11T13:00:01Z"}
        d = go(facts(), ctx=waits(held), cfg=pushing)
        self.assertEqual((d["outcome"], d["reason"], d["attention"]), ("defer", "github_capacity", "review"))
        # At the reset it is admitted; another owner's installation, another Role's, or a Role that does not push, waits
        # for nothing.
        for entry, cfg in ((dict(held, until=NOW), pushing), (dict(held, owner="combsmith-labs"), pushing),
                           (dict(held, owner="comb"), pushing), (dict(held, role="dev-lead"), pushing),
                           (held, CONFIG), (held, dict(CONFIG, pushers=["dev-lead"]))):
            self.assertEqual(go(facts(), ctx=waits(entry), cfg=cfg)["outcome"], "admit", (entry, cfg.get("pushers")))
        self.assertEqual(go(facts(), ctx=waits(dict(held, until=NOW), held), cfg=pushing)["reason"], "github_capacity")
        self.assertEqual(go(facts(), ctx=waits(held, dict(held, owner="combsmith-labs")), cfg=pushing)["reason"],
                         "github_capacity")
        self.assertEqual(go(facts(), ctx=waits(dict(held, until="2026-10-11T12:59:59Z")), cfg=pushing)["outcome"], "admit")
        # The owner is the item's, in any case; and the Role is the one the Run is wanted for.
        elsewhere = facts(item=dict(facts()["item"], repo="combsmith-labs/x"))
        self.assertEqual(go(elsewhere, ctx=waits(dict(held, owner="combsmith-labs")), cfg=pushing)["reason"],
                         "github_capacity")
        self.assertEqual(go(elsewhere, ctx=waits(held), cfg=pushing)["outcome"], "admit")
        self.assertEqual(go(facts(), ctx=waits(dict(held, owner="CombSmith")), cfg=pushing)["reason"], "github_capacity")
        fixing = facts(**AGENT, checks=with_check(0, "failure"))
        fixer = dict(held, role="dev-lead")
        d = go(fixing, REVIEWED, ctx=waits(fixer), cfg=dict(CONFIG, pushers=["dev-lead"]))
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("addressing", "github_capacity", "defer"))
        self.assertEqual(go(fixing, REVIEWED, ctx=waits(fixer), cfg=pushing)["outcome"], "admit")
        # The model's own deferral is not read for it, and the whole-scope causes are named first.
        self.assertEqual(go(facts(), ctx=waits(held), cfg=pushing)["reason"], "github_capacity")
        ctx = dict(waits(held), model_deferred_until="2026-10-11T14:00:00Z")
        self.assertEqual(go(facts(), ctx=ctx, cfg=pushing)["reason"], "capacity")
        self.assertEqual(go(facts(), ctx=dict(waits(held), active_runs=None), cfg=pushing)["reason"],
                         "capacity_unreadable")

    def test_a_wait_or_a_list_of_pushers_that_cannot_be_read_defers_a_pushing_role_alone(self):  # issue 838
        pushing = dict(CONFIG, pushers=["pr-review"])
        held = {"role": "pr-review", "owner": "combsmith", "until": "2026-10-11T13:00:01Z"}
        for bad in (None, "x", [None], [dict(held, until="soon")], [dict(held, role=7)], [dict(held, owner=None)],
                    [{"role": "pr-review", "owner": "combsmith"}], [dict(held, owner="")], [dict(held, role="")]):
            ctx = context(github_deferred=bad)
            d = go(facts(), ctx=ctx, cfg=pushing)
            self.assertEqual((d["outcome"], d["reason"]), ("defer", "github_capacity_unreadable"), bad)
            self.assertEqual(go(facts(), ctx=ctx)["outcome"], "admit", bad)
        unread = context()
        del unread["github_deferred"]
        self.assertEqual(go(facts(), ctx=unread, cfg=pushing)["reason"], "github_capacity_unreadable")
        self.assertEqual(go(facts(), ctx=unread)["outcome"], "admit")
        for bad in (None, "pr-review", [7], {"pr-review": True}):
            cfg = dict(CONFIG, pushers=bad)
            self.assertEqual(go(facts(), cfg=cfg)["reason"], "github_capacity_unreadable", bad)
        cfg = dict(CONFIG)
        del cfg["pushers"]
        self.assertEqual(go(facts(), cfg=cfg)["reason"], "github_capacity_unreadable")
        self.assertEqual(go(facts(), cfg=pushing)["outcome"], "admit")
        # An item's owner, or a time, that cannot be read defers a Role that pushes, and no other.
        for item, now in (({"repo": None}, NOW), ({"repo": "software-factory"}, NOW), ({"repo": "/x"}, NOW),
                          ({"repo": "combsmith/x"}, "later")):
            self.assertIsNone(derive.github_waiting(context(), item, "pr-review", ["pr-review"], now), (item, now))
            self.assertIs(derive.github_waiting(context(), item, "pr-review", [], now), False, (item, now))
        self.assertIs(derive.github_waiting(context(), {"repo": "combsmith/x"}, "pr-review", ["pr-review"], NOW), False)

    def test_a_run_github_limited_is_no_attempt(self):  # issue 838
        limited = [run(conclusion="failure", outcome="github_capacity", at="2026-10-11T12:1%d:00Z" % i, name="g%d" % i)
                   for i in range(LIMITS["max_attempts"])]
        self.assertEqual(go(facts(), limited)["outcome"], "admit")
        # It reached a model, so it counts toward the Run ceiling.
        spent = [run(conclusion="failure", outcome="github_capacity", at="2026-10-11T12:%02d:00Z" % i, name="s%d" % i)
                 for i in range(LIMITS["max_runs_per_item"])]
        self.assertEqual(brakes.run_ceilings(_decision, facts(), [], "review-change", spent, LIMITS)["reason"],
                         "run_ceiling")
        self.assertIsNone(brakes.run_ceilings(_decision, facts(), [], "review-change", spent[1:], LIMITS))


class Staleness(unittest.TestCase):
    """A wait past its State's limit is the Maintainer's to see, and what happens next does not change (I-1, FR-3)."""

    # The poller has run without a break since long before any of these items last moved.
    PASSING = context(passes_since="2026-10-11T09:00:00Z")
    # Every required check passed at minute 5, but one that has not reported.
    SILENT = [dict(GREEN[0], conclusion="pending", completed_at=None)] + GREEN[1:]

    def waits(self) -> list:
        """(facts, runs, State, its attention, when it last moved): one wait for each State that can go stale."""
        return [(facts(checks=self.SILENT), (), "verifying", "review", at(5)),
                (facts(), REVIEWED, "converged", "ready", at(10)),
                (facts(queue=True, reviews=APPROVED), REVIEWED, "queued", "ready", at(15))]

    def test_a_lens_that_never_reports_is_stale(self):  # I-1
        for f, runs, state, waiting, moved in self.waits():
            limit = CONFIG["lifecycle"]["stale_after_minutes"][state]
            before = go(f, runs, self.PASSING, now=later(moved, limit - 1))
            self.assertEqual((before["state"], before["attention"]), (state, waiting), state)
            # At the limit it is not yet past it.
            self.assertEqual(go(f, runs, self.PASSING, now=later(moved, limit))["attention"], waiting, state)
            past = go(f, runs, self.PASSING, now=later(moved, limit + 1))
            self.assertEqual(past["attention"], "stale", state)
            # Only the attention changes: the State, the reason, the outcome and any act are as they were.
            self.assertEqual(dict(past, attention=waiting), before, state)

    def test_staleness_counts_only_while_passes_run(self):  # I-1, §4.6
        # The check went silent at minute 5, so by 13:00 the wait is 55 minutes against a limit of 30. But a wait
        # counts only while passes ran: an outage of the poller is one health alert, not one for each item.
        f = facts(checks=self.SILENT)
        for since, attention in (("2026-10-11T12:40:00Z", "review"), ("2026-10-11T12:30:00Z", "review"),
                                 ("2026-10-11T12:29:00Z", "stale"), ("2026-10-11T11:00:00Z", "stale")):
            d = go(f, ctx=context(passes_since=since))
            self.assertEqual((d["state"], d["attention"]), ("verifying", attention), since)
        # A start that cannot be read is passed over: that shows more, never less.
        missing = context()
        del missing["passes_since"]
        for ctx in (missing, context(passes_since=None), context(passes_since="2026-10-11 12:40"),
                    context(passes_since="yesterday"), context(passes_since=1760187600)):
            self.assertEqual(go(f, ctx=ctx)["attention"], "stale", ctx.get("passes_since", "missing"))

    def test_only_what_a_writer_a_lens_or_the_factory_does_moves_an_item(self):  # I-1, I-28, decision 0002
        # State is never stored, so the time an item entered it is read from what moved it last.
        f, past = facts(checks=self.SILENT), "2026-10-11T12:36:00Z"
        self.assertEqual(go(f, ctx=self.PASSING, now=past)["attention"], "stale")
        lens = {"kind": "lens", "name": "coderabbit", "can_write": False}
        moves = {"a push": {"last_push_at": at(20)},
                 "a required check that reports": {"checks": self.SILENT[:1] + [dict(GREEN[1], completed_at=at(20))]
                                                   + GREEN[2:]},
                 "a writer's review": {"reviews": [review(state="commented", kind="human", name="a-colleague", at=at(20))]},
                 "a Lens's review": {"reviews": [review(state="commented", **REVIEWER_APP, at=at(20))]},
                 "the machine user's review": {"reviews": [review(state="commented", at=at(20))]},
                 "a Lens's thread": {"threads": [dict(thread(severity=None, at=at(20)), opened_by=lens)]},
                 "a writer's thread, resolved": {"threads": [thread(kind="human", name="don-petry", resolved=True,
                                                                    severity=None, at=at(20))]},
                 "a writer's action": {"last_writer_action_at": at(20)}}
        for what, over in moves.items():
            d = go(facts(**dict({"checks": self.SILENT}, **over)), ctx=self.PASSING, now=past)
            self.assertEqual((d["state"], d["attention"]), ("verifying", "review"), what)
        d = go(f, [run(at=at(20))], ctx=self.PASSING, now=past)
        self.assertEqual((d["state"], d["attention"]), ("verifying", "review"), "a Run")
        # The other side: anyone can comment, so a stranger's review or thread moves nothing, and nor does a check
        # that is not required, or a Run on another item. Otherwise a comment every half hour would hide a stall. Nor
        # does an App that is no Lens's: no configuration names it, and any App installed on the repo could comment.
        stranger = {"a stranger's review": {"reviews": [review(state="commented", kind="human", name="stranger",
                                                               can_write=False, at=at(20))]},
                    "a stranger's thread": {"threads": [thread(kind="human", name="stranger", can_write=False,
                                                               severity=None, at=at(20))]},
                    "an App's review": {"reviews": [review(state="commented", **AUTHOR_APP, at=at(20))]},
                    "an App's thread": {"threads": [dict(thread(severity=None, at=at(20)), opened_by=AUTHOR_APP)]},
                    "a check that is not required": {"checks": self.SILENT + [
                        {"name": "template-drift", "app_id": OTHER_APP, "conclusion": "success",
                         "completed_at": at(20)}]}}
        for what, over in stranger.items():
            d = go(facts(**dict({"checks": self.SILENT}, **over)), ctx=self.PASSING, now=past)
            self.assertEqual((d["state"], d["attention"]), ("verifying", "stale"), what)
        elsewhere = dict(run(at=at(20)), item=dict(f["item"], number=43))
        self.assertEqual(go(f, [elsewhere], ctx=self.PASSING, now=past)["attention"], "stale")

    def test_only_a_check_from_its_lens_app_moves_an_item(self):  # I-1, I-28
        # Any App with checks: write can post a check under a required Lens's name, so only the check the Lens's own App
        # reports is its completion. Read whole, such a check leaves the item unreadable for the Maintainer to see, so
        # what moved it is read here alone.
        f = facts(checks=self.SILENT)
        self.assertEqual(derive.moved_at(f, [], CONFIG, NOW), at(5))
        own = dict(GREEN[1], completed_at=at(20))
        self.assertEqual(derive.moved_at(facts(checks=self.SILENT + [own]), [], CONFIG, NOW), at(20))
        another_lens = next(c["app_id"] for c in GREEN if c["app_id"] != own["app_id"])
        for app in (OTHER_APP, another_lens, None, str(own["app_id"]), float(own["app_id"])):
            impostor = dict(own, app_id=app)
            self.assertEqual(derive.moved_at(facts(checks=self.SILENT + [impostor]), [], CONFIG, NOW), at(5), app)
        missing = dict(own)
        del missing["app_id"]
        self.assertEqual(derive.moved_at(facts(checks=self.SILENT + [missing]), [], CONFIG, NOW), at(5))

    def test_only_a_check_from_its_lens_workflow_moves_an_item(self):  # I-1, I-28
        # GitHub Actions runs any job a pull request adds, under any name, so only the check from a Lens's own workflow
        # file is its completion; a Lens no workflow runs is read only from a check that names none.
        own = dict(GREEN[1], completed_at=at(20))
        self.assertIsInstance(own["workflow"], str)
        self.assertEqual(derive.moved_at(facts(checks=self.SILENT + [own]), [], CONFIG, NOW), at(20))
        for path in (OTHER_WORKFLOW, GREEN[0]["workflow"], None, own["workflow"].upper(), "absent"):
            impostor = dict(own, workflow=path)
            if path == "absent":
                del impostor["workflow"]
            self.assertEqual(derive.moved_at(facts(checks=self.SILENT + [impostor]), [], CONFIG, NOW), at(5), path)
        unrun = next(c for c in GREEN if c["workflow"] is None)
        self.assertEqual(derive.moved_at(facts(checks=self.SILENT + [dict(unrun, completed_at=at(20))]), [], CONFIG,
                                         NOW), at(20))
        for path in (OTHER_WORKFLOW, "absent"):
            impostor = dict(unrun, workflow=path, completed_at=at(20))
            if path == "absent":
                del impostor["workflow"]
            self.assertEqual(derive.moved_at(facts(checks=self.SILENT + [impostor]), [], CONFIG, NOW), at(5), path)

    def test_a_time_that_is_no_moment_or_still_to_come_moves_nothing(self):  # I-1, I-13
        # A time is read only when it is a real moment no later than now. Any other is passed over, so a time in the
        # future, or one with a field no calendar has, never hides a stalled item: that shows more, never less. Each
        # time that is no moment sorts, as text, between the item's last movement and now, where it would hide it.
        lens = {"kind": "lens", "name": "coderabbit", "can_write": False}
        frames = [("2026-10-11T12:05:00Z", "2026-10-11T12:36:00Z",
                   ["2026-10-11T12:37:00Z", "9999-12-31T23:59:59Z", "2026-10-11T12:20:60Z"]),
                  ("2026-10-11T12:05:00Z", "2026-10-11T13:00:00Z", ["2026-10-11T12:60:00Z"]),
                  ("2026-10-11T23:50:00Z", "2026-10-12T00:30:00Z", ["2026-10-11T24:10:00Z"]),
                  ("2026-02-28T23:50:00Z", "2026-03-01T00:30:00Z",
                   ["2026-02-29T00:10:00Z", "2026-02-30T00:10:00Z", "2026-02-31T00:10:00Z"]),
                  ("2026-04-30T23:50:00Z", "2026-05-01T00:30:00Z", ["2026-04-31T00:10:00Z"]),
                  ("2026-10-31T23:50:00Z", "2026-11-01T00:30:00Z", ["2026-10-32T00:10:00Z"]),
                  ("2026-09-30T23:50:00Z", "2026-10-01T00:30:00Z", ["2026-10-00T00:10:00Z"]),
                  ("2026-12-31T23:50:00Z", "2027-01-01T00:30:00Z", ["2026-13-01T00:10:00Z", "2026-99-99T99:99:99Z"]),
                  ("2025-12-31T23:50:00Z", "2026-01-01T00:30:00Z", ["2026-00-01T00:10:00Z"])]
        for moved, now, whens in frames:
            silent = [dict(self.SILENT[0])] + [dict(c, completed_at=moved) for c in GREEN[1:]]
            base = {"checks": silent, "last_push_at": moved, "last_writer_action_at": moved}
            self.assertEqual(go(facts(**base), ctx=self.PASSING, now=now)["attention"], "stale", (moved, now))
            # The other side: a real moment between the two moves the item.
            between = later(now, -10)
            for when in whens + [between]:
                expected = "review" if when == between else "stale"
                over = {"last_push_at": {"last_push_at": when},
                        "completed_at": {"checks": silent[:1] + [dict(silent[1], completed_at=when)] + silent[2:]},
                        "opened_at": {"threads": [dict(thread(severity=None, at=when), opened_by=lens)]},
                        "last_writer_action_at": {"last_writer_action_at": when}}
                if when > now or when == between:
                    # A review whose time is no moment cannot be read at all, and needs a person: a writer's could gate.
                    over["submitted_at"] = {"reviews": [review(state="commented", kind="human", name="a-colleague",
                                                               at=when)]}
                for field, more in over.items():
                    d = go(facts(**dict(base, **more)), ctx=self.PASSING, now=now)
                    self.assertEqual((d["state"], d["attention"]), ("verifying", expected), (field, when))
                d = go(facts(**base), [run(at=when)], ctx=self.PASSING, now=now)
                self.assertEqual(d["attention"], expected, ("started_at", when))
                if when != between:
                    d = go(facts(**base), ctx=context(passes_since=when), now=now)
                    self.assertEqual(d["attention"], "stale", ("passes_since", when))
                    # Nor does it hide a real movement behind it: the newest real moment is the one counted.
                    d = go(facts(**dict(base, last_push_at=when, last_writer_action_at=between)), ctx=self.PASSING,
                           now=now)
                    self.assertEqual(d["attention"], "review", ("behind", when))

    def test_the_kernel_never_raises_on_a_time_the_schema_accepts(self):  # I-13
        # The schema's pattern bounds each field, but not the day to its month. Whatever it lets through, every time
        # the Kernel reads, `now` among them, gives a Decision and never an exception.
        schema = json.loads((ROOT / "schemas" / "facts.schema.json").read_text())
        edges = ["0000-01-01T00:00:00Z", "0001-01-01T00:00:00Z", "1900-02-29T00:00:00Z", "2000-02-29T23:59:59Z",
                 "2026-02-29T12:00:00Z", "2026-02-31T12:00:00Z", "2026-04-31T12:00:00Z", "2026-12-31T23:59:59Z",
                 "2026-10-11T12:59:59Z", "9999-12-31T23:59:59Z", "9999-02-31T23:59:59Z"]
        # And the schema refuses a field no calendar has.
        refused = ["2026-13-01T00:00:00Z", "2026-00-01T00:00:00Z", "9999-99-01T00:00:00Z", "2026-10-32T00:00:00Z",
                   "2026-10-00T00:00:00Z", "2026-10-11T24:00:00Z", "2026-10-11T12:60:00Z", "2026-10-11T12:00:60Z"]
        for when in refused:
            self.assertNotEqual(validate(facts(last_push_at=when), schema), [], when)
        lost = {"queue": True, "reviews": [review(commit="c0", content="sha256:0000")]}
        for when in edges + [w for w in refused if not validate(facts(last_push_at=w), schema)]:
            checks = [dict(c, completed_at=when) for c in GREEN]
            items = [facts(checks=checks, last_push_at=when, last_writer_action_at=when, threads=[thread(at=when)]),
                     facts(checks=checks, last_push_at=when, last_writer_action_at=when, **lost),
                     facts(checks=self.SILENT, last_push_at=when, reviews=[review(state="commented", at=when)])]
            for f in items:
                self.assertEqual(validate(f, schema), [], when)
                for now in (NOW, when):
                    d = go(f, [run(at=when)], ctx=context(passes_since=when), now=now)
                    self.assertIn(d["outcome"], ("nothing", "defer", "hold", "act", "admit"), (when, now))
        # An approval lost while queued is still taken out, whatever time a passing check gives.
        d = go(facts(checks=[dict(GREEN[0], completed_at="2026-02-31T00:00:00Z")] + GREEN[1:], **lost), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"], d["action"]), ("approval_lost", "act", "dequeue"))

    def test_a_deferral_of_the_whole_scope_is_never_stale(self):  # I-1, §4.6
        # A Pause, read or not, the model provider's deferral, capacity that cannot be read and the org's limit on Runs
        # each hold every item at once. Each is one cause, reported once, and the item keeps the attention it had.
        day_on = "2026-10-12T13:00:00Z"
        waiting = dict(self.PASSING)
        deferrals = [({"paused": True}, (), "paused", "ready"),
                     ({"paused": None}, (), "pause_unreadable", "ready"),
                     ({"model_deferred_until": "2026-10-13T00:00:00Z"}, (), "capacity", "review"),
                     ({"model_deferred_until": "unreadable"}, (), "capacity_unreadable", "review"),
                     ({"active_runs": None}, (), "capacity_unreadable", "review"),
                     ({"active_runs": LIMITS["org_max_active_runs"]}, (), "concurrency", "review"),
                     ({"unidentified_runs": [dict(UNNAMED, created_at=day_on)]}, (), "run_unidentified", "review"),
                     ({"unidentified_runs": [dict(UNNAMED, created_at=day_on)]}, (), "run_unidentified", "ready"),
                     ({"unidentified_runs": [{"run": str(7 + i), "created_at": NOW, "status": "completed"}
                                             for i in range(LIMITS["max_unnamed_runs"] + 1)]}, (), "runs_unnamed", "review")]
        for over, _, reason, attention in deferrals:
            runs = REVIEWED if attention == "ready" else ()
            ctx = dict(waiting, **over)
            if over.get("model_deferred_until") == "unreadable":
                del ctx["model_deferred_until"]
            d = go(facts(), runs, ctx, now=day_on)
            self.assertEqual((d["reason"], d["outcome"], d["attention"]), (reason, "defer", attention), reason)
            # The other side: once the deferral ends, a wait that is still silent goes stale as usual.
            d = go(facts(), runs, waiting, now=day_on)
            self.assertEqual((d["outcome"], d["attention"]), ("act" if runs else "admit", "stale"), reason)

    def test_a_wait_for_acceptance_evidence_goes_stale(self):  # I-1, I-31
        # Evidence that never comes is a wait in verifying, counted from when the item last moved: here the review Run
        # at minute 10. Past the limit it is the Maintainer's to see, and nothing else changes.
        f = facts(acceptance=contract(results=[evidence("AC-1")]))
        limit = CONFIG["lifecycle"]["stale_after_minutes"]["verifying"]
        before = go(f, REVIEWED, self.PASSING, now=later(at(10), limit))
        self.assertEqual((before["reason"], before["attention"]), ("acceptance_evidence_missing", "review"))
        past = go(f, REVIEWED, self.PASSING, now=later(at(10), limit + 1))
        self.assertEqual((past["attention"], dict(past, attention="review")), ("stale", before))
        # A contract that cannot be read already needs a person, and is never stale.
        f = facts(acceptance=contract(results=[evidence("AC-9")]))
        self.assertEqual(go(f, REVIEWED, self.PASSING, now="2026-10-12T13:00:00Z")["attention"], "needs_you")

    def test_a_now_that_is_no_moment_shows_a_wait_as_stale_and_raises_nothing(self):  # I-1, §4.1
        f, held = facts(checks=self.SILENT), facts(label_events=[labelled("factory:hold")])
        own, kept = go(f, ctx=self.PASSING, now=at(6)), go(held, ctx=self.PASSING, now=at(6))
        for now in (None, 5, True, float("nan"), "never", "2026-02-30T12:00:00Z"):
            try:
                d, h = go(f, ctx=self.PASSING, now=now), go(held, ctx=self.PASSING, now=now)
            except Exception as e:  # what is asserted is that it returns at all
                self.fail("a now of %r raised %r" % (now, e))
            self.assertEqual((d["attention"], dict(d, attention="review")), ("stale", own), now)
            # The other side: a Decision that never goes stale is as it was.
            self.assertEqual(h, kept, now)
            # A capacity deadline cannot be compared with such a now: the Run a review wants defers, as on a capacity
            # unread, and a deferral of the whole scope is never stale.
            try:
                d = go(facts(), ctx=context(passes_since=at(0), model_deferred_until=at(5)), now=now)
            except Exception as e:
                self.fail("a now of %r with a capacity deadline raised %r" % (now, e))
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             ("verifying", "capacity_unreadable", "defer", "review"), now)
        # Nor can a deadline that is no moment be compared with a real now.
        for until in (5, True, "never", "2026-02-30T12:00:00Z"):
            try:
                d = go(facts(), ctx=context(passes_since=at(0), model_deferred_until=until), now=at(6))
            except Exception as e:
                self.fail("a capacity deadline of %r raised %r" % (until, e))
            self.assertEqual((d["reason"], d["outcome"]), ("capacity_unreadable", "defer"), until)
        # The other side: a real deadline and a real now compare, at the boundary.
        for until, want in ((at(7), ("capacity", "defer")), (at(6), ("awaiting_review", "admit"))):
            d = go(facts(), ctx=context(passes_since=at(0), model_deferred_until=until), now=at(6))
            self.assertEqual((d["reason"], d["outcome"]), want, until)

    def test_a_lifecycle_whose_limit_cannot_be_read_shows_the_wait_as_stale(self):  # I-1, §4.1
        f, now = facts(checks=self.SILENT), at(6)
        own = go(f, ctx=self.PASSING, now=now)
        lifecycle = CONFIG["lifecycle"]
        limits = lifecycle["stale_after_minutes"]
        # A limit for the State that is no finite number of minutes, a bool among them; json.loads reads NaN too.
        for cap in (json.loads("NaN"), float("inf"), True, "30", None, [30]):
            cfg = dict(CONFIG, lifecycle=dict(lifecycle, stale_after_minutes=dict(limits, verifying=cap)))
            try:
                d = go(f, ctx=self.PASSING, cfg=cfg, now=now)
            except Exception as e:  # what is asserted is that it returns at all
                self.fail("a limit of %r raised %r" % (cap, e))
            self.assertEqual((d["attention"], dict(d, attention="review")), ("stale", own), cap)
        # No limit for the State, no limits that can be read, a Lifecycle that only names the pull request, one that
        # is not the pull request's, the issue's among them, or no Lifecycle at all.
        absent = dict(limits)
        del absent["verifying"]
        issues = json.loads((ROOT / "lifecycle" / "issue.json").read_text())
        shapes = [dict(lifecycle, stale_after_minutes=absent), dict(lifecycle, stale_after_minutes=None),
                  dict(lifecycle, stale_after_minutes=[]), dict(lifecycle, stale_after_minutes={}),
                  {"work_item": "pull_request"}, dict(lifecycle, work_item="issue"), issues, None, "lifecycle", []]
        for shape in shapes:
            try:
                d = go(f, ctx=self.PASSING, cfg=dict(CONFIG, lifecycle=shape), now=now)
            except Exception as e:
                self.fail("a Lifecycle of %r raised %r" % (shape, e))
            self.assertEqual((d["attention"], dict(d, attention="review")), ("stale", own), shape)
        missing = dict(CONFIG)
        del missing["lifecycle"]
        try:
            d = go(f, ctx=self.PASSING, cfg=missing, now=now)
        except Exception as e:
            self.fail("no Lifecycle raised %r" % e)
        self.assertEqual((d["attention"], dict(d, attention="review")), ("stale", own))
        # The other side: a limit in minutes as a whole or a fractional number is read.
        for cap, want in ((30, "review"), (30.0, "review"), (1.5, "review"), (0, "stale"), (0.5, "stale")):
            cfg = dict(CONFIG, lifecycle=dict(lifecycle, stale_after_minutes=dict(limits, verifying=cap)))
            self.assertEqual(go(f, ctx=self.PASSING, cfg=cfg, now=now)["attention"], want, cap)

    def test_an_end_never_goes_stale(self):  # I-1
        # lifecycle/pull_request.json sets no limit on an end, which never waits.
        lifecycle = CONFIG["lifecycle"]
        far = later(at(0), 10 * max(lifecycle["stale_after_minutes"].values()))
        for end in lifecycle["terminal"]:
            self.assertFalse(derive.overdue(lifecycle, "pull_request", end, at(0), at(0), far), end)
            # The other side: a Lifecycle whose ends cannot be read has no limit for them, and shows the wait.
            self.assertTrue(derive.overdue(dict(lifecycle, terminal=None), "pull_request", end, at(0), at(0), far), end)
        self.assertTrue(derive.overdue(lifecycle, "pull_request", "verifying", at(0), at(0), far))
        self.assertFalse(derive.overdue(lifecycle, "pull_request", "verifying", at(0), at(0), at(1)))

    def test_a_context_that_cannot_be_read_says_nothing_of_the_passes(self):  # I-1, §4.6
        # A context that is no mapping says nothing: not whether the Pause holds, so every act and Run defers as under a
        # Pause that cannot be read, nor when the passes began. A dequeue, which only the Pause stops, shows it.
        f = facts(queue=True, label_events=[labelled("factory:hold")], reviews=APPROVED)
        unread = decide(f, REVIEWED, {}, CONFIG, at(6))
        self.assertEqual((unread["state"], unread["reason"], unread["outcome"], unread["attention"]),
                         ("held", "pause_unreadable", "defer", "needs_you"))
        for ctx in (None, "paused", [], 5):
            try:
                d = decide(f, REVIEWED, ctx, CONFIG, at(6))
            except Exception as e:  # what is asserted is that it returns at all
                self.fail("a context of %r raised %r" % (ctx, e))
            self.assertEqual(d, unread, ctx)
            # And a Run a review wants defers the same way, a day on: a deferral of the whole scope is never stale.
            try:
                d = decide(facts(), [], ctx, CONFIG, "2026-10-12T13:00:00Z")
            except Exception as e:
                self.fail("a context of %r raised %r" % (ctx, e))
            self.assertEqual((d["reason"], d["outcome"], d["attention"]), ("pause_unreadable", "defer", "review"), ctx)
        # A wait that asks the brakes nothing reads only the passes from the context, and none can be read: stale.
        d = decide(facts(checks=self.SILENT), [], None, CONFIG, "2026-10-12T13:00:00Z")
        self.assertEqual((d["reason"], d["outcome"], d["attention"]), ("awaiting_checks", "nothing", "stale"))

    def test_needs_you_is_never_stale(self):  # I-1
        # A person is already called to an item that needs them, and a Run holds one that is working: neither is stale.
        # Nor is one that failed, which is the author's, or one the Factory leaves alone.
        incomplete = facts()["complete"]
        incomplete["checks"] = False
        busy = [run(role="dev-lead", intent="fix-findings", status="in_progress", at=at(20), name="r2")]
        cases = [(facts(label_events=[labelled("factory:hold")]), (), "needs_you"),
                 (facts(checks=with_check(0, "neutral")), (), "needs_you"),
                 (facts(threads=[thread(kind="human", name="don-petry", severity=None)]), REVIEWED, "needs_you"),
                 (facts(threads=[thread()]), REVIEWED + busy, "working"),
                 (facts(checks=with_check(0, "failure")), (), "failed"),
                 (facts(is_draft=True), (), "none"),
                 (facts(label_events=[labelled("factory:hands-off")]), (), "none"),
                 (facts(complete=incomplete), (), "none")]
        for f, runs, attention in cases:
            self.assertEqual(go(f, runs, self.PASSING, now="2026-10-12T13:00:00Z")["attention"], attention, attention)
        # The other side: a day on, a wait for a Lens is stale.
        self.assertEqual(go(facts(checks=self.SILENT), (), self.PASSING, now="2026-10-12T13:00:00Z")["attention"],
                         "stale")

    def test_the_kernel_counts_time_as_the_calendar_does(self):
        # The Kernel reads no clock and imports nothing, so it counts the seconds between two times itself.
        rng = random.Random(36)
        shape = "%Y-%m-%dT%H:%M:%SZ"
        edges = ["1900-02-28T23:59:59Z", "2000-02-29T00:00:00Z", "2024-12-31T23:59:59Z", "2100-03-01T00:00:00Z",
                 "2026-10-11T12:00:00Z", "2400-02-29T12:00:00Z"]
        start = datetime.datetime(1890, 1, 1)
        span = int((datetime.datetime(2410, 1, 1) - start).total_seconds())
        # random() only, whose sequence is the same on every Python version.
        times = edges + [(start + datetime.timedelta(seconds=int(rng.random() * span))).strftime(shape)
                         for _ in range(400)]
        for a in times:
            for b in (times[0], times[1], times[-1], a):
                want = (datetime.datetime.strptime(b, shape) - datetime.datetime.strptime(a, shape)).total_seconds()
                self.assertEqual(derive.seconds(b) - derive.seconds(a), want, (a, b))
        # The limit accepts any Lifecycle, the issue's among them.
        issue = json.loads((ROOT / "lifecycle" / "issue.json").read_text())
        limit = issue["stale_after_minutes"]["in_review"]
        self.assertFalse(derive.stale(issue, "in_review", at(0), None, later(at(0), limit)))
        self.assertTrue(derive.stale(issue, "in_review", at(0), None, later(at(0), limit + 1)))

class TheFactorysOwnRules(unittest.TestCase):
    """A change to a protected path or to a Lens's input converges only once every model Lens has reviewed its head,
    whatever its class, and the machine user then approves it as it does every item (decision 0020, I-45)."""

    def waits_for_review(self, paths, pattern=None, cls=DEPENDENCY, content="sha256:bbbb"):
        """A pull request of `cls` that changes `paths`, reviewed only on the head before, waits for the review of this one,
        naming `pattern`."""
        d = go(changing(**cls, changed_paths=list(paths), content_id=content), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["evidence"][0]),
                         ("verifying", "awaiting_review", "admit", "pr-review"), paths)
        self.assertEqual(d["admit"], dict(REVIEW_IT, content_id=content), paths)
        if pattern is not None:
            self.assertIn(pattern, d["evidence"], paths)
        return d

    def converges(self, paths, cls=DEPENDENCY):
        """A pull request of `cls` that changes `paths`, with no review at all, is due its approval."""
        d = go(changing(**cls, changed_paths=list(paths)))
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]),
                         ("converged", "approval_due", "act", "issue_approval"), paths)

    def test_a_change_to_a_protected_path_needs_the_model_review(self):  # I-45
        # A dependency update is judged by the deterministic Lenses alone while it changes nothing on the list.
        self.converges(["docs/notes.md"])
        for entry in HOOKS["protected"]:
            path = example(entry["path"])
            self.waits_for_review(["docs/notes.md", path], entry["path"])
            # Reviewed on this head, it converges, and the machine user approves it as usual; but a model Lens's own
            # input waits for a person as well (issue 140).
            d = go(changing(**DEPENDENCY, changed_paths=["docs/notes.md", path]), REVIEWED)
            if any(derive.matches(own, path) for own in CONFIG["model_lens_inputs"]):
                alone = any(derive.matches(own, path) for own in CONFIG["person_only_paths"])
                self.assertEqual(d["reason"], "path_needs_person" if alone else "model_lens_input_needs_person", path)
                continue
            self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approval_due", "issue_approval"),
                             path)
        # Every other class needs the review anyway; the list names what it touched.
        d = go(changing(changed_paths=["lifecycle/pull_request.json"]))
        self.assertEqual((d["reason"], d["evidence"], d["admit"]), ("awaiting_review", ["pr-review", "lifecycle/"],
                                                                    REVIEW_IT))

    def test_a_lens_input_counts_like_a_protected_path(self):  # I-45, decision 0018
        for entry in HOOKS["lens_inputs"]:
            self.waits_for_review([example(entry["path"])], entry["path"])
        # Deep below a directory, and the directory's own name; never a name that only starts with it, nor the same
        # name further down.
        for path in ("tests/a/b/test_x.py", "tests", "sim/world.py", "Makefile", "makefile", "GNUmakefile", "json.py",
                     "kernel/gate.py", ".gitleaks.toml", ".gitleaksignore"):
            self.waits_for_review([path])
        for path in ("testsuite/x.py", "docs/tests/x.py", "docs/Makefile", "docs/json.py", "x/.gitleaks.toml",
                     "kernelx/a.py", "tests.d/x.md"):
            self.converges([path])

    def test_a_package_at_the_top_of_the_repo_counts_as_a_lens_input(self):  # I-45
        # `python3 -m tools.verify` puts the top of the repo first on the path, so a package there, `unittest/` with an
        # `__init__`, is imported before the standard library's, and changes what verify does.
        f = changing(**DEPENDENCY, changed_paths=["unittest/__init__.py", "unittest/AGENTS.md"])
        d = go(f)
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["admit"]),
                         ("verifying", "awaiting_review", ["pr-review", "*/__init__.*"], REVIEW_IT))
        for path in ("ast/__init__.pyc", "json.cpython-39-darwin.so", "json.pyd", "__pycache__/json.cpython-39.pyc"):
            self.waits_for_review([path])
        # The other side: a directory with no __init__ is a namespace package, which shadows no module; nor does a
        # package below the top.
        for path in ("unittest/AGENTS.md", "docs/unittest/__init__.py", "docs/a/__pycache__/x.pyc"):
            self.converges([path])

    def test_anything_at_the_top_of_the_repo_counts_as_a_lens_input(self):  # I-45
        # verify may import any file or link at the top of the repo before the standard library, whatever its name: a
        # link `json` to a package elsewhere among them, which no suffix names.
        f = changing(**DEPENDENCY, changed_paths=["json", "docs/payload/__init__.py"])
        d = go(f)
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["admit"]),
                         ("verifying", "awaiting_review", ["pr-review", "*"], REVIEW_IT))
        for path in ("README.md", "LICENSE", ".gitignore", "json.py", "x.so"):
            self.waits_for_review([path])
        # The other side: below the top, outside every package and every other entry, a file is not on the list.
        self.converges(["docs/payload/__init__.py"])

    def test_a_module_of_a_package_at_the_top_of_the_repo_counts_as_a_lens_input(self):  # I-45
        # A package verify imports changes what it does through any of its modules, or the bytecode cached beside them,
        # without its __init__: every package at the top of the repo is listed whole.
        for path in ("sim/whatever.py", "sim/__pycache__/world.cpython-39.pyc", "kernel/__pycache__/x.pyc",
                     "newpkg/__pycache__/__init__.cpython-39.pyc"):
            self.waits_for_review([path])
        d = go(changing(**DEPENDENCY, changed_paths=["sim/whatever.py"]))
        self.assertEqual((d["reason"], d["evidence"], d["admit"]), ("awaiting_review", ["pr-review", "sim/"],
                                                                    dict(REVIEW_IT, content_id="sha256:aaaa")))

    def test_a_pattern_matches_one_name_per_star_in_any_case(self):  # I-45
        # `*` stands for any part of one name, none included, and never for a `/`.
        for path in ("config/rubric-pr-review.json", "config/rubric-.json", ".claude/settings.local.json"):
            self.waits_for_review([path])
        for path in ("config/rubric-a/b.json", ".claude/settings/x.json", "config/rubrics.json",
                     "config/rubric-pr-review.jsonx"):
            self.converges([path])
        # Case is not compared, so the list holds more, never less.
        for path, pattern in (("LIFECYCLE/pull_request.json", "lifecycle/"), (".GitHub/Workflows/Verify.yml", ".github/"),
                              ("config/Rubric-PR-Review.JSON", "config/rubric-*.json"), ("makefile", "Makefile"),
                              (".GITLEAKS.toml", ".gitleaks.toml")):
            self.waits_for_review([path], pattern)
        self.assertTrue(derive.matches("Makefile", "MAKEFILE"))
        self.assertFalse(derive.matches("config/rubric-*.json", "config/rubric-a/b.json"))

    def test_a_pattern_of_several_stars_matches_each_piece_in_order_once(self):  # I-45
        # Each piece between the stars is found in its order, no two overlap, and a star stands for nothing across a
        # `/`, between pieces as at the ends.
        cfg = config(protected_paths=["a*b*c", "x*x"])
        for path in ("abc", "axbyc", "abbc", "xx", "xyx", "XAX"):
            d = go(changing(**DEPENDENCY, changed_paths=[path]), cfg=cfg)
            self.assertEqual(d["reason"], "awaiting_review", path)
        for path in ("axc", "acb", "a/xbc", "ab/c", "x", "xa", "a"):
            d = go(changing(**DEPENDENCY, changed_paths=[path]), cfg=cfg)
            self.assertEqual(d["reason"], "approval_due", path)
        self.assertFalse(derive.matches("a*a", "a"))
        self.assertTrue(derive.matches("a*a", "aa"))

    def test_either_name_of_a_rename_counts(self):  # I-45
        # A rename or a copy gives both of its names: a file moved onto the list, or off it, changes the list.
        for paths in ([(PIN, "docs/pin.yml")], [("docs/pin.yml", PIN)], [("docs/a.md", None), ("docs/pin.yml", PIN)]):
            d = self.waits_for_review(paths)
            self.assertEqual(d["evidence"], ["pr-review", ".github/"], paths)
        self.converges([("docs/new.md", "docs/old.md")])

    def test_a_dependency_update_to_a_workflow_pin_needs_the_model_review(self):  # I-45, decision 0018
        # The dependency bot edits the pin of an Action in the file the verify Lens is read from: the Lens it edits
        # would otherwise be its only judge.
        f = changing(**DEPENDENCY, changed_paths=[PIN])
        d = go(f)
        self.assertEqual((d["state"], d["reason"], d["evidence"], d["admit"]),
                         ("verifying", "awaiting_review", ["pr-review", ".github/"], REVIEW_IT))
        d = go(f, REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["action"]),
                         ("converged", "approval_due", "act", "issue_approval"))
        d = go(dict(f, reviews=APPROVED), REVIEWED)
        self.assertEqual((d["reason"], d["action"]), ("approved", "enqueue"))
        # What the review raised gates it, and a review of another head is none of this one.
        self.assertEqual(go(dict(f, threads=[thread()]), REVIEWED)["reason"], "findings_open")
        self.waits_for_review([PIN], ".github/")
        # The other side: the same update to a path on neither list needs no model review.
        self.converges(["docs/standards/workflows.md"])

    def test_a_queued_change_to_the_list_whose_head_moves_leaves_the_queue(self):  # I-45, I-9
        f = changing(**DEPENDENCY, changed_paths=[PIN], queue=True)
        d = go(dict(f, reviews=APPROVED), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"))
        # Its head moved: the review is of the head before, and it leaves the queue whatever approval it holds, one
        # given before the path was on the list among them. Then it waits for the review of this head.
        for reviews in (APPROVED, [review(content="sha256:bbbb", commit="c2")]):
            moved = dict(f, content_id="sha256:bbbb", reviews=reviews)
            d = go(moved, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["action"]),
                             ("verifying", "awaiting_review", ["pr-review", ".github/"], "act", "dequeue"), reviews)
            d = go(dict(moved, queue=False), REVIEWED)
            self.assertEqual((d["reason"], d["admit"]), ("awaiting_review", dict(REVIEW_IT, content_id="sha256:bbbb")))
        # The other side: an item off the list, approved on this head, is read past a review not yet listed, as before.
        d = go(dict(f, **{"class": "maintainer", "author": "don-petry", "last_pusher": "don-petry"},
                    changed_paths=[changed("docs/notes.md")], content_id="sha256:bbbb",
                    reviews=[review(content="sha256:bbbb", commit="c2")]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["outcome"]), ("queued", "in_merge_queue", "nothing"))

    def test_changed_paths_read_short_defer(self):  # I-13, I-20
        # A list read short could leave out the one path on the list.
        for value in ("missing", False, None, "true", 1):
            f = changing(**DEPENDENCY, changed_paths=["docs/notes.md"])
            if value == "missing":
                del f["complete"]["changed_paths"]
            else:
                f["complete"]["changed_paths"] = value
            d = go(f)
            self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"]),
                             (None, "facts_incomplete", ["changed_paths"], "defer"), value)
            d = go(dict(f, queue=True, reviews=APPROVED))
            self.assertEqual((d["reason"], d["outcome"], d["action"]), ("facts_incomplete", "act", "dequeue"), value)
        # The other side: read in full, it converges.
        self.converges(["docs/notes.md"])

    def test_an_unreadable_changed_path_defers_for_the_maintainer(self):  # I-13
        # A path that cannot be read could be a protected one, read as another: no name of it is empty, `.` or `..`.
        unreadable = ("", "/lifecycle/a.json", "lifecycle/", "lifecycle//a.json", "./lifecycle/a.json",
                      "docs/../lifecycle/a.json", "..", ".", "docs/..", 5, None, ["lifecycle/a.json"])
        for path in unreadable:
            for cls in (DEPENDENCY, AGENT):
                d = go(changing(**cls, changed_paths=["docs/notes.md", path]), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["evidence"], d["outcome"], d["attention"]),
                                 (None, "paths_unreadable", [], "defer", "needs_you"), (path, cls["class"]))
        # So is a list that is no list, or none, and a record that is not one file's: its path and its previous path,
        # null or a path, each given.
        for value in ("missing", None, "docs/notes.md", {"docs/notes.md": True}, 5, ["docs/notes.md"], [{"path": "docs/notes.md"}],
                      [changed("docs/notes.md", "")], [changed("docs/notes.md", "../x")], [changed("docs/notes.md", 5)],
                      [changed("docs/notes.md", "/x")]):
            f = changing(**DEPENDENCY, changed_paths=["docs/a.md"])
            if value == "missing":
                del f["changed_paths"]
            else:
                f["changed_paths"] = value
            d = go(f, REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             (None, "paths_unreadable", "defer", "needs_you"), value)
            # Queued, it leaves the queue.
            d = go(dict(f, queue=True, reviews=APPROVED), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"], d["action"]), ("paths_unreadable", "act", "dequeue"), value)
        # The other side: a name that only starts or ends with dots is a name.
        for path in ("docs/..lifecycle", "docs/...", "docs/a..b", "docs/.github.md", ("docs/b.md", "docs/..a")):
            self.converges([path])
        # It is read where an unreadable review is: after what needs no paths, a draft or a Hold.
        self.assertEqual(go(changing(changed_paths=None, is_draft=True))["reason"], "draft")
        d = go(changing(changed_paths=[""], label_events=[labelled("factory:hold")]))
        self.assertEqual((d["state"], d["reason"]), ("held", "human_hold"))

    def test_a_list_of_paths_with_a_record_for_each_file_and_no_other(self):  # I-13
        # One record for each file of the diff, each by its own path once. A list of another length, though said to be
        # whole, left a file out or misread one, which could be on the list: a short read that gives a rename's two
        # names as two files, and leaves out the protected file beside it, among them.
        two = {"files": 2, "lines": 40, "truncated": False, "characters": 1600}
        for paths in ([], [changed("docs/notes.md")], [changed("docs/notes.md"), changed("docs/notes.md")],
                      [changed("docs/new.md", "docs/old.md")],
                      [changed("a.md"), changed("b.md"), changed("c.md")]):
            f = facts(**DEPENDENCY, changed_paths=paths, diff=two)
            d = go(f)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             (None, "paths_unreadable", "defer", "needs_you"), paths)
            d = go(dict(f, queue=True, reviews=APPROVED))
            self.assertEqual((d["reason"], d["outcome"], d["action"]), ("paths_unreadable", "act", "dequeue"), paths)
        # The other side: a record for each file, a rename's with the name it had before, is whole.
        for paths, files in (([changed("docs/notes.md"), changed("docs/a.md")], 2),
                             ([changed("docs/new.md", "docs/old.md")], 1),
                             ([changed("docs/new.md", "docs/old.md"), changed("docs/old.md")], 2)):
            d = go(facts(**DEPENDENCY, changed_paths=paths, diff=dict(two, files=files)))
            self.assertEqual((d["state"], d["reason"]), ("converged", "approval_due"), paths)

    def test_an_unreadable_list_of_protected_paths_defers_for_the_maintainer(self):  # I-13
        # The list is the Kernel's configuration, built from the base branch's config/hooks.json. Empty or not read,
        # it would let a change to the rules pass as any other.
        f = changing(**DEPENDENCY, changed_paths=[PIN])
        # A pattern that matches nothing is unreadable too: an empty, `.` or `..` name, or a leading separator.
        for rules in ("missing", [], None, ".github/", [""], [5], ["/"], ["./.github/"], [".github//"], ["../.github/"],
                      ["foo//bar"], ["/foo"], ["foo/../bar"],
                      ["/.github/"], [".github/", "lifecycle/../x"]):
            cfg = config()
            if rules == "missing":
                del cfg["protected_paths"]
            else:
                cfg["protected_paths"] = rules
            d = go(f, cfg=cfg)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             (None, "protected_paths_unreadable", "defer", "needs_you"), rules)
            d = go(dict(f, queue=True, reviews=APPROVED), REVIEWED, cfg=cfg)
            self.assertEqual((d["reason"], d["action"]), ("protected_paths_unreadable", "dequeue"), rules)
        # The other side: one pattern is a list, and one named twice is named once.
        for rules in ([".github/"], [".github/", ".github/"]):
            d = go(f, cfg=config(protected_paths=rules))
            self.assertEqual((d["reason"], d["evidence"]), ("awaiting_review", ["pr-review", ".github/"]), rules)

    # Issue 140: with one model family, the only judge of a change to a model Lens's own inputs that is not the Lens is a
    # person. The review still counts, and none suffices.
    OWN = [e["path"] for e in HOOKS["lens_inputs"] if e["lens"] in CONFIG["required_lenses"]["model"]]
    # Decision 0200: the paths only a person decides, which no Lens reads, given to the Kernel after a model Lens's own.
    PERSONS = [e["path"] for e in HOOKS["person_only"]]

    def waits_for_a_person(self, f, runs=REVIEWED, cfg=None, reason="model_lens_input_needs_person"):
        d = go(f, runs, cfg=cfg)
        self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                         ("verifying", reason, "nothing", "needs_you"))
        return d

    def test_a_change_to_a_model_lenss_own_input_waits_for_a_person(self):  # issue 140
        self.assertEqual(self.OWN, ["roles/pr-review.*", "roles/pr-review/", "config/rubric-pr-review.json",
                                    "config/harness.json", "harness/",
                                    "config/hooks.json", "config/defaults.json", "tools/hooks/protected.py",
                                    "kernel/gate.py", "kernel/coverage.py", "config/authority.json"])
        self.assertEqual(CONFIG["model_lens_inputs"], self.OWN + self.PERSONS)
        for pattern in self.OWN:
            for cls in (AGENT, DEPENDENCY):
                f = changing(**cls, changed_paths=["docs/notes.md", example(pattern)])
                # The model review is needed first, as for any change on the list; then a person.
                self.waits_for_review([example(pattern)], pattern, cls=cls)
                d = self.waits_for_a_person(f)
                self.assertEqual(d["evidence"], [pattern])
        # The manifest and a prompt beside it, whatever its suffix, the Role's own directory, anything in the Harness, and
        # what says which Lens is a model Lens and which files are its own; never another Role's file, nor one further
        # down (the security pass).
        for path in ("roles/pr-review.json", "roles/pr-review.md", "ROLES/PR-REVIEW.JSON", "roles/pr-review/prompt.md",
                     "harness/__init__.py", "harness/apply.py", "config/hooks.json", "config/defaults.json",
                     "tools/hooks/protected.py"):
            self.waits_for_a_person(changing(**AGENT, changed_paths=[path]))
        for path in ("roles/dev-lead.json", "roles/pr-review-b.json", "roles/x/pr-review.json", "harnesses/x.py",
                     "tools/hooks/identity.py"):
            d = go(changing(**AGENT, changed_paths=[path]), REVIEWED)
            self.assertNotEqual(d["reason"], "model_lens_input_needs_person", path)
        # A rename or a copy out of a listed path waits too: its previous name is read (Muse's read).
        moved = changing(**AGENT, changed_paths=[("docs/notes.md", "roles/pr-review.json")])
        self.assertEqual(self.waits_for_a_person(moved)["evidence"], ["roles/pr-review.*"])
        # Each pattern it matched, once, in the configuration's order.
        both = changing(**AGENT, changed_paths=["harness/engine.py", "roles/pr-review.json", "roles/pr-review.md"])
        self.assertEqual(self.waits_for_a_person(both)["evidence"], ["roles/pr-review.*", "harness/"])

    def test_what_grades_the_review_stays_on_model_review(self):  # issue 471
        # The Maintainer's ruling, and his accepted risk: each is reviewed by the model, of any class, and waits for no person.
        for path in ("tools/eval_result.py", "evals/pr-review/cases.json", "schemas/eval-case.schema.json",
                     "schemas/eval-report.schema.json", "schemas/eval-set.schema.json", ".github/workflows/eval.yml",
                     "adapters/heldout.py", "release/cut.py", "release/move.py", "adapters/candidate.py", "adapters/artifacts.py",
                     ".github/workflows/release.yml"):
            self.assertFalse([p for p in CONFIG["model_lens_inputs"] if derive.matches(p, path)], path)
            for cls in (AGENT, DEPENDENCY):
                self.waits_for_review([path], cls=cls)
                d = go(changing(**cls, changed_paths=[path]), REVIEWED)
                self.assertEqual((d["state"], d["reason"]), ("converged", "approval_due"), path)
        # All of evals/ is on model review, the context's test with the manifest, and it waits for no person.
        for cls in (AGENT, DEPENDENCY):
            self.waits_for_review(["evals/context/task.json"], cls=cls)
        # The job's modules stay on the list, through the Harness (decision 0052).
        self.assertEqual(self.waits_for_a_person(changing(**AGENT, changed_paths=["harness/eval/run.py"]))["evidence"], ["harness/"])

    def test_a_change_to_a_path_only_a_person_decides_waits_for_a_person(self):  # decisions 0200 and 0207
        self.assertEqual(self.PERSONS, ["release/decision-points.json"])
        self.assertEqual(CONFIG["person_only_paths"], self.PERSONS)
        alone = "path_needs_person"
        for path in self.PERSONS:
            self.assertNotIn(path, self.OWN)
            for cls in (AGENT, DEPENDENCY):
                # The model review first, as for any protected path; then a person, under the path's own code, and the
                # path is the evidence.
                self.waits_for_review(["docs/notes.md", path], path, cls=cls)
                f = changing(**cls, changed_paths=["docs/notes.md", path])
                self.assertEqual(self.waits_for_a_person(f, reason=alone)["evidence"], [path])
                # The machine user's approval is no person's, whoever gave it; a colleague's lets it converge.
                self.waits_for_a_person(dict(f, reviews=[review()]), reason=alone)
                d = go(dict(f, reviews=[review(kind="human", name="a-colleague")]), REVIEWED)
                self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approval_due", "issue_approval"))
            # The Maintainer's own change to it: his approval is its author's, and the machine user's is nobody's, so
            # on those the Factory never converges it, and it merges by his hand, outside the Factory (decision 0198).
            own = changing(changed_paths=[path])
            for reviews in ([], [review()], [review(kind="human", name="don-petry")],
                            [review(), review(kind="human", name="don-petry")]):
                self.waits_for_a_person(dict(own, reviews=reviews), reason=alone)
            # Another person's approval passes it, his own change too: the rule is 0052's, any person with write
            # access but the author and the last pusher, and not the Maintainer's alone.
            d = go(dict(own, reviews=[review(kind="human", name="a-colleague")]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approval_due", "issue_approval"))
            # In the merge queue on the machine user's approval, it is taken out; a person's approval keeps it there.
            d = go(dict(own, queue=True, reviews=[review()]), REVIEWED)
            self.assertEqual((d["reason"], d["outcome"], d["action"]), (alone, "act", "dequeue"))
            # A rename or a copy out of it waits too, by its previous name.
            moved = changing(**AGENT, changed_paths=[("docs/notes.md", path)])
            self.assertEqual(self.waits_for_a_person(moved, reason=alone)["evidence"], [path])
            # The lists are what hold it: with the path off both the Kernel is given, the same change waits for no one.
            only = changing(**AGENT, changed_paths=[path])
            d = go(only, REVIEWED, cfg=config(model_lens_inputs=self.OWN, person_only_paths=[]))
            self.assertEqual((d["state"], d["reason"]), ("converged", "approval_due"))
            # Either list alone holds it. The person-only list names the wait: off that list, the path is taken for
            # a model Lens's input, as it was before the code had a name of its own.
            d = self.waits_for_a_person(only, cfg=config(model_lens_inputs=self.OWN), reason=alone)
            self.assertEqual(d["evidence"], [path])
            # The feed asks a person the same two choices as for a model Lens's input, under the path's own question.
            asked = {row["reason"]: row for row in json.loads((ROOT / "config" / "feed.json").read_text())["decision_required"]}
            self.assertEqual((asked[alone]["question"], asked[alone]["choices"]),
                             ("a_path_needs_you", asked["model_lens_input_needs_person"]["choices"]))
            # The example of the Decision is this one, whole.
            self.assertEqual(go(only, REVIEWED), json.loads((ROOT / "examples" / "decision.path-needs-person.json").read_text()))
            d = self.waits_for_a_person(only, cfg=config(person_only_paths=[]))
            self.assertEqual(d["evidence"], [path])
        # A person-only path is a pattern in the one syntax of the lists, matched as a model Lens's input is: a
        # directory holds what is below it, a star stands for part of one name, and neither reaches further.
        for pattern, path, held in (("release/", "release/decision-points.json", True), ("release/", "releases/x.json", False),
                                    ("release/decision-*.json", "release/decision-points.json", True),
                                    ("release/decision-*.json", "release/fixtures/decision-points.json", False),
                                    ("*.lock", "poetry.lock", True), ("*.lock", "docs/poetry.lock.md", False)):
            cfg = config(model_lens_inputs=self.OWN, person_only_paths=[pattern])
            d = go(changing(**AGENT, changed_paths=["docs/notes.md", path]), REVIEWED, cfg=cfg)
            self.assertEqual((d["reason"], d["evidence"]) if held else d["reason"],
                             (alone, [pattern]) if held else "approval_due", (pattern, path))
        # The file alone, never one beside it or one of its name elsewhere.
        for path in ("release/rings.json", "release/decision-points.schema.json", "release/decision-points.json.bak",
                     "docs/release/decision-points.json", "release/fixtures/decision-points.json"):
            d = go(changing(**AGENT, changed_paths=[path]), REVIEWED)
            self.assertNotIn(d["reason"], (alone, "model_lens_input_needs_person"), path)

    def test_the_wait_is_named_for_a_model_lenss_input_wherever_the_change_touches_one(self):  # decision 0207
        person, lens = self.PERSONS[0], "roles/pr-review.json"
        # A person-only path beside a path on no list keeps its own code.
        d = self.waits_for_a_person(changing(**AGENT, changed_paths=["docs/notes.md", person]), reason="path_needs_person")
        self.assertEqual(d["evidence"], [person])
        # Beside a model Lens's input, the change waits as a Lens's input does, and the evidence names both, the
        # Lens's inputs first, whatever order the change gives them in.
        for paths in ([person, lens], [lens, person], [person, lens, "harness/task.py"]):
            d = self.waits_for_a_person(changing(**AGENT, changed_paths=paths))
            self.assertEqual(d["evidence"], ["roles/pr-review.*"] + (["harness/"] if len(paths) > 2 else []) + [person])
            queued = go(dict(changing(**AGENT, changed_paths=paths), queue=True, reviews=[review()]), REVIEWED)
            self.assertEqual((queued["reason"], queued["action"]), ("model_lens_input_needs_person", "dequeue"))
        # The same where the two lists are given apart, the person-only path on its own list alone.
        apart = config(model_lens_inputs=self.OWN)
        for paths in ([person, lens], [lens, person]):
            d = self.waits_for_a_person(changing(**AGENT, changed_paths=paths), cfg=apart)
            self.assertEqual(d["evidence"], ["roles/pr-review.*", person])
        # One person's approval ends either wait, and both at once.
        for paths in ([person], [person, lens]):
            d = go(dict(changing(**AGENT, changed_paths=paths), reviews=[review(kind="human", name="a-colleague")]), REVIEWED)
            self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approval_due", "issue_approval"))
        # A person-only path inside a model Lens's input, or a Lens's input inside a person-only directory, is still
        # a Lens's input: the change is matched against both lists, and one touched pattern that is the Lens's gives
        # the Lens's code. Only what is the person's alone is named for itself.
        inside = config(person_only_paths=["harness/eval/"])
        d = self.waits_for_a_person(changing(**AGENT, changed_paths=["harness/eval/run.py"]), cfg=inside)
        self.assertEqual(d["evidence"], ["harness/", "harness/eval/"])
        around = config(person_only_paths=["config/"])
        d = self.waits_for_a_person(changing(**AGENT, changed_paths=["config/harness.json"]), cfg=around)
        self.assertEqual(d["evidence"], ["config/harness.json", "config/"])
        d = self.waits_for_a_person(changing(**AGENT, changed_paths=["config/notes.json"]), cfg=around,
                                    reason="path_needs_person")
        self.assertEqual(d["evidence"], ["config/"])
        # Each pattern is named once, however often the configuration names it, on either list.
        for twice in (config(person_only_paths=self.PERSONS + self.PERSONS),
                      config(model_lens_inputs=self.OWN, person_only_paths=self.PERSONS + self.PERSONS)):
            d = self.waits_for_a_person(changing(**AGENT, changed_paths=[person]), cfg=twice, reason="path_needs_person")
            self.assertEqual(d["evidence"], [person])
        # A model Lens's input alone is never named a person-only path, and no path the change leaves alone is named.
        for pattern in self.OWN:
            d = self.waits_for_a_person(changing(**AGENT, changed_paths=[example(pattern)]))
            self.assertEqual(d["evidence"], [pattern])

    def test_an_unreadable_list_of_person_only_paths_defers_for_the_maintainer(self):  # decision 0207, I-13
        f = changing(**AGENT, changed_paths=["docs/notes.md"])
        for rules in ("missing", None, "release/", {}, [""], [5], ["/"], ["release/../x"], self.PERSONS + [None]):
            cfg = config()
            if rules == "missing":
                del cfg["person_only_paths"]
            else:
                cfg["person_only_paths"] = rules
            d = go(f, REVIEWED, cfg=cfg)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             (None, "protected_paths_unreadable", "defer", "needs_you"), rules)
            d = go(dict(f, queue=True, reviews=APPROVED), REVIEWED, cfg=cfg)
            self.assertEqual((d["reason"], d["action"]), ("protected_paths_unreadable", "dequeue"), rules)
        # The other side: a configuration may name none, which is a list read whole, and one path is a list.
        for rules in ([], self.PERSONS):
            d = go(f, REVIEWED, cfg=config(person_only_paths=rules))
            self.assertEqual((d["state"], d["reason"]), ("converged", "approval_due"), rules)

    def test_a_persons_approval_of_the_current_head_lets_it_converge(self):  # issue 140
        f = changing(**AGENT, changed_paths=["roles/pr-review.json"])
        d = go(dict(f, reviews=[review(kind="human", name="a-colleague")]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approval_due", "issue_approval"))
        # The machine user's approval as well, as for any change: it is enqueued.
        d = go(dict(f, reviews=[review(kind="human", name="a-colleague"), review()]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approved", "enqueue"))
        # A Lens's dismissal, or any App's, ends nothing a person did (L-17): the approval stands.
        by_app = review(kind="human", name="a-colleague", state="dismissed", dismissed_by=REVIEWER_APP,
                        dismissed_from="approved")
        d = go(dict(f, reviews=[by_app]), REVIEWED)
        self.assertEqual((d["state"], d["reason"]), ("converged", "approval_due"))
        # That person's latest verdict counts: a later request for changes, on this content, supersedes the approval,
        # even once a person dismisses the request; a later comment does not (Muse's read).
        approved = review(kind="human", name="a-colleague", at="2026-10-11T12:10:00Z")
        asked = review(kind="human", name="a-colleague", state="dismissed", dismissed_by=MAINTAINER,
                       dismissed_from="changes_requested", at="2026-10-11T12:20:00Z")
        said = review(kind="human", name="a-colleague", state="commented", at="2026-10-11T12:30:00Z")
        self.waits_for_a_person(dict(f, reviews=[approved, asked]))
        self.waits_for_a_person(dict(f, reviews=[asked, approved, dict(asked, submitted_at="2026-10-11T12:40:00Z")]))
        d = go(dict(f, reviews=[approved, said]), REVIEWED)
        self.assertEqual((d["state"], d["reason"]), ("converged", "approval_due"))
        for later in ([asked, dict(approved, submitted_at="2026-10-11T12:25:00Z")],
                      [dict(approved, submitted_at="2026-10-11T12:25:00Z"), asked]):     # by time, not by place
            d = go(dict(f, reviews=later), REVIEWED)
            self.assertEqual((d["state"], d["reason"]), ("converged", "approval_due"))
        # None of these is a person's judgment of this head.
        for rv in (review(kind="human", name="a-colleague", content="sha256:0bd0"),          # an earlier head
                   review(kind="human", name="a-colleague", state="dismissed", dismissed_by=COLLEAGUE,
                          dismissed_from="approved"),
                   review(kind="human", name="a-colleague", state="dismissed", dismissed_by=COLLEAGUE,
                          dismissed_from="changes_requested"),
                   review(kind="human", name="a-colleague", state="commented"),
                   review(kind="human", name="stranger", can_write=False),                    # no write access
                   review(),                                                                   # the machine user
                   review(can_write=False),                                                    # nor without write
                   review(kind="app", name="combsmith-sf-dev-lead[bot]"),                      # an App
                   review(kind="lens", name="pr-review")):                                     # the Lens itself
            self.waits_for_a_person(dict(f, reviews=[rv]))
        # The author's or the last pusher's approval is no other judge's, each on its own (Argon's read).
        pushed = changing(**dict(AGENT, last_pusher="a-colleague"), changed_paths=["harness/task.py"])
        self.waits_for_a_person(dict(pushed, reviews=[review(kind="human", name="a-colleague")]))
        authored = changing(**{"class": "maintainer", "author": "a-colleague",
                               "last_pusher": "combsmith-sf-dev-lead[bot]"}, changed_paths=["harness/task.py"])
        self.waits_for_a_person(dict(authored, reviews=[review(kind="human", name="a-colleague")]))

    def test_a_model_review_alone_never_suffices(self):  # issue 140
        f = changing(**AGENT, changed_paths=["config/rubric-pr-review.json"])
        self.waits_for_a_person(f)
        self.waits_for_a_person(f, runs=REVIEWED + [run(name="r2")])
        # Queued with no judge's approval of this head, it leaves the queue.
        d = go(dict(f, queue=True, reviews=[]), REVIEWED)
        self.assertEqual((d["reason"], d["outcome"], d["action"]), ("model_lens_input_needs_person", "act", "dequeue"))

    def test_the_maintainers_own_change_waits_for_another_judge(self):  # issue 140, L-44
        # A session may push as the Maintainer, so opening and pushing a change judges no head. A colleague with write
        # access approves it, or the Maintainer merges it by hand outside the Factory (the Maintainer, 2026-10-22).
        own = changing(changed_paths=["roles/pr-review.json"])
        self.assertEqual((own["class"], own["author"], own["last_pusher"]), ("maintainer", "don-petry", "don-petry"))
        self.waits_for_a_person(own)
        self.waits_for_a_person(dict(own, reviews=[review(kind="human", name="don-petry")]))
        d = go(dict(own, reviews=[review(kind="human", name="a-colleague")]), REVIEWED)
        self.assertEqual((d["state"], d["reason"]), ("converged", "approval_due"))
        self.waits_for_a_person(dict(own, reviews=APPROVED))
        d = go(dict(own, reviews=APPROVED + [review(kind="human", name="a-colleague")]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approved", "enqueue"))

    def test_the_factorys_own_approval_never_supplies_the_judgment(self):  # issue 140, the Maintainer, 2026-10-21
        # The Factory's approving act cannot supply the judgment: no Decision issues an approval for such a change while
        # no person's approval stands, and an approval Run that succeeded without its review on the timeline yet is no
        # review.
        f = changing(**AGENT, changed_paths=["kernel/gate.py"])
        d = self.waits_for_a_person(f)
        self.assertNotIn("action", d)
        landed = REVIEWED + [run(role="pr-review", intent="issue-approval", name="r9", at="2026-10-11T12:30:00Z")]
        d = self.waits_for_a_person(f, runs=landed)
        self.assertNotIn("action", d)
        # Once a judge's approval stands the approval is issued as for any change, and it adds nothing the rule reads.
        d = go(dict(f, reviews=[review(kind="human", name="a-colleague")]), REVIEWED)
        self.assertEqual((d["outcome"], d["action"]), ("act", "issue_approval"))
        self.assertTrue(derive.judged_by_a_person(dict(f, reviews=[review(kind="human", name="a-colleague")])))
        self.assertFalse(derive.judged_by_a_person(f))

    def test_the_machine_users_approval_never_judges_a_change_to_a_model_lenss_input(self):  # the Maintainer, 2026-10-22
        # "Only a different person with write can approve." The machine user's approval never counts, whoever made it:
        # the Factory's approving act makes it too, so counting it would let the Factory approve the change to its own
        # review and then converge on that approval.
        f = changing(**AGENT, changed_paths=["roles/pr-review.json"])
        for alone in (APPROVED, [review(content="sha256:aaaa", at="2026-10-11T12:40:00Z")]):
            d = self.waits_for_a_person(dict(f, reviews=alone))
            self.assertNotIn("action", d)
        self.assertFalse(derive.judged_by_a_person(dict(f, reviews=APPROVED)))
        # A second person's approval converges it, and the machine user's beside it then enqueues it.
        d = go(dict(f, reviews=APPROVED + [review(kind="human", name="a-colleague")]), REVIEWED)
        self.assertEqual((d["state"], d["reason"], d["action"]), ("converged", "approved", "enqueue"))

    def test_an_approval_of_a_change_to_a_model_lenss_inputs_is_still_wanted_only_while_a_judge_approves(self):
        # Issue 195, ruling 7: the approving act asks the Kernel again on what it just read, so the wait for a person
        # binds as the act starts. An approval decided while a judge's approval stood is no longer wanted once a person
        # dismisses it, or once a push puts a listed path in the change; the Factory's own approval never stands in.
        judge = review(kind="human", name="a-colleague")
        f = changing(**AGENT, changed_paths=["kernel/gate.py"])
        decided = go(dict(f, reviews=[judge]), REVIEWED)
        self.assertEqual((decided["outcome"], decided["action"]), ("act", "issue_approval"))
        self.assertTrue(still_wanted(decided, go(dict(f, reviews=[judge]), REVIEWED)))
        dismissed = review(kind="human", name="a-colleague", state="dismissed", dismissed_by=COLLEAGUE,
                           dismissed_from="approved")
        for again in (go(dict(f, reviews=[dismissed]), REVIEWED),
                      go(f, REVIEWED + [run(role="pr-review", intent="issue-approval", name="r9",
                                            at="2026-10-11T12:30:00Z")])):
            self.assertEqual(again["reason"], "model_lens_input_needs_person")
            self.assertFalse(still_wanted(decided, again))
        # The machine user's approval landed beside the dismissal: whether it waits for a person (#308) or is enqueued,
        # no second approval is wanted.
        self.assertFalse(still_wanted(decided, go(dict(f, reviews=[dismissed, review()]), REVIEWED)))
        # A change off the list, approved, then pushed onto it: the same content id stands for neither, and the push
        # waits for a person whatever it is.
        plain = changing(**AGENT, changed_paths=["docs/notes.md"])
        self.assertFalse(still_wanted(go(plain, REVIEWED), go(f, REVIEWED)))

    def test_the_list_is_the_configurations_never_the_change(self):  # issue 140, decision 0020
        # A change that takes the manifest off the list in config/hooks.json still waits: the list is the base branch's.
        f = changing(**AGENT, changed_paths=["docs/hooks-notes.md", "roles/pr-review.json"])
        self.assertEqual(self.waits_for_a_person(f)["evidence"], ["roles/pr-review.*"])
        dropped = [p for p in self.OWN if p != "roles/pr-review.*"]
        d = go(f, REVIEWED, cfg=config(model_lens_inputs=dropped))
        self.assertNotEqual(d["reason"], "model_lens_input_needs_person")
        # And the files that make the list are on it: a change that edits the list waits for a person too, so no
        # change judged by the Lens alone can take a row off it, or name another Lens the model Lens.
        for path in ("config/hooks.json", "config/defaults.json", "tools/hooks/protected.py"):
            self.assertEqual(self.waits_for_a_person(changing(**AGENT, changed_paths=[path]))["evidence"], [path])

    def test_an_unreadable_list_of_a_model_lenss_inputs_defers_for_the_maintainer(self):  # issue 140, I-13
        f = changing(**AGENT, changed_paths=["docs/notes.md"])
        for rules in ("missing", [], None, "roles/", [""], [5], ["/"], ["roles/../x"]):
            cfg = config()
            if rules == "missing":
                del cfg["model_lens_inputs"]
            else:
                cfg["model_lens_inputs"] = rules
            d = go(f, REVIEWED, cfg=cfg)
            self.assertEqual((d["state"], d["reason"], d["outcome"], d["attention"]),
                             (None, "protected_paths_unreadable", "defer", "needs_you"), rules)
            d = go(dict(f, queue=True, reviews=APPROVED), REVIEWED, cfg=cfg)
            self.assertEqual((d["reason"], d["action"]), ("protected_paths_unreadable", "dequeue"), rules)

    def test_a_decision_names_the_pattern_never_the_path(self):  # I-45
        # A path is text from outside. The Decision names each pattern of the configuration that matched, once, in the
        # configuration's order.
        paths = [PIN, ".github/dependabot.yml", "tests/test_decide.py", "docs/notes.md"]
        d = go(changing(**DEPENDENCY, changed_paths=paths))
        self.assertEqual(d["evidence"], ["pr-review", ".github/", "tests/"])
        spelt = ".GitHub/workflows/a\u202eb.yml"
        d = go(changing(**DEPENDENCY, changed_paths=[spelt]))
        self.assertEqual(d["evidence"], ["pr-review", ".github/"])
        self.assertNotIn(spelt, d["evidence"])


class NotYetHeld(unittest.TestCase):
    """Rules that are decided and that the Kernel does not hold yet. See `pending` in tests/support.py."""



class StillWanted(unittest.TestCase):
    """Issue 195, ruling 4 (I-38): an act or a Run asks the Kernel again on what it just read before it writes, and
    goes ahead only if that wants the same thing for the same item and content."""

    def test_a_run_or_an_approval_is_still_wanted_only_for_the_same_content(self):  # I-38
        approval = go(facts(), REVIEWED)
        self.assertEqual((approval["outcome"], approval["action"]), ("act", "issue_approval"))
        self.assertTrue(still_wanted(approval, go(facts(), REVIEWED)))
        # A Hold, a Pause, a Run in flight, new content, an approver who is now the author, or an approval that landed
        # since: the Kernel, asked again, no longer issues this approval.
        for again in (go(facts(label_events=[labelled("factory:hold")]), REVIEWED),
                      go(facts(), REVIEWED, ctx=context(paused=True)),
                      go(facts(), REVIEWED + [run(status="in_progress", name="r2", at="2026-10-11T12:30:00Z")]),
                      go(facts(content_id="sha256:bbbb"), REVIEWED),
                      go(facts(author="donpetry-bot"), REVIEWED),
                      go(facts(reviews=APPROVED), REVIEWED)):
            self.assertFalse(still_wanted(approval, again), (again["reason"], again["outcome"]))
        # Each part of the approval is read: the act, the action, the content and the item.
        for part in ({"outcome": "nothing"}, {"action": "enqueue"}, {"content_id": "sha256:bbbb"},
                     {"item": dict(approval["item"], number=43)}):
            self.assertFalse(still_wanted(approval, dict(approval, **part)), part)
        self.assertFalse(still_wanted(dict(approval, content_id=None), dict(approval, content_id=None)))
        # A Run admitted is still wanted only if the same Run is admitted again: the same Role, Intent and content.
        admitted = go(facts(), [])
        self.assertEqual(admitted["admit"], REVIEW_IT)
        self.assertTrue(still_wanted(admitted, go(facts(), [])))
        for again in (go(facts(content_id="sha256:bbbb"), []), go(facts(), REVIEWED),
                      go(facts(label_events=[labelled("factory:hold")]), [])):
            self.assertFalse(still_wanted(admitted, again), again["reason"])
        for admit in (dict(REVIEW_IT, role="dev-lead"), dict(REVIEW_IT, intent="fix-findings"), None):
            self.assertFalse(still_wanted(admitted, dict(admitted, admit=admit)), admit)
        # The Decision's own act is read: an enqueue, or a deferral that names the approval, wants no approval, whatever
        # the Kernel decides again (the fresh review).
        enqueue = go(facts(reviews=APPROVED), REVIEWED)
        self.assertEqual(enqueue["action"], "enqueue")
        self.assertFalse(still_wanted(dict(enqueue, content_id=approval["content_id"]), approval))
        for outcome in ("defer", "nothing", "hold", "admit"):
            self.assertFalse(still_wanted(dict(approval, outcome=outcome), approval), outcome)
        # Neither an approval nor a Run: an enqueue, a deferral or nothing is never still wanted, even by its twin.
        for d in (go(facts(reviews=APPROVED), REVIEWED), go(facts(), ctx=context(paused=True)),
                  go(facts(label_events=[labelled("factory:hold")]))):
            self.assertFalse(still_wanted(d, d), d["reason"])
        # An item or a Run that cannot be read wants nothing, even of its twin (Argon's read).
        item = approval["item"]
        for d in (dict(approval, item=None), dict(admitted, item=None), dict(admitted, admit={}),
                  dict(approval, item={}), dict(admitted, item={}), dict(approval, item=dict(item, repo="")),
                  dict(approval, item=dict(item, repo=None)), dict(approval, item=dict(item, type="issue")),
                  dict(approval, item=dict(item, number=None)), dict(approval, item=dict(item, number=True)),
                  dict(approval, item=dict(item, number=0)), dict(approval, item=dict(item, number="42")),
                  dict(approval, item=dict(item, repo=7)),
                  dict(admitted, admit=dict(REVIEW_IT, content_id=None)), dict(admitted, admit=dict(REVIEW_IT, role=None)),
                  dict(admitted, admit=dict(REVIEW_IT, intent=None)), dict(admitted, admit="pr-review"),
                  dict(admitted, admit=dict(REVIEW_IT, role="")), dict(admitted, admit=dict(REVIEW_IT, content_id=7)),
                  dict(approval, content_id=""), dict(approval, content_id=7)):
            self.assertFalse(still_wanted(d, d), (d.get("admit"), d.get("content_id")))
        # Only an admission admits, on either side, and only for its own item (Muse's read).
        for outcome in ("hold", "defer", "nothing", "act"):
            self.assertFalse(still_wanted(admitted, dict(admitted, outcome=outcome)), outcome)
            self.assertFalse(still_wanted(dict(admitted, outcome=outcome), admitted), outcome)
        self.assertFalse(still_wanted(admitted, dict(admitted, item=dict(admitted["item"], number=43))))
        # Each side's item is read on its own: True is no number, though Python counts it equal to 1 (Argon's read).
        one = dict(approval, item=dict(approval["item"], number=1))
        self.assertTrue(still_wanted(one, one))
        for number in (True, 1.0):
            odd = dict(one, item=dict(one["item"], number=number))
            self.assertFalse(still_wanted(one, odd), number)
            self.assertFalse(still_wanted(odd, one), number)
        # What cannot be read wants nothing.
        for bad in (None, [], "act", {}):
            self.assertFalse(still_wanted(approval, bad), bad)
            self.assertFalse(still_wanted(bad, approval), bad)

if __name__ == "__main__":
    unittest.main()

