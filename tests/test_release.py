"""The Release: the cut, the move and the rollback planned by `release/cut.py`, a commit's Release named by
`release/current.py`, the tags read by `adapters/tags.py`, and the skill's commands (#197's rulings 2 to 7, 4′, 4″,
5′ and 10′). No test writes a tag or reads GitHub: the refs are made up, and the port is answered by a replay."""
from __future__ import annotations

import ast
import contextlib
import copy
import datetime
import email.utils
import hashlib
import io
import json
import pathlib
import re
import shlex
import subprocess
import sys
import tempfile
import unittest

from adapters import effects, github, tags
from harness import eval as eval_gate
from release import current, cut, cutover, move, notes, promote
from tests import support
from tools import check_examples, check_release, check_rulesets, walk
from tools.jsonschema_lite import validate

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "cut-a-release" / "SKILL.md"
# The skill's section "When the Factory cannot approve", word for word (decision 0198): what it says of who approves,
# and by what, changes only with this line.
CANNOT_APPROVE_SHA256 = "56da0259997aece1f9d98a1902ba4552bc21ee64c4459e9594083f4e6d678a78"
REPO = "combsmith/software-factory"
A, B, C, D = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)
# The v0 channels the recorded fixtures hold; the two tests that pin the live ring file to them move with the major.
NEXT, STABLE = "factory/v0-next", "factory/v0-stable"
# Two Releases, `next` on the later; a commit D on main, verified, with the eval gate open for the version cut.
REFS = {"factory/v0.1.0": A, "factory/v0.2.0": B, NEXT: B}
OPEN = {"commit": D, "on_main": True, "verified": True, "gate": cut.PASS, "release": "factory/v0.3.0"}
CHANNELS = frozenset({NEXT, STABLE})
TO_A = dict(OPEN, commit=A, release="factory/v0.1.0")


# `next`'s evidence for v0.2.0, enough for the bar the ring file asks.
EVIDENCE = {"release": "factory/v0.2.0", "whole": True, "served": True, "runs": 10, "evals": {"review-change": cut.PASS}}
PROMOTED = dict(OPEN, commit=B, release="factory/v0.2.0", evidence=EVIDENCE)
BAR = {"runs": 10, "families": frozenset({"review-change"})}


def plan(step, refs, facts, channels=CHANNELS, bar=None):
    return cut.plan(step, refs, facts, channels, bar)


def promoting(to="factory/v0.2.0", channel=STABLE):
    return {"command": "promote", "channel": channel, "to": to}


def cutting(version="factory/v0.3.0", commit=D, channel=NEXT):
    return {"command": "cut", "version": version, "commit": commit, "channel": channel}


class Cut(unittest.TestCase):
    def test_a_cut_creates_the_release_and_moves_next_to_it_in_one_plan(self):
        self.assertEqual(plan(cutting(), REFS, OPEN), ([("create", "factory/v0.3.0", D), ("move", NEXT, D)], None))

    def test_each_rule_of_a_cut_refuses_with_its_own_code(self):
        for step, facts, code in (
                (cutting(version="factory/v0.2.0"), dict(OPEN, release="factory/v0.2.0"), cut.NOT_NEWER),
                (cutting(), dict(OPEN, on_main=False), cut.NOT_ON_MAIN),
                (cutting(), dict(OPEN, on_main=None), cut.NOT_ON_MAIN),
                (cutting(), dict(OPEN, verified=False), cut.NOT_VERIFIED),
                (cutting(), dict(OPEN, verified="true"), cut.NOT_VERIFIED),
                (cutting(commit=A), dict(OPEN, commit=A), cut.ALREADY_RELEASED),
                # Unverified is said before already released, so the first fault read is the one reported.
                (cutting(commit=A), dict(OPEN, commit=A, verified=False), cut.NOT_VERIFIED),
                (cutting(version="factory/v0.1.5"), dict(OPEN, release="factory/v0.1.5"), cut.NOT_NEWER),
                (cutting(version="factory/v1.0.0"), dict(OPEN, release="factory/v1.0.0"), cut.ANOTHER_MAJOR),
                (cutting(), dict(OPEN, gate="eval_set_empty"), cut.EVAL_GATE_CLOSED),
                (cutting(), dict(OPEN, commit=C), cut.STEP_UNREADABLE),
                (cutting(version="factory/v0.3"), OPEN, cut.STEP_UNREADABLE),
                (cutting(commit=""), dict(OPEN, commit=""), cut.STEP_UNREADABLE),
                (cutting(commit="main"), dict(OPEN, commit="main"), cut.STEP_UNREADABLE),
                (cutting(commit=D.upper()), dict(OPEN, commit=D.upper()), cut.STEP_UNREADABLE),
                (cutting(commit=D[:39]), dict(OPEN, commit=D[:39]), cut.STEP_UNREADABLE),
                (cutting(commit=None), dict(OPEN, commit=None), cut.STEP_UNREADABLE)):
            with self.subTest(step=step, facts=facts):
                self.assertEqual(plan(step, REFS, facts), ([], code))

    def test_a_closed_eval_gate_refuses_every_cut_and_move_and_burns_no_version(self):
        # The gate is the eval report's verdict on the commit, for the Release asked (ruling 4″): anything but `pass`
        # refuses, and so does a pass judged for another Release. It is read before any write, so the version asked
        # is still free once the gate opens.
        self.assertEqual(cut.PASS, eval_gate.PASS)
        to = {"command": "move", "channel": NEXT, "to": "factory/v0.1.0"}
        for word in ("eval_set_empty", "case_failed", "another_commit", "report_unreadable", None, True, "PASS"):
            with self.subTest(gate=word):
                self.assertEqual(plan(cutting(), REFS, dict(OPEN, gate=word)), ([], cut.EVAL_GATE_CLOSED))
                self.assertEqual(plan(to, REFS, dict(TO_A, gate=word)), ([], cut.EVAL_GATE_CLOSED))
        for judged in ("factory/v0.3.1", None, "factory/v0.1.0"):
            with self.subTest(release=judged):
                self.assertEqual(plan(cutting(), REFS, dict(OPEN, release=judged)), ([], cut.EVAL_GATE_CLOSED))
                if judged != "factory/v0.1.0":
                    self.assertEqual(plan(to, REFS, dict(TO_A, release=judged)), ([], cut.EVAL_GATE_CLOSED))
        self.assertIsNone(plan(cutting(), REFS, OPEN)[1])

    def test_no_step_writes_a_release_tag_and_none_names_anything_but_a_channel(self):
        for command in ("cut", "move", "rollback"):
            for channel, code in (("factory/v0.2.0", cut.RELEASE_IS_IMMUTABLE), ("factory/v0-latest", cut.NOT_A_CHANNEL),
                                  ("main", cut.NOT_A_CHANNEL), (None, cut.NOT_A_CHANNEL)):
                with self.subTest(command=command, channel=channel):
                    step = dict(cutting(channel=channel), command=command, to="factory/v0.1.0")
                    self.assertEqual(plan(step, REFS, OPEN), ([], code))
                    # A name of no Channel's form is refused even where the ring file is read as naming it.
                    self.assertEqual(plan(step, REFS, OPEN, CHANNELS | {channel}), ([], code))

    def test_only_a_channel_the_ring_file_declares_is_moved(self):
        # A Channel of another major is of the right form, and still refused: once a v1 Release existed it could never
        # be deleted (ruling 3), and every v0 cut after it would be refused as not newer.
        v1 = cutting(version="factory/v1.0.0", channel="factory/v1-next")
        self.assertEqual(plan(v1, REFS, dict(OPEN, release="factory/v1.0.0")), ([], cut.NOT_A_CHANNEL))
        self.assertEqual(plan(cutting(), REFS, OPEN, frozenset()), ([], cut.NOT_A_CHANNEL))
        self.assertEqual(plan(cutting(), REFS, OPEN, [NEXT]), ([], cut.STEP_UNREADABLE))
        # The live file is pinned to v0 on purpose: the pull request that moves the major edits this line.
        rings = json.loads((ROOT / "release" / "rings.json").read_text())
        self.assertEqual(move.channels(rings), CHANNELS)
        for odd in (None, [], {"channels": []}, {"channels": {"next": "factory/v0-next"}}):
            with self.subTest(rings=odd):
                self.assertEqual(move.channels(odd), frozenset())

    def test_stable_moves_only_by_a_promotion_or_a_rollback(self):
        for command in ("cut", "move"):
            with self.subTest(command=command):
                step = dict(cutting(channel=STABLE), command=command, to="factory/v0.1.0")
                self.assertEqual(plan(step, dict(REFS, **{STABLE: B}), TO_A), ([], cut.STABLE_ONLY_BY_PROMOTION))
        back = {"command": "rollback", "channel": STABLE, "to": "factory/v0.1.0"}
        self.assertEqual(plan(back, dict(REFS, **{STABLE: B}), {}), ([("move", STABLE, A)], None))
        self.assertEqual(plan(promoting(), REFS, PROMOTED, bar=BAR), ([("move", STABLE, B)], None))

    def test_a_step_or_refs_that_cannot_be_read_are_refused(self):
        for step, refs, facts in (("cut", REFS, OPEN), (cutting(), None, OPEN), (cutting(), REFS, None),
                                  (dict(cutting(), command="delete"), REFS, OPEN),
                                  (cutting(), dict(REFS, **{"factory/v0.0.1": None}), OPEN),
                                  (cutting(), dict(REFS, **{NEXT: "junk"}), OPEN),
                                  (cutting(), {**REFS, 3: A}, OPEN)):
            with self.subTest(step=step, refs=refs):
                self.assertEqual(plan(step, refs, facts), ([], cut.STEP_UNREADABLE))
        self.assertTrue(set(cut.CODES - promote.CODES) <= set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", (ROOT / "release" / "cut.py")
                                                         .read_text())))


class Move(unittest.TestCase):
    def test_next_moves_only_to_an_existing_release_of_its_major_through_the_gate(self):
        step = {"command": "move", "channel": NEXT, "to": "factory/v0.1.0"}
        self.assertEqual(plan(step, REFS, TO_A), ([("move", NEXT, A)], None))
        for to, code in (("factory/v0.9.0", cut.NOT_A_RELEASE), (NEXT, cut.NOT_A_RELEASE), (None, cut.NOT_A_RELEASE),
                         ("factory/v1.0.0", cut.ANOTHER_MAJOR)):
            with self.subTest(to=to):
                refs = dict(REFS, **{"factory/v1.0.0": C})
                self.assertEqual(plan(dict(step, to=to), refs, dict(OPEN, commit=C, release=to)), ([], code))
        self.assertEqual(plan(step, REFS, dict(TO_A, on_main=False)), ([], cut.NOT_ON_MAIN))
        self.assertEqual(plan(step, REFS, dict(TO_A, verified=False)), ([], cut.NOT_VERIFIED))
        self.assertEqual(plan(step, REFS, dict(TO_A, commit=D)), ([], cut.STEP_UNREADABLE))

    def test_a_channel_moves_only_to_a_commit_one_release_names_alone(self):
        # Two Releases on one commit resolve to none, so a Channel moved there would name no Release (ruling 7).
        twice = dict(REFS, **{"factory/v0.1.1": A})
        self.assertEqual(plan({"command": "move", "channel": NEXT, "to": "factory/v0.1.0"}, twice, TO_A),
                         ([], cut.NOT_A_RELEASE))
        self.assertEqual(plan({"command": "rollback", "channel": NEXT, "to": "factory/v0.1.0"}, twice, {}),
                         ([], cut.NOT_A_RELEASE))
        self.assertEqual(cut.default_target(NEXT, twice), None)
        self.assertEqual(cut.default_target(NEXT, dict(twice, **{"factory/v0.0.9": C})), "factory/v0.0.9")


class Rollback(unittest.TestCase):
    def test_a_rollback_by_default_takes_the_greatest_release_below_the_one_next_is_on(self):
        refs = dict(REFS, **{"factory/v0.1.9": C, "factory/v0.3.0": D, "factory/v1.0.0": "e" * 40})
        self.assertEqual(cut.default_target(NEXT, refs), "factory/v0.1.9")
        self.assertEqual(plan({"command": "rollback", "channel": NEXT}, refs, {}), ([("move", NEXT, C)], None))
        self.assertEqual(cut.default_target(NEXT, {"factory/v0.1.0": A, NEXT: A}), None)
        self.assertEqual(cut.default_target(NEXT, {"factory/v0.1.0": A}), None)

    def test_a_rollback_passes_no_gate_and_never_moves_forward(self):
        # It must work while the Factory is broken (section 9.1), so it reads no facts; and since it passes no gate,
        # a rollback to a later Release, or from a Channel at no Release, is refused: that is the admin login's.
        step = {"command": "rollback", "channel": NEXT, "to": "factory/v0.1.0"}
        self.assertEqual(plan(step, REFS, {"gate": "case_failed", "verified": False}), ([("move", NEXT, A)], None))
        later = dict(REFS, **{"factory/v0.3.0": D})
        self.assertEqual(plan(dict(step, to="factory/v0.3.0"), later, {}), ([], cut.NOT_EARLIER))
        self.assertEqual(plan(dict(step, to="factory/v0.2.0"), REFS, {}), ([], cut.NOT_EARLIER))
        self.assertEqual(plan(step, dict(REFS, **{NEXT: C}), {}), ([], cut.NOT_EARLIER))
        self.assertEqual(plan({"command": "rollback", "channel": NEXT}, {"factory/v0.1.0": A, NEXT: A}, {}),
                         ([], cut.NO_EARLIER_RELEASE))
        self.assertEqual(plan(dict(step, to="factory/v0.0.9"), REFS, {}), ([], cut.NOT_A_RELEASE))
        # A target that is named, but is no Release, is refused, never read as no target and the default taken.
        for to in ("", 0, False, []):
            with self.subTest(to=to):
                self.assertEqual(plan(dict(step, to=to), REFS, {}), ([], cut.NOT_A_RELEASE))


class Promote(unittest.TestCase):
    """`stable` moves forward only to a Release `next` served, through the gate, on the evidence the ring file asks."""

    def test_each_rule_of_a_promotion_refuses_with_its_own_code(self):
        on_a = dict(REFS, **{STABLE: A})
        for step, refs, facts, code in (
                (promoting(channel=NEXT), REFS, PROMOTED, promote.ONLY_STABLE_IS_PROMOTED),
                (promoting(to="factory/v0.9.0"), REFS, PROMOTED, cut.NOT_A_RELEASE),
                (promoting(to=None), REFS, PROMOTED, cut.NOT_A_RELEASE),
                (promoting(), REFS, dict(PROMOTED, commit=A), cut.STEP_UNREADABLE),
                (promoting(), REFS, dict(PROMOTED, on_main=False), cut.NOT_ON_MAIN),
                (promoting(), REFS, dict(PROMOTED, verified=False), cut.NOT_VERIFIED),
                (promoting(), REFS, dict(PROMOTED, gate="case_failed"), cut.EVAL_GATE_CLOSED),
                (promoting(), REFS, dict(PROMOTED, release="factory/v0.1.0"), cut.EVAL_GATE_CLOSED),
                (promoting(), REFS, dict(PROMOTED, evidence=dict(EVIDENCE, served=False)), promote.NOT_SERVED_BY_NEXT),
                (promoting(), REFS, dict(PROMOTED, evidence=dict(EVIDENCE, served="true")), promote.NOT_SERVED_BY_NEXT),
                (promoting(), REFS, dict(PROMOTED, evidence=dict(EVIDENCE, runs=9)), promote.TOO_FEW_RUNS),
                (promoting(), REFS, dict(PROMOTED, evidence=dict(EVIDENCE, evals={})), promote.FAMILY_NOT_EVALUATED),
                (promoting(), REFS, dict(PROMOTED, evidence=dict(EVIDENCE, evals={"review-change": "case_failed"})),
                 promote.FAMILY_NOT_EVALUATED),
                (promoting(to="factory/v0.1.0"), on_a, dict(PROMOTED, commit=A, release="factory/v0.1.0",
                                                            evidence=dict(EVIDENCE, release="factory/v0.1.0")),
                 promote.NOT_NEWER_THAN_STABLE),
                (promoting(to="factory/v0.1.0"), dict(REFS, **{STABLE: B}),
                 dict(PROMOTED, commit=A, release="factory/v0.1.0", evidence=dict(EVIDENCE, release="factory/v0.1.0")),
                 promote.NOT_NEWER_THAN_STABLE),
                (promoting(), dict(REFS, **{STABLE: C}), PROMOTED, promote.NOT_NEWER_THAN_STABLE)):
            with self.subTest(step=step, refs=refs, facts=facts):
                self.assertEqual(plan(step, refs, facts, bar=BAR), ([], code))
        self.assertEqual(plan(promoting(), on_a, PROMOTED, bar=BAR), ([("move", STABLE, B)], None))
        # A family the ring file names beyond the one evaluated closes it too.
        two = dict(BAR, families=frozenset({"review-change", "fix-change"}))
        self.assertEqual(plan(promoting(), REFS, PROMOTED, bar=two), ([], promote.FAMILY_NOT_EVALUATED))

    def test_evidence_not_read_whole_or_of_another_release_refuses_the_promotion(self):
        for evidence in (None, [], dict(EVIDENCE, whole=False), dict(EVIDENCE, whole=None),
                         dict(EVIDENCE, release="factory/v0.1.0"), dict(EVIDENCE, runs="10"), dict(EVIDENCE, runs=True),
                         dict(EVIDENCE, runs=None), dict(EVIDENCE, evals=None), dict(EVIDENCE, evals=["review-change"])):
            with self.subTest(evidence=evidence):
                self.assertEqual(plan(promoting(), REFS, dict(PROMOTED, evidence=evidence), bar=BAR),
                                 ([], promote.EVIDENCE_UNREADABLE))
        for bar in (None, {}, {"runs": 10}, {"families": BAR["families"]}, dict(BAR, families=frozenset()),
                    dict(BAR, runs=0), dict(BAR, families={"review-change"})):
            with self.subTest(bar=bar):
                self.assertEqual(plan(promoting(), REFS, PROMOTED, bar=bar), ([], cut.STEP_UNREADABLE))

    def test_the_bar_is_the_ring_files_runs_and_every_family_it_serves(self):
        rings = json.loads((ROOT / "release" / "rings.json").read_text())
        self.assertEqual(promote.bar(rings), {"runs": 10, "families": frozenset({"review-change"})})
        two = dict(rings, serves=[{"repo": "combsmith/other", "family": "fix-change", "channel": "next"}] + rings["serves"])
        self.assertEqual(promote.bar(two)["families"], frozenset({"fix-change", "review-change"}))
        evidence = rings["promotion"]["evidence"]
        for odd in (None, {}, dict(rings, promotion=None), dict(rings, serves=[]), dict(rings, serves=None),
                    dict(rings, serves=[{"repo": REPO}]),
                    dict(rings, promotion=dict(rings["promotion"], to="next")),
                    dict(rings, promotion=dict(rings["promotion"], **{"from": "stable"})),
                    dict(rings, promotion=dict(rings["promotion"], evidence=dict(evidence, runs=0))),
                    dict(rings, promotion=dict(rings["promotion"], evidence=dict(evidence, runs=True))),
                    dict(rings, promotion=dict(rings["promotion"], evidence=dict(evidence, effects_read_back=False))),
                    dict(rings, promotion=dict(rings["promotion"],
                                               evidence=dict(evidence, eval_for_each_changed_intent=False)))):
            with self.subTest(rings=odd):
                self.assertIsNone(promote.bar(odd))

    def test_a_run_counts_only_with_an_effect_read_back_and_none_failed(self):
        def record(*states, release="factory/v0.2.0"):
            return {"schema": "applied/1", "run": "r_ABCDEF", "release": release, "findings": [],
                    "effects": [{"id": "e%d" % i, "type": "approve", "state": s, "key": "k", "reason": "ok"}
                                for i, s in enumerate(states)]}
        for states, counts in ((("applied",), True), (("already_applied",), True), (("applied", "refused"), True),
                               (("refused",), False), ((), False), (("applied", "failed"), False),
                               (("failed",), False), (("applied", "Failed"), False), (("applied", None), False),
                               (("applied", ["failed"]), False)):
            with self.subTest(states=states):
                self.assertIs(promote.counted(record(*states), "factory/v0.2.0"), counts)
        self.assertFalse(promote.counted(record("applied", release="factory/v0.1.0"), "factory/v0.2.0"))
        self.assertFalse(promote.counted(dict(record("applied"), schema="result/1"), "factory/v0.2.0"))
        self.assertFalse(promote.counted(dict(record("applied"), effects=None), "factory/v0.2.0"))
        self.assertFalse(promote.counted(dict(record("applied"), effects=["applied"]), "factory/v0.2.0"))
        self.assertFalse(promote.counted(None, "factory/v0.2.0"))

    def test_each_run_counts_once_by_its_run_id(self):
        def record(run, *states):
            return {"schema": "applied/1", "run": run, "release": "factory/v0.2.0", "findings": [],
                    "effects": [{"id": "e%d" % i, "type": "approve", "state": s, "key": "k", "reason": "ok"}
                                for i, s in enumerate(states)]}
        one, other = record("r_ABCDEF", "applied"), record("r_GHIJKL", "already_applied")
        self.assertEqual(promote.runs([one, copy.deepcopy(one), other], "factory/v0.2.0"), 2)
        self.assertEqual(promote.runs([one, record("r_ABCDEF", "failed")], "factory/v0.2.0"), 1)
        self.assertEqual(promote.runs([record("r_MNOPQR", "refused"), dict(one, run=None)], "factory/v0.2.0"), 0)
        self.assertEqual(promote.runs([one, other], "factory/v0.1.0"), 0)
        self.assertEqual(promote.runs([], "factory/v0.2.0"), 0)

    def test_stable_rolls_back_as_next_does_and_never_from_no_release(self):
        refs = dict(REFS, **{STABLE: B})
        self.assertEqual(plan({"command": "rollback", "channel": STABLE}, refs, {}), ([("move", STABLE, A)], None))
        self.assertEqual(plan({"command": "rollback", "channel": STABLE}, REFS, {}), ([], cut.NO_EARLIER_RELEASE))
        self.assertEqual(plan({"command": "rollback", "channel": STABLE, "to": "factory/v0.1.0"}, REFS, {}),
                         ([], cut.NOT_EARLIER))

    def test_every_code_is_written_in_the_rules(self):
        self.assertTrue(promote.CODES <= cut.CODES)
        self.assertTrue(set(promote.CODES) <= set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", (ROOT / "release" / "promote.py")
                                                             .read_text())))


# A Consumer's family cut over to `stable`, its eval set there and the proof of concept's line paused.
CUTTING = {"command": "cutover", "repo": "combsmith/other", "family": "review-change", "channel": "stable"}
READY = {"eval_set": True, "paused": True}


class Cutover(unittest.TestCase):
    """Cutover is pause, then repoint; a rollback takes the row out (decision 0010, section 9.6)."""

    def rings(self):
        return json.loads((ROOT / "release" / "rings.json").read_text())

    def test_a_cutover_adds_one_row_on_stable_and_a_rollback_takes_it_out(self):
        rings = self.rings()
        given = copy.deepcopy(rings)
        serves, code = cutover.plan(CUTTING, rings, READY)
        self.assertIsNone(code)
        self.assertEqual(serves, rings["serves"] + [{"repo": "combsmith/other", "family": "review-change",
                                                     "channel": "stable"}])
        self.assertEqual(rings, given)
        # Exactly one line serves each repo and family, as the check of the ring file reads it.
        self.assertEqual(check_release.ring_problems(dict(rings, serves=serves)), [])
        for repo in ("combsmith/other", "Combsmith/Other"):
            with self.subTest(repo=repo):
                back = dict(CUTTING, command="rollback", repo=repo)
                self.assertEqual(cutover.plan(back, dict(rings, serves=serves), {}), (rings["serves"], None))
        # A rollback asks no fact, so it reads none.
        self.assertEqual(cutover.plan(dict(CUTTING, command="rollback"), dict(rings, serves=serves), None),
                         (rings["serves"], None))
        self.assertEqual(cutover.plan(dict(CUTTING, repo="Comb-Smith9/other.repo_x", family="fix-change"), rings, READY)[1],
                         None)

    def test_each_rule_refuses_with_its_own_code(self):
        rings = self.rings()
        on_stable = dict(rings, serves=rings["serves"] + [dict(CUTTING)])
        home = dict(CUTTING, repo=REPO)
        for step, given, facts, code in (
                (dict(CUTTING, channel="next"), rings, READY, cutover.ONLY_STABLE_IS_CUT_OVER),
                (dict(CUTTING, channel="Stable"), rings, READY, cutover.ONLY_STABLE_IS_CUT_OVER),
                (CUTTING, dict(rings, channels={"next": rings["channels"]["next"]}), READY,
                 cutover.ONLY_STABLE_IS_CUT_OVER),
                (dict(CUTTING, command="rollback", channel="next"), on_stable, {}, cutover.ONLY_STABLE_IS_CUT_OVER),
                (home, rings, READY, cutover.ALREADY_SERVED),
                (dict(home, repo=REPO.upper()), rings, READY, cutover.ALREADY_SERVED),
                (CUTTING, on_stable, READY, cutover.ALREADY_SERVED),
                (CUTTING, rings, dict(READY, eval_set=False), cutover.NO_EVAL_SET),
                (CUTTING, rings, dict(READY, eval_set="true"), cutover.NO_EVAL_SET),
                (CUTTING, rings, {"paused": True}, cutover.NO_EVAL_SET),
                (CUTTING, rings, dict(READY, paused=False), cutover.NOT_PAUSED),
                (CUTTING, rings, dict(READY, paused=1), cutover.NOT_PAUSED),
                (CUTTING, rings, {"eval_set": True}, cutover.NOT_PAUSED),
                (dict(CUTTING, command="rollback"), rings, {}, cutover.NOT_CUT_OVER),
                (dict(CUTTING, command="rollback", family="fix-change"), on_stable, {}, cutover.NOT_CUT_OVER),
                # The Factory's own repo, on `next`, is no Consumer cut over, and a rollback leaves it.
                (dict(home, command="rollback"), rings, {}, cutover.NOT_CUT_OVER)):
            with self.subTest(step=step, facts=facts):
                self.assertEqual(cutover.plan(step, given, facts), (None, code))

    def test_a_cutover_that_cannot_be_read_is_refused(self):
        rings = self.rings()
        for step, given, facts in (
                (CUTTING, None, READY), (CUTTING, dict(rings, serves=None), READY),
                (CUTTING, dict(rings, channels=None), READY),
                (CUTTING, dict(rings, serves=["x"]), READY),
                (CUTTING, dict(rings, serves=[{"repo": REPO, "family": "review-change"}]), READY),
                (CUTTING, dict(rings, serves=[{"repo": REPO, "family": "", "channel": "next"}]), READY),
                (None, rings, READY), (dict(CUTTING, command="move"), rings, READY),
                (dict(CUTTING, repo=None), rings, READY), (dict(CUTTING, family=""), rings, READY),
                (dict(CUTTING, channel=None), rings, READY), (CUTTING, rings, None),
                # The repo and family as the ring file's schema spells them, in ASCII alone.
                (dict(CUTTING, family="Review-Change"), rings, READY), (dict(CUTTING, family="review-"), rings, READY),
                (dict(CUTTING, family="r"), rings, READY), (dict(CUTTING, family="review-Change"), rings, READY), (dict(CUTTING, repo="combsmith/other "), rings, READY),
                (dict(CUTTING, repo=" combsmith/other"), rings, READY), (dict(CUTTING, repo="combsmith"), rings, READY),
                (dict(CUTTING, repo="combsmith/"), rings, READY), (dict(CUTTING, repo="/other"), rings, READY),
                (dict(CUTTING, repo="a/b/c"), rings, READY), (dict(CUTTING, repo="combsmith/other\u200b"), rings, READY),
                (dict(CUTTING, command="rollback", repo="combsmith/\u212aother"), rings, {}),
                (dict(CUTTING, repo="comb.smith/other"), rings, READY)):
            with self.subTest(step=step, rings=given, facts=facts):
                self.assertEqual(cutover.plan(step, given, facts), (None, cutover.CUTOVER_UNREADABLE))

    def test_every_code_is_written_in_the_rules(self):
        self.assertTrue(set(cutover.CODES) <= set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b",
                                                             (ROOT / "release" / "cutover.py").read_text())))


class Current(unittest.TestCase):
    def test_a_commit_with_no_release_or_two_resolves_to_none(self):
        self.assertEqual(current.resolve(B, REFS), "factory/v0.2.0")
        self.assertIsNone(current.resolve(C, REFS))
        self.assertIsNone(current.resolve(B, dict(REFS, **{"factory/v0.2.1": B})))
        # A Channel is never a Release, whatever it points at, nor is a name that only looks like one.
        self.assertIsNone(current.resolve(C, {NEXT: C, STABLE: C, "factory/v0.1": C, "factory/v0.01.0": C,
                                              "factory/v0.1.0-rc": C, "factory/v0.1.0.0": C, "v0.1.0": C,
                                              "factory/v0.١.0": C}))
        self.assertIsNone(current.resolve(None, REFS))
        self.assertIsNone(current.resolve(None, {"factory/v0.1.0": None}))

    def test_a_name_is_a_release_or_a_channel_and_never_both(self):
        self.assertEqual(current.version("factory/v10.0.3"), (10, 0, 3))
        self.assertEqual(current.channel("factory/v10-next"), (10, "next"))
        for name in (NEXT, STABLE, "factory/v0-stable-2", "factory/v00-next", "factory/v-next", "factory/v0.1",
                     "factory/v0.1.0.0", "factory/v0..1", None, 3):
            with self.subTest(name=name):
                self.assertEqual(current.version(name), ())
        for name in ("factory/v0.1.0", "factory/v0-beta", "factory/v01-next", "factory/v0-", None):
            with self.subTest(name=name):
                self.assertEqual(current.channel(name), ())


def ref(name, sha=A, kind="commit"):
    return {"ref": "refs/tags/" + name, "node_id": "x", "url": "https://api.github.com/x",
            "object": {"sha": sha, "type": kind, "url": "https://api.github.com/y"}}


def answered(body, status=200, headers=None):
    asked = github.request("GET", tags.path(REPO))
    return github.Replay([{"request": {"via": "rest", "call": "%s %s" % (asked["method"], asked["path"]),
                                       "headers": {"accept": asked["accept"]}, "body": None},
                           "response": {"status": status, "headers": headers or {}, "body": body}}])


class Tags(unittest.TestCase):
    def test_a_move_reads_refs_and_nothing_at_any_tag(self):
        # One read, of the refs alone: no file is read at any tag, so a rollback runs nothing it rolls back (0006).
        self.assertEqual(tags.path(REPO), "/repos/combsmith/software-factory/git/matching-refs/tags/factory")
        read = tags.read(answered([ref("factory/v0.1.0"), ref(NEXT, B), ref("factory-old", C), ref("factory/v0.2.0", B)]),
                         REPO)
        self.assertEqual(read, {"factory/v0.1.0": A, NEXT: B, "factory/v0.2.0": B})
        tree = ast.parse((ROOT / "adapters" / "tags.py").read_text())
        imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        imported |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        self.assertEqual(imported, {"__future__", "re", "adapters.github", "release"})
        self.assertEqual(check_release.run(), [])

    def test_the_refs_github_answered_are_read_as_the_port_reads_them(self):
        # One read of this repo's factory/ tags, through the Maintainer's login, on 2026-10-26: none exist yet, so the
        # first cut has no Release to be newer than, and no rollback has a target.
        fixture = json.loads((ROOT / "release" / "fixtures" / "refs.read.json").read_text())
        self.assertEqual(tags.read(github.Replay(fixture["exchanges"]), REPO), {})
        self.assertEqual(check_release.fixture_problems(fixture, "refs.read.json"), [])
        for planted in ({"authorization": "token " + "x" * 30}, {"x-github-edge-region": "iad"}):
            with self.subTest(planted=planted):
                held = copy.deepcopy(fixture)
                held["exchanges"][0]["response"]["headers"].update(planted)
                self.assertTrue(check_release.fixture_problems(held, "refs.read.json"))
        held = copy.deepcopy(fixture)
        held["exchanges"][0]["response"]["body"] = [{"ref": "refs/tags/factory/v0.1.0", "note": "ghp_" + "x" * 36}]
        self.assertTrue(check_release.fixture_problems(held, "refs.read.json"))

    def test_each_page_github_links_is_read_and_only_this_lists(self):
        # GitHub may page the list, thirty to a page: each next page is read by its link, held to this list's own.
        def page(path, body, link=None):
            asked = github.request("GET", path)
            return {"request": {"via": "rest", "call": "GET %s" % asked["path"], "headers": {"accept": asked["accept"]},
                                "body": None},
                    "response": {"status": 200, "headers": {"Link": link} if link else {}, "body": body}}
        first = tags.path(REPO)
        nxt = "/repositories/1234/git/matching-refs/tags/factory?page=%d"
        link = lambda n, host="https://api.github.com": '<%s%s>; rel="next", <%s%s>; rel="last"' % (
            host, nxt % n, host, nxt % 3)
        # A link by the repo's id is held to the id GitHub gives for this repo, read once.
        repo_id = {"request": {"via": "rest", "call": "GET /repos/%s" % REPO, "headers": {"accept": github.JSON},
                               "body": None}, "response": {"status": 200, "headers": {}, "body": {"id": 1234}}}
        three = [page(first, [ref("factory/v0.1.0")], link(2)), repo_id,
                 page(nxt % 2, [ref("factory/v0.2.0", B)], link(3)), page(nxt % 3, [ref(NEXT, B)])]
        self.assertEqual(tags.read(github.Replay(three), REPO), {"factory/v0.1.0": A, "factory/v0.2.0": B, NEXT: B})
        named = [page(first, [ref("factory/v0.1.0")], '<https://api.github.com/repos/%s/git/matching-refs/tags/factory'
                                                      '?per_page=30&page=2>; rel="next"' % REPO.upper()),
                 page("/repos/%s/git/matching-refs/tags/factory?per_page=30&page=2" % REPO.upper(), [ref(NEXT, A)])]
        self.assertEqual(tags.read(github.Replay(named), REPO), {"factory/v0.1.0": A, NEXT: A})
        # Each refused next page is one GitHub would answer, so that reading it is what a test would see.
        heads = "/repositories/1234/git/matching-refs/heads/main?page=2"
        for why, link_, then in (("another host", link(2, "https://evil.example"), nxt % 2),
                                 ("another list", '<https://api.github.com%s>; rel="next"' % heads, heads),
                                 ("a page skipped", link(3), nxt % 3),
                                 ("the same page again", '<https://api.github.com%s>; rel="next"' % (nxt % 1), nxt % 1),
                                 ("a next with no link", 'rel="next"', nxt % 2),
                                 ("another repo by its name", '<https://api.github.com/repos/combsmith/other/git/'
                                  'matching-refs/tags/factory?page=2>; rel="next"',
                                  "/repos/combsmith/other/git/matching-refs/tags/factory?page=2")):
            with self.subTest(why=why):
                by_id = [repo_id] if then.startswith("/repositories/") else []
                answered_ = [page(first, [ref("factory/v0.1.0")], link_)] + by_id + [page(then, [ref(NEXT, A)])]
                self.assertIsNone(tags.read(github.Replay(answered_), REPO))
        # Another repo by its id is not this one, and nor is any id when this repo's own cannot be read.
        for answered_id in ({"id": 99}, {"message": "Not Found"}, {"id": 1234.0}, {"id": "1234"}):
            with self.subTest(id=answered_id):
                other = [page(first, [ref("factory/v0.1.0")], link(2)),
                         dict(repo_id, response=dict(repo_id["response"], body=answered_id)), page(nxt % 2, [ref(NEXT, A)])]
                self.assertIsNone(tags.read(github.Replay(other), REPO))
        # A name on two pages is no whole read, and nor is a list longer than MOST_PAGES pages.
        twice = [page(first, [ref("factory/v0.1.0")], link(2)), repo_id, page(nxt % 2, [ref("factory/v0.1.0", B)])]
        self.assertIsNone(tags.read(github.Replay(twice), REPO))
        most = tags.MOST_PAGES
        endless = [page(first, [], link(2)), repo_id] + [page(nxt % n, [], '<https://api.github.com%s>; rel="next"'
                                                          % (nxt % (n + 1))) for n in range(2, most + 1)] + \
            [page(nxt % (most + 1), [])]
        self.assertIsNone(tags.read(github.Replay(endless), REPO))
        self.assertEqual(tags.read(github.Replay(endless[:-1][:-1] + [page(nxt % most, [])]), REPO), {})

    def test_tags_are_read_whole_or_not_at_all(self):
        for body, status, headers in (
                ([ref("factory/v0.1.0", kind="tag")], 200, None),
                ([ref("factory/v0.1.0"), ref("factory/v0.1.0", B)], 200, None),
                ([ref("factory/v0.1.0", sha="A" * 40)], 200, None),
                ([ref("factory/v0.1.0")], 200, {"Link": '<https://api.github.com/x?page=2>; rel="next"'}),
                ([{"ref": "refs/tags/factory/v0.1.0"}], 200, None),
                (["refs/tags/factory/v0.1.0"], 200, None),
                ({"ref": "refs/tags/factory/v0.1.0", "object": {"sha": A, "type": "commit"}}, 200, None),
                ({"message": "Not Found"}, 404, None),
                ([], 500, None)):
            with self.subTest(body=body, status=status):
                self.assertIsNone(tags.read(answered(body, status, headers), REPO))
        self.assertEqual(tags.read(answered([]), REPO), {})
        self.assertIsNone(tags.read(github.Replay([]), REPO))
        self.assertIsNone(tags.read(None, REPO))
        for repo in ("combsmith", "combsmith/..", "combsmith/.", "combsmith/x/y", "../x", None):
            with self.subTest(repo=repo):
                asked = []
                self.assertIsNone(tags.read(type("Sent", (), {"send": lambda _, req: asked.append(req)})(), repo))
                self.assertEqual(asked, [], "a repo that is none, or climbs out, is never asked")


class Fixture(unittest.TestCase):
    """`release/fixtures/gate.v0-1-0.json`: each release.yml run's outcome and what can be read from outside it (#197's
    ruling 9′, as amended on 2026-11-03), read through the Maintainer's login."""
    PATH = ROOT / "release" / "fixtures" / "gate.v0-1-0.json"
    CUT = ROOT / "release" / "fixtures" / "cut.v0-1-0.json"
    NEXT_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-1.json"
    THIRD_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-2.json"
    FOURTH_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-3.json"
    FIFTH_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-4.json"
    SIXTH_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-5.json"
    SEVENTH_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-6.json"
    EIGHTH_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-7.json"
    NINTH_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-8.json"
    TENTH_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-9.json"
    ELEVENTH_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-10.json"
    TWELFTH_CUT = ROOT / "release" / "fixtures" / "cut.v0-1-11.json"
    ROLLBACK = ROOT / "release" / "fixtures" / "rollback.refused.json"
    FIRST_ROLLBACK = ROOT / "release" / "fixtures" / "rollback.v0-1-10.json"
    # The cuts a rollback and a move forward again followed, by the fixture of those two steps: each recorded a
    # Deployment of its own above the cut's.
    LATER = {ELEVENTH_CUT: FIRST_ROLLBACK}
    # The last cut that read next's whole list of Deployments: every cut after it reads a page (issue 792).
    WHOLE_LIST = TWELFTH_CUT
    # The cuts made with no fixture, by version: the Deployment `next` recorded for each and its commit, as GitHub lists
    # them. Each stands in the chain of earlier cuts in its place by version, with no rollback after it (issue 1496).
    UNRECORDED = {"factory/v0.1.14": (7943054321, "279271913ec4d542ea4eaf8bf3dcd55ce4ba959f"),
                  "factory/v0.1.15": (7946923532, "457a1e421ff0f6419591934731213e7e9d34f828"),
                  "factory/v0.1.16": (7948297339, "d53baceb7319c32272e387a3e3bd540383430a1f"),
                  "factory/v0.1.17": (7949916159, "a67841fb12f84ebb88e90f914de7bc9bfe624ef3"),
                  "factory/v0.1.18": (7954889451, "576cdbd53a674428e5cefe82c96685f9b9a04a5d")}
    EVENT = ROOT / "release" / "fixtures" / "event.slice-1.json"

    def item(self, fixture, name):
        found = [item for item in fixture["items"] if item["item"] == name]
        self.assertEqual(len(found), 1, name)
        return found[0]

    def answered(self, item, path, method="GET"):
        found = [e["response"] for e in item["exchanges"] if e["request"]["call"].split(" ")[:2] == [method, path]]
        self.assertEqual(len(found), 1, path)
        return found[0]

    def test_the_first_cut_was_refused_by_the_closed_gate_and_wrote_nothing(self):
        # Run 41201305939 dispatched the cut of factory/v0.1.0 on 2026-10-31, before any eval: the gate refused it,
        # and two days later neither the Release nor `next` existed, and `next` had no Deployment.
        fixture = json.loads(self.PATH.read_text())
        self.assertEqual(check_release.fixture_problems(fixture, "gate.v0-1-0.json"), [])
        first = self.item(fixture, "cut_refused_by_the_closed_gate")
        self.assertEqual((first["asked"]["command"], first["asked"]["version"]), ("cut", fixture["version"]))
        self.assertEqual(first["printed"], {"writes": [], "deployments": [], "refused": cut.EVAL_GATE_CLOSED})
        self.assertEqual(first["conclusion"], "failure")
        for tag in (fixture["version"], NEXT):
            with self.subTest(tag=tag):
                self.assertEqual(self.answered(first, "/repos/%s/git/ref/tags/%s" % (REPO, tag))["status"], 404)
        deployed = self.answered(first, "/repos/%s/deployments?environment=factory-next" % REPO)
        self.assertEqual((deployed["status"], deployed["body"]), (200, []))

    def test_the_first_cut_moved_next_and_its_release_is_neither_moved_nor_cut_again(self):
        # Run 42348605675 cut factory/v0.1.0 at the commit its eval passed, moved `next` to it and recorded one Deployment
        # of `next`; run 42348650504 asked the same cut again, was refused, and wrote nothing. The Maintainer's admin
        # PATCH, forcing factory/v0.1.0 to an older commit, was refused, and the tag read after it still names the cut.
        # The tag ruleset keeps every Release tag from being updated or deleted, by anyone (records 0071 and 0120).
        fixture = json.loads(self.CUT.read_text())
        self.assertEqual(check_release.fixture_problems(fixture, "cut.v0-1-0.json"), [])
        made = self.item(fixture, "cut_and_move_of_next")
        commit, channel = made["asked"]["cut_commit"], NEXT
        self.assertEqual((made["conclusion"], made["printed"]["writes"]),
                         ("success", [["create", fixture["version"], commit], ["move", channel, commit]]))
        for tag in (fixture["version"], channel):
            with self.subTest(tag=tag):
                ref = self.answered(made, "/repos/%s/git/ref/tags/%s" % (REPO, tag))
                self.assertEqual((ref["status"], ref["body"]["object"]["sha"]), (200, commit))
        # Each read is GitHub's answer, 200 (the Claude read of the follow-on to #627).
        body = lambda item, path: (lambda answer: self.assertEqual(answer["status"], 200, path) or answer["body"])(
            self.answered(item, path))
        deployed = body(made, "/repos/%s/deployments?environment=factory-next" % REPO)
        self.assertEqual([(d["id"], d["sha"], d["description"]) for d in deployed],
                         [(made["printed"]["deployments"][0], commit, fixture["version"])])
        statuses = body(made, "/repos/%s/deployments/%d/statuses" % (REPO, deployed[0]["id"]))
        self.assertEqual([s["state"] for s in statuses], ["success"])
        again = self.item(fixture, "refused_move_of_the_release")
        self.assertEqual((again["conclusion"], again["printed"]),
                         ("failure", {"writes": [], "deployments": [], "refused": cut.ALREADY_RELEASED}))
        self.assertEqual(len(body(again, "/repos/%s/deployments?environment=factory-next" % REPO)), 1)
        calls = [e["request"]["call"].split(" ")[:2] for e in again["exchanges"]]
        forcing = again["exchanges"][calls.index(["PATCH", "/repos/%s/git/refs/tags/%s" % (REPO, fixture["version"])])]
        asked, forced = forcing["request"]["body"], forcing["response"]
        self.assertTrue(asked["force"] is True and asked["sha"] != commit, asked)
        self.assertEqual((forced["status"], forced["body"]["message"].split("\n")[0]),
                         (422, "Repository rule violations found"))
        # Made by the Maintainer, whose admin role the ruleset gives no bypass, and refused as a protected ref.
        maintainer = json.loads((ROOT / "config" / "hooks.json").read_text())["maintainer"]["login"]
        self.assertEqual(forcing["request"]["as"], {"kind": "person", "name": maintainer})
        self.assertIn("the admin role", forcing["request"]["call"])
        self.assertIn("Cannot update this protected ref.", forced["body"]["message"].split("\n"))
        # The exchanges are kept in the order they were made: the reads after the PATCH were made after it.
        made_at = [email.utils.parsedate_to_datetime(e["response"]["headers"]["date"]) for e in again["exchanges"]]
        self.assertEqual(made_at, sorted(made_at))
        read = "/repos/%s/git/ref/tags/%s" % (REPO, fixture["version"])
        self.assertLess(again["exchanges"].index(forcing), calls.index(["GET", read]))
        self.assertEqual(body(again, read)["object"]["sha"], commit)
        rules = body(again, "/repos/%s/rulesets/25996980" % REPO)
        self.assertEqual((rules["target"], rules["enforcement"], rules["bypass_actors"]), ("tag", "active", []))
        # The rules the repo holds this ruleset to, force-pushes among them (tools/check_rulesets.py).
        self.assertLessEqual(check_rulesets.TAG_RULESETS["factory releases are immutable"], {rule["type"] for rule in rules["rules"]})
        self.assertIn("refs/tags/factory/v*.*.*", rules["conditions"]["ref_name"]["include"])
        self.assertEqual(rules["conditions"]["ref_name"]["exclude"], [])

    def deployments_after(self, path) -> list:
        """The Deployments recorded after the cut `path` holds by steps that were no cut, newest first, as the fixture
        of those steps lists them: a move forward's, of the cut's Release again, above the rollback's before it. An
        empty list for a cut no such step followed."""
        later = {p.name: steps for p, steps in self.LATER.items()}
        if path.name not in later:
            return []
        steps, cut_ = json.loads(later[path.name].read_text()), json.loads(path.read_text())
        back, on = self.item(steps, "rollback"), self.item(steps, "move_forward_again")
        answer = self.answered(on, "/repos/%s/deployments?environment=factory-next&per_page=4" % REPO)
        self.assertEqual(answer["status"], 200)
        since = [(d["id"], d["sha"], d["description"]) for d in answer["body"][:2]]
        self.assertEqual([ident for ident, _, _ in since], on["printed"]["deployments"] + back["printed"]["deployments"])
        self.assertEqual((steps["version"], since[0][1]),
                         (cut_["version"], self.item(cut_, "cut_and_move_of_next")["asked"]["cut_commit"]))
        return since

    DEPLOYMENTS = "/repos/%s/deployments?environment=factory-next" % REPO

    def deployments_read(self, item) -> tuple:
        """`(the Deployments of next as `item` read them, newest first, and the page's length)`: a page of `per_page`, at
        most 9, as a cut's fixture asks from issue 792 on, or the whole list, as the cuts before it read it, of no length. One read,
        answered 200."""
        paged = re.compile(re.escape(self.DEPLOYMENTS) + r"(?:&per_page=([1-9]))?")
        found = [(e, paged.fullmatch(e["request"]["call"].split(" ")[1])) for e in item["exchanges"]
                 if e["request"]["call"].split(" ")[1].startswith(self.DEPLOYMENTS)]
        self.assertEqual(len(found), 1, "one read of next's Deployments")
        (exchange, matched), = found
        self.assertTrue(matched, "the whole list, or its first page, and nothing else is asked")
        answer, size = exchange["response"], matched.group(1)
        self.assertEqual(answer["status"], 200)
        if size is None:
            return answer["body"], None
        self.assertLessEqual(len(answer["body"]), int(size))
        return answer["body"], int(size)

    LINK_REMOVED = check_release.LINK_REMOVED

    def a_page_of_deployments_keeps_no_link(self, fixture):
        """A read of a page of next's Deployments in `fixture` keeps no `Link` header, and the fixture's `removed` says
        it was taken out (issue 863): the read's own call, `per_page` and no `page`, is what says the page is the first,
        so every fixture says the same of GitHub's answer. A fixture that read the whole list had none to take out."""
        pages = [e for item in fixture["items"] for e in item["exchanges"]
                 if e["request"]["call"].split(" ")[1].startswith(self.DEPLOYMENTS + "&per_page=")]
        for e in pages:
            self.assertNotIn("link", {name.lower() for name in e["response"]["headers"]}, e["request"]["call"])
        if pages:
            self.assertEqual(len([said for said in fixture["removed"] if self.LINK_REMOVED in said]), 1,
                             "removed says the page's link header was taken out")

    def eval_run(self, item) -> int:
        """The eval job's run `item` read, by its workflow file: one, the run the cut passed the gate on."""
        ran = [e["response"]["body"]["id"] for e in item["exchanges"]
               if re.fullmatch(r"GET /repos/%s/actions/runs/[0-9]+" % re.escape(REPO), " ".join(e["request"]["call"].split(" ")[:2]))
               and e["response"]["body"].get("path") == ".github/workflows/eval.yml"]
        self.assertEqual(len(ran), 1, "one eval run read")
        return ran[0]

    def a_later_cut_moved_next_on(self, path, eval_run, earlier):
        """The cut `path` records, at the commit eval run `eval_run` had passed, the eval job's one
        run on that commit, ended before the cut; `next` moved to it with a Deployment of its own, the newest, before
        those of `earlier`, the cuts before it, newest first, and of the cuts `UNRECORDED` names below it; the Release
        before it stayed where its cut left it, and the Deployment `next` moved off went inactive. Where a rollback and a move forward again followed a cut, their
        two Deployments stand above that cut's (`deployments_after`): a cut read after its own reads its Deployment
        inactive above its success, `next` having moved off it since."""
        fixture, before = json.loads(path.read_text()), [json.loads(p.read_text()) for p in earlier]
        self.assertEqual(check_release.fixture_problems(fixture, path.name), [])
        self.a_page_of_deployments_keeps_no_link(fixture)
        made = self.item(fixture, "cut_and_move_of_next")
        commit, channel = made["printed"]["writes"][0][2], NEXT
        self.assertEqual((made["conclusion"], made["printed"]["writes"]),
                         ("success", [["create", fixture["version"], commit], ["move", channel, commit]]))
        body = lambda path: (lambda answer: self.assertEqual(answer["status"], 200, path) or answer["body"])(
            self.answered(made, path))
        run, ran = body("/repos/%s/actions/runs/%d" % (REPO, made["run"])), body("/repos/%s/actions/runs/%d" % (REPO, eval_run))
        self.assertEqual((ran["id"], ran["path"], ran["conclusion"], ran["head_sha"]),
                         (eval_run, ".github/workflows/eval.yml", "success", commit))
        # A schedule's cut names no version and is of the commit the scheduled eval judged, whatever main's head was by
        # then (issue 2657); a dispatched one names its version and is of its own run's commit.
        timed = run["event"] == "schedule"
        self.assertEqual((made["asked"]["command"], made["asked"]["version"]), ("cut", "" if timed else fixture["version"]))
        self.assertIn(ran["event"], ("schedule",) if timed else ("workflow_dispatch", "schedule"))
        listed = body("/repos/%s/actions/workflows/%d/runs?head_sha=%s" % (REPO, ran["workflow_id"], commit))
        self.assertEqual((listed["total_count"], [r["id"] for r in listed["workflow_runs"]]), (1, [ran["id"]]))
        self.assertLess(ran["updated_at"], run["created_at"], "the eval had ended before the cut was asked")
        # The cut's own run: a dispatch or the schedule's, on main, at the commit its step was given.
        self.assertIn(run["event"], ("workflow_dispatch", "schedule"))
        self.assertEqual((run["head_branch"], run["head_sha"]), ("main", made["asked"]["cut_commit"]))
        self.assertTrue(timed or run["head_sha"] == commit, "a dispatched cut is of its run's commit")
        # It had ended, so its `updated_at` is when it did, and it ran once, so its `created_at` is when that run began
        # (issue 863).
        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["run_attempt"], 1)
        for tag in (fixture["version"], channel):
            with self.subTest(tag=tag):
                self.assertEqual(body("/repos/%s/git/ref/tags/%s" % (REPO, tag))["object"]["sha"], commit)
        # The cuts before it, newest first: each fixture's, with the Deployments recorded after it, and each cut named
        # in `UNRECORDED` below this one's version, in its place (issue 1496).
        chain = [(current.version(f["version"]), self.deployments_after(p) + [
                     (c["printed"]["deployments"][0], c["printed"]["writes"][0][2], f["version"])])
                 for p, f in zip(earlier, before) for c in [self.item(f, "cut_and_move_of_next")]]
        chain += [(current.version(version), [(ident, sha, version)]) for version, (ident, sha) in self.UNRECORDED.items()
                  if current.version(version) < current.version(fixture["version"])]
        chain.sort(key=lambda link: link[0], reverse=True)
        previous = chain[0][1][-1]
        self.assertEqual(body("/repos/%s/git/ref/tags/%s" % (REPO, previous[2]))["object"]["sha"], previous[1])
        deployed, size = self.deployments_read(made)
        since, own = self.deployments_after(path), made["printed"]["deployments"][0]
        below = [entry for _, entries in chain for entry in entries]
        expected = since + [(own, commit, fixture["version"])] + below
        if size is not None:
            # A page holds what stands above the cut's own Deployment, that Deployment and the one `next` moved off, in
            # their order, newest first: the first of the list the cuts before it build (issue 792).
            self.assertGreaterEqual(size, len(since) + 2)
            expected = expected[:size]
        self.assertEqual([(d["id"], d["sha"], d["description"]) for d in deployed], expected)
        statuses = body("/repos/%s/deployments/%d/statuses" % (REPO, own))
        self.assertEqual([s["state"] for s in statuses], ["inactive", "success"] if since else ["success"])
        self.assertEqual({s["environment"] for s in statuses}, {"factory-next"}, "the cut's own Deployment's statuses")
        # The cut's own Deployment was made inside the run that printed it, and succeeded there, no earlier than it was made.
        mine, = [d["created_at"] for d in deployed if d["id"] == own]
        self.assertTrue(run["created_at"] <= mine <= statuses[-1]["created_at"] <= run["updated_at"],
                        (mine, statuses[-1]["created_at"]))
        # GitHub marks the Deployment `next` moved off, the newest below the cut's own, inactive, newest first, beside
        # the success it kept, and no earlier than the cut's own was made.
        statuses = body("/repos/%s/deployments/%d/statuses" % (REPO, below[0][0]))
        self.assertEqual([s["state"] for s in statuses], ["inactive", "success"])
        self.assertGreaterEqual(statuses[0]["created_at"], mine)
        # Its statuses are of next's environment too, and the success it kept is no later than the inactive above it:
        # the times say the order the states do (issue 863).
        self.assertEqual({s["environment"] for s in statuses}, {"factory-next"}, "the Deployment next moved off")
        self.assertLessEqual(statuses[1]["created_at"], statuses[0]["created_at"])
        # What else the reads say of the cut (the readers of factory/v0.1.12's fixture). The run's one job, and its step
        # of the move, succeeded at the run's commit. The eval had completed, on main, and its workflow's list says of it
        # what its own read says. Each tag is read as itself, and names a commit. Each Deployment is of next's
        # environment, at the commit it names. And each read was made after the run had ended, the item's own time
        # among them, so what it shows is what the run left: the Deployment `next` moved off inactive by then.
        jobs = body("/repos/%s/actions/runs/%d/jobs" % (REPO, made["run"]))
        job, = jobs["jobs"]
        moved, = [step for step in job["steps"] if step.get("name") == "Run python3 -m release.move"]
        self.assertEqual((jobs["total_count"], job["run_id"], job["status"], job["conclusion"], job["head_sha"]),
                         (1, made["run"], "completed", "success", run["head_sha"]))
        self.assertEqual((moved["status"], moved["conclusion"]), ("completed", "success"))
        self.assertEqual((ran["status"], ran["head_branch"]), ("completed", "main"))
        self.assertEqual(listed["workflow_runs"], [ran])
        for tag in (fixture["version"], channel, previous[2]):
            read = body("/repos/%s/git/ref/tags/%s" % (REPO, tag))
            self.assertEqual((read["ref"], read["object"]["type"]), ("refs/tags/" + tag, "commit"), tag)
        self.assertEqual({(d["environment"], d["task"], d["ref"] == d["sha"]) for d in deployed},
                         {("factory-next", "deploy", True)})
        at = lambda said: datetime.datetime.strptime(said, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        dated = lambda answer: email.utils.parsedate_to_datetime(answer["headers"]["date"])
        for e in made["exchanges"]:
            # Later by a whole second: a read in the second the run ended cannot be told from one before it ended.
            self.assertGreater(dated(e["response"]), at(run["updated_at"]), e["request"]["call"])
        self.assertLess(run["updated_at"], made["read_at"])
        # No read lists a status made after it: the bound is that read's own time, whenever the reads began.
        self.assertLessEqual(at(statuses[0]["created_at"]),
                             dated(self.answered(made, "/repos/%s/deployments/%d/statuses" % (REPO, below[0][0]))))

    def cuts(self, folder=None) -> list:
        """Every cut's fixture in `folder`, release/fixtures/ by default, in version order, the first refused by nothing:
        so a cut adds no line here (issue 792)."""
        found = sorted((folder or self.CUT.parent).glob("cut.v*.json"),
                       key=lambda p: current.version(json.loads(p.read_text())["version"]))
        self.assertEqual(found[0].name, self.CUT.name)
        named = [p.name for p in found if json.loads(p.read_text())["version"] in self.UNRECORDED]
        self.assertEqual(named, [], "a cut named as made with no fixture has none")
        return found

    def each_cut_moved_next_on(self, folder=None, apart=True, whole=None):
        """Each cut after the first in `folder`, each above the cuts before it, newest first, at the eval run its fixture
        reads, and each after `whole`, `WHOLE_LIST` by default, reading a page of next's Deployments; each a subtest of
        its own, `apart`, or the first that fails stops the rest."""
        cuts = self.cuts(folder)
        names, whole = [p.name for p in cuts], whole or self.WHOLE_LIST
        self.assertIn(whole.name, names, "the last cut that read the whole list is read too")
        last = names.index(whole.name)
        for i, path in enumerate(cuts[1:], 1):
            made = self.item(json.loads(path.read_text()), "cut_and_move_of_next")
            with self.subTest(cut=path.name) if apart else contextlib.nullcontext():
                if i > last:
                    self.assertIsNotNone(self.deployments_read(made)[1], "a cut after %s reads a page" % cuts[last].name)
                self.a_later_cut_moved_next_on(path, self.eval_run(made), list(reversed(cuts[:i])))

    def paged(self, size, order=lambda page: page, more=""):
        """factory/v0.1.10's fixture, its read of next's Deployments asked again as a page of `size`, `more` after it,
        the page answered in `order`: the path of the copy, in a folder of its own."""
        fixture = copy.deepcopy(json.loads(self.ELEVENTH_CUT.read_text()))
        for e in self.item(fixture, "cut_and_move_of_next")["exchanges"]:
            if e["request"]["call"].split(" ")[1] == self.DEPLOYMENTS:
                e["request"]["call"] = e["request"]["call"].replace(self.DEPLOYMENTS, self.DEPLOYMENTS + "&per_page=%d" % size + more)
                e["response"]["body"] = order(e["response"]["body"][:size])
        fixture["removed"] = fixture["removed"] + ["items[*].exchanges[*].response.headers: %s" % self.LINK_REMOVED]
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = pathlib.Path(folder.name) / self.ELEVENTH_CUT.name
        path.write_text(json.dumps(fixture))
        return path

    def test_the_next_cut_moved_next_on(self):
        # Each cut after the first, read from release/fixtures/ in version order, each at the commit the eval run its
        # fixture reads had passed, each above the cuts before it, newest first. The first, factory/v0.1.1, was cut by run
        # 42697380276 on 2026-11-09 at the commit eval run 42694638100 had passed; factory/v0.1.10's fixture was read after
        # the first rollback and the move forward again, whose two Deployments stand above the cut's; factory/v0.1.11, cut
        # by run 43348353598 on 2026-11-13 at the commit eval run 43346447730 had passed, was the first cut after that
        # rollback: the two Deployments stand below its own, and the one `next` moved off is the move forward's.
        cuts = self.cuts()
        self.assertEqual(cuts[1:12], [self.NEXT_CUT, self.THIRD_CUT, self.FOURTH_CUT, self.FIFTH_CUT, self.SIXTH_CUT,
                                      self.SEVENTH_CUT, self.EIGHTH_CUT, self.NINTH_CUT, self.TENTH_CUT, self.ELEVENTH_CUT,
                                      self.TWELFTH_CUT])
        self.assertEqual(self.eval_run(self.item(json.loads(self.NEXT_CUT.read_text()), "cut_and_move_of_next")), 42694638100)
        self.each_cut_moved_next_on()

    def test_a_cut_the_schedule_made_is_held_at_the_commit_its_eval_judged(self):  # issue 2657
        # No scheduled cut is recorded yet: factory/v0.1.35's fixture, told as one whose run was of a later commit.
        newest = ROOT / "release" / "fixtures" / "cut.v0-1-35.json"
        earlier = list(reversed(self.cuts()[:self.cuts().index(newest)]))

        def told(cut_event="schedule", eval_event="schedule", version="", head=A, given=A):
            fixture = json.loads(newest.read_text())
            made = self.item(fixture, "cut_and_move_of_next")
            commit = made["asked"]["cut_commit"]
            for e in made["exchanges"]:
                body = e["response"]["body"]
                if isinstance(body, str):
                    e["response"]["body"] = body.replace("VERSION: " + fixture["version"], "VERSION: " + version) \
                        .replace("CUT_COMMIT: " + commit, "CUT_COMMIT: " + given)
                    continue
                for read in [body] + body.get("workflow_runs", []) + body.get("jobs", []) if isinstance(body, dict) else []:
                    if read.get("path") == ".github/workflows/eval.yml":
                        read["event"] = eval_event
                    elif read.get("path") == ".github/workflows/release.yml":
                        read.update(event=cut_event, head_sha=head)
                    elif "run_id" in read:
                        read["head_sha"] = head
            made["asked"].update(version=version, cut_commit=given)
            folder = tempfile.TemporaryDirectory()
            self.addCleanup(folder.cleanup)
            path = pathlib.Path(folder.name) / newest.name
            path.write_text(json.dumps(fixture))
            return path

        version = json.loads(newest.read_text())["version"]
        commit = self.item(json.loads(newest.read_text()), "cut_and_move_of_next")["asked"]["cut_commit"]
        eval_run = self.eval_run(self.item(json.loads(newest.read_text()), "cut_and_move_of_next"))
        for held in (told(), told(head=commit, given=commit),
                     told(cut_event="workflow_dispatch", version=version, head=commit, given=commit)):
            self.a_later_cut_moved_next_on(held, eval_run, earlier)
        for why, wrong, said in (
                ("a dispatched eval", told(eval_event="workflow_dispatch"), "'workflow_dispatch' not found in"),
                ("a version named", told(version=version), "'%s'" % version),
                ("a step given another commit", told(given=B), B),
                ("a dispatch of another commit", told(cut_event="workflow_dispatch", version=version), "its run's commit")):
            with self.subTest(why=why), self.assertRaisesRegex(AssertionError, said):
                self.a_later_cut_moved_next_on(wrong, eval_run, earlier)

    def test_a_cut_made_with_no_fixture_is_named_and_none_named_has_one(self):  # issue 1496
        # factory/v0.1.14 to factory/v0.1.18 were cut with no fixture, so factory/v0.1.19's reads v0.1.18 as the Release
        # before it, and its page lists v0.1.18, v0.1.17 and v0.1.16 below its own Deployment. Held with the five named;
        # refused with one of them left out, or named at another Deployment; and a fixture of a named cut is refused.
        newest = ROOT / "release" / "fixtures" / "cut.v0-1-19.json"
        made = self.item(json.loads(newest.read_text()), "cut_and_move_of_next")
        earlier = list(reversed(self.cuts()[:self.cuts().index(newest)]))
        self.a_later_cut_moved_next_on(newest, self.eval_run(made), earlier)
        named = dict(self.UNRECORDED)
        swapped = dict(named, **{"factory/v0.1.16": (named["factory/v0.1.17"][0], named["factory/v0.1.16"][1])})
        for why, unrecorded in (("none named", {}),
                                ("the Release before it left out", {v: d for v, d in named.items() if v != "factory/v0.1.18"}),
                                ("one below it left out", {v: d for v, d in named.items() if v != "factory/v0.1.17"}),
                                ("one at another Deployment", swapped)):
            self.UNRECORDED = unrecorded
            with self.subTest(why=why), self.assertRaises(AssertionError):
                self.a_later_cut_moved_next_on(newest, self.eval_run(made), earlier)
        self.UNRECORDED = named
        # The page reaches only the newest three of the five. Each is held to its place all the same: the fixtures and
        # the cuts named fill every version from the first cut to the last, and their Deployments rise with them. One
        # left out, or named at a Deployment out of order or at no commit, is refused.
        def in_place(unrecorded):
            own = {json.loads(p.read_text())["version"]: self.item(json.loads(p.read_text()), "cut_and_move_of_next")
                   ["printed"]["deployments"][0] for p in self.cuts()}
            own.update({version: ident for version, (ident, sha) in unrecorded.items()})
            ordered = sorted(own, key=current.version)
            self.assertEqual([current.version(v) for v in ordered], [(0, 1, patch) for patch in range(len(ordered))])
            self.assertEqual([own[v] for v in ordered], sorted(set(own.values())), "Deployments rise with the versions")
            self.assertTrue(all(re.fullmatch("[0-9a-f]{40}", sha) for _, sha in unrecorded.values()))
        in_place(named)
        for why, unrecorded in (("one below the page left out", {v: d for v, d in named.items() if v != "factory/v0.1.15"}),
                                ("one at a Deployment out of order", dict(named, **{"factory/v0.1.14": (1, named["factory/v0.1.14"][1])})),
                                ("one at no commit", dict(named, **{"factory/v0.1.14": (named["factory/v0.1.14"][0], "")}))):
            with self.subTest(why=why), self.assertRaises(AssertionError):
                in_place(unrecorded)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for path in self.cuts():
            (pathlib.Path(folder.name) / path.name).write_text(path.read_text())
        fixture = json.loads(newest.read_text())
        fixture["version"] = "factory/v0.1.18"
        (pathlib.Path(folder.name) / "cut.v0-1-18.json").write_text(json.dumps(fixture))
        with self.assertRaisesRegex(AssertionError, "a cut named as made with no fixture has none"):
            self.cuts(pathlib.Path(folder.name))

    def test_a_recorded_cut_above_the_cuts_named_is_held_in_its_place(self):  # issue 1523
        # factory/v0.1.20 is the first cut whose Release before it, v0.1.19, has a fixture while the cuts below that
        # are named with none: its page lists v0.1.19's Deployment, then v0.1.18's and v0.1.17's. Held so; refused with
        # either named cut left out, with one named at another Deployment, or with v0.1.19's fixture left out.
        newest = ROOT / "release" / "fixtures" / "cut.v0-1-20.json"
        made = self.item(json.loads(newest.read_text()), "cut_and_move_of_next")
        earlier = list(reversed(self.cuts()[:self.cuts().index(newest)]))
        self.assertEqual(earlier[0].name, "cut.v0-1-19.json")
        self.a_later_cut_moved_next_on(newest, self.eval_run(made), earlier)
        named = dict(self.UNRECORDED)
        moved = dict(named, **{"factory/v0.1.17": (named["factory/v0.1.17"][0] + 1, named["factory/v0.1.17"][1])})
        for why, unrecorded, before in (
                ("v0.1.18 left out", {v: d for v, d in named.items() if v != "factory/v0.1.18"}, earlier),
                ("v0.1.17 left out", {v: d for v, d in named.items() if v != "factory/v0.1.17"}, earlier),
                ("one at another Deployment", moved, earlier),
                ("the recorded Release before it left out", named, earlier[1:])):
            self.UNRECORDED = unrecorded
            with self.subTest(why=why), self.assertRaises(AssertionError):
                self.a_later_cut_moved_next_on(newest, self.eval_run(made), before)
        self.UNRECORDED = named

    def test_a_cut_added_later_is_held_as_every_cut_is(self):  # issue 792
        # A cut's fixture added under release/fixtures/ is read with the rest, in its place by version, and held: here a
        # cut after the last, v0.1.10's fixture under the next version, fails, where every cut before it passes. Asked of
        # the whole list it is refused for that, after factory/v0.1.11, the last that read the whole list; asked of a
        # page it passes the page rule and is refused by the checks every cut is held to, here the version its cut asked.
        found = self.cuts()
        major, minor, patch = current.version(json.loads(found[-1].read_text())["version"])
        name = "cut.v%d-%d-%d.json" % (major, minor, patch + 1)
        page_rule = "a cut after %s reads a page" % self.WHOLE_LIST.name
        for page, refused in ((None, re.escape(page_rule)), (4, "^(?!.*%s)" % re.escape(page_rule))):
            folder = tempfile.TemporaryDirectory()
            self.addCleanup(folder.cleanup)
            for path in found:
                (pathlib.Path(folder.name) / path.name).write_text(path.read_text())
            self.each_cut_moved_next_on(pathlib.Path(folder.name), apart=False)
            later = json.loads((self.paged(page) if page else self.ELEVENTH_CUT).read_text())
            later["version"] = "factory/v%d.%d.%d" % (major, minor, patch + 1)
            (pathlib.Path(folder.name) / name).write_text(json.dumps(later))
            self.assertEqual(self.cuts(pathlib.Path(folder.name))[-1].name, name)
            with self.subTest(page=page), self.assertRaisesRegex(AssertionError, re.compile(refused, re.S)):
                self.each_cut_moved_next_on(pathlib.Path(folder.name), apart=False)

    def test_a_cut_after_the_last_that_read_the_whole_list_reads_a_page(self):  # issue 792
        # Every cut after factory/v0.1.11, the last that read next's whole list of Deployments, reads a page, so no cut's
        # pull request grows with the list. Shown with factory/v0.1.10 as the last: factory/v0.1.11, the cut right after
        # it, read the whole list and is refused; and with factory/v0.1.9 as the last, factory/v0.1.10 asked again as a
        # page of four, the last cut, is held.
        with self.assertRaisesRegex(AssertionError, "a cut after %s reads a page" % self.ELEVENTH_CUT.name):
            self.each_cut_moved_next_on(apart=False, whole=self.ELEVENTH_CUT)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for path in self.cuts()[:self.cuts().index(self.ELEVENTH_CUT)]:
            (pathlib.Path(folder.name) / path.name).write_text(path.read_text())
        (pathlib.Path(folder.name) / self.ELEVENTH_CUT.name).write_text(self.paged(4).read_text())
        self.each_cut_moved_next_on(pathlib.Path(folder.name), apart=False, whole=self.TENTH_CUT)

    def test_a_cut_that_reads_a_page_of_next_s_deployments_is_held_to_its_order(self):  # issue 792
        # A cut's fixture reads a page of next's Deployments, so its pull request is the same size however many there
        # are: the page holds what stands above the cut's own Deployment, that Deployment and the one `next` moved off,
        # in their order. A page too short for them, or in another order, is refused. Shown on factory/v0.1.10's
        # fixture, asked again as a page of four.
        earlier = list(reversed(self.cuts()[:self.cuts().index(self.ELEVENTH_CUT)]))
        eval_run = self.eval_run(self.item(json.loads(self.ELEVENTH_CUT.read_text()), "cut_and_move_of_next"))
        self.a_later_cut_moved_next_on(self.paged(4), eval_run, earlier)
        # A later page is not the first, whatever it holds (Astra), and a page of 10 or more grows with the list.
        for wrong in (self.paged(3), self.paged(4, lambda page: page[1:2] + page[:1] + page[2:]),
                      self.paged(4, lambda page: page[:3]), self.paged(4, more="&page=2"), self.paged(10)):
            with self.subTest(wrong=wrong), self.assertRaises(AssertionError):
                self.a_later_cut_moved_next_on(wrong, eval_run, earlier)

    def test_no_read_of_the_deployments_list_keeps_a_link_header_however_it_is_written(self):  # issue 899
        # The check reads a read of the list of Deployments however its call is written, and a Link header kept on one
        # is refused in any fixture of a Release's runs; where the read is of a page, `removed` says once it went.
        link = '<https://api.github.com/repositories/1/deployments?page=2>; rel="next"'
        paged = json.loads(self.FIRST_ROLLBACK.read_text())
        page, = [e for item in paged["items"] for e in item["exchanges"] if self.DEPLOYMENTS + "&per_page=" in e["request"]["call"]]
        path = "/repos/%s/deployments" % REPO
        for call in ("GET %s?per_page=4&environment=factory-next" % path, "GET %s?environment=factory-next&per_page=4&page=2" % path,
                     "GET %s?environment=factory-stable&per_page=100" % path, "GET https://api.github.com%s?per_page=4" % path,
                     "gh api --include %s?per_page=4" % path.lstrip("/"), "GET %s/?per_page=4" % path, "GET\t%s?per_page=4" % path,
                     "GET %s?environment=factory-next" % path, "GET %s" % path, "gh api --include '%s'" % path.lstrip("/")):
            kept = copy.deepcopy(paged)
            kept_page, = [e for item in kept["items"] for e in item["exchanges"] if e["request"]["call"] == page["request"]["call"]]
            kept_page["request"]["call"], kept_page["response"]["headers"]["link"] = call, link
            self.assertTrue(any("keeps the Link header of a read of Deployments" in p
                                for p in check_release.fixture_problems(kept, "rollback.json")), call)
        # A fixture of another schema is held the same way, and a page's `removed` must say it once.
        loose = {"exchanges": [{"request": {"call": "GET %s?per_page=4" % path, "headers": {}},
                                "response": {"status": 200, "headers": {"link": link}, "body": []}}], "removed": []}
        found = check_release.fixture_problems(loose, "refs.json")
        self.assertTrue(any("keeps the Link header" in p for p in found) and any("removed says 0 times" in p for p in found), found)
        later = copy.deepcopy(loose)
        later["exchanges"][0]["request"]["call"], later["exchanges"][0]["response"]["headers"] = "GET %s?page=2" % path, {}
        self.assertEqual([p for p in check_release.fixture_problems(later, "refs.json") if "removed says 0 times" in p],
                         ["refs.json: reads a page of Deployments, and removed says 0 times that the link header of the read of "
                          "a Channel's Deployments was taken out, not once"])
        # A page asked as a field gh api sends in the query is a page too (Astra's read).
        field = copy.deepcopy(later)
        for call in ("gh api --include --method GET %s -F page=2" % path.lstrip("/"),
                     "gh api --include -F per_page=4 --method GET %s" % path.lstrip("/")):
            field["exchanges"][0]["request"]["call"] = call
            self.assertTrue(any("removed says 0 times" in p for p in check_release.fixture_problems(field, "refs.json")), call)
        # Of whichever Channel's Deployments the page was, `removed` says it of that Channel.
        stable = copy.deepcopy(later)
        stable["exchanges"][0]["request"]["call"] = "GET %s?environment=factory-stable&per_page=4" % path
        stable["removed"] = ["exchanges[0].response.headers: the link header of the read of stable's Deployments"]
        self.assertEqual(check_release.fixture_problems(stable, "refs.json"), [])
        # And of that Channel alone: next's said of a page of stable's is not said (cubic's read).
        stable["removed"] = ["exchanges[0].response.headers: the link header of the read of next's Deployments"]
        self.assertTrue(any("removed says 0 times that the link header of the read of stable's" in p
                            for p in check_release.fixture_problems(stable, "refs.json")))
        # A repo's name in any case is the repo; and a write to the list is no read of it (cubic's reads).
        upper = copy.deepcopy(loose)
        upper["exchanges"][0]["request"]["call"] = "GET /repos/Combsmith/Software-Factory/deployments?per_page=4"
        self.assertTrue(any("keeps the Link header" in p for p in check_release.fixture_problems(upper, "refs.json")))
        for write in ("POST %s" % path, "gh api --method POST %s" % path.lstrip("/"), "gh api -X PATCH %s?page=2" % path.lstrip("/")):
            posted = copy.deepcopy(loose)
            posted["exchanges"][0]["request"]["call"] = write
            self.assertEqual(check_release.fixture_problems(posted, "refs.json"), [], write)
        # A `removed` or a response of another type is said, never a crash (Carbon's read).
        for odd in ({"removed": 1}, {"removed": {"x": 1}}):
            broken = dict(copy.deepcopy(later), **odd)
            self.assertTrue(check_release.fixture_problems(broken, "refs.json"))
        for side in ("request", "response"):
            odd_part = copy.deepcopy(later)
            odd_part["exchanges"][0][side] = ["not", "a", side]
            self.assertIsInstance(check_release.fixture_problems(odd_part, "refs.json"), list, side)
        # A read of the whole list needs no word in `removed`; one of a Deployment, or of its statuses, is no read of it.
        whole = copy.deepcopy(loose)
        whole["exchanges"][0]["request"]["call"], whole["exchanges"][0]["response"]["headers"] = "GET %s?environment=x" % path, {}
        self.assertEqual(check_release.fixture_problems(whole, "refs.json"), [])
        for one in ("GET %s/123" % path, "GET %s/123/statuses?per_page=4" % path):
            single = copy.deepcopy(loose)
            single["exchanges"][0]["request"]["call"] = one
            self.assertEqual(check_release.fixture_problems(single, "refs.json"), [], one)

    def test_a_cut_s_fixture_is_held_to_each_field_its_readers_passed_over(self):  # issue 863
        # Five fields of a cut's fixture that no test read, each changed alone in a copy of the newest cut's: the cut's
        # own run still in progress, so its `updated_at` is no end; a second attempt of it, so its `created_at` is not
        # when the run that cut began; its one job under another name; a status of the cut's own Deployment, or of the
        # one `next` moved off, of another environment; and the success the Deployment `next` moved off kept, dated
        # after the inactive above it. Each is refused by the helper every later cut is read by, the job's name by the
        # check of the fixture it asks first (`tools/check_release.py`), and the copy unchanged is held.
        newest = self.cuts()[-1]
        earlier = list(reversed(self.cuts()[:-1]))
        made = self.item(json.loads(newest.read_text()), "cut_and_move_of_next")
        eval_run, own = self.eval_run(made), made["printed"]["deployments"][0]
        off = self.deployments_read(made)[0][1]["id"]
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)

        def changed(path, change):
            fixture = json.loads(newest.read_text())
            found = [e["response"]["body"] for e in self.item(fixture, "cut_and_move_of_next")["exchanges"]
                     if e["request"]["call"].split(" ")[1] == "/repos/%s%s" % (REPO, path)]
            self.assertEqual(len(found), 1, path)
            change(found[0])
            copy_ = pathlib.Path(folder.name) / newest.name
            copy_.write_text(json.dumps(fixture))
            return copy_

        def later(statuses):
            self.assertEqual([s["state"] for s in statuses], ["inactive", "success"])
            at = datetime.datetime.strptime(statuses[0]["created_at"], "%Y-%m-%dT%H:%M:%SZ") + datetime.timedelta(seconds=1)
            statuses[1]["created_at"] = at.strftime("%Y-%m-%dT%H:%M:%SZ")

        run, moved_off = "/actions/runs/%d" % made["run"], "/deployments/%d/statuses" % off
        self.a_later_cut_moved_next_on(changed(run, lambda body: None), eval_run, earlier)
        wrong = {"the cut's run had not ended": (run, lambda body: body.update(status="in_progress")),
                 "the cut's run ran twice": (run, lambda body: body.update(run_attempt=2)),
                 "the run's job is not the release job": (run + "/jobs", lambda body: body["jobs"][0].update(name="verify")),
                 "the cut's own Deployment's status is of another environment":
                     ("/deployments/%d/statuses" % own, lambda body: body[-1].update(environment="factory-stable")),
                 "the status of the Deployment next moved off is of another environment":
                     (moved_off, lambda body: body[0].update(environment="factory-stable")),
                 "the success kept is later than the inactive above it": (moved_off, later)}
        for why, (path, change) in wrong.items():
            copy_ = changed(path, change)       # made outside the refusal, so that only the helper's own is counted
            with self.subTest(why=why), self.assertRaises(AssertionError):
                self.a_later_cut_moved_next_on(copy_, eval_run, earlier)
        # A success dated the second its inactive was is no later than it, and is held.
        self.a_later_cut_moved_next_on(changed(moved_off, lambda body: body[1].update(created_at=body[0]["created_at"])),
                                       eval_run, earlier)
        # The page's read keeps no Link header, and `removed` says it was taken out: each fixture that reads a page,
        # the first rollback's among them, and a copy that keeps the header, or does not say, is refused.
        for path in [p for p in self.cuts() if self.deployments_read(self.item(json.loads(p.read_text()), "cut_and_move_of_next"))[1]] \
                + [self.FIRST_ROLLBACK]:
            fixture = json.loads(path.read_text())
            self.a_page_of_deployments_keeps_no_link(fixture)
            kept, unsaid = copy.deepcopy(fixture), copy.deepcopy(fixture)
            page, = [e for item in kept["items"] for e in item["exchanges"] if self.DEPLOYMENTS + "&per_page=" in e["request"]["call"]]
            page["response"]["headers"]["Link"] = '<https://api.github.com/repositories/1/deployments?page=2>; rel="next"'
            unsaid["removed"] = [said.replace(self.LINK_REMOVED, "") for said in unsaid["removed"]]
            twice = copy.deepcopy(fixture)
            twice["removed"] += [said for said in twice["removed"] if self.LINK_REMOVED in said]
            for why, wrong_ in (("the header kept", kept), ("removed does not say", unsaid), ("removed says twice", twice)):
                with self.subTest(path=path.name, why=why), self.assertRaises(AssertionError):
                    self.a_page_of_deployments_keeps_no_link(wrong_)
                # The check asks it of every fixture of a Release's runs, whatever test reads it (issue 899); and the
                # helper every later cut is read by asks it too.
                found = check_release.fixture_problems(wrong_, path.name)
                self.assertEqual(len(found), 1, (path.name, why, found))
                self.assertIn({"the header kept": "keeps the Link header of a read of Deployments",
                               "removed does not say": "removed says 0 times that the link header of the read of next's",
                               "removed says twice": "removed says 2 times"}[why], found[0])
                if path == newest:
                    copy_ = pathlib.Path(folder.name) / path.name
                    copy_.write_text(json.dumps(wrong_))
                    with self.subTest(path=path.name, why=why, by="the helper"), self.assertRaises(AssertionError):
                        self.a_later_cut_moved_next_on(copy_, eval_run, earlier)
        whole = json.loads(self.ELEVENTH_CUT.read_text())
        self.assertFalse(any(self.LINK_REMOVED in said for said in whole["removed"]))
        self.a_page_of_deployments_keeps_no_link(whole)

    def test_the_first_rollback_moved_next_back_within_its_time_and_a_move_brought_it_forward_again(self):
        # Issue 197's ruling 9', items 4 and 5. Run 43317751252 rolled `next` back from factory/v0.1.10 to factory/v0.1.9
        # on 2026-11-12, while the repo's Pause stood, and run 43317854989, asked 39 seconds after the rollback was,
        # moved it forward again on the eval the cut had passed. Every read was made after both runs, so where `next`
        # stood between them is the rollback's own last line and the Deployment it recorded; the tags are as the step's
        # port lists them, with `next` on again.
        fixture = json.loads(self.FIRST_ROLLBACK.read_text())
        self.assertEqual(check_release.fixture_problems(fixture, self.FIRST_ROLLBACK.name), [])
        self.a_page_of_deployments_keeps_no_link(fixture)
        self.assertEqual([item["item"] for item in fixture["items"]], ["rollback", "move_forward_again"])
        back, on = self.item(fixture, "rollback"), self.item(fixture, "move_forward_again")
        channel, left = NEXT, fixture["version"]
        body = lambda item, path: (lambda answer: self.assertEqual(answer["status"], 200, path) or answer["body"])(
            self.answered(item, path))
        at = lambda text: datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
        refs = tags.read(github.Replay([e for e in on["exchanges"] if e["request"]["call"].split(" ")[1] == tags.path(REPO)]), REPO)
        target = refs[left]
        self.assertEqual(refs[channel], target, "`next` is on the Release again")
        # No Release was made, moved or deleted: every Release among the tags is one a cut's fixture records, this
        # one's among them, on the commit that cut left it, and there is no other.
        cuts = {f["version"]: f for f in (json.loads(p.read_text()) for p in sorted(self.FIRST_ROLLBACK.parent.glob("cut.v*.json")))}
        self.assertEqual({name: commit for name, commit in refs.items() if current.version(name)},
                         {name: self.item(f, "cut_and_move_of_next")["asked"]["cut_commit"] for name, f in cuts.items()
                          if current.version(name) <= current.version(left)})
        # The rollback: asked with no `to`, it moves `next` to the greatest Release below, as the rules plan it from
        # these tags, and writes nothing else: no Release is made, moved or deleted.
        self.assertEqual((back["asked"]["command"], back["asked"]["version"], back["asked"]["to"], back["conclusion"]),
                         ("rollback", "", "", "success"))
        below = max(v for v in cut.releases(refs) if v < current.version(left))
        earlier = cut.releases(refs)[below]
        older = refs[earlier]
        self.assertNotEqual(older, target)
        step = move.asked({"RELEASE_" + k.upper(): v for k, v in back["asked"].items()}, channel)
        self.assertEqual(cut.plan(step, refs, {}, CHANNELS), ([("move", channel, older)], None))
        self.assertEqual(back["printed"]["writes"], [["move", channel, older]])
        # One action, timed (FR-49): dispatched, it moved `next`, read it back and recorded the Deployment inside the
        # run, which ended within 15 minutes of being asked.
        ran = body(back, "/repos/%s/actions/runs/%d" % (REPO, back["run"]))
        self.assertEqual((ran["event"], ran["head_branch"], ran["head_sha"]), ("workflow_dispatch", "main", back["asked"]["cut_commit"]))
        took = (at(ran["updated_at"]) - at(ran["created_at"])).total_seconds()
        self.assertTrue(0 <= took <= 15 * 60, took)
        deployed = body(on, "/repos/%s/deployments?environment=factory-next&per_page=4" % REPO)
        ident, = back["printed"]["deployments"]
        self.assertEqual([(d["id"], d["sha"], d["description"]) for d in deployed if d["id"] == ident], [(ident, older, earlier)])
        self.assertTrue(ran["created_at"] <= deployed[1]["created_at"] <= ran["updated_at"])
        marks = body(back, "/repos/%s/deployments/%d/statuses" % (REPO, ident))
        # Newest first: it succeeded inside the run, and went inactive once `next` moved on again.
        self.assertEqual([m["state"] for m in marks], ["inactive", "success"])
        self.assertTrue(ran["created_at"] <= marks[-1]["created_at"] <= ran["updated_at"])
        # The move forward: asked after the rollback had ended, to the Release `next` had left, through the eval gate:
        # the eval job's own dispatch on that commit, its one run there, ended in success before either run.
        again = body(on, "/repos/%s/actions/runs/%d" % (REPO, on["run"]))
        self.assertEqual((on["asked"]["command"], on["asked"]["to"], on["conclusion"], again["event"]),
                         ("move", left, "success", "workflow_dispatch"))
        self.assertLess(ran["updated_at"], again["created_at"])
        self.assertEqual((again["head_branch"], again["head_sha"]), ("main", on["asked"]["cut_commit"]))
        # Both ran while the repo's Pause stood: set before the rollback was asked, and still set when read after both.
        pause = body(on, "/repos/%s/actions/variables/FACTORY_PAUSED" % REPO)
        self.assertEqual((pause["name"], pause["value"]), ("FACTORY_PAUSED", "true"))
        self.assertLess(pause["updated_at"], ran["created_at"])
        # Every read was made after both runs had ended.
        ended = at(again["updated_at"]).replace(tzinfo=datetime.timezone.utc)
        for item in (back, on):
            self.assertGreater(item["read_at"], again["updated_at"])
            for exchange in item["exchanges"]:
                self.assertGreater(email.utils.parsedate_to_datetime(exchange["response"]["headers"]["date"]), ended,
                                   exchange["request"]["call"])
        step = move.asked({"RELEASE_" + k.upper(): v for k, v in on["asked"].items()}, channel)
        between = dict(refs, **{channel: older})
        facts = {"commit": target, "on_main": True, "verified": True, "gate": cut.PASS, "release": left}
        self.assertEqual(cut.plan(step, between, facts, CHANNELS), ([("move", channel, target)], None))
        self.assertEqual(cut.plan(step, between, dict(facts, gate="report_unreadable"), CHANNELS),
                         ([], cut.EVAL_GATE_CLOSED))
        self.assertEqual(on["printed"]["writes"], [["move", channel, target]])
        judged = [e["response"]["body"] for e in on["exchanges"]
                  if e["request"]["call"].split(" ")[1].startswith("/repos/%s/actions/runs/" % REPO)
                  and e["response"]["body"].get("path") == ".github/workflows/eval.yml"]
        self.assertEqual(len(judged), 1)
        self.assertEqual((judged[0]["event"], judged[0]["conclusion"], judged[0]["head_sha"]), ("workflow_dispatch", "success", target))
        listed = body(on, "/repos/%s/actions/workflows/%d/runs?head_sha=%s" % (REPO, judged[0]["workflow_id"], target))
        self.assertEqual((listed["total_count"], [r["id"] for r in listed["workflow_runs"]]), (1, [judged[0]["id"]]))
        self.assertLess(judged[0]["updated_at"], ran["created_at"])
        # `next`'s Deployments, newest first: the move's, of the Release again, in success; the rollback's; and below
        # them the two cuts' own, each Release's.
        moved, = on["printed"]["deployments"]
        self.assertEqual([(d["id"], d["sha"], d["description"]) for d in deployed[:2]],
                         [(moved, target, left), (ident, older, earlier)])
        self.assertEqual([(d["sha"], d["description"]) for d in deployed[2:]], [(target, left), (older, earlier)])
        self.assertEqual([d["id"] for d in deployed[2:]],
                         [self.item(cuts[name], "cut_and_move_of_next")["printed"]["deployments"][0] for name in (left, earlier)])
        # The rollback's went inactive only once the move forward had recorded its own.
        self.assertGreaterEqual(marks[0]["created_at"], deployed[0]["created_at"])
        self.assertTrue(again["created_at"] <= deployed[0]["created_at"] <= again["updated_at"])
        done, = body(on, "/repos/%s/deployments/%d/statuses" % (REPO, moved))
        self.assertEqual(done["state"], "success")
        self.assertTrue(again["created_at"] <= done["created_at"] <= again["updated_at"])

    def test_the_slice_1_event_is_whole(self):  # issue 198's ruling 6
        # Slice 1's event: a pull request the Maintainer opened after `main` began to count an approval (decision
        # 0191), which a Release on `next` reviewed, whose head the Factory's approving act approved as the machine
        # user, and which merged through the queue on that approval. It is the switch's own record, the pull request
        # the rulings name; two others merged on the approval minutes before it, and "first" is no read's to show. The
        # fixture holds what GitHub answered of it afterwards, and each pass whose Decision on the merged head differed
        # from the pass before's. The Maintainer's login enqueued it, as it enqueues every pull request; no enqueue by
        # the Factory's queue step is claimed.
        fixture = json.loads(self.EVENT.read_text())
        self.assertEqual(check_release.fixture_problems(fixture, "event.slice-1.json"), [])
        self.assertEqual(fixture["repo"], REPO)
        event, steps, api = fixture["event"], fixture["steps"], "/repos/%s" % REPO
        body = lambda path, method="GET": (lambda answer: self.assertEqual(answer["status"], 200, path) or answer["body"])(
            self.answered(fixture, path, method))
        defaults = json.loads((ROOT / "config" / "defaults.json").read_text())
        maintainer = json.loads((ROOT / "config" / "hooks.json").read_text())["maintainer"]["login"]
        apps = json.loads((ROOT / "config" / "apps.json").read_text())["apps"]
        pull = body("%s/pulls/%d" % (api, event["pull_request"]))
        self.assertEqual((pull["number"], pull["state"], pull["merged"], pull["base"]["ref"], pull["head"]["sha"],
                          pull["merge_commit_sha"]),
                         (event["pull_request"], "closed", True, "main", event["head"], event["merged"]["commit"]))
        # Opened after `main` began to count an approval: the ruleset, read afterwards, counts one as the repo's record
        # of it says, and was last changed before the pull request was opened.
        ruleset = body("%s/rulesets/%d" % (api, event["ruleset"]))
        recorded = json.loads((ROOT / "config" / "rulesets.json").read_text())["rulesets"]["main"]
        counted, = [r["parameters"] for r in ruleset["rules"] if r["type"] == "pull_request"]
        self.assertEqual((ruleset["id"], ruleset["name"], ruleset["target"], ruleset["enforcement"], ruleset["bypass_actors"]),
                         (recorded["id"], "main", "branch", "active", []))
        # It covers the default branch, which the pull request's base is, and leaves no branch out.
        self.assertEqual(ruleset["conditions"]["ref_name"], {"include": recorded["include"], "exclude": []})
        self.assertEqual(recorded["include"], ["~DEFAULT_BRANCH"])
        self.assertEqual(body(api), {"full_name": REPO, "default_branch": pull["base"]["ref"]})
        self.assertEqual(counted, {k: recorded["rules"]["pull_request"][k] for k in (
            "required_approving_review_count", "require_code_owner_review", "require_last_push_approval",
            "dismiss_stale_reviews_on_push", "required_reviewers")})
        self.assertEqual((counted["required_approving_review_count"], counted["require_code_owner_review"],
                          counted["require_last_push_approval"], counted["dismiss_stale_reviews_on_push"]), (1, True, True, True))
        utc = lambda at: datetime.datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(datetime.timezone.utc)
        self.assertLess(utc(ruleset["updated_at"]), utc(pull["created_at"]))
        pushed = body("%s/pulls/%d/commits" % (api, event["pull_request"]))
        # Its author is the Maintainer, whose own approval GitHub does not count: the one that counted is the approver's.
        self.assertEqual((pull["user"]["login"], pull["user"]["type"]), (maintainer, "User"))
        reviews = body("%s/pulls/%d/reviews" % (api, event["pull_request"]))
        approved = [r for r in reviews if r["state"] == "APPROVED"]
        self.assertEqual([(r["id"], r["user"]["login"], r["user"]["type"], r["commit_id"], r["submitted_at"]) for r in approved],
                         [(event["approval"]["review"], defaults["approver"], "User", pull["head"]["sha"], event["approval"]["at"])])
        self.assertEqual((event["approval"]["by"], event["approval"]["commit"]), (defaults["approver"], event["head"]))
        # It is of the last push, the last review made, and no review asks for changes or was dismissed.
        self.assertEqual(pushed[-1]["sha"], pull["head"]["sha"])
        self.assertLess(pushed[-1]["commit"]["committer"]["date"], event["approval"]["at"])
        self.assertEqual(max(r["submitted_at"] for r in reviews), event["approval"]["at"])
        self.assertLessEqual({r["state"] for r in reviews}, {"APPROVED", "COMMENTED"})
        # The queue took the head the approval is of, after it, and the merge is the pull request's own.
        asked, = [e["request"]["body"]["variables"] for e in fixture["exchanges"] if e["request"]["call"].startswith("POST /graphql")]
        self.assertEqual(asked, dict(zip(("owner", "name"), REPO.split("/")), n=event["pull_request"]))
        told = body("/graphql", "POST")["data"]["repository"]["pullRequest"]["timelineItems"]["nodes"]
        self.assertEqual([n["__typename"] for n in told],
                         ["AddedToMergeQueueEvent", "MergedEvent", "RemovedFromMergeQueueEvent"])
        queued, merged, left = told
        self.assertEqual((queued["enqueuer"]["login"], queued["actor"]["login"], queued["actor"]["__typename"],
                          queued["createdAt"]), (maintainer, maintainer, "User", event["enqueued"]["at"]))
        self.assertEqual(event["enqueued"]["by"], maintainer)
        self.assertEqual((merged["commit"]["oid"], merged["createdAt"], merged["mergeRefName"], merged["actor"]["login"],
                          left["reason"]), (event["merged"]["commit"], pull["merged_at"], pull["base"]["ref"], maintainer, "merged"))
        self.assertEqual(event["merged"]["at"], pull["merged_at"])
        # One Release, on `next`, at every step, and cut before the change existed (FR-50).
        self.assertEqual({s["release"] for s in steps}, {event["release"]})
        channel = NEXT
        for tag in (channel, event["release"]):
            ref = body("%s/git/ref/tags/%s" % (api, tag))
            self.assertEqual((ref["ref"], ref["object"]["type"], ref["object"]["sha"]),
                             ("refs/tags/" + tag, "commit", event["release_commit"]), tag)
        commit = body("%s/git/commits/%s" % (api, event["release_commit"]))
        self.assertEqual(commit["sha"], event["release_commit"])
        # The cut itself, as its own fixture holds it, ended before the first commit, not only the commit it cut at.
        was_cut = json.loads(self.SEVENTH_CUT.read_text())
        made = self.item(was_cut, "cut_and_move_of_next")
        self.assertEqual((was_cut["version"], made["asked"]["cut_commit"]), (event["release"], event["release_commit"]))
        cut_at = self.answered(made, "/repos/%s/actions/runs/%d" % (REPO, made["run"]))["body"]["updated_at"]
        first = min(c["commit"]["committer"]["date"] for c in pushed)
        self.assertLess(commit["committer"]["date"], cut_at)
        self.assertLess(cut_at, first, "the Release was cut before the pull request's first commit")
        # Each step is one pass's Decision, in the order the passes ran, and its record is the artifact GitHub lists.
        self.assertEqual([(s["state"], s["reason"], s["outcome"], s["action"]) for s in steps],
                         [("verifying", "awaiting_checks", "nothing", None), ("verifying", "awaiting_review", "admit", None),
                          ("converged", "approval_due", "act", "issue_approval"), ("queued", "in_merge_queue", "nothing", None)])
        self.assertEqual([s["attention"] for s in steps], ["review", "review", "ready", "ready"])
        # Each a pass of its own, by its id, its run and its record, after the head was pushed and one after another.
        self.assertEqual([s["now"] for s in steps], sorted({s["now"] for s in steps}))
        for key in ("pass", "poller_run", "artifact", "digest"):
            self.assertEqual(len({s[key] for s in steps}), len(steps), key)
        self.assertLess(pushed[-1]["commit"]["committer"]["date"], steps[0]["now"])
        # Each pass read the head that merged: a commit's date is its author's word, the head a pass read is the pass's.
        self.assertEqual({s["head"] for s in steps}, {event["head"]})
        for s in steps:
            with self.subTest(step=s["pass"]):
                ran = body("%s/actions/runs/%d" % (api, s["poller_run"]))
                self.assertEqual((ran["id"], ran["path"], ran["status"], ran["conclusion"], ran["head_branch"]),
                                 (s["poller_run"], ".github/workflows/poller.yml", "completed", "success", "main"))
                self.assertTrue(ran["created_at"] <= s["now"] <= ran["updated_at"], s)
                held = [a for a in body("%s/actions/runs/%d/artifacts" % (api, s["poller_run"]))["artifacts"] if a["name"] == "pass"]
                self.assertEqual([(a["id"], a["digest"], a["expired"]) for a in held], [(s["artifact"], s["digest"], False)])
        # The review Run and the approving act are the Runs those passes admitted, by the name each carries: the item,
        # its Intent, the Role and the Run's id, and for the act the content the Decision approved. Each succeeded.
        admitted, acted = steps[1], steps[2]
        self.assertEqual((event["review_run"]["run"], event["approving_run"]["run"]), (admitted["run"], acted["run"]))
        item = "sf %s#%d" % (fixture["repo"], event["pull_request"])
        for which, step, path, intent in (("review_run", admitted, "run.yml", "review-change"),
                                          ("approving_run", acted, "approve.yml", "issue-approval")):
            with self.subTest(run=which):
                ran = body("%s/actions/runs/%d" % (api, event[which]["github_run"]))
                self.assertEqual((ran["id"], ran["path"], ran["event"], ran["status"], ran["conclusion"], ran["run_attempt"],
                                  ran["head_branch"]), (event[which]["github_run"], ".github/workflows/" + path,
                                                        "workflow_dispatch", "completed", "success", 1, "main"))
                # The name is the item, the Intent, the Role, the content and the Run's id: the review was of the
                # content the act approved.
                self.assertEqual(ran["name"].split(" "),
                                 item.split(" ") + [intent, defaults["owner_role"], acted["content_id"], step["run"]])
                self.assertLessEqual(step["now"], ran["created_at"])
                kept = body("%s/actions/runs/%d/artifacts" % (api, event[which]["github_run"]))["artifacts"]
                self.assertEqual(len([a for a in kept if a["name"] == "applied"]), 1)
                # The Run's own outcome names the Release it ran under, the event's, and no fault.
                ended = event[which]["outcome"]
                self.assertEqual([(a["id"], a["digest"]) for a in kept if a["name"] == "outcome"], [(ended["artifact"], ended["digest"])])
                self.assertEqual((ended["release"], ended["outcome"], ended["reason"]), (event["release"], None, None))
        act = body("%s/actions/runs/%d" % (api, event["approving_run"]["github_run"]))
        self.assertTrue(act["created_at"] <= event["approval"]["at"] <= act["updated_at"])
        review = body("%s/actions/runs/%d" % (api, event["review_run"]["github_run"]))
        self.assertLessEqual(review["updated_at"], acted["now"])
        # The Role's own review, a comment by its App on the head, was posted within its Run.
        posted = [r for r in reviews if r["user"]["login"] == apps[defaults["owner_role"]]["name"] + "[bot]"]
        self.assertEqual([(r["user"]["type"], r["state"], r["commit_id"]) for r in posted], [("Bot", "COMMENTED", event["head"])])
        self.assertTrue(review["created_at"] <= posted[0]["submitted_at"] <= review["updated_at"])
        self.assertLess(event["approval"]["at"], event["enqueued"]["at"])
        self.assertLess(event["enqueued"]["at"], steps[-1]["now"])
        self.assertLess(steps[-1]["now"], event["merged"]["at"])
        # The status on the item, read back after the merge, is the last step's: its State and code.
        status = body("%s/commits/%s/check-runs?check_name=%s" % (api, event["head"], defaults["status_on_item"]))
        self.assertEqual(status["total_count"], 1)
        shown, = status["check_runs"]
        self.assertEqual((shown["name"], shown["app"]["slug"], shown["conclusion"], shown["head_sha"]),
                         (defaults["status_on_item"], apps["controller"]["name"], "neutral", event["head"]))
        # Word for word what the effects port writes for the last step's Decision under this pass and Release, who
        # acts next among it, as `config/feed.json` gives it. That Release's feed gave no sentences (decision 1123).
        feed = {k: v for k, v in json.loads((ROOT / "config" / "feed.json").read_text()).items() if k != "sentences"}
        self.assertEqual(shown["output"], effects.status_output(dict(steps[-1], evidence=[]),
                                                                {"pass": steps[-1]["pass"], "release": event["release"]}, feed))

    def test_a_rollback_with_no_earlier_release_was_refused_and_moved_nothing(self):
        # Run 42405016612 asked a rollback on 2026-11-07 while factory/v0.1.0 was the one Release: the step was refused,
        # as the rules refuse it for every tag read after it, and `next` still names the Release, with its one
        # Deployment, the cut's (#197).
        fixture = json.loads(self.ROLLBACK.read_text())
        self.assertEqual(check_release.fixture_problems(fixture, "rollback.refused.json"), [])
        refused = self.item(fixture, "refused_rollback_with_no_earlier_release")
        channel = NEXT
        self.assertEqual((refused["asked"]["command"], refused["asked"]["version"], refused["asked"]["to"]),
                         ("rollback", "", ""))
        self.assertEqual((refused["conclusion"], refused["printed"]),
                         ("failure", {"writes": [], "deployments": [], "refused": cut.NO_EARLIER_RELEASE}))
        # Every factory/ tag, read as the step's port reads them: one Release, and `next` on its commit.
        listed = [e for e in refused["exchanges"] if e["request"]["call"].split(" ")[1] == tags.path(REPO)]
        refs = tags.read(github.Replay(listed), REPO)
        commit = refs[fixture["version"]]
        self.assertEqual(refs, {fixture["version"]: commit, channel: commit})
        for tag in (fixture["version"], channel):
            with self.subTest(tag=tag):
                ref = self.answered(refused, "/repos/%s/git/ref/tags/%s" % (REPO, tag))
                self.assertEqual((ref["status"], ref["body"]["object"]["sha"]), (200, commit))
        step = move.asked({"RELEASE_" + k.upper(): v for k, v in refused["asked"].items()}, channel)
        self.assertEqual(cut.plan(step, refs, {}, CHANNELS), ([], cut.NO_EARLIER_RELEASE))
        run = self.answered(refused, "/repos/%s/actions/runs/%d" % (REPO, refused["run"]))["body"]
        made = self.item(json.loads(self.CUT.read_text()), "cut_and_move_of_next")
        # Each read is GitHub's answer, 200: a read it refused would show nothing of what the run left.
        listing = self.answered(refused, "/repos/%s/deployments?environment=factory-next" % REPO)
        self.assertEqual(listing["status"], 200)
        deployed = listing["body"]
        self.assertEqual([(d["id"], d["sha"], d["description"]) for d in deployed],
                         [(made["printed"]["deployments"][0], commit, fixture["version"])])
        answered = self.answered(refused, "/repos/%s/deployments/%d/statuses" % (REPO, deployed[0]["id"]))
        self.assertEqual(answered["status"], 200)
        statuses = answered["body"]
        self.assertEqual([s["state"] for s in statuses], ["success"])
        for made_at in [deployed[0]["created_at"]] + [s["created_at"] for s in statuses]:
            self.assertLess(made_at, run["created_at"])
        # Each read was made after the run had ended: what it shows is what the run left.
        ended = datetime.datetime.strptime(run["updated_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        for e in refused["exchanges"]:
            with self.subTest(call=e["request"]["call"]):
                self.assertGreater(email.utils.parsedate_to_datetime(e["response"]["headers"]["date"]), ended)

    def test_an_item_that_says_other_than_its_own_exchanges_is_refused(self):
        fixture = json.loads(self.PATH.read_text())

        def refused(change):
            held = copy.deepcopy(fixture)
            change(held["items"][0])
            return check_release.fixture_problems(held, "gate.v0-1-0.json")

        def exchange(item, part):
            return next(e for e in item["exchanges"] if part in e["request"]["call"])

        changes = {
            "the step printed another code": lambda i: i["printed"].update(refused="not_verified"),
            "the step printed a write": lambda i: i["printed"]["writes"].append(["create", "factory/v0.1.0", A]),
            "another version was asked": lambda i: i["asked"].update(version="factory/v0.2.0"),
            "another commit was asked": lambda i: i["asked"].update(cut_commit=A),
            "another run": lambda i: i.update(run=i["run"] + 1),
            "another conclusion": lambda i: i.update(conclusion="success"),
            "the run's answer names another run": lambda i: exchange(i, "/actions/runs/")["response"]["body"].update(
                id=i["run"] + 1),
            "a second job of the run, its log not read": lambda i: exchange(i, "/jobs")["response"]["body"]["jobs"].append(
                {"id": 1, "run_id": i["run"]}),
            "a line of the log beyond the step's": lambda i: exchange(i, "/logs")["response"].update(body="\n".join(
                (lambda lines: lines[:1] + ["2026-10-31T12:29:15.6000000Z x-oauth-scopes: admin:org"] + lines[1:])(
                    exchange(i, "/logs")["response"]["body"].splitlines()))),
            "an input after the last line": lambda i: exchange(i, "/logs")["response"].update(
                body=exchange(i, "/logs")["response"]["body"] + "\n2026-10-31T12:29:19.0000000Z   RELEASE_TO: "),
            "the run read again and refused": lambda i: i["exchanges"].append(dict(
                copy.deepcopy(exchange(i, "/actions/runs/")), response={"status": 404, "headers": {}, "body": None})),
            "a line of the log with no time": lambda i: exchange(i, "/logs")["response"].update(
                body=exchange(i, "/logs")["response"]["body"] + "\nHTTP/2.0 302 Found"),
            "the step's group not first": lambda i: exchange(i, "/logs")["response"].update(body="\n".join(
                (lambda lines: [lines[1], lines[0]] + lines[2:])(exchange(i, "/logs")["response"]["body"].splitlines()))),
            "two last lines": lambda i: exchange(i, "/logs")["response"].update(
                body=exchange(i, "/logs")["response"]["body"] + '\n2026-10-31T12:29:18.3000000Z {"writes": [], "deployments": []}'),
            "the run of another workflow": lambda i: exchange(i, "/actions/runs/")["response"]["body"].update(
                path=".github/workflows/verify.yml"),
            "the run read twice": lambda i: i["exchanges"].append(copy.deepcopy(exchange(i, "/actions/runs/"))),
            "the run refused": lambda i: exchange(i, "/actions/runs/")["response"].update(status=404),
            "the log of another run's job": lambda i: exchange(i, "/jobs")["response"]["body"]["jobs"][0].update(
                run_id=i["run"] + 1),
            "the run's one job under another name": lambda i: exchange(i, "/jobs")["response"]["body"]["jobs"][0].update(
                name="verify"),
            "the log not read": lambda i: i["exchanges"].remove(exchange(i, "/logs")),
            "the log's last line in other words": lambda i: exchange(i, "/logs")["response"].update(
                body=exchange(i, "/logs")["response"]["body"].replace('"eval_gate_closed"', '"not_verified"')),
            "a header a fixture drops": lambda i: i["exchanges"][0]["response"]["headers"].update(
                {"x-github-edge-region": "iad"}),
            "a credential in an answer": lambda i: i["exchanges"][3]["response"]["body"].update(
                note="ghp_" + "x" * 36),
        }
        for name, change in changes.items():
            with self.subTest(name):
                self.assertTrue(refused(change))
        # Every fixture of a Release's runs is held to its schema, whatever its name: nothing kept beside its items.
        for name, change in {"exchanges beside the items": lambda f: f.update(exchanges=[{"request": {"headers": {}},
                                                         "response": {"headers": {"x-oauth-scopes": "admin:org"}}}]),
                             "headers kept under another name": lambda f: f["items"][0]["exchanges"][0]["response"].update(
                                 raw_headers={"x-oauth-scopes": "admin:org"})}.items():
            with self.subTest(name):
                held = copy.deepcopy(fixture)
                change(held)
                self.assertTrue(check_release.fixture_problems(held, "gate.v0-2-0.json"))


class Plan(unittest.TestCase):
    def planned(self, reads, rings=None):
        out = io.StringIO()
        text = reads if isinstance(reads, str) else json.dumps(reads)
        with tempfile.TemporaryDirectory() as scratch:
            if rings is None:
                # The ring file with v0's channels, whatever major the live one names.
                v0 = json.loads(move.RINGS.read_text())
                v0["channels"] = {"next": dict(v0["channels"]["next"], tag=NEXT),
                                  "stable": dict(v0["channels"]["stable"], tag=STABLE)}
                rings = pathlib.Path(scratch) / "rings.json"
                rings.write_text(json.dumps(v0))
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = move.main(["plan"], io.StringIO(text), rings)
        return code, out.getvalue()

    def test_the_plan_is_printed_from_what_was_read_and_nothing_is_written(self):
        reads = {"step": cutting(), "refs": REFS, "facts": OPEN}
        self.assertEqual(self.planned(reads),
                         (0, json.dumps({"writes": [["create", "factory/v0.3.0", D], ["move", NEXT, D]]}) + "\n"))
        self.assertEqual(self.planned(dict(reads, facts=dict(OPEN, gate="eval_set_empty"))),
                         (1, json.dumps({"refused": cut.EVAL_GATE_CLOSED}) + "\n"))
        for odd in ("{", "[]", dict(reads, refs=None)):
            with self.subTest(reads=odd):
                self.assertEqual(self.planned(odd), (1, json.dumps({"refused": cut.STEP_UNREADABLE}) + "\n"))
        with tempfile.TemporaryDirectory() as scratch:
            self.assertEqual(self.planned(reads, pathlib.Path(scratch) / "none.json"),
                             (1, json.dumps({"refused": cut.NOT_A_CHANNEL}) + "\n"))
        # It is given its reads on standard input, and opens no path it is given (SonarCloud's S2083 and S8707).
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(move.main(["cut"], io.StringIO("{}")), 2)
            self.assertEqual(move.main(["plan", "reads.json"], io.StringIO("{}")), 2)


class Rings(unittest.TestCase):
    def test_next_serves_this_repo_and_stable_serves_nothing(self):
        # The live file is pinned to v0 on purpose: the pull request that moves the major edits this test.
        rings = json.loads((ROOT / "release" / "rings.json").read_text())
        self.assertEqual({k: v["tag"] for k, v in rings["channels"].items()}, {"next": NEXT, "stable": STABLE})
        self.assertEqual({(s["repo"], s["channel"]) for s in rings["serves"]}, {(REPO, "next")})
        role = json.loads((ROOT / "roles" / "pr-review.json").read_text())
        self.assertEqual({s["family"] for s in rings["serves"]}, {i["name"] for i in role["intents"]})

    def test_no_repo_and_family_is_served_by_two_channels_and_both_are_of_one_major(self):
        rings = json.loads((ROOT / "release" / "rings.json").read_text())
        self.assertEqual(check_release.ring_problems(rings), [])
        twice = dict(rings, serves=rings["serves"] + [dict(rings["serves"][0], channel="stable")])
        self.assertEqual(len(check_release.ring_problems(twice)), 1)
        # One repo spelled in another case is the same repo (decision 0080, Muse's read of #340).
        cased = dict(rings, serves=rings["serves"] + [dict(rings["serves"][0], repo=rings["serves"][0]["repo"].upper(),
                                                           channel="stable")])
        self.assertEqual(len(check_release.ring_problems(cased)), 1)
        other = dict(rings, serves=rings["serves"] + [dict(rings["serves"][0], family="other-family", channel="stable")])
        self.assertEqual(check_release.ring_problems(other), [])
        majors = dict(rings, channels={"next": {"tag": NEXT}, "stable": {"tag": "factory/v1-stable"}})
        self.assertEqual(len(check_release.ring_problems(majors)), 1)
        # What the schema refuses is said there; this rule reads it without failing.
        for odd in ({"serves": ["x"], "channels": {"next": "x"}}, {"serves": None, "channels": []}, {}):
            with self.subTest(rings=odd):
                self.assertEqual(check_release.ring_problems(odd), [])

    def test_the_release_rules_import_nothing_but_each_other(self):
        for planted, found in (("import os\n", 1), ("from adapters import tags\n", 1), ("from . import x\n", 1),
                               ("x = open\n", 1), ("from release import move\n", 1), ("import release.move\n", 1),
                               ("from release.move import main\n", 1), ("from release import current, move\n", 1),
                               ("from __future__ import annotations\nfrom release import current\n", 0),
                               ("import release.current\n", 0)):
            with self.subTest(planted=planted), tempfile.TemporaryDirectory() as scratch:
                root = pathlib.Path(scratch)
                for rel in (check_release.RINGS, check_release.POINTS, check_release.HOOKS) + check_release.PURE:
                    (root / rel).parent.mkdir(parents=True, exist_ok=True)
                    (root / rel).write_text((ROOT / rel).read_text())
                (root / "release" / "cut.py").write_text(planted)
                self.assertEqual(len(check_release.run(root)), found)
        # The cutover's rules are held as the cut's are.
        self.assertIn("release/cutover.py", check_release.PURE)
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            for rel in (check_release.RINGS, check_release.POINTS, check_release.HOOKS) + check_release.PURE:
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text((ROOT / rel).read_text())
            (root / "release" / "cutover.py").write_text("import os\n")
            self.assertEqual(len(check_release.run(root)), 1)


class Points(unittest.TestCase):
    """The Maintainer's continue or stop, and what he was shown before it (decision 0194)."""
    FIRST = "first_release_on_next"

    def live(self) -> dict:
        return json.loads((ROOT / check_release.POINTS).read_text())

    def test_the_first_decision_point_is_of_slice_1s_event_and_its_count_is_read_against_the_designs_figure(self):
        first, = [p for p in self.live()["points"] if p["point"] == self.FIRST]
        event = json.loads((ROOT / "release" / "fixtures" / "event.slice-1.json").read_text())["event"]
        shown = first["shown"]
        # The Release is the one that reviewed the event's pull request, and what is counted merged before it did.
        self.assertEqual(first["release"], event["release"])
        self.assertEqual(shown["before"], event["merged"]["at"])
        self.assertGreaterEqual(shown["read_on"], event["merged"]["at"][:10])
        design = (ROOT / "docs" / "architecture" / "software-factory-design.md").read_text()
        self.assertIn("against a starting figure of %d |" % shown["starting_figure"], design)
        self.assertEqual([p for p in check_examples.run() if "decision-points" in p], [])

    def test_a_point_is_decided_by_the_maintainer_alone_whole_once_and_on_what_he_was_shown(self):
        who = check_release.maintainer()
        self.assertEqual(who, json.loads((ROOT / check_release.HOOKS).read_text())["maintainer"]["login"])
        open_ = dict(self.live()["points"][0], decided=None, day=None, by=None)
        shown = open_["shown"]
        read = datetime.date.fromisoformat(shown["read_on"])
        decided = dict(open_, decided="continue", day=shown["read_on"], by=who)

        def found(*points, by=who) -> int:
            return len(check_release.point_problems({"schema": "decision-points/1", "points": list(points)}, by))

        # Not yet decided, and decided by him on the day he was shown the counts or after: nothing is wrong.
        self.assertEqual(found(open_), 0)
        self.assertEqual(found(decided), 0)
        self.assertEqual(found(dict(decided, decided="stop", day=(read + datetime.timedelta(days=1)).isoformat())), 0)
        self.assertEqual(found(dict(decided, day=(read - datetime.timedelta(days=1)).isoformat())), 1)
        # Another's decision is none, the machine user's among them; a login is one account whatever its case.
        for other in ("donpetry-bot", who + "x", who[:-1]):
            self.assertEqual(found(dict(decided, by=other)), 1, other)
        self.assertEqual(found(dict(decided, by=who.upper())), 0)
        self.assertEqual(found(dict(decided, by=who.lower()), by=who.upper()), 0)
        self.assertEqual(found(dict(decided, by=7)), 1)
        # With no Maintainer named, nobody's decision counts, and a point not decided is still nothing wrong.
        self.assertEqual(found(decided, by=None), 1)
        self.assertEqual(found(open_, by=None), 0)
        # What he writes is written whole: each one or two of the three alone is one problem, whoever is named.
        early = (read - datetime.timedelta(days=1)).isoformat()
        for kept in (("decided",), ("day",), ("by",), ("decided", "day"), ("decided", "by"), ("day", "by")):
            with self.subTest(kept=kept):
                self.assertEqual(found(dict(open_, **{name: decided[name] for name in kept})), 1)
                half = dict(open_, **{name: dict(decided, by="donpetry-bot", day=early)[name] for name in kept})
                self.assertEqual(found(half), 1)
                self.assertEqual(found(half, by=None), 1)
        # A point is recorded once, decided or not; two points of two names are two points.
        self.assertEqual(found(open_, dict(open_)), 1)
        self.assertEqual(found(decided, dict(decided, decided="stop")), 1)
        self.assertEqual(found(open_, dict(open_, point="first_consumer")), 0)
        self.assertEqual(found(decided, dict(decided, point="first_consumer")), 0)
        # What is counted merged before the event, so it is read on the event's day, in UTC, or after.
        event = datetime.date.fromisoformat(shown["before"][:10])
        self.assertEqual(found(dict(open_, shown=dict(shown, read_on=event.isoformat()))), 0)
        self.assertEqual(found(dict(open_, shown=dict(shown, read_on=(event - datetime.timedelta(days=1)).isoformat()))), 1)
        self.assertEqual(found(dict(open_, shown=dict(shown, read_on=(event + datetime.timedelta(days=1)).isoformat()))), 0)
        # A day is a day of the calendar, wherever one is written: the schema's pattern lets a 31st of November by.
        month = shown["read_on"][:8]
        self.assertEqual(found(dict(decided, day=month + "31")), 1 if month.endswith("-11-") else 0)
        self.assertEqual(found(dict(decided, day="2099-02-30")), 1)
        self.assertEqual(found(dict(open_, shown=dict(shown, read_on="2099-02-30"))), 1)
        self.assertEqual(found(dict(open_, shown=dict(shown, before="2000-02-30T00:00:00Z"))), 1)
        self.assertEqual(found(dict(decided, day="2096-02-29", shown=dict(shown, before="2000-02-29T00:00:00Z"))), 0)
        # A share is at most the count it is of, and a count is a number: true is not one.
        for share in ("the_maintainers", "touched_protected"):
            with self.subTest(share=share):
                self.assertEqual(found(dict(open_, shown=dict(shown, **{share: shown["merged"]}))), 0)
                self.assertEqual(found(dict(open_, shown=dict(shown, **{share: shown["merged"] + 1}))), 1)
        self.assertEqual(found(dict(open_, shown=dict(shown, merged=True, the_maintainers=0, touched_protected=0))), 0)
        self.assertEqual(found(dict(open_, shown=dict(shown, merged=True, the_maintainers=2, touched_protected=0))), 0)
        self.assertEqual(found(dict(open_, shown=dict(shown, merged=0, the_maintainers=True, touched_protected=0))), 0)
        # What the schema refuses is said there; this rule reads it without failing, each odd part alone.
        without = lambda name: {key: value for key, value in shown.items() if key != name}
        nameless = {key: value for key, value in open_.items() if key != "point"}
        for odd in ({}, [], {"points": None}, {"points": ["x"]}, {"points": [{"point": ["x"], "shown": 3}]},
                    {"points": [nameless, dict(nameless)]}, {"points": [dict(open_, point=7), dict(open_, point=7)]},
                    {"points": [dict(decided, shown=None)]}, {"points": [dict(decided, day=3)]},
                    {"points": [dict(decided, shown=without("read_on"))]}, {"points": [dict(open_, shown=without("before"))]},
                    {"points": [dict(decided, shown=dict(shown, read_on=3))]}, {"points": [dict(open_, shown=dict(shown, before=3))]},
                    {"points": [dict(open_, shown={"merged": 5})]}, {"points": [dict(open_, shown=dict(shown, merged="5"))]}):
            with self.subTest(points=odd):
                self.assertEqual(check_release.point_problems(odd, who), [])

    def test_each_counter_example_is_wrong_in_its_one_way(self):
        schema = json.loads((ROOT / "schemas" / "decision-points.schema.json").read_text())
        who = check_release.maintainer()
        self.assertEqual(validate(self.live(), schema), [])
        # A decision another login wrote is one the schema takes, and the check refuses for that alone.
        another = json.loads((ROOT / "examples" / "invalid" / "decision-points.decided-by-another.json").read_text())
        self.assertEqual(validate(another, schema), [])
        self.assertEqual(len(check_release.point_problems(another, who)), 1)
        # Either decision, in his name, is one the schema and the check both take.
        for decided in ("continue", "stop"):
            his = dict(another, points=[dict(another["points"][0], by=who, decided=decided)])
            self.assertEqual(validate(his, schema), [], decided)
            self.assertEqual(check_release.point_problems(his, who), [], decided)
        self.assertEqual(len(validate(dict(his, points=[dict(his["points"][0], decided="pause")]), schema)), 1)
        # A point with no count is refused by the schema, for that alone: the rest is the live file's, and the check's
        # own rule finds nothing in it.
        bare = json.loads((ROOT / "examples" / "invalid" / "decision-points.no-count.json").read_text())
        self.assertEqual(len(validate(bare, schema)), 1)
        self.assertEqual(check_release.point_problems(bare, who), [])
        self.assertEqual(dict(bare["points"][0]["shown"], merged=self.live()["points"][0]["shown"]["merged"]),
                         self.live()["points"][0]["shown"])
        self.assertEqual(validate(dict(bare, points=[dict(bare["points"][0], shown=dict(bare["points"][0]["shown"], merged=387))]),
                                  schema), [])

    def test_a_rule_too_deep_for_ast_parse_cannot_be_read(self):  # issue 1544
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            for rel in (check_release.RINGS, check_release.POINTS, check_release.HOOKS) + check_release.PURE:
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text((ROOT / rel).read_text())
            self.assertEqual(check_release.run(root), [])
            (root / "release/cut.py").write_text(support.DEEP)
            with support.unparsed(support.DEEP):
                self.assertEqual(check_release.run(root), [
                    "release/cut.py cannot be read as Python (a line holds more than %d operators and keywords, so "
                    "ast.parse could crash on it (cut.py, line 1)), so what it imports cannot be told" % walk.DEEPEST])
            # A NUL in a string, which ast.parse refuses by ValueError, and bytes not UTF-8 are named as well.
            for raw in (b"x = '\0'\n", b"x = '\xff'\n"):
                with self.subTest(raw=raw):
                    (root / "release/cut.py").write_bytes(raw)
                    self.assertEqual([p.split(" (")[0] for p in check_release.run(root)],
                                     ["release/cut.py cannot be read as Python"])

    def test_the_check_reads_the_points_and_the_maintainer_of_the_tree_it_is_given(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = pathlib.Path(scratch)
            for rel in (check_release.RINGS, check_release.POINTS, check_release.HOOKS) + check_release.PURE:
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text((ROOT / rel).read_text())
            self.assertEqual(check_release.run(root), [])
            live = self.live()
            day = live["points"][0]["shown"]["read_on"]

            def decided_by(login: str) -> list:
                held = dict(live, points=[dict(live["points"][0], decided="continue", day=day, by=login)])
                (root / check_release.POINTS).write_text(json.dumps(held))
                return check_release.run(root)

            # The Maintainer is the one this tree's hooks file names, not the one the check's own tree does.
            (root / check_release.HOOKS).write_text(json.dumps({"maintainer": {"login": "someone-else"}}))
            self.assertEqual(check_release.maintainer(root), "someone-else")
            self.assertEqual(decided_by("someone-else"), [])
            self.assertEqual(len(decided_by(check_release.maintainer())), 1)
            # A hooks file that names nobody, is not JSON, or is not there names no Maintainer, and nobody decides.
            for text in ('{"maintainer": {"login": ""}}', '{"maintainer": {"login": ["someone-else"]}}',
                         '{"maintainer": "someone-else"}', '["someone-else"]', "{", None):
                with self.subTest(hooks=text):
                    if text is None:
                        (root / check_release.HOOKS).unlink()
                    else:
                        (root / check_release.HOOKS).write_text(text)
                    self.assertIsNone(check_release.maintainer(root))
                    self.assertEqual(len(decided_by("someone-else")), 1)
            # Points that are not JSON, or not there, are one problem each, named.
            (root / check_release.POINTS).write_text("{")
            self.assertEqual([p.split(" ")[0] for p in check_release.run(root)], [check_release.POINTS])
            (root / check_release.POINTS).unlink()
            self.assertEqual([p.split(" ")[0] for p in check_release.run(root)], [check_release.POINTS])


class Apps(unittest.TestCase):
    def test_each_of_the_release_apps_needs_is_its_own(self):
        # Ruling 4′: each write its workflow needs, and its read of runs, is the release App's and no other App's, so
        # nothing else can write a tag or move a Channel. The read of the tags is the reader's too, which names a Run's
        # own Release (ruling 8), under the contents read it holds.
        apps = json.loads((ROOT / "config" / "apps.json").read_text())
        # checks: read beside ruling 4′'s grants: adapters/candidate.verified reads verify's check runs (2026-10-26).
        own = {"write:release_tag": ("contents", "write"), "write:move_channel": ("contents", "write"),
               "write:workflow_commit_tag": ("workflows", "write"), "write:deployment": ("deployments", "write"),
               "read:release.runs": ("actions", "read"), "read:release.checks": ("checks", "read"),
               "read:release.repo": ("metadata", "read")}
        release = apps["apps"]["release"]["permissions"]
        for need, (permission, level) in own.items():
            with self.subTest(need=need):
                self.assertEqual(apps["needs"][need], {"permission": permission, "level": level})
                self.assertIn(need, release[permission]["needs"])
        others = {n for name, app in apps["apps"].items() if name != "release" for grant in app["permissions"].values()
                  for n in grant["needs"]}
        self.assertFalse(others & set(own))
        self.assertEqual(apps["needs"]["read:release.refs"], {"permission": "contents", "level": "read"})
        self.assertIn("read:release.refs", release["contents"]["needs"])
        self.assertIn("read:release.refs", apps["apps"]["reader"]["permissions"]["contents"]["needs"])


class Skill(unittest.TestCase):
    def test_every_command_the_skill_prints_is_one_the_tool_accepts(self):
        text = SKILL.read_text()
        commands = [line.strip() for block in re.findall(r"```(?:bash)?\n(.*?)```", text, re.S)
                    for line in block.splitlines() if line.strip() and not line.strip().startswith("#")]
        plans = [c for c in commands if "release.move" in c]
        dispatches = [c for c in commands if c.startswith("gh workflow run")]
        self.assertTrue(plans and dispatches)
        for command in plans:
            with self.subTest(command=command):
                words = shlex.split(command)
                self.assertEqual(words[:3], ["python3", "-m", "release.move"])
                self.assertEqual(words[3:5], ["plan", "<"])
                self.assertEqual(len(words), 6)
        for command in dispatches:
            with self.subTest(command=command):
                words = shlex.split(command)
                self.assertEqual(words[:4], ["gh", "workflow", "run", "release.yml"])
                fields = dict(w.split("=", 1) for w in words[4:] if "=" in w)
                self.assertEqual([w for w in words[4:] if w not in ("-f", "-R", REPO) and "=" not in w], [])
                self.assertIn(fields.get("command"), move.COMMANDS)
                for name in ("version", "to"):
                    if name in fields:
                        self.assertTrue(current.version(fields[name]) or re.fullmatch(r"factory/v0\.X\.Y", fields[name]),
                                        fields[name])
        # A cut's notes (issue 1093): one line, each step only after the one before succeeded: a full clone, the squash
        # subjects since the Release before, release.notes, the index of the decision records printed by the tag's own
        # tools.records from a copy of the tag's tree (issue 1173), then the GitHub Release of a tag that is already
        # there with the index attached, so that the line creates no tag and moves none, and publishes nothing from a
        # history it could not read.
        made = [c for c in commands if "release.notes" in c]
        self.assertEqual(made, ['SCRATCH="$(mktemp -d)" && test "$(git rev-parse --is-shallow-repository)" = false && git log --reverse --format=%s factory/vPREVIOUS..factory/vNEW > "$SCRATCH/subjects" && python3 -m release.notes factory/vNEW factory/vPREVIOUS < "$SCRATCH/subjects" > "$SCRATCH/notes.md" && mkdir "$SCRATCH/tree" && git archive -o "$SCRATCH/tree.tar" factory/vNEW && tar -x -f "$SCRATCH/tree.tar" -C "$SCRATCH/tree" && (cd "$SCRATCH/tree" && python3 -m tools.records) > "$SCRATCH/decision-records.md" && gh release create factory/vNEW --repo combsmith/software-factory --verify-tag --title factory/vNEW --notes-file "$SCRATCH/notes.md" "$SCRATCH/decision-records.md"'])
        # Nothing else is printed to run: no write but the dispatch and that Release, and nothing that mints or shows a
        # credential.
        self.assertEqual(sorted(commands), sorted(plans + dispatches + made))
        for command in commands:
            self.assertNotRegex(command, r"auth token|--show-token|\.pem|git (tag|push)|-X |--method")

    def test_when_the_factory_cannot_approve_the_skill_leaves_the_approval_to_the_maintainers_hand_and_runs_nothing(self):
        text = SKILL.read_text()
        section = text[text.index("## When the Factory cannot approve"):text.index("## Verify, then hand over")]
        # A Release that cannot approve: the Pause, the rollback, the hand approval last, and no other step or bullet.
        items = re.findall(r"^[ \t]*([0-9]+[.)]|[-*+])[ \t]+(.*)$", section, re.M)
        self.assertEqual([mark for mark, _ in items], ["1.", "2.", "3."])
        self.assertEqual([said.split("**")[1] for _, said in items], ["Pause.", "Roll `next` back.", "The hand approval."])
        self.assertIn("3. **The hand approval.** Only when no Release can serve.", section)
        # The Pause is a person's, the approval is the Maintainer's hand as the machine user, and no token is stored.
        self.assertIn("1. **Pause.** The Maintainer sets the repo variable `FACTORY_PAUSED` to `true`.", section)
        self.assertIn("he approves the head by hand as the machine user, in a browser\nsigned in to that account", section)
        self.assertIn("His own needs no Release, no Run and no stored token;", section)
        # A session approves as his delegate in one case, by one write the identity hook holds, and nowhere else
        # (the decision of the delegation); what it may never do, it does in neither.
        self.assertIn("gives the hand approval for him in one case", section)
        self.assertIn("which the last pass read as `model_lens_input_needs_person` at the head it approves", section)
        self.assertIn("The session did\nnot write the change.", section)
        self.assertIn("and another model family's\nread of that head is done and triaged, and it approves a head once", section)
        self.assertIn("that one commit, here, the whole of its command, its body opening", section)
        self.assertIn("refuses every other write it knows as one, not every write, and the session alone "
                      "holds the conditions above.", section)
        self.assertIn("and back at\nonce, in commands of their own", section)
        self.assertIn("shows no token, and puts none in the environment", section)
        self.assertIn("An approval the next pass reads as `write_unmatched` stops it, and it tells him.", section)
        self.assertIn("Everything else is his alone: a Release that cannot approve, with its Pause and its rollback; a path "
                      "only a person\ndecides, `path_needs_person`; and a change to the delegation itself", section)
        self.assertIn("There a session stops\nbefore the hand approval and hands him the steps", section)
        self.assertIn("It approves nothing there, and anywhere it signs in to no account, sets no variable and rotates "
                      "no token.", section)
        # A change the Factory may not approve is taken out of the queue by the Kernel's own Decision; the section
        # says when a Pause is needed for it, on either side of the day a queue account is named.
        self.assertIn("While `accounts.queue` in\n`config/controller.json` is null, nothing carries that Decision out", section)
        self.assertIn("Once it names an account,\nthe Maintainer sets the Pause before the enqueue", section)
        # A hand approval of a pull request waiting for a person is information, any other approval alarms, the section
        # says so, and every entry is read while it stands (decision 0241).
        self.assertIn("The next pass reports it as the entry `hand_approval`, information that names", section)
        self.assertIn("the first approval of that head alone, by a pass whose reads are whole.", section)
        self.assertIn("Any other approval no Effect records\nraises the alert `write_unmatched`", section)
        self.assertIn("so every entry is read for as long as it stands", section)
        self.assertIn("The match clears nothing else", section)
        self.assertIn("No session rotates or revokes the token.", section)
        # It gives nothing to run, in a fence, an indented block or a span; and beyond these, word for word it is the
        # text this file names, so a command put in any other way, or any other change, fails here until it is read.
        self.assertNotRegex(section, r"```|~~~|``")
        self.assertIsNone(re.search(r"^(?: {4}|\t)", section, re.M))
        self.assertEqual([span for span in re.findall(r"`([^`]*)`", section) if re.search(r"\s", span)], [])
        self.assertEqual(hashlib.sha256(section.encode()).hexdigest(), CANNOT_APPROVE_SHA256)


class Notes(unittest.TestCase):
    """A Release's notes: the squash subjects since the Release before it, grouped by area (issue 1093)."""

    def test_the_notes_list_each_subject_once_under_its_area_in_the_order_merged(self):
        subjects = ["kernel: hold an item while its issue is held (#850) (#901)",
                    "azure: refuse malformed answers (#390, part 3 of 3) (#1087)",
                    "Trial P-73: one request takes 50 annotations (#1030) (#1031)",
                    "kernel: count implementing rounds apart (#1038, part 1 of 4) (#1058)",
                    ".github: add a pull request template (#1072)",
                    "kernel: no issue here (#1100)", ".github: add an issue form (#1094) (#1101)"]
        said = notes.notes(subjects, "factory/v0.1.19", "factory/v0.1.18")
        self.assertEqual(said, "\n".join([
            "## factory/v0.1.19", "", "7 changes since factory/v0.1.18.",
            "", "### .github", "", "- add an issue form (#1094) (#1101)",
            "", "### azure", "", "- refuse malformed answers (#390, part 3 of 3) (#1087)",
            "", "### kernel", "", "- hold an item while its issue is held (#850) (#901)",
            "- count implementing rounds apart (#1038, part 1 of 4) (#1058)",
            "", "### Other changes", "", "- Trial P-73: one request takes 50 annotations (#1030) (#1031)",
            "- .github: add a pull request template (#1072)", "- kernel: no issue here (#1100)"]) + "\n")
        # One change is one, and none is none, with no heading for an area or for the others that has nothing.
        self.assertIn("1 change since", notes.notes(["kernel: hold it (#1) (#2)"], "factory/v0.1.1", "factory/v0.1.0"))
        # No subject at all is a history that was not read: a cut has at least one commit.
        with self.assertRaises(ValueError):
            notes.notes([], "factory/v0.1.1", "factory/v0.1.0")
        self.assertNotIn("Other changes", notes.notes(["kernel: hold it (#1) (#2)"], "factory/v0.1.1", "factory/v0.1.0"))
        # A subject with a capital area, no space, no issue or no pull request is listed as it is.
        for odd in ("Kernel: hold it (#1) (#2)", "kernel:hold it (#1) (#2)", "kernel: hold it (#2)", "kernel: hold it (#1)",
                    "kernel: hold it (#1) (#2) x", "kernel:  (#1) (#2)", "kernel: hold it(#1) (#2)", "kernel: hold it (#0) (#2)",
                    "kernel: hold it (#1) (#0)"):
            self.assertIn("### Other changes\n\n- %s\n" % odd, notes.notes([odd], "factory/v0.1.1", "factory/v0.1.0"), odd)
        # Surrounding spaces are not part of a subject.
        self.assertIn("### kernel\n\n- hold it (#1) (#2)\n", notes.notes(["  kernel: hold it (#1) (#2) "],
                                                                            "factory/v0.1.1", "factory/v0.1.0"))
        # Only Releases are named, and a subject is one line of text.
        for release, previous in (("factory/v0-next", "factory/v0.1.0"), ("factory/v0.1.1", "v0.1.0"), ("", "factory/v0.1.0")):
            with self.assertRaises(ValueError):
                notes.notes([], release, previous)
        # A subject is shown literally: markup is escaped and a mention notifies no one.
        said = notes.notes(["kernel: hold <!-- x --> [a](b) `c` *d* @ada @org/team (#1) (#2)", "<img src=x> @bob"],
                           "factory/v0.1.1", "factory/v0.1.0")
        self.assertIn("- hold \\<\\!-- x --\\> \\[a\\](b) \\`c\\` \\*d\\* @\u2060ada @\u2060org/team (#1) (#2)\n", said)
        self.assertIn("- \\<img src=x\\> @\u2060bob\n", said)
        self.assertNotRegex(said, r"@[A-Za-z0-9]")
        # A character reference is shown as typed, so it neither renders nor makes a mention; a subject that would open
        # a block (a heading, a quote, a list item, a numbered one, a rule) shows its first mark escaped; an area's heading
        # is literal too; and an issue's number stays a link.
        said = notes.notes(["api_v1_auth: a &lt;b&gt; &#64;ada (#1) (#2)", "# old change", "> quoted", "- dash", "+ plus",
                            "1. one", "10) ten", "=== rule", ".github: x (#3) (#4)"], "factory/v0.1.1", "factory/v0.1.0")
        self.assertIn("### api\\_v1\\_auth\n\n- a \\&lt;b\\&gt; \\&#64;ada (#1) (#2)\n", said)
        self.assertIn("### .github\n\n- x (#3) (#4)\n", said)
        for shown in ("\\# old change", "\\> quoted", "\\- dash", "\\+ plus", "1\\. one", "10\\) ten", "\\=== rule"):
            self.assertIn("\n- %s\n" % shown, said)
        self.assertNotIn("\\#1", said)
        for subject in ("", "  ", "a\nb", "a\rb", "a\u2028b", "a\x85b", None, 3):
            with self.assertRaises(ValueError):
                notes.notes([subject], "factory/v0.1.1", "factory/v0.1.0")
        # The desk's command reads stdin, skips blank lines, and says why it cannot print notes.
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(notes.main(["factory/v0.1.1", "factory/v0.1.0"], io.StringIO("kernel: hold it (#1) (#2)\n\n")), 0)
        self.assertEqual(printed.getvalue(), notes.notes(["kernel: hold it (#1) (#2)"], "factory/v0.1.1", "factory/v0.1.0"))
        # What goes wrong is said on stderr, never in the notes; a subject is one line as git prints it, so one that holds
        # another kind of break refuses rather than becoming two.
        for argv, given, code, said in ((["factory/v0-next", "factory/v0.1.0"], "kernel: hold it (#1) (#2)\n", 1, "both names"),
                                        (["factory/v0.1.1", "factory/v0.1.0"], "", 1, "no subject was given"),
                                        (["factory/v0.1.1", "factory/v0.1.0"], "docs: a\u2028b (#1) (#2)\n", 1, "one line"),
                                        (["factory/v0.1.1"], "", 2, "usage")):
            with contextlib.redirect_stdout(io.StringIO()) as printed, contextlib.redirect_stderr(io.StringIO()) as told:
                self.assertEqual(notes.main(argv, io.StringIO(given)), code)
            self.assertEqual(printed.getvalue(), "")
            self.assertIn(said, told.getvalue())
        # The module run as the desk runs it exits with what main returns.
        ran = subprocess.run([sys.executable, "-B", "-m", "release.notes", "factory/v0-next", "factory/v0.1.0"], input="",
                             capture_output=True, text=True, cwd=str(ROOT), timeout=60)
        self.assertEqual((ran.returncode, ran.stdout), (1, ""))
        ran = subprocess.run([sys.executable, "-B", "-m", "release.notes", "factory/v0.1.1", "factory/v0.1.0"],
                             input="kernel: hold it (#1) (#2)\n", capture_output=True, text=True, cwd=str(ROOT), timeout=60)
        self.assertEqual((ran.returncode, ran.stdout), (0, notes.notes(["kernel: hold it (#1) (#2)"], "factory/v0.1.1",
                                                                       "factory/v0.1.0")))


if __name__ == "__main__":
    unittest.main()
