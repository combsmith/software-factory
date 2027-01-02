"""Seeded simulation. The seeds are fixed, so this check cannot fail at random."""
from __future__ import annotations

import os
import pathlib
import re
import unittest
from unittest import mock

from kernel import terms
from kernel.decide import decide
from sim import world
from sim.world import World
from tests import test_transitions
from tools.hooks import protected

# Fixed seeds: the required check cannot fail at random. SIM_SEEDS shortens a local run.
SEEDS = range(1, 1 + int(os.environ.get("SIM_SEEDS", "300")))
# The first Maintainer's world that waits for its author on a Lens's thread and merges on a person's third mend, and
# the first that merges with no mend, and the first with an acceptance contract that merges after a mend, which the
# contract's person approved again at the mended head (test_a_world_a_person_mends_once_the_faults_stop_merges_or_holds).
MENDED_SEED, UNMENDED_SEED, CONFIRMED_SEED = 15, 11, 31
# The first seed whose Hold takes a queued item out, the first whose lost approval does since a killed Run may leave no
# outcome (issue 286), the first whose open gate does, and the first that shows another App's check under a Lens's
# name, since only an agent's pull request is mended by a Role (issue 824)
# (test_the_seeds_take_a_pull_request_out_of_the_queue_for_each_cause); the first of each world on which a
# newer Run cancels the one waiting (a_run_waits_its_turn); and the first whose review left a criterion uncovered until
# its attempts held the item (test_the_seeds_serve_a_review_that_left_a_criterion_uncovered).
HOLD_SEED, LOST_SEED, GATE_SEED, APP_SEED, LANE_SEED, ISSUE_LANE_SEED, UNCOVERED_SEED = 1, 237, 351, 57, 2, 54, 221
# The first seed on which a Lens's review is asked again on unchanged content, the head pushed past it with the diff as
# it was while its thread stands (test_the_seeds_push_a_head_that_leaves_the_diff_as_it_was_and_ask_a_lens_again).
AGAIN_SEED = 261
# The first seed on which a push deletes the contract, past a run of forty seeds such as the mutation check's
# (test_the_seeds_serve_items_with_an_acceptance_contract_and_without).
DELETED_SEED = 47
# A seed past 40 that serves its case, for at least every case of that test that falls on three seeds or fewer in 1 to
# 40. A run of forty seeds then has one more, and the test holds each to its case, so a world change that moves it fails
# at 300 too (issue 1505). The test finds the thin cases itself, so a case that grows thin needs a witness here.
WITNESSES = {"acceptance_evidence_missing": 45, "acceptance_needs_person": 182, "acceptance_failed": 91,
             "contract_changed": 63,
             "the push changed the contract": DELETED_SEED, "the push deleted the contract": DELETED_SEED,
             "another workflow gave a result": 45, "another App gave a result": 59,
             "the reporter's check gave a result": 42}
# Seeds on which the item is a dependency update with no acceptance contract: to a workflow's pin, and to neither list.
DEPENDENCY_ON_THE_LIST, DEPENDENCY_OFF_THE_LIST = 4, 34


class Roll:
    """A generator that always draws 0.0: every chance taken, in a fixed order."""
    def random(self):
        return 0.0


class Never:
    """A generator that always draws 1.0: no chance taken."""
    def random(self):
        return 1.0


def queued() -> World:
    """An agent's pull request in the merge queue, approved, reviewed and with every check passing."""
    w = World(2, faults=False, people=False)
    w.checks = dict.fromkeys(w.checks, "success")
    w.runs.append({"run": "r0", "item": dict(world.ITEM), "role": "pr-review", "intent": "review-change",
                   "content_id": w.cid(), "status": "completed", "conclusion": "success", "outcome": None,
                   "started_at": w.now(), "began_at": w.now()})
    w.reviews.append({"by": dict(world.MACHINE),
                      "state": "approved", "commit": "c1", "content_id": w.cid(), "submitted_at": w.now(),
                      "dismissed_by": None, "dismissed_from": None})
    w.queue, w.rng = True, Roll()
    w.minute += 1
    w.starts()
    return w


def reviewed(w: World) -> World:
    """The world with every check passing and every model Lens's review of this content succeeded."""
    w.checks = dict.fromkeys(w.checks, "success")
    for lens in world.CONFIG["required_lenses"]["model"]:
        w.runs.append({"run": "r%d" % len(w.runs), "item": dict(world.ITEM), "role": lens, "intent": "review-change",
                       "content_id": w.cid(), "status": "completed", "conclusion": "success", "outcome": None,
                       "started_at": w.now(), "began_at": w.now()})
    w.minute += 1
    w.starts()
    return w


class Simulation(unittest.TestCase):
    def test_invariants_hold_under_faults(self):
        made, stopped, readings, writers = set(), set(), set(), set()
        for seed in SEEDS:
            world = World(seed)
            writers.add(world.last_writer is None)
            for _ in range(250):
                world.step()
            made |= world.made
            stopped |= set(world.stopped)
            if world.paused_passes:
                readings.add(world.pause_reading)
        # Some worlds start with no writer's action, and some pause for a span, or cannot read the Pause for one: in
        # those passes a Run and an approval were each held back (decision 0003).
        self.assertEqual(writers, {True, False})
        self.assertEqual(readings, {True, None})
        self.assertLessEqual({"admit", "issue_approval"}, stopped)
        # Each change of State the seeds make, and who made it, is one the exploration of every change finds too: what
        # the world reaches and the exploration does not is a gap in the exploration.
        # It holds at any number of seeds; that each of a person, a Lens, the Factory and the platform changes a State
        # is held by the exploration, which needs no seeds.
        found, _ = test_transitions.explored()
        self.assertEqual(sorted(made - set(found)), [])

    def test_a_run_begins_when_its_lane_starts_it_and_never_if_cancelled_while_it_waited(self):
        # trials/P-64.json (a_run_begins_with_its_job, decision 0204): a Run's record says when it was made; it says
        # when it began only once its lane has started it, a step after it was made at the least, and null where its
        # group cancelled it while it waited. One that started and found itself superseded began all the same. The
        # approving act and the queue App's resolution wait in no lane here: they begin as they are made.
        seen, at_once = set(), (terms.ISSUE_APPROVAL, terms.RESOLVE_THREAD)
        for seed in SEEDS:
            w, said = World(seed), {}
            for _ in range(250):
                waited = {r["run"] for r in w.runs if r["status"] == "queued"}
                w.step()
                for r in w.runs:
                    kind = ("waiting" if r["status"] == "queued"
                            else "never" if (r["conclusion"], r["outcome"]) == ("cancelled", "superseded")
                            else "at once" if r["intent"] in at_once else "superseded" if r["outcome"] == "superseded"
                            else "began")
                    seen.add(kind)
                    # What a Run's record once says of its beginning, it says at every later step.
                    if "began_at" in r:
                        self.assertEqual(said.setdefault(r["run"], r["began_at"]), r["began_at"], (seed, r))
                    if kind == "waiting":
                        self.assertNotIn("began_at", r, (seed, r))
                    elif kind == "never":
                        self.assertIsNone(r.get("began_at", "none"), (seed, r))
                    elif kind == "at once":
                        self.assertEqual(r.get("began_at"), r["started_at"], (seed, r))
                    else:
                        self.assertGreater(r.get("began_at") or "", r["started_at"], (seed, r))
                        # The step that took it out of its lane is when it began, to the minute.
                        self.assertTrue(r["run"] not in waited or r["began_at"] == w.now(), (seed, r, w.now()))
        self.assertEqual(seen, {"waiting", "never", "at once", "superseded", "began"})

    def test_a_newer_run_cancels_the_one_waiting_in_each_world(self):
        # trials/P-44.json (a_run_waits_its_turn): in the item's concurrency group one Run is in progress and at most one
        # waits; a newer Run cancels the one waiting, which never starts, and never the one running. A cancelled Run is
        # read as superseded, so it is no attempt. The pull request's world and the issue's alike.
        from sim.issues import IssueWorld
        for make in (lambda: World(2, faults=False, people=False), lambda: IssueWorld(2, faults=False, people=False)):
            w = make()
            w.runs.clear()
            base = {"item": dict(world.ITEM), "role": "pr-review", "intent": "review-change", "content_id": "c",
                    "conclusion": None, "outcome": None, "started_at": "2026-10-21T00:00:00Z"}
            w.runs.append(dict(base, run="r0", status="in_progress"))
            for n in (1, 2, 3):
                w.enqueue(dict(base, run="r%d" % n, status="queued"))
            got = [(r["run"], r["status"], r["conclusion"], r["outcome"]) for r in w.runs]
            self.assertEqual(got, [("r0", "in_progress", None, None),
                                   ("r1", "completed", "cancelled", "superseded"),
                                   ("r2", "completed", "cancelled", "superseded"),
                                   ("r3", "queued", None, None)], type(w).__name__)
            # With nothing in progress, the first Run queued holds the group and is never cancelled; only one waiting
            # behind it is, and then it starts first.
            w.runs.clear()
            for n in (0, 1, 2):
                w.enqueue(dict(base, run="r%d" % n, status="queued"))
            got = [(r["run"], r["status"], r["conclusion"]) for r in w.runs]
            self.assertEqual(got, [("r0", "queued", None), ("r1", "completed", "cancelled"), ("r2", "queued", None)],
                             type(w).__name__)
        # Each world queues its Runs through enqueue(): on a pinned seed of each, a newer Run cancels the one waiting.
        for w in (World(LANE_SEED), IssueWorld(ISSUE_LANE_SEED)):
            for _ in range(250):
                w.step()
            self.assertTrue(any("cancelled by its concurrency group" in line for line in w.trace), type(w).__name__)

    def test_a_change_of_state_in_the_first_step_is_checked(self):  # I-12
        # The world starts from the State the Kernel gives it, so the first change is checked like any other.
        w = World(1, faults=False, people=False)
        self.assertEqual((w.true_state, w.made), ("verifying", set()))
        w.label(terms.LABEL_HOLD, world.MAINTAINER)
        w.caused("human")
        self.assertEqual(w.made, {("verifying", "held", "human")})
        w = World(1, faults=False, people=False)
        w.label(terms.LABEL_HOLD, world.AUTHOR_APP)
        with mock.patch.object(world, "DECLARED", world.DECLARED - {("verifying", "held", "factory")}):
            self.assertRaises(world.Broken, w.caused, "factory")
        w = World(1, faults=False, people=False)
        w.pr_state = "closed"
        w.caused("human")
        self.assertEqual(w.made, {("verifying", "closed", "human")})

    def test_each_act_that_settles_the_world_is_checked_on_its_own(self):  # I-12
        # The Maintainer ends a Hold, then resolves their thread: two changes of State, each checked, not the one they
        # make together.
        w = queued()
        w.queue = False
        w.label(terms.LABEL_HOLD, world.MAINTAINER)
        w.open_thread()
        w.starts()
        self.assertEqual(w.true_state, "held")
        w.settle(steps=0)
        self.assertEqual(w.made, {("held", "addressing", "human"), ("addressing", "converged", "human")})

    def test_every_change_of_state_is_checked_with_who_made_it(self):  # I-12
        # The queue merges an item: the world records the transition as the platform's, and checks it is declared so.
        w = queued()
        w.read = w.unstamped(w.facts())
        w.caused("factory")
        w.platform()
        self.assertEqual((w.pr_state, w.made), ("merged", {("queued", "merged", "platform")}))
        # Had the Lifecycle declared it as anyone else's, the invariant breaks.
        w = queued()
        w.read = w.unstamped(w.facts())
        w.caused("factory")
        with mock.patch.object(world, "DECLARED", world.DECLARED - {("queued", "merged", "platform")}):
            self.assertRaises(world.Broken, w.platform)
        # Someone with no write access is nobody the Lifecycle names: a comment of theirs changes nothing, and any
        # change of State put down to them breaks the invariant.
        w = queued()
        w.caused("factory")
        w.stranger_comments()
        w.caused(w.by_of(world.STRANGER))
        self.assertEqual((w.by_of(world.STRANGER), w.made), ("stranger", set()))
        w.queue = False
        self.assertRaises(world.Broken, w.caused, w.by_of(world.STRANGER))

    def test_the_seeds_serve_a_maintainers_and_an_agents_pull_request(self):
        # The Maintainer's own pull request, where their review is refused, an agent's, which they review, and a
        # dependency bot's update.
        classes = {World(seed).facts()["class"] for seed in SEEDS}
        self.assertEqual(classes, {"maintainer", "agent", "dependency"})

    def test_the_seeds_change_the_list_by_a_role_the_dependency_bot_and_the_maintainer(self):  # I-45
        # A Role's fix Run touches a Lens's input, the dependency bot a workflow's pin, the Maintainer the brakes'
        # limits; and the list is read short now and then, or, said to be whole, leaves a path out, which the
        # Maintainer is shown. Every invariant holds, I-45 among them.
        by, short, left = set(), False, False
        for seed in SEEDS:
            w = World(seed)
            for _ in range(250):
                w.step()
            by |= w.listed_by
            short = short or any("the paths were read short" in line for line in w.trace)
            left = left or any("pass: None paths_unreadable -> defer" in line for line in w.trace)
        self.assertEqual(by, {"role", "dependency", "maintainer"})
        self.assertTrue(short and left)
        # The dependency bot's update to a workflow's pin, its checks passed, is reviewed before the machine user
        # approves it; the same update to a path on neither list is approved with no review.
        for seed, listed in ((DEPENDENCY_ON_THE_LIST, True), (DEPENDENCY_OFF_THE_LIST, False)):
            w = World(seed, faults=False, people=False)
            self.assertEqual((w.cls, w.on_the_list(w.changed)), ("dependency", listed), seed)
            w.checks = dict.fromkeys(w.checks, "success")
            w.starts()
            w.poll()
            self.assertEqual([r["intent"] for r in w.runs], ["review-change"] if listed else ["issue-approval"], seed)
            if listed:
                w.runs[-1].update(status="completed", conclusion="success")
                w.caused("lens")
                w.poll()
            self.assertEqual([rv["by"]["kind"] for rv in w.reviews], ["machine_user"], seed)
        # The world's paths on the list are the hooks' too, and those off it are on neither list.
        self.assertEqual([p for p, _ in protected.listed(protected.load(), list(world.ON_THE_LIST.values()))],
                         list(world.ON_THE_LIST.values()))
        for path in world.OFF_THE_LIST.values():
            self.assertFalse(any(protected.entries([(p, "")])[0][3].match(path) for p in world.CONFIG["protected_paths"]),
                             path)
        # Had the Kernel let a dependency update to a workflow pin converge with no review, the invariant breaks.
        w = World(DEPENDENCY_ON_THE_LIST, faults=False, people=False)
        w.checks = dict.fromkeys(w.checks, "success")
        w.starts()
        with mock.patch.dict(world.CONFIG, protected_paths=["lifecycle/"]):
            self.assertRaises(world.Broken, w.poll)

    def test_every_actors_write_access_is_read_from_the_permission(self):  # issue 299, decision 0048
        # The pull request's world serves each person's permission, the machine user's among them, and builds every
        # actor's write access from it, as the port does, with its own copy of the rule: a label event's, a review's and
        # a thread's actor alike, and whoever the world asks is a person.
        from adapters import timeline
        self.assertEqual((set(world.WRITE_ACCESS), set(world.PERMISSIONS.values()) - timeline.PERMISSIONS),
                         (timeline.WRITE, set()))
        self.assertNotIn("adapters", pathlib.Path(world.__file__).read_text())
        w = World(1, faults=False, people=False)
        w.events.append({"label": "factory:hold", "action": "labeled", "by": dict(world.COLLEAGUE), "at": w.now()})
        w.reviews.append({"by": dict(world.MACHINE), "state": "approved", "commit": "c1", "content_id": w.cid(),
                          "submitted_at": w.now(), "dismissed_by": None, "dismissed_from": None})
        w.threads.append({"id": "PRRT_299", "resolved": True, "opened_by": dict(world.COLLEAGUE),
                          "resolved_by": dict(world.COLLEAGUE), "category": "human", "severity": None,
                          "opened_at": w.now()})
        for permission, writes in (("admin", True), ("maintain", True), ("write", True), ("triage", False),
                                   ("read", False), ("none", False)):
            with mock.patch.dict(world.PERMISSIONS, {world.COLLEAGUE["name"]: permission,
                                                     world.MACHINE["name"]: permission}):
                facts = w.facts()
                self.assertEqual((facts["label_events"][-1]["by"]["can_write"], facts["reviews"][-1]["by"]["can_write"],
                                  facts["threads"][-1]["opened_by"]["can_write"],
                                  facts["threads"][-1]["resolved_by"]["can_write"], w.is_person(world.COLLEAGUE)),
                                 (writes,) * 5, permission)
                # The approver's approval stands in the world's own reading only while the approver can write, as the
                # Kernel reads it.
                self.assertEqual("no standing approval" in w.objections(), not writes, permission)
        # A login the world serves no permission for writes nothing; an App's is left as the world made it.
        w.events.append({"label": "factory:hold", "action": "labeled", "by": dict(world.COLLEAGUE, name="someone"),
                         "at": w.now()})
        w.events.append({"label": "factory:hold", "action": "labeled", "by": dict(world.IMPOSTOR), "at": w.now()})
        self.assertEqual([e["by"]["can_write"] for e in w.facts()["label_events"][-2:]], [False, True])
        # A Lens's App, which opens and resolves its threads, is an App too: no permission is read for it.
        w.threads.append({"id": "PRRT_lens", "resolved": True, "opened_by": dict(world.REVIEWER_APP),
                          "resolved_by": dict(world.REVIEWER_APP), "category": "functional", "severity": "major",
                          "opened_at": w.now()})
        lens = w.facts()["threads"][-1]
        self.assertEqual((lens["opened_by"], lens["resolved_by"]), (world.REVIEWER_APP, world.REVIEWER_APP))

    def test_a_seed_replays_exactly(self):
        traces = []
        for _ in range(2):
            world = World(7)
            for _ in range(200):
                world.step()
            traces.append(world.trace)
        self.assertEqual(traces[0], traces[1])
        self.assertTrue(traces[0])

    def test_a_stall_shows_whoever_comments_and_only_while_passes_run(self):  # I-1, I-28
        # A required check never reports, and a stranger comments every ten minutes. The world counts the wait itself,
        # and each pass checks the Kernel against that count: a comment does not hide the stall, and a lost tick
        # starts the count again.
        w = World(2, faults=False, people=False)
        silent = sorted(w.checks)[0]
        for lens in w.checks:
            if lens != silent:
                w.checks[lens], w.completed[lens] = "success", w.now()
        seen = {}
        for minute in range(1, 101):
            w.minute = minute
            if minute % 10 == 0:
                w.stranger_comments()
            if minute == 60:
                w.gap = True       # the poller missed a pass: the next one starts a new chain
            w.poll()
            seen[minute] = decide(w.facts(), w.records(), w.context(), world.CONFIG, w.now())["attention"]
        limit = world.CONFIG["lifecycle"]["stale_after_minutes"]["verifying"]
        for start in (0, 60):
            self.assertEqual((seen[start + limit], seen[start + limit + 1]), ("review", "stale"), start)

    def test_work_is_never_lost_once_faults_stop(self):  # I-1
        for seed in SEEDS:
            world = World(seed)
            for _ in range(150):
                world.step()
            last = world.settle()
            # A check with no verdict that a person has not run again waits for that person, and says so.
            stuck = last["reason"] == "check_unreadable" and last["attention"] == "needs_you"
            # A pull request the Factory did not open waits for its author, a person, to mend it (issue 824).
            resting = last["state"] in ("merged", "held") or stuck or world.waits_for_its_author(last) \
                or self.rests_on_a_ruling(world, last)
            self.assertTrue(resting, "seed %d rests in %s (%s)\n%s" % (
                seed, last["state"], last["reason"], "\n".join(world.trace[-15:])))

    def test_an_approval_that_never_lands_is_bounded(self):  # I-8
        self.rests_on_its_bound(dict(approval_fails="item"), "attempts_exhausted")

    def test_an_approval_killed_with_no_outcome_is_bounded(self):  # I-8, issue 595
        # Killed with its apply, it leaves no outcome: it counts toward max_attempts all the same (issue 286).
        w = World(SEEDS[0], approval_fails="killed")
        for _ in range(250):
            w.step()
        killed = [r for r in w.runs if r["intent"] == terms.ISSUE_APPROVAL and r["status"] == "completed"]
        self.assertTrue(killed)
        self.assertEqual({(r["conclusion"], r["outcome"]) for r in killed}, {("failure", None)})
        self.rests_on_its_bound(dict(approval_fails="killed"), "attempts_exhausted")

    def test_an_approval_that_keeps_failing_for_the_environment_is_bounded(self):  # I-8
        # Not an attempt and never an act: the Run ceiling bounds it.
        self.rests_on_its_bound(dict(approval_fails="environment"), "run_ceiling")

    def test_a_queue_that_ejects_every_time_is_bounded(self):  # I-8
        self.rests_on_its_bound(dict(queue_merges=False), "act_ceiling")

    @staticmethod
    def rests_on_a_ruling(w: World, last: dict) -> bool:
        """The one wait for a person `settle` leaves standing: it resolves each person's thread, and the world makes
        no conflict, so the Factory's own item resting on either is work lost (issue 2763)."""
        return w.waits_for_a_person(last) and last["reason"] == "adjudication_needs_person"

    def rests_on_its_bound(self, world: dict, reason: str):
        """A world that never ends on its own stops on its bound, or earlier on the Run ceiling. One the Factory did not
        open may wait for its author instead, who acts no more once the faults stop (issue 824)."""
        reasons = []
        for seed in SEEDS:
            w = World(seed, **world)
            for _ in range(250):
                w.step()
            last = w.settle()
            if w.waits_for_its_author(last) or self.rests_on_a_ruling(w, last):
                continue
            self.assertEqual((w.pr_state, last["state"]), ("open", "held"), "seed %d: %s\n%s" % (
                seed, last["reason"], "\n".join(w.trace[-15:])))
            # Or on a description edited after the approval, on the Maintainer's own pull request, where GitHub refuses
            # their approval and no other person comes: a Hold only a person ends (decision 0140).
            edited = "description_edited_after_approval" if w.cls == "maintainer" and w.edits is not None else None
            # Or earlier on the rounds, where a Lens's Finding stands through each fix of it (issue 2724).
            self.assertIn(last["reason"], (reason, "run_ceiling", "max_rounds", edited), "seed %d" % seed)
            reasons.append(last["reason"])
        self.assertIn(reason, reasons)

    def test_only_a_writers_action_renews_the_allowance(self):  # I-28
        # The person's last choice resolves the writer's own threads. With none open, nobody acted.
        class Roll:
            def random(self):
                return 0.99

        for human_thread, renewed in ((False, False), (True, True)):
            w = World(1)
            w.minute, w.acts, w.rng = 30, 3, Roll()
            if human_thread:
                w.threads.append({"id": "T0", "resolved": False,
                                  "opened_by": {"kind": "human", "name": "don-petry", "can_write": True},
                                  "category": "human", "severity": None, "resolved_by": None, "opened_at": w.now()})
            before = w.last_writer
            w.person()
            self.assertEqual((w.acts == 0, w.last_writer != before), (renewed, renewed), human_thread)

    def test_an_invariant_not_yet_held_is_noted_until_it_is_held(self):
        w = World(1)
        with mock.patch.object(world, "NOT_YET_HELD", ("test_later",)):
            w.check_unheld(False, "test_later", "a rule")
        self.assertEqual(w.unheld, ["test_later"])
        # Once the rule is held, the same breach raises.
        self.assertRaises(world.Broken, w.check_unheld, False, "test_later", "a rule")

    def test_what_happens_while_queued_takes_the_item_out_before_it_merges(self):  # L-19
        # The Maintainer asks for changes, opens a thread, dismisses the approval or adds a Hold after the item
        # entered the queue. The queue does not wait for a pass (trials/P-2.no-pass.json, issue 677): what comes while
        # queued is merged over, noted and never asserted, unless a pass reads it first and takes it out. A required
        # check that fails keeps the queue from merging at all.
        # Each is made here by hand, so each says who made it. A check that passed fails on this content only on a run a
        # person started again, so its verdict is that person's (the ruling on #38).
        acts = {"changes": lambda w: w.review("changes_requested") or "human",
                "thread": lambda w: w.while_queued("thread") or "human",
                "dismiss": lambda w: w.while_queued("dismiss") or "human",
                "hold": lambda w: w.while_queued("hold") or "human",
                "check": lambda w: w.checks.update({sorted(w.checks)[0]: "failure"}) or "human"}
        for name, act in acts.items():
            w = queued()
            w.caused(act(w))
            w.platform()
            if name == "check":
                self.assertEqual((w.pr_state, w.queue), ("open", True), name)
            else:
                self.assertEqual(w.pr_state, "merged", name)
                self.assertIn("merged before a pass read", "\n".join(w.trace), name)
                w.invariants()      # merged over, and the queue's: no invariant of the Factory's is broken
            # A pass that reads it first takes it out.
            w = queued()
            w.caused(act(w))
            w.poll()
            self.assertEqual((w.pr_state, w.queue), ("open", False), name)
            # Had the queue merged over it once a pass had read it, the invariant breaks.
            w = queued()
            act(w)
            w.read = w.unstamped(w.facts())
            if name == "check":
                w.platform()
                self.assertEqual(w.pr_state, "open", name)
            else:
                self.assertRaises(world.Broken, w.platform)
        # The other side: with nothing in the way, the queue merges on its checks, with or without a pass read, and says
        # nothing was merged over.
        for read in (False, True):
            w = queued()
            if read:
                w.poll()
            w.platform()
            self.assertEqual(w.pr_state, "merged", read)
            self.assertNotIn("merged before a pass read", "\n".join(w.trace), read)

    def test_the_factorys_own_enqueue_holds_what_the_queue_merges_on_alone(self):  # L-19, NFR-4, I-29, I-37
        # The queue merges on its checks alone (issue 677), so whatever the item may not merge over is held at the
        # Factory's own enqueue. A Kernel that enqueues over one breaks there; one that enqueues a clean item does not.
        def enqueue(w):
            d = {"outcome": terms.ACT, "action": "enqueue", "content_id": w.cid(), "reason": "converged"}
            with mock.patch.object(world, "decide", lambda f, r, c, cfg, now: d):
                w.apply_action(d)

        def contract(w):
            w.criteria, w.kinds, w.results, w.head = ["AC-1"], {"AC-1": "test"}, [], w.digest()

        def failed(w):
            for r in w.runs:
                r["conclusion"] = "failure"

        over = {"L-19 enqueued over no standing approval": lambda w: w.while_queued("dismiss"),
                "L-19 enqueued over a writer's open thread": lambda w: w.while_queued("thread"),
                "L-19 enqueued over a required check that failed": lambda w: w.checks.update({sorted(w.checks)[0]: "failure"}),
                "L-19 enqueued over a contract no person approved": contract,
                "I-37 enqueued with no successful review": failed}
        for said, make in over.items():
            w = queued()
            w.queue = False
            make(w)
            self.assertRaisesRegex(world.Broken, said, enqueue, w)
        w = queued()
        w.queue = False
        enqueue(w)
        self.assertTrue(w.queue)

    def test_a_run_listed_unnamed_admits_nothing(self):  # I-46, decision 0036
        # On a seed that lists a new Run unnamed, the pass after its admission reads it among the unidentified Runs and
        # not among the Runs it can name. It may be the Run in flight here, so that pass admits no second review.
        w = World(11, faults=False, people=False)
        self.assertEqual(w.seed % world.UNNAMED_EVERY, world.UNNAMED)
        w.checks = dict.fromkeys(w.checks, "success")
        w.minute += 1
        w.starts()
        w.poll()
        self.assertEqual([(r["intent"], r["status"]) for r in w.runs], [("review-change", "queued")])
        w.minute += 1
        w.poll()
        self.assertEqual(w.trace[-1].split(" ", 1)[1], "pass: verifying run_unidentified -> defer")
        self.assertEqual((len(w.runs), w.unnamed_passes), (1, 1))
        # The pass after it reads the Run by its name, which keeps the item working.
        w.minute += 1
        w.poll()
        self.assertEqual((w.trace[-1].split(" ", 1)[1], len(w.runs)), ("pass: verifying awaiting_review -> nothing", 1))
        # The other side: a seed that lists every Run by its name never reads one unidentified.
        w = World(2, faults=False, people=False)
        w.checks = dict.fromkeys(w.checks, "success")
        w.minute += 1
        w.starts()
        w.poll()
        w.minute += 1
        w.poll()
        self.assertEqual((w.unnamed_passes, w.trace[-1].split(" ", 1)[1]),
                         (0, "pass: verifying awaiting_review -> nothing"))
        # A Kernel that read an unidentified Run as nobody's would admit a second review: the invariant breaks.
        w = World(11, faults=False, people=False)
        w.checks = dict.fromkeys(w.checks, "success")
        w.minute += 1
        w.starts()
        w.poll()
        w.minute += 1
        with mock.patch.object(world, "decide", lambda f, r, c, cfg, now: decide(f, r, dict(c, unidentified_runs=[]),
                                                                                 cfg, now)):
            self.assertRaisesRegex(world.Broken, "I-46", w.poll)

    def test_an_approval_listed_unnamed_is_not_issued_again(self):  # I-46, decision 0036
        # On the same seed an approval's run is read unnamed at the next pass. One that did not land is not yet counted
        # there, so the item still reads as due an approval: that pass defers it, and the pass after issues it again.
        w = reviewed(World(11, faults=False, people=False, approval_fails="item"))
        w.poll()
        # The approval's run is in flight, as on GitHub seconds later: a record the decision reads unnamed never completed.
        approval = w.runs[-1]
        self.assertEqual((approval["intent"], approval["status"], approval["conclusion"]),
                         (terms.ISSUE_APPROVAL, "in_progress", None))
        w.finish_run()
        self.assertEqual(approval["status"], "in_progress")
        w.minute += 1
        w.poll()
        self.assertEqual(w.trace[-1].split(" ", 1)[1], "pass: converged run_unidentified -> defer")
        self.assertEqual(len([r for r in w.runs if r["intent"] == terms.ISSUE_APPROVAL]), 1)
        # Once that pass has read the list, the run's end is recorded.
        self.assertEqual((approval["status"], approval["conclusion"], approval["outcome"]), ("completed", "failure", "item"))
        w.minute += 1
        w.poll()
        self.assertEqual(len([r for r in w.runs if r["intent"] == terms.ISSUE_APPROVAL]), 2)
        # A Kernel that let the approval through while its run is unnamed breaks the invariant.
        w = reviewed(World(11, faults=False, people=False, approval_fails="item"))
        w.poll()
        w.minute += 1
        with mock.patch.object(world, "decide", lambda f, r, c, cfg, now: decide(f, r, dict(c, unidentified_runs=[]),
                                                                                 cfg, now)):
            self.assertRaisesRegex(world.Broken, "I-46", w.poll)

    def test_the_seeds_upload_under_codeqls_tool(self):  # P-36
        # An upload turns CodeQL's success to neutral on the same check run, at any time after it passed, whatever else is
        # pending. It posts no second check, the Kernel approves and queues nothing on that reading, and every invariant holds.
        turned, read = 0, 0

        def recording(f, r, c, cfg, now):
            nonlocal read
            d = decide(f, r, c, cfg, now)
            if [x["conclusion"] for x in f["checks"] if x["name"] == world.CHECKS[world.SCANNING]] == ["neutral"]:
                read += 1
                self.assertNotIn(d.get("action"), ("issue_approval", "enqueue"))
            return d

        with mock.patch.object(world, "decide", recording):
            for seed in sorted(SEEDS):
                w = World(seed)
                for _ in range(250):
                    before, seen = dict(w.checks), len(w.trace)
                    w.step()
                    if any("an upload under its tool" in line for line in w.trace[seen:]):
                        self.assertTrue(w.faults and seed % world.UPLOAD_EVERY == world.UPLOAD, seed)
                        self.assertEqual((before[world.SCANNING], w.checks[world.SCANNING]), ("success", "neutral"), seed)
                        turned += 1
        self.assertTrue(turned)
        self.assertTrue(read)

    def test_the_seeds_edit_the_description_after_the_approval(self):  # decision 0140, P-58
        # On every seed a reviewer App edits the description as the pull request opens, which holds nothing; on one seed
        # in seven an App or the Maintainer edits it again, and an edit after the first approval holds the item until a
        # person approves after it. The Kernel approves and queues nothing on that reading, and every invariant holds.
        edited, held, current = 0, 0, None

        def recording(f, r, c, cfg, now):
            nonlocal held
            d = decide(f, r, c, cfg, now)
            if d.get("reason") == "description_edited_after_approval":
                # Only a seed that edits after opening holds on it: the App's summary as it opens holds nothing.
                self.assertEqual(current % world.EDITS_EVERY, world.EDITS, current)
                held += 1
                self.assertNotIn(d.get("action"), ("issue_approval", "enqueue"))
            return d

        with mock.patch.object(world, "decide", recording):
            for seed in sorted(SEEDS):
                current = seed
                w = World(seed)
                self.assertLess(w.facts()["description_edited_at"], w.now(), seed)
                for _ in range(250):
                    seen = len(w.trace)
                    w.step()
                    if any("edited the description" in line for line in w.trace[seen:]):
                        self.assertTrue(w.faults and seed % world.EDITS_EVERY == world.EDITS, seed)
                        self.assertEqual(w.facts()["description_edited_at"], w.now(), seed)
                        edited += 1
        self.assertTrue(edited)
        self.assertTrue(held)

    def test_the_worlds_reading_of_an_edit_after_the_approval_is_the_kernels(self):  # decision 0140
        # The queue's merge objects to a description edited since the approval in the world's own words, so those words
        # must be the Kernel's anchor: any person's approval is a look, a colleague's too, and one a person dismissed since
        # is taken back; with no machine approval since the look but one before it, the look itself anchors.

        def review(by, at, dismissed_by=None):
            return {"by": dict(by), "state": "dismissed" if dismissed_by else "approved", "commit": "c1",
                    "content_id": "sha256:00c1", "submitted_at": world.World.at(at), "dismissed_by":
                    dict(dismissed_by) if dismissed_by else None, "dismissed_from": "approved" if dismissed_by else None}

        def run(at, intent=terms.ISSUE_APPROVAL, content="sha256:00c1", began="at"):
            # It began when it started, unless it waited in its lane: then at `began`, a minute, or never, None; or
            # its jobs were not read, "unread", and its record says nothing of it.
            began = at if began == "at" else began
            said = {} if began == "unread" else {"began_at": None if began is None else world.World.at(began)}
            return dict({"run": "r%d" % at, "item": dict(world.ITEM), "role": "pr-review", "intent": intent,
                         "content_id": content, "status": "completed", "conclusion": "success", "outcome": None,
                         "started_at": world.World.at(at)}, **said)

        machine, person, colleague = world.MACHINE, world.MAINTAINER, world.COLLEAGUE
        # As the world runs, each machine approval's act starts in its own second: the readings agree as they did.
        for reviews, edited, held in (
                ([review(machine, 15)], 20, True),
                ([review(machine, 15, dismissed_by=person)], 20, True),
                ([review(machine, 15), review(machine, 25)], 20, True),
                ([review(machine, 15), review(colleague, 25)], 20, False),
                ([review(machine, 15), review(person, 25, dismissed_by=colleague)], 20, True),
                ([review(machine, 15), review(person, 25, dismissed_by=world.REVIEWER_APP)], 20, False),
                ([review(machine, 5), review(person, 10)], 12, True),
                ([review(machine, 5), review(person, 10), review(machine, 15)], 10, True),
                # A look before the edit moves the anchor to the first machine approval after it, the last such look.
                ([review(machine, 5), review(person, 10), review(machine, 15)], 12, False),
                ([review(machine, 5), review(person, 8), review(machine, 9), review(person, 10), review(machine, 15)], 12,
                 False),
                ([review(person, 10)], 12, False),
                ([review(machine, 15)], 10, False),
                # In one second no order can be told: an edit in the anchor's second, and an approval in the look's.
                ([review(machine, 15)], 15, True),
                ([review(person, 10), review(machine, 10), review(machine, 15)], 12, True)):
            acts = [run(int(rv["submitted_at"][14:16])) for rv in reviews if rv["by"] == machine]
            self.assertEqual(self.read(reviews, edited, acts), (held, held), (reviews, edited))
        # Issue 608: an approval is dated by the act's Run that read the description, as the Kernel dates it (decision
        # 0158). An act that started before it reaches back; the latest act on its content counts, and no other Run does;
        # with no act, a Run of the item as old as it dates it at its own time, and with none, before every time.
        for runs, edited, held in (
                ([run(12)], 13, True),
                ([run(8), run(12)], 10, False),
                ([run(10), run(13, intent="review-change")], 12, True),
                ([run(10), run(13, content="sha256:00c2")], 12, True),
                ([run(5, intent="review-change")], 10, False),
                # A Run of the item in the approval's own second is as old as it (the Muse read of issue 608's change).
                ([run(15, intent="review-change")], 10, False),
                # A Run made before the approval that waited in its lane and began after it, or never began, is not as
                # old as it (decision 0204, trials/P-64.json); one that began in its second is.
                ([run(5, intent="review-change", began=16)], 10, True),
                ([run(5, intent="review-change", began=None)], 10, True),
                ([run(5, intent="review-change", began="unread")], 10, True),
                ([run(5, intent="review-change", began=15)], 10, False),
                # One said to have begun before it was made, as no run does, is not as old as it either.
                ([run(16, intent="review-change", began=15)], 10, True),
                ([], 10, True),
                ([run(16)], 10, True)):
            self.assertEqual(self.read([review(machine, 15)], edited, runs), (held, held), (runs, edited))

    @staticmethod
    def read(reviews, edited, runs):
        """The world's reading of an edit at `edited` and the Kernel's, from the same reviews and run records."""
        from kernel import derive
        w = World(1, faults=False, people=False)
        w.reviews, w.edited, w.runs = reviews, world.World.at(edited), runs
        anchor = derive.description_anchor(w.facts(), w.edited, runs=w.records())
        return w.edited_since_approval(), anchor is not None and w.edited >= anchor

    def test_the_seeds_end_a_run_on_a_persons_code(self):  # issue 1223
        # A Run killed past its limit may end on a code only a person can mend: on these seeds the item is held for a
        # person, and the world checks at every pass and start that no Run of the Role starts until a person acts.
        for seed in (4, 9):
            w = World(seed)
            for _ in range(250):
                w.step()
            self.assertGreater(w.person_holds, 0, seed)

    def test_the_world_breaks_on_a_run_started_for_a_role_held_for_a_person(self):  # issue 1223
        def held_for(w, module, name, role, intent):
            # A Kernel blind to the Run that ended `person` admits its Role: the world breaks at that pass.
            w.minute += 1
            w.runs.append({"run": "p1", "item": dict(w.facts()["item"]), "role": role, "intent": intent,
                           "content_id": w.cid(), "status": "completed", "conclusion": "failure",
                           "outcome": terms.ENDED_PERSON, "started_at": w.now(), "began_at": w.now(), "minute": w.minute})
            real = getattr(module, name)
            blind = lambda facts, runs, *rest: real(facts, [r for r in runs if r["run"] != "p1"], *rest)
            with mock.patch.object(module, name, blind), \
                    self.assertRaisesRegex(world.Broken, "a Run admitted for a Role held for a person"):
                for _ in range(200):
                    w.step()
        # The world's own reading: the Role's latest Run since a writer acted ended `person`, of those that ran.
        def ran(name, minute, outcome, conclusion="failure"):
            return {"run": name, "role": "pr-review", "status": "completed", "conclusion": conclusion, "outcome": outcome,
                    "started_at": World.at(minute)}
        ended = ran("p1", 10, terms.ENDED_PERSON)
        self.assertTrue(world.held_for_a_person([ended], "pr-review", None))
        self.assertTrue(world.held_for_a_person([ended, ran("s1", 11, "superseded")], "pr-review", World.at(9)))
        self.assertTrue(world.held_for_a_person([ended, ran("c1", 11, None, "cancelled")], "pr-review", None))
        for tied in ([ran("i0", 10, "item"), ended], [ended, ran("i0", 10, "item")]):
            self.assertTrue(world.held_for_a_person(tied, "pr-review", None), [r["run"] for r in tied])
        for runs, role, writer in (([ended, ran("i1", 11, "item")], "pr-review", None), ([ended], "pr-review", World.at(10)),
                                   ([ended], "dev-lead", None)):
            self.assertFalse(world.held_for_a_person(runs, role, writer), (runs, role, writer))
        # A Kernel that let such a Run start would break the world at its start.
        w = World(2, faults=False, people=False)
        w.runs = [dict(ended, item=dict(world.ITEM), intent="review-change", content_id=w.cid()),
                  dict(ended, run="q1", item=dict(world.ITEM), intent="review-change", content_id=w.cid(),
                       status="queued", conclusion=None, outcome=None, started_at=w.now())]
        admits = {"outcome": "admit", "admit": {"role": "pr-review", "intent": "review-change", "content_id": w.cid()}}
        with mock.patch.object(world, "decide", lambda *a: admits), \
                self.assertRaisesRegex(world.Broken, "a Run started for a Role held for a person"):
            w.start_next()
        # And at the pass that admits it, on what the pass read.
        w = World(1, faults=False, people=False)
        held_for(w, world, "decide", "pr-review", "review-change")

    def test_the_seeds_list_a_new_run_unnamed(self):  # I-46, decision 0036
        # On one seed in eight a Run is listed unnamed at the pass after its admission, and that pass defers what it
        # would admit or approve; every invariant holds throughout.
        unnamed, deferred = False, False
        for seed in SEEDS:
            w = World(seed)
            for _ in range(250):
                w.step()
            unnamed = unnamed or w.unnamed_passes > 0
            deferred = deferred or any(line.endswith("run_unidentified -> defer") for line in w.trace)
            self.assertTrue(w.unnamed_passes == 0 or seed % world.UNNAMED_EVERY == world.UNNAMED, seed)
        self.assertTrue(unnamed and deferred, (unnamed, deferred))

    def test_the_seeds_list_a_run_that_never_takes_its_name(self):  # issue 270, decision 0036
        # On one seed in eight a run whose name never resolves is listed unnamed from minute NEVER_FROM: inside the
        # window it defers what a pass would admit, and past it the pass admits as usual and names it as one alert, on
        # every pass after; every invariant holds throughout. Every other seed lists no such run.
        reached = False
        for seed in SEEDS:
            w = World(seed)
            for _ in range(250):
                w.step()
            if seed % world.NEVER_NAMED_EVERY != world.NEVER_NAMED:
                self.assertIsNone(w.never, seed)
                continue
            self.assertIsNotNone(w.never, seed)
            reached = reached or bool(w.alerted)
            self.assertTrue(any("never takes its name" in line for line in w.trace), seed)
        self.assertTrue(reached)

    def test_a_short_read_that_lasts_calls_a_person_in_each_world(self):  # issues 1313 and 1457
        # On one seed in thirteen a list stays read short for longer than the Lifecycle's deferred_after_minutes, and no
        # tick is lost meanwhile. Each pass defers on facts read short and carries since when, and for how many passes,
        # as the Controller does; once that has lasted past both of the Lifecycle's bounds the pass calls a person, and
        # each world's invariant holds on every pass that it does so exactly then. Seeds 9 and 22, the first two it
        # chooses, reach it in both worlds, on these seeds never before the span's first minute and the bound; with no
        # faults, never. On its seeds 9, 22, 48 and 61 a pull request's count is one more than the last pass's while that
        # pass deferred so on the same head, and starts again at one, at the pass's time, after a push or another outcome.
        from sim import issues
        for module, make in ((world, World), (issues, issues.IssueWorld)):
            bound = module.LASTING_FROM + module.CONFIG["lifecycle"]["deferred_after_minutes"]
            for seed in (9, 22):
                self.assertEqual(seed % module.LASTING_EVERY, module.LASTING)
                w = make(seed)
                for _ in range(250):
                    w.step()
                self.assertTrue(w.lasted, (module.__name__, seed))
                self.assertTrue(all(bound < m < module.LASTING_FROM + module.LASTING_FOR for m in w.lasted), w.lasted)
                calm = make(seed, faults=False)
                for _ in range(250):
                    calm.step()
                self.assertEqual(calm.lasted, [], (module.__name__, seed))
        pushed = other = 0
        for seed in (9, 22, 48, 61):
            w = World(seed)
            for _ in range(250):
                w.step()
            for before, now in zip(w.deferrals, w.deferrals[1:]):
                carried = before[4] and before[1] == now[1]
                pushed, other = pushed + (before[4] and not carried), other + (not before[4])
                self.assertEqual(now[2:4], (before[2], before[3] + 1) if carried else (World.at(now[0]), 1), now)
        self.assertTrue(pushed and other, (pushed, other))
        # An issue has no head: its count is one more than the last pass's while that pass deferred so, and starts again
        # at one, at the pass's time, after another outcome.
        carried = other = 0
        for seed in (9, 22):
            w = issues.IssueWorld(seed)
            for _ in range(250):
                w.step()
            for before, now in zip(w.deferrals, w.deferrals[1:]):
                carried, other = carried + before[3], other + (not before[3])
                self.assertEqual(now[1:3], (before[1], before[2] + 1) if before[3] else (World.at(now[0]), 1), now)
        self.assertTrue(carried and other, (carried, other))
        # The span comes on the seeds the constant chooses alone, in each world; in the pull request world, never on a
        # seed that starts another run of a Lens, so that seed 35 still starts a re-run within the first 40.
        for module, make, said, rerun in ((world, World, "the threads were read short", {35}),
                                          (issues, issues.IssueWorld, "the timeline was read short", set())):
            for seed in range(1, 41):
                w = make(seed)
                for _ in range(80):
                    w.step()
                self.assertEqual(any(said in line for line in w.trace), seed % 13 == 9 and seed not in rerun,
                                 (module.__name__, seed))
        # Seed 35 still starts a re-run of an earlier run, and the next seed both constants choose, 87, has no span
        # either, while 61, which RERUNS does not name, has one.
        w = World(35)
        for _ in range(250):
            w.step()
        self.assertTrue(any(re.search(r"and a re-run of run \d+ started run", line) for line in w.trace))
        for seed, span in ((87, False), (61, True)):
            w = World(seed)
            w.minute = world.LASTING_FROM
            self.assertEqual(w.lasting(), span, seed)

    def test_the_worlds_count_of_a_lasting_deferral_is_the_lifecycles(self):  # issue 1457
        # A deferral has lasted at three passes and more than thirty minutes since the latest of its start, the last push
        # and the chain's start; a push given as the read's own time is none, and an issue's facts have no push.
        life = world.CONFIG["lifecycle"]
        self.assertEqual((life["deferred_after_passes"], life["deferred_after_minutes"]), (3, 30))
        at = World.at
        facts = lambda passes, since=0, pushed=None, read=40: {"deferred_passes": passes, "deferred_since": at(since),
                                                                "last_push_at": None if pushed is None else at(pushed),
                                                                "read_at": at(read)}
        for given, minute, chain, lasted in ((facts(3), 31, 0, True), (facts(3), 30, 0, False), (facts(2), 31, 0, False),
                                             (facts(3, pushed=5), 31, 0, False), (facts(3, pushed=5), 36, 0, True),
                                             (facts(3, pushed=31, read=31), 31, 0, True), (facts(3), 31, 1, False),
                                             (facts(3, since=5), 36, 0, True), (facts(3, since=5), 35, 0, False),
                                             ({k: v for k, v in facts(3).items() if k != "last_push_at"}, 31, 0, True)):
            self.assertEqual(world.has_lasted(given, minute, chain, life)[0], lasted, (given, minute, chain))

    def test_the_seeds_read_a_push_missing_from_the_activity(self):  # I-13, I-26, issue 163
        # On one seed in nine the push that left the head is now and then missing from the branch's activity, and the
        # last pusher reads null: that pass defers for the Maintainer, approves, enqueues and admits nothing, and takes
        # a queued item out; every invariant holds throughout. Every other seed never reads one.
        missing, deferred = False, False
        for seed in SEEDS:
            w = World(seed)
            for _ in range(250):
                w.step()
            missing = missing or w.missing_passes > 0
            deferred = deferred or any(line.endswith("pass: None last_pusher_unreadable -> defer") for line in w.trace)
            self.assertTrue(w.missing_passes == 0 or seed % world.MISSING_PUSH_EVERY == world.MISSING_PUSH, seed)
        self.assertTrue(missing and deferred, (missing, deferred))
        # A queued item read so is taken out: `apply` asks the Kernel again on what GitHub holds now, where the entry is
        # back, so the dequeue is refused and the item stays, as a dequeue on a path left out of the list is.
        w = queued()
        # Faults on, with a generator that takes no chance of its own, so only the activity's draw fires.
        w.faults, w.rng, w.activity = True, Never(), Roll()
        w.poll()
        self.assertEqual(([line.split(" ", 1)[1] for line in w.trace[-2:]], w.queue, w.missing_passes),
                         (["pass: None last_pusher_unreadable -> act", "apply: refused, the item changed"], True, 1))
        w.minute += 1
        w.activity = None
        w.poll()
        self.assertEqual(w.trace[-1].split(" ", 1)[1], "pass: queued in_merge_queue -> nothing")
        # A Kernel that read a null last pusher as the author's own push would approve on it: the invariant breaks.
        w = World(world.MISSING_PUSH)
        self.assertIsNotNone(w.activity)
        with mock.patch.object(world, "decide", lambda f, r, c, cfg, now: decide(
                dict(f, last_pusher=f["author"] if f["last_pusher"] is None else f["last_pusher"]), r, c, cfg, now)):
            with self.assertRaisesRegex(world.Broken, "I-13 .* on a last pusher nobody can name"):
                for _ in range(2000):
                    w.step()

    def test_a_pause_admits_nothing_and_stops_every_act(self):  # decision 0003
        # A Hold added to a queued item would take it out. Under a Pause, or one that cannot be read, the dequeue defers
        # and the item is the Maintainer's to see; the first pass after the Pause takes it out.
        for reading in (True, None):
            w = queued()
            w.pause_from, w.pause_reading = w.minute, reading
            w.caused(w.while_queued("hold") or "human")
            w.poll()
            self.assertEqual((w.queue, w.paused_passes, w.stopped), (True, 1, ["dequeue"]), reading)
            w.minute = w.pause_from + world.PAUSE_FOR
            w.poll()
            self.assertFalse(w.queue, reading)
        # A Kernel that let the dequeue through under the Pause breaks the invariant.
        w = queued()
        w.pause_from, w.pause_reading = w.minute, True
        w.caused(w.while_queued("hold") or "human")
        with mock.patch.object(world, "decide", lambda f, r, c, cfg, now: decide(f, r, dict(c, paused=False), cfg, now)):
            self.assertRaises(world.Broken, w.poll)

    def test_under_a_pause_a_spent_count_shows(self):  # decision 0003, issues 158 and 169
        # Seed 297's Runs: a review superseded, three that failed by a fault of the item, and a fourth waiting or none.
        # A Hold of the brakes is a reading and no act, so a count already spent holds the item under a Pause, or one
        # that cannot be read, as it does without one: the Hold shows through unchanged, with a Run in flight or none.
        def review(name, minute, status="completed", conclusion="failure", outcome="item"):
            return {"run": name, "item": dict(world.ITEM), "role": "pr-review", "intent": "review-change",
                    "content_id": w.cid(), "status": status, "conclusion": conclusion, "outcome": outcome,
                    "started_at": w.at(minute)}

        for reading, status in ((True, "queued"), (None, "in_progress")):
            w = World(2, faults=False, people=False)
            w.checks = dict.fromkeys(w.checks, "success")
            w.minute += 6
            spent = [review("r0", 1, outcome="superseded")] + [review("r%d" % i, 1 + i) for i in (1, 2, 3)]
            waiting = review("r4", 5, status=status, conclusion=None, outcome=None)
            w.pause_from, w.pause_reading = w.minute, reading
            f, ctx = w.facts(), w.context()
            why = "paused" if reading else "pause_unreadable"
            for runs in (spent + [waiting], spent):
                d = decide(f, runs, ctx, world.CONFIG, w.now())
                self.assertEqual((d["state"], d["reason"], d["outcome"]), ("held", "attempts_exhausted", "hold"),
                                 (reading, len(runs)))
                w.paused(f, runs, d)
                self.assertEqual(w.stopped, [], reading)   # the Pause held nothing back: the count did
                # A Kernel that let the Pause hide the Hold breaks the invariant, with a Run in flight or none.
                self.assertRaises(world.Broken, w.paused, f, runs,
                                  dict(d, state="verifying", outcome="defer", reason=why, evidence=["pr-review"]))
            # One attempt short, the Pause defers the review it would admit, and that is what it held back.
            d = decide(f, spent[:-1], ctx, world.CONFIG, w.now())
            self.assertEqual((d["outcome"], d["reason"]), ("defer", why))
            w.paused(f, spent[:-1], d)
            self.assertEqual(w.stopped, ["admit"], reading)

    def test_the_pause_falls_due_with_an_approval(self):  # I-7, decision 0003
        # On a seed that pauses, a pass before the Pause that would issue the approval, asked with no Pause, starts the
        # Pause there: the approval is what it holds back.
        w = World(20, faults=False, people=False)
        self.assertIn(w.seed % 5, world.PAUSES)
        self.assertTrue(w.pause_reading)
        reviewed(w)
        w.pause_from = w.minute + 10
        w.poll()
        self.assertEqual(w.pause_from, w.minute)
        self.assertEqual(w.trace[-1].split(" ", 1)[1], "pass: converged paused -> defer")
        self.assertEqual((w.stopped, w.reviews), (["issue_approval"], []))
        # The other side: a seed with no Pause gets none, and the approval is issued.
        w = reviewed(World(2, faults=False, people=False))
        w.poll()
        self.assertEqual((w.pause_from, w.stopped), (None, []))
        self.assertEqual([rv["by"]["kind"] for rv in w.reviews], ["machine_user"])
        # Nor does a pass that would admit a Run, enqueue, or hold the item on a Hold the facts establish move the Pause.
        w = World(20, faults=False, people=False)
        w.checks = dict.fromkeys(w.checks, "success")
        w.minute += 1
        w.starts()
        w.pause_from = w.minute + 10
        w.poll()
        self.assertEqual((w.pause_from, w.stopped), (w.minute + 10, []))
        self.assertEqual([r["intent"] for r in w.runs], ["review-change"])
        w = reviewed(World(20, faults=False, people=False))
        w.reviews.append({"by": dict(world.MACHINE), "state": "approved", "commit": "c1", "content_id": w.cid(),
                          "submitted_at": w.now(), "dismissed_by": None, "dismissed_from": None})
        w.starts()
        w.pause_from = w.minute + 10
        w.poll()
        self.assertEqual((w.pause_from, w.stopped, w.queue), (w.minute + 10, [], True))
        w = reviewed(World(20, faults=False, people=False))
        w.label(terms.LABEL_HOLD, world.MAINTAINER)
        w.starts()
        w.pause_from = w.minute + 10
        w.poll()
        self.assertEqual((w.pause_from, w.trace[-1].split(" ", 1)[1]), (w.minute + 10, "pass: held human_hold -> hold"))

    def test_the_pause_falls_due_with_a_spent_count(self):  # decision 0003, issues 158 and 169
        # Three reviews of this content failed by a fault of the item: the count is spent. On a seed that pauses, a pass
        # before the Pause that holds the item on it starts the Pause there, and the Hold shows through it.
        w = World(20, faults=False, people=False)
        w.checks = dict.fromkeys(w.checks, "success")
        for i in (1, 2, 3):
            w.runs.append({"run": "r%d" % i, "item": dict(world.ITEM), "role": "pr-review", "intent": "review-change",
                           "content_id": w.cid(), "status": "completed", "conclusion": "failure", "outcome": "item",
                           "started_at": w.at(i)})
        w.minute += 6
        w.starts()
        w.pause_from = w.minute + 10
        w.poll()
        self.assertEqual(w.pause_from, w.minute)
        self.assertEqual(w.trace[-1].split(" ", 1)[1], "pass: held attempts_exhausted -> hold")
        self.assertEqual((w.paused_passes, w.stopped), (1, []))

    def test_what_a_pause_holds_back_as_it_begins_is_checked(self):  # I-6, I-20
        # A Kernel that would issue the approval on a held item, or on facts read short, and that under the Pause defers
        # as a converged item would: the pass that starts the Pause checks what it holds back, as every Decision is.
        def careless(f, r, c, cfg, now):
            free = decide(f, r, dict(c, paused=False), cfg, now)
            if free["state"] in (terms.HELD, None):
                if c.get("paused") is False:
                    return dict(free, state=terms.CONVERGED, reason="approval_due", outcome=terms.ACT,
                                action="issue_approval", content_id=f["content_id"])
                return dict(free, state=terms.CONVERGED, reason="paused", outcome=terms.DEFER, evidence=[])
            return decide(f, r, c, cfg, now)

        for case, invariant in (("hold", "I-6"), ("short", "I-20")):
            w = reviewed(World(20, faults=False, people=False))
            if case == "hold":
                w.label(terms.LABEL_HOLD, world.MAINTAINER)
            else:
                read = w.facts
                w.facts = lambda: dict(read(), complete=dict(read()["complete"], reviews=False))
            w.pause_from = w.minute + 10
            with mock.patch.object(world, "decide", careless):
                self.assertRaisesRegex(world.Broken, invariant, w.poll)

    def test_the_evidence_expires_as_the_approval_falls_due(self):  # I-31
        # On a seed with a contract, under faults, the reporter's result on this content expires with its artifact once
        # on each content, as the approval falls due: the pass reads the criterion lacking, and waits for it.
        class Never:
            def random(self):
                return 0.99

        def due(faults):
            w = reviewed(World(17, faults=faults, people=False))
            self.assertEqual((w.criteria, w.pause_from), (["AC-1"], None))
            w.rng = w.judge = Never()
            if not w.agreed():
                w.confirm()
            w.results.append({"criterion": "AC-1", "content_id": w.cid(), "result": "passing",
                              "check": dict(world.REPORTER)})
            w.minute += 1
            w.starts()
            return w

        def approved(w):
            return [rv["content_id"] for rv in w.reviews if rv["by"] == world.MACHINE]

        w = due(True)
        w.poll()
        self.assertEqual((w.results, approved(w)), ([], []))
        self.assertEqual(w.trace[-1].split(" ", 1)[1], "pass: verifying acceptance_evidence_missing -> nothing")
        # The reporter gives it again, and on the same content it does not expire twice: the approval is issued.
        self.assertTrue(w.gives_evidence())
        w.poll()
        self.assertEqual((len(w.results), approved(w)), (1, [w.cid()]))
        # The other side: with faults off, nothing expires, and the approval is issued at once.
        w = due(False)
        w.poll()
        self.assertEqual((len(w.results), approved(w)), (1, [w.cid()]))
        # Nor does anything expire where no approval falls due: the review is admitted, and the result stays.
        w = due(True)
        w.runs = []
        w.starts()
        w.poll()
        self.assertEqual((len(w.results), [r["intent"] for r in w.runs]), (1, ["review-change"]))

    def test_a_dequeue_at_the_act_ceiling_is_the_one_act_past_it(self):  # I-8
        # A required check fails after the item entered the queue, with the acts since a writer at the ceiling. The
        # dequeue stops work, so it is made, and takes the count one past the ceiling.
        ceiling = world.CONFIG["limits"]["max_acts_per_item"]
        w = queued()
        w.acts, w.last_act = ceiling, "enqueue"
        w.checks[sorted(w.checks)[0]] = "failure"
        w.caused("human")     # on a run a person started again: a passing check fails on this content no other way
        w.poll()
        self.assertEqual((w.queue, w.acts, w.last_act), (False, ceiling + 1, "dequeue"))
        w.invariants()
        # Nothing moves it on from there: no approval, no enqueue.
        w.poll()
        self.assertEqual((w.queue, w.acts), (False, ceiling + 1))
        w.invariants()
        # The other side: an act past the ceiling that moves work on breaks the invariant, and so does a second
        # act past it.
        w.last_act = "enqueue"
        self.assertRaises(world.Broken, w.invariants)
        w.acts, w.last_act = ceiling + 2, "dequeue"
        self.assertRaises(world.Broken, w.invariants)

    def test_the_seeds_create_a_check_under_a_lens_name(self):  # issue 439, decision 0104, P-35
        # A job's created check is reached in both forms P-35 recorded: beside a Lens's failure, and alone before its job has
        # a check run. Whatever it concludes no Run or act follows it (the invariant), and the Kernel names it.
        beside, alone, shown = 0, 0, set()

        def recording(f, r, c, cfg, now):
            d = decide(f, r, c, cfg, now)
            if d["reason"] == "check_unreadable":
                shown.update(":".join(e.split(":")[1:]) for e in d["evidence"] if ":" in e)
            return d

        with mock.patch.object(world, "decide", recording):
            for seed in sorted(SEEDS):
                w = World(seed)
                for _ in range(250):
                    seen = len(w.trace)
                    w.step()
                    for line in w.trace[seen:]:
                        found = re.search(r"check (\S+): pending, and a job created", line)
                        # Alone: its job has no check run yet, so the created one is all that has the name, but for
                        # an earlier run's, which stays on the head (trials/P-65.json, issue 749).
                        if found:
                            named = [c for c in w.facts()["checks"] if c["name"] == world.CHECKS[found.group(1)]
                                     and c.get("run_id") in (None, w.run_ids.get(found.group(1)))]
                            self.assertEqual({c["workflow"] for c in named}, {None}, seed)
                    # And once its job has reported, its check run is listed.
                    self.assertEqual({w.checks[lens] for lens in w.not_started} - {"pending"}, set(), seed)
                beside += sum("failure, and a job created" in line for line in w.trace)
                alone += sum("pending, and a job created" in line for line in w.trace)
        self.assertTrue(beside)
        self.assertTrue(alone)
        self.assertIn("from_workflow:unreadable", shown)

    def test_the_seeds_start_another_run_of_a_lens_on_the_head(self):  # issue 749, P-65
        # Another run of a Lens starts on the head by each cause P-65 recorded, on the seeds RERUNS names alone: a push
        # back to it, a reopening, and a re-run of an earlier run, which keeps that run's id. The run it leaves stays beside
        # it: cancelled while in progress, its judging check failed, or as it concluded. The Kernel reads the Lens passing
        # with a cancelled run beside a run that passed, and a completed failure still fails it beside one.
        from kernel import derive
        lenses = {lens["lens"]: lens for lens in world.CONFIG["required_lenses"]["deterministic"]}
        causes, left, passed_over, stuck, seeds = set(), set(), 0, 0, set()

        def recording(f, r, c, cfg, now):
            nonlocal passed_over, stuck
            d = decide(f, r, c, cfg, now)
            for lens in [k for k, file in world.WORKFLOWS.items() if file is not None]:
                mine = [x for x in f["checks"] if x["name"] == world.CHECKS[lens] and x["workflow"] == world.WORKFLOWS[lens]]
                stopped = [x for x in mine if x["suite_conclusion"] == "cancelled"]
                done = [x for x in mine if x["suite_conclusion"] == "success"]
                failed = [x for x in mine if x["suite_conclusion"] == "failure" and x["conclusion"] == "failure"]
                if stopped and done and len(mine) == 2:
                    self.assertEqual(derive.lens_reading(f["checks"], lenses[lens], cfg), "passing", current)
                    passed_over += 1
                if failed and done:
                    stuck += 1
                    self.assertNotIn(d.get("action"), ("issue_approval", "enqueue"), current)
            return d

        with mock.patch.object(world, "decide", recording):
            for current in sorted(SEEDS):
                w = World(current)
                for _ in range(250):
                    w.step()
                for line in w.trace:
                    found = re.search(r"check \S+: run \d+ left (\S+) \((\S+)\), and (.+) started run (\d+)", line)
                    if found:
                        seeds.add(current)
                        again = re.fullmatch(r"a re-run of run (\d+)", found.group(3))
                        if again:
                            self.assertEqual(again.group(1), found.group(4), line)
                        left.add(found.group(1, 2))
                        causes.add(re.sub(r"\d+", "N", found.group(3)))
                        # A run cancelled mid-way leaves its judging check failed; one that had concluded cancelled
                        # already is left as it concluded. Neither passes.
                        if found.group(1) == "cancelled":
                            self.assertIn(found.group(2), ("failure", "cancelled"), line)
        self.assertEqual(causes, {"a push back to the head", "a reopening", "a re-run of run N"})
        self.assertEqual({s % world.RERUNS_EVERY for s in seeds}, {world.RERUNS})
        self.assertIn(("cancelled", "failure"), left)
        self.assertIn(("failure", "failure"), left)
        self.assertTrue(passed_over)
        self.assertTrue(stuck)

    def test_a_created_check_stands_beside_the_lens_run_and_replaces_only_one_created_before(self):  # issue 496
        # A created check and the Lens's own run of one name both stay in its suite (trials/P-35.json); a later created
        # check replaces the earlier one there (trials/P-42.rollup.json); another workflow's or App's stays as well.
        lens = next(k for k in world.APPS if world.WORKFLOWS[k] is not None)
        # Another Lens GitHub Actions runs, whose created check has the same App and no file, but another name.
        neighbour = next((k for k in world.APPS if world.WORKFLOWS[k] is not None and k != lens
                          and world.APPS[k] == world.APPS[lens]), None)
        self.assertIsNotNone(neighbour)
        w = World(sorted(SEEDS)[0])
        w.checks[lens], w.completed[lens] = "failure", w.now()
        other = {"name": world.CHECKS[lens], "app_id": world.IMPOSTOR_APP, "workflow": None, "conclusion": "success",
                 "completed_at": w.now()}
        w.impostors += [dict(other), dict(other, app_id=world.APPS[lens], workflow=world.IMPOSTOR_WORKFLOW)]
        w.create(neighbour)
        w.create(lens)
        first = w.impostors[-1]["completed_at"]
        w.minute += 60
        w.create(lens)
        named = [c for c in w.facts()["checks"] if c["name"] == world.CHECKS[lens]]
        self.assertEqual(sorted(((c["app_id"], c["workflow"], c["conclusion"]) for c in named), key=str),
                         sorted([(world.APPS[lens], world.WORKFLOWS[lens], "failure"), (world.APPS[lens], None, "success"),
                                 (world.IMPOSTOR_APP, None, "success"),
                                 (world.APPS[lens], world.IMPOSTOR_WORKFLOW, "success")], key=str), named)
        created = [c for c in named if c["app_id"] == world.APPS[lens] and c["workflow"] is None]
        self.assertNotEqual(created[0]["completed_at"], first)
        # The other Lens's created check stays: one replaces only its own name's.
        self.assertEqual([c["conclusion"] for c in w.facts()["checks"]
                          if c["name"] == world.CHECKS[neighbour] and c["workflow"] is None], ["success"])

    def test_the_seeds_take_a_pull_request_out_of_the_queue_for_each_cause(self):
        # The faults while queued are reached: a dismissed approval, an open gate and a Hold each take one out.
        # So is another App's passing check under the name of a Lens that failed, which no Run or act may follow, and
        # one from another workflow file of the Lens's own App, which the Kernel shows as from that file.
        causes, impostors, workflows, shown = set(), 0, 0, set()

        def recording(f, r, c, cfg, now):
            d = decide(f, r, c, cfg, now)
            if d["reason"] == "check_unreadable":
                shown.update(e.split(":")[1] for e in d["evidence"] if e.count(":") >= 2)
            return d

        # The first seed whose approval is lost lies past a local run of forty seeds since a killed Run may leave no
        # outcome (issue 286), the first whose gate is open past the default three hundred, and the first that shows
        # another App's check past forty, since only an agent's pull request is mended by a Role (issue 824): each is
        # run as well, so a short run still asks for each cause.
        with mock.patch.object(world, "decide", recording):
            for seed in sorted(set(SEEDS) | {HOLD_SEED, LOST_SEED, GATE_SEED, APP_SEED}):
                w = World(seed)
                for _ in range(250):
                    w.step()
                    # The Lens's own App posts from another file, never the Lens's own, which the Kernel could not
                    # tell from the Lens's run.
                    own = [c for c in w.impostors for lens in world.CHECKS
                           if c["name"] == world.CHECKS[lens] and c["app_id"] == world.APPS[lens]
                           and c["workflow"] == world.WORKFLOWS[lens]]
                    self.assertEqual(own, [], seed)
                causes |= {line.split("(")[-1].rstrip(")") for line in w.trace if "apply: dequeued" in line}
                impostors += sum("another App posted" in line for line in w.trace)
                workflows += sum("another workflow posted" in line for line in w.trace)
        self.assertLessEqual({"approval_lost", "gate_open", "human_hold"}, causes)
        self.assertTrue(impostors)
        self.assertTrue(workflows)
        self.assertLessEqual({"from_app", "from_workflow"}, shown)

    def test_the_seeds_serve_items_with_an_acceptance_contract_and_without(self):  # I-29, I-10, I-31
        # Some worlds carry a contract, and its evidence goes missing for a while, fails, is given twice and disagrees,
        # expires, is read short or unreadable and is left behind on content that changed. Its approval is missing, or
        # withdrawn; a push edits or deletes the contract; another App or workflow gives a result, and a check one for a
        # criterion only a person passes. With every invariant holding, some merge once the faults stop. The others
        # carry none.
        reasons, contracts, notes, behind, merged = set(), set(), set(), False, False
        held = ("acceptance_evidence_missing", "acceptance_needs_person", "acceptance_failed", "acceptance_unreadable",
                "contract_not_approved", "contract_changed")
        happened = ("expired", "a second result", "withdrew the contract's approval", "the push changed the contract",
                    "the push deleted the contract", "another App gave a result", "another workflow gave a result",
                    "the reporter's check gave a result")
        # A push that says it deleted the contract took a contract head away in that step. A short run still asks for
        # one: the first seed it happens on is run as well, and must. So is each witness, and it must serve its case.
        deleted, witnessed, hits = False, set(), []     # hits: each case once for each seed in 1 to 40 serving it
        for seed in sorted(set(SEEDS) | {DELETED_SEED} | set(WITNESSES.values())):
            w = World(seed)
            for _ in range(250):
                said, before = len(w.trace), w.head
                w.step()
                if any("the push deleted the contract" in line for line in w.trace[said:]):
                    self.assertEqual((before is None, w.head), (False, None), seed)
                    deleted = deleted or seed == DELETED_SEED
            contracts.add(w.criteria is not None)
            given = {r for line in w.trace if "pass: " in line for r in held if r in line}
            seen = {n for line in w.trace for n in happened if n in line}
            reasons |= given
            notes |= seen
            witnessed |= {case for case, at in WITNESSES.items() if at == seed and case in given | seen}
            hits += list(given | seen) if seed <= 40 else []
            behind = behind or any(ev["content_id"] != w.cid() for ev in w.results)
            if w.criteria is not None and not merged:
                w.settle()
                merged = w.pr_state == "merged"
        self.assertTrue(deleted, DELETED_SEED)
        self.assertEqual(witnessed, set(WITNESSES))
        self.assertGreater(min(WITNESSES.values()), 40)     # a witness in 1 to 40 adds no seed to a run of forty
        if 40 in SEEDS:
            self.assertLessEqual({case for case in held + happened if hits.count(case) <= 3}, set(WITNESSES))
        self.assertEqual(contracts, {True, False})
        self.assertEqual(reasons, set(held))
        self.assertEqual(notes, set(happened))
        self.assertTrue(behind and merged)

    def test_the_seeds_serve_a_ruleset_that_dismisses_stale_approvals_and_one_that_does_not(self):  # issue 265
        # Under a ruleset that dismisses stale approvals, a push dismisses each standing approval and names the pusher
        # (trials/P-7.json); a person's push so ends the contract's approval, which the person gives again. Under one
        # that does not, an approval stands. Every invariant holds under both, and items merge under both.
        dismissed, ended, stood, merged = False, False, False, {True: False, False: False}
        for seed in SEEDS:
            w = World(seed)
            for _ in range(250):
                w.step()
            if w.dismisses_stale:
                dismissed = dismissed or any(rv["state"] == "dismissed" and rv["dismissed_from"] == "approved"
                                             and rv["dismissed_by"]["name"] in (world.MAINTAINER["name"], world.AUTHOR)
                                             for rv in w.reviews)
                ended = ended or any("the push dismissed the contract's approval" in line for line in w.trace)
            else:
                self.assertFalse(any("the push dismissed" in line for line in w.trace), "seed %d" % seed)
                stood = stood or any(rv["state"] == "approved" and rv["commit"] != "c%d" % w.content for rv in w.reviews)
            if not merged[w.dismisses_stale]:
                w.settle()
                merged[w.dismisses_stale] = w.pr_state == "merged"
        self.assertEqual((dismissed, ended, stood, merged), (True, True, True, {True: True, False: True}))

    def test_a_stale_dismissal_takes_approvals_alone_and_ends_only_the_contracts_own(self):  # issue 265
        # Under a ruleset that dismisses stale approvals, a push dismisses each approval that stands and no other review:
        # a request for changes stays. A person's push ends the contract's approval only when it dismisses the review
        # that carried it: one an App dismissed before, which still stands for the Kernel (L-17), is not ended again.
        seed = next(s for s in range(7, 400) if s % world.DISMISSES_STALE[0] == world.DISMISSES_STALE[1]
                    and World(s).criteria is not None)
        w = World(seed)
        self.assertTrue(w.dismisses_stale)
        w.head = w.digest()
        w.approve_contract(world.COLLEAGUE, commit="c-old")
        held = dict(w.approved)
        w.reviews = [
            {"by": dict(world.COLLEAGUE), "state": "dismissed", "commit": "c-old", "content_id": "sha256:old",
             "submitted_at": w.now(), "dismissed_by": dict(world.AUTHOR_APP), "dismissed_from": "approved"},
            {"by": dict(world.MACHINE), "state": "approved", "commit": "c%d" % w.content, "content_id": w.cid(),
             "submitted_at": w.now(), "dismissed_by": None, "dismissed_from": None},
            {"by": dict(world.MAINTAINER), "state": "changes_requested", "commit": "c%d" % w.content,
             "content_id": w.cid(), "submitted_at": w.now(), "dismissed_by": None, "dismissed_from": None}]
        w.push(world.MAINTAINER["name"], writer=True)
        self.assertEqual([(rv["state"], rv["dismissed_from"], (rv["dismissed_by"] or {}).get("name")) for rv in w.reviews],
                         [("dismissed", "approved", world.AUTHOR), ("dismissed", "approved", world.MAINTAINER["name"]),
                          ("changes_requested", None, None)])
        self.assertEqual(w.approved, held)
        # The review that carried it, standing, is dismissed by the Maintainer's push, and the approval ends.
        w.reviews[0].update(state="approved", dismissed_by=None, dismissed_from=None)
        w.push(world.MAINTAINER["name"], writer=True)
        self.assertIsNone(w.approved)
        # Only that review: its approver's on another commit, or another's on its commit, ends nothing (the
        # second-family read of #357).
        for by, commit in ((world.COLLEAGUE, "c-new"), (world.MACHINE, "c-old")):
            w.approved = dict(held)
            w.reviews = [{"by": dict(by), "state": "approved", "commit": commit, "content_id": w.cid(),
                          "submitted_at": w.now(), "dismissed_by": None, "dismissed_from": None}]
            w.push(world.MAINTAINER["name"], writer=True)
            self.assertEqual(w.approved, held, by["name"])
        # Under a ruleset that does not dismiss stale approvals, the same push leaves each approval standing, and the
        # contract's approval with it.
        w = World(seed)
        w.dismisses_stale = False
        w.head = w.digest()
        w.approve_contract(world.COLLEAGUE)
        held = dict(w.approved)
        w.reviews = [{"by": dict(world.COLLEAGUE), "state": "approved", "commit": held["commit"], "content_id": w.cid(),
                      "submitted_at": w.now(), "dismissed_by": None, "dismissed_from": None}]
        for who in (world.MAINTAINER["name"], world.AUTHOR):
            w.push(who, writer=who == world.MAINTAINER["name"])
        self.assertEqual([(rv["state"], rv["dismissed_by"]) for rv in w.reviews], [("approved", None)])
        self.assertEqual(w.approved, held)

    def test_the_seeds_serve_a_review_that_left_a_criterion_uncovered(self):  # I-37, decision 0029
        # Now and then a review's Result leaves a criterion of its rubric uncovered: `apply` refuses it, so its Run fails
        # by a fault of the item and opens no thread. The same Lens's review of the same content is admitted again, and
        # at its attempts the item is held with those Runs as evidence; every invariant holds throughout.
        again, exhausted, noted = False, False, False

        def uncovered(r: dict) -> bool:
            return r["intent"] == "review-change" and (r["conclusion"], r["outcome"]) == ("failure", "item")

        def recording(f, r, c, cfg, now):
            nonlocal exhausted
            d = decide(f, r, c, cfg, now)
            if d["reason"] == "attempts_exhausted":
                ran = {x["run"]: x for x in r}
                exhausted = exhausted or any(uncovered(ran[e]) for e in d["evidence"])
            return d

        # The first seed that reaches the attempts lies past a local run of eighty seeds since only an agent's pull
        # request is mended by a Role (issue 824): it is run as well.
        with mock.patch.object(world, "decide", recording):
            for seed in sorted(set(SEEDS) | {UNCOVERED_SEED}):
                w = World(seed)
                for _ in range(250):
                    w.step()
                noted = noted or any("left a criterion uncovered" in line for line in w.trace)
                again = again or any(uncovered(r) and any(x["intent"] == "review-change" and x["role"] == r["role"]
                                                          and x["content_id"] == r["content_id"] for x in w.runs[i + 1:])
                                     for i, r in enumerate(w.runs))
        self.assertTrue(noted and again and exhausted, (noted, again, exhausted))

    def test_a_queued_item_whose_evidence_is_gone_is_taken_out_before_it_merges(self):  # I-31
        # GitHub's merge queue knows nothing of the contract. The evidence a queued item converged on is gone, as an
        # artifact is after its retention: the queue merges over it unless a pass reads it first and takes it out.
        class Never:
            def random(self):
                return 0.99

        def gone(w):
            w.criteria, w.kinds, w.results, w.judge, w.head = ["AC-1"], {"AC-1": "test"}, [], Never(), w.digest()
            w.reviews.append({"by": dict(world.COLLEAGUE), "state": "approved", "commit": "c0",
                              "content_id": "sha256:c0c0", "submitted_at": w.at(-1), "dismissed_by": None,
                              "dismissed_from": None})
            w.approve_contract(world.COLLEAGUE, "c0")

        # The queue does not wait for a pass (issue 677): with no pass between, it merges over the evidence gone, and says
        # so; a pass that reads it first takes it out.
        w = queued()
        gone(w)
        w.caused("platform")
        w.platform()
        self.assertEqual(w.pr_state, "merged")
        self.assertIn("merged before a pass read", "\n".join(w.trace))
        w.invariants()
        w = queued()
        gone(w)
        w.caused("platform")
        w.poll()
        self.assertEqual((w.pr_state, w.queue), ("open", False))
        self.assertIn("apply: dequeued (acceptance_evidence_missing)", w.trace[-1])
        # Had the queue merged over it once a pass had read it, the invariant breaks.
        w = queued()
        gone(w)
        w.read = w.unstamped(w.facts())
        self.assertRaises(world.Broken, w.platform)
        # The other side: with the evidence there, on this content, the queue merges, here after a pass has read it.
        w = queued()
        gone(w)
        w.results = [{"criterion": "AC-1", "content_id": w.cid(), "result": "passing", "check": dict(world.REPORTER)}]
        w.poll()
        w.platform()
        self.assertEqual(w.pr_state, "merged")

    def test_every_label_act_in_the_world_takes_its_own_minute(self):  # I-6
        # The world never leans on how a tie is read: a label placed and released in one step, or put back and taken
        # off again, gives each event its own time, and the Kernel reads what the world holds.
        def kernel(w):
            return decide(w.facts(), w.records(), w.context(), world.CONFIG, w.now())

        for name in (terms.LABEL_HOLD, terms.LABEL_HANDS_OFF):
            w = queued()
            w.label(name, world.MAINTAINER)
            w.release()
            self.assertFalse(w.held(), name)
            self.assertNotEqual(kernel(w)["state"], "held", name)
            w.label(name, world.MAINTAINER)
            w.unlabel(name, world.AUTHOR_APP)
            w.release()
            self.assertFalse(w.held(), name)
            self.assertNotEqual(kernel(w)["state"], "held", name)
        for seed in SEEDS:
            w = World(seed)
            for _ in range(250):
                w.step()
            w.settle(steps=0)
            times = [ev["at"] for ev in w.events]
            self.assertEqual(times, sorted(set(times)), seed)

    def test_anyone_else_putting_back_a_persons_hands_off_leaves_it_theirs(self):  # L-17
        # The Maintainer marks the item hands-off; an App takes the label off and adds it again. In the world's words
        # and the Kernel's, it is still the Maintainer's hands-off: the item stays where it is.
        w = queued()
        w.label(terms.LABEL_HANDS_OFF, world.MAINTAINER)
        w.unlabel(terms.LABEL_HANDS_OFF, world.AUTHOR_APP)
        w.label(terms.LABEL_HANDS_OFF, world.AUTHOR_APP)
        self.assertEqual(w.hands_off, "person")
        self.assertEqual(w.objections(), [])
        w.poll()
        self.assertEqual((w.queue, w.trace[-1].split()[-3:]), (True, ["hands_off", "->", "hold"]))
        # The other side: once a person has removed it, an App's is the App's, and read as a Hold.
        w.release()
        w.label(terms.LABEL_HANDS_OFF, world.AUTHOR_APP)
        self.assertEqual(w.hands_off, "app")
        w.poll()
        self.assertIn("apply: dequeued (human_hold)", w.trace[-1])

    def test_what_an_app_does_in_a_persons_place_ends_nothing(self):  # L-17, I-6
        # An App takes the Maintainer's Hold off, adds hands-off, or resolves the Maintainer's thread. On a queued item,
        # each takes it out of the queue; and the seeds reach each, with every invariant holding.
        def unhold(w):
            w.label(terms.LABEL_HOLD, world.MAINTAINER)
            w.unlabel(terms.LABEL_HOLD, world.AUTHOR_APP)

        def resolve(w):
            w.open_thread()
            w.threads[-1].update(resolved=True, resolved_by=dict(world.AUTHOR_APP))

        # Each says who made the change of State: the person's Hold or thread, or the App's hands-off.
        acts = {"unhold": (unhold, "human_hold", "human"),
                "hands-off": (lambda w: w.label(terms.LABEL_HANDS_OFF, world.AUTHOR_APP), "human_hold", "factory"),
                "resolve": (resolve, "gate_open", "human")}
        for name, (act, reason, by) in acts.items():
            w = queued()
            act(w)
            w.caused(by)
            self.assertTrue(w.objections(), name)
            w.poll()
            self.assertEqual(w.queue, False, name)
            self.assertIn("apply: dequeued (%s)" % reason, w.trace[-1], name)
            # Had the queue merged over it once a pass had read it, the invariant breaks.
            w = queued()
            act(w)
            w.read = w.unstamped(w.facts())
            self.assertRaises(world.Broken, w.platform)
        # The other side: the Maintainer's own hands-off leaves the item where it is, and the Maintainer ends each.
        w = queued()
        w.label(terms.LABEL_HANDS_OFF, world.MAINTAINER)
        w.poll()
        self.assertEqual((w.queue, w.trace[-1].split()[-3:]), (True, ["hands_off", "->", "hold"]))
        w.release()
        self.assertFalse(w.held())
        seen = set()
        for seed in SEEDS:
            w = World(seed)
            for _ in range(250):
                w.step()
            seen |= {line.split(" ", 1)[1].rstrip("T0123456789 ") for line in w.trace if " an App " in line}
        self.assertEqual(seen, {"an App took the Hold off", "an App added hands-off",
                                "an App resolved the Maintainer's thread"})

    def test_only_a_pull_request_the_factory_did_not_open_waits_for_its_author(self):  # issue 824, decision 0216
        # An agent's pull request names the issue the Factory opened it for; the Maintainer's and the bot's name none.
        worlds = [World(seed) for seed in (1, 2, world.DEPENDENCY_SEED)]
        self.assertEqual({w.cls: w.facts()["opened_for"] for w in worlds},
                         {"maintainer": None, "agent": world.ISSUE, "dependency": None})
        # Only one that names none rests on its author, and only in addressing, for what a fix answers, with nothing
        # admitted. The Factory's own item rests where it always has.
        waiting = {"state": terms.ADDRESSING, "reason": "findings_open", "outcome": terms.NOTHING}
        for w in worlds:
            self.assertEqual(w.waits_for_its_author(waiting), w.cls != "agent", w.cls)
            for other in (dict(waiting, state=terms.HELD), dict(waiting, outcome=terms.ADMIT),
                          dict(waiting, outcome=terms.HOLD), dict(waiting, reason="awaiting_review")):
                self.assertFalse(w.waits_for_its_author(other), (w.cls, other))
        # Nor while a Run of its is open, queued or in progress: the item waits on that Run first.
        for status in ("queued", "in_progress"):
            w = World(1)
            while not w.runs:
                w.step()
            w.runs = [dict(r, status="completed") for r in w.runs] + [dict(w.runs[0], run="open", status=status)]
            self.assertFalse(w.waits_for_its_author(waiting), status)
            w.runs = w.runs[:-1]
            self.assertTrue(w.waits_for_its_author(waiting), status)
        self.assertEqual(set(world.MENDS), {"check_failed", "findings_open", "human_finding", "conflict",
                                            "acceptance_failed"})
        # On their own pull request the Maintainer, its author, mends what waits for them, as a writer: on the first seed.
        pushes, push = [], World.push

        def pushing(w, who, writer, keep=False):
            pushes.append((w.trace[-1].endswith("the author mends it"), who, writer))
            return push(w, who, writer, keep)

        w = World(1)
        with mock.patch.object(World, "push", pushing):
            for _ in range(250):
                w.step()
        self.assertEqual(w.cls, "maintainer")
        self.assertEqual({(who, writer) for mends, who, writer in pushes if mends}, {(world.MAINTAINER["name"], True)})
        # And only there: on an agent's pull request a Role mends it, and the bot's waits for its own author, on the seed
        # whose bot's pull request comes to wait while the Maintainer acts.
        for seed in (2, world.DEPENDENCY_SEED, DEPENDENCY_OFF_THE_LIST):
            w, pushes[:] = World(seed), []
            with mock.patch.object(World, "push", pushing):
                for _ in range(250):
                    w.step()
            self.assertNotEqual(w.cls, "maintainer")
            self.assertEqual([p for p in pushes if p[0]], [], seed)
            self.assertFalse(any(line.endswith("the author mends it") for line in w.trace), seed)
        # No fix Run is ever admitted on one that names no issue: the world's own invariant says so if one is.
        for w in worlds:
            while not w.runs:
                w.step()
            w.runs.append(dict(w.runs[0], intent="fix-findings", run="fix"))
            if w.cls == "agent":
                w.invariants()
            else:
                self.assertRaises(world.Broken, w.invariants)

    def test_the_factorys_own_item_waits_for_a_person_on_what_no_fix_is_built_for(self):  # issue 2735
        # No fix is built for a conflict or a person's Finding, so the Factory's own item rests on a person for them
        # alone, and never while a Run is open.
        agent, other = World(2), World(1)
        self.assertEqual((agent.cls, other.cls), ("agent", "maintainer"))
        self.assertEqual(set(world.UNBUILT), {"human_finding", "conflict"})
        for reason in world.MENDS:
            waiting = {"state": terms.ADDRESSING, "reason": reason, "outcome": terms.NOTHING}
            self.assertEqual(agent.waits_for_a_person(waiting), reason in world.UNBUILT, reason)
            self.assertFalse(other.waits_for_a_person(waiting), reason)
            self.assertFalse(agent.waits_for_its_author(waiting), reason)
        # So it does for the ruling on its author's answer, which no Role declares a Run for (issue 2771), and for
        # nothing else in adjudicating.
        for state, reason, waits in ((terms.ADJUDICATING, "adjudication_needs_person", True),
                                     (terms.ADDRESSING, "adjudication_needs_person", False),
                                     (terms.ADJUDICATING, "resolve_due", False), (terms.ADJUDICATING, "conflict", False)):
            waiting = {"state": state, "reason": reason, "outcome": terms.NOTHING}
            self.assertEqual(agent.waits_for_a_person(waiting), waits, (state, reason))
            self.assertFalse(other.waits_for_a_person(waiting), (state, reason))
        waiting = {"state": terms.ADDRESSING, "reason": "human_finding", "outcome": terms.NOTHING}
        for off in (dict(waiting, state=terms.HELD), dict(waiting, outcome=terms.ADMIT)):
            self.assertFalse(agent.waits_for_a_person(off), off)
        for _ in range(150):
            if not agent.runs:
                agent.step()
        self.assertTrue(agent.runs, "no Run in 150 steps")
        agent.runs = [dict(r, status="completed") for r in agent.runs]
        self.assertTrue(agent.waits_for_a_person(waiting))
        agent.runs.append(dict(agent.runs[0], run="open", status="in_progress"))
        self.assertFalse(agent.waits_for_a_person(waiting))
        # The person's mend resolves their own thread, and leaves another person's alone.
        mine = {"id": "TP", "opened_by": dict(world.MAINTAINER), "resolved": False, "resolved_by": None}
        theirs = {"id": "TC", "opened_by": dict(world.COLLEAGUE), "resolved": False, "resolved_by": None}
        agent.threads += [mine, theirs]
        agent.mend()
        self.assertEqual((mine["resolved"], mine["resolved_by"]), (True, world.MAINTAINER))
        self.assertFalse(theirs["resolved"])
        # A person mends such an item when the check asks it.
        w = World(2)
        for _ in range(150):
            w.step()
        with mock.patch.object(World, "waits_for_a_person", side_effect=[True] + [False] * 10), \
                mock.patch.object(World, "mend") as mends:
            w.settle(mend=True)
        self.assertEqual(mends.call_count, 1)

    def test_the_seeds_push_a_head_that_leaves_the_diff_as_it_was_and_ask_a_lens_again(self):  # issue 855
        # A person's push now and then leaves the diff as it was, its content the same (trials/P-29.base.json); the
        # queue App never resolves a thread on no accepted ruling (issue 856); and the Lens is asked again on unchanged
        # content, pushed past while its thread stood. Every invariant holds throughout: the check on the act takes an
        # accepted thread alone, and I-11 allows that review.
        contents, resolved, again = [], False, False
        for seed in sorted(set(SEEDS) | {AGAIN_SEED}):
            w = World(seed)
            for _ in range(250):
                before, lines = w.cid(), len(w.trace)
                w.step()
                if any(line.endswith("pushed a head that leaves the diff as it was") for line in w.trace[lines:]):
                    contents.append((seed, before, w.cid()))
            resolved = resolved or any(th["resolved"] and th["ruling"] != "accepted"
                                       and th["resolved_by"] == world.QUEUE_APP for th in w.threads)
            reviews = [r["content_id"] for r in w.runs if r["intent"] == "review-change" and r["conclusion"] == "success"]
            again = again or len(reviews) != len(set(reviews))
        # Every push that left the diff as it was kept the content, on every seed.
        self.assertTrue(contents)
        self.assertEqual([c for c in contents if c[1] != c[2]], [])
        self.assertEqual((resolved, again), (False, True))

    def test_the_queue_app_resolves_no_thread_a_later_review_said_nothing_of(self):  # issue 856
        # The world's check on the queue App's act takes a Lens's open thread only on its accepted ruling. One a later
        # review said nothing of, with a push before that review, breaks the world: the Kernel never asks it.
        w = World(2)
        w.minute = 30
        w.last_push = w.at(20)
        th = {"id": "D", "resolved": False, "opened_by": {"kind": "lens", "name": "pr-review", "can_write": True},
              "category": "functional", "severity": "major", "resolved_by": None, "opened_at": w.at(10), "ruling": None}
        review = {"run": "rv", "item": dict(world.ITEM), "role": "pr-review", "intent": "review-change",
                  "content_id": w.cid(), "status": "completed", "conclusion": "success", "started_at": w.at(25)}

        def resolving(thread):
            w.runs = [dict(review)]
            w.threads = [dict(thread)]
            d = {"outcome": "act", "action": "resolve_thread", "evidence": [thread["id"]], "content_id": w.cid()}
            with mock.patch.object(world, "decide", lambda *a: dict(d)):
                w.apply_action(d)
            return w.threads[0]
        self.assertEqual(resolving(dict(th, ruling="accepted"))["resolved_by"], world.QUEUE_APP)
        # The other side: silence or a rejected ruling; a security Finding's thread whatever its ruling; an accepted
        # thread a person who cannot write opened, which no gate holds (issue 1979); a resolved one.
        for broken in (th, dict(th, ruling="rejected"), dict(th, category="security"),
                       dict(th, ruling="accepted", opened_by=dict(th["opened_by"], kind="human")),
                       dict(th, ruling="accepted", resolved=True),
                       dict(th, category="security", ruling="accepted")):
            with self.assertRaises(world.Broken):
                resolving(broken)

    def test_a_review_rules_on_its_own_lenss_threads_alone(self):  # issue 2724
        w = World(2)
        w.faults = False
        lens = {"kind": "lens", "name": "pr-review", "can_write": True}
        th = {"id": "A", "resolved": False, "opened_by": lens, "category": "functional", "severity": "major",
              "resolved_by": None, "opened_at": w.at(10), "ruling": None, "ruled_at": None}
        other = dict(lens, name="another-lens")
        # E opened while the first review was queued, in the minute its job began and read its input, so that review
        # rules on it; L opened later, so it says nothing of it (issue 2763).
        w.threads = [th, dict(th, id="B", opened_by=other), dict(th, id="S", category="security"),
                     dict(th, id="L", opened_at=w.at(27)), dict(th, id="E", opened_at=w.at(26))]
        review = {"run": "rv", "item": dict(world.ITEM), "role": "pr-review", "intent": "review-change",
                  "content_id": w.cid(), "status": "in_progress", "conclusion": None, "started_at": w.at(25),
                  "began_at": w.at(26)}

        def ends(run):
            with mock.patch.object(World, "held", lambda self: False), mock.patch.object(World, "agreed", lambda self: True):
                w.ending(run)
            return {x["id"]: (x["ruling"], x["ruled_at"]) for x in w.threads if x["id"] in "ABSLE"}
        first = ends(review)
        for ruled in ("A", "E"):
            self.assertIn(first[ruled][0], ("accepted", "rejected"))
        # Each ruling says when its Run was made, not when its job began (issue 2756).
        self.assertEqual(first, {"A": (first["A"][0], w.at(25)), "E": (first["E"][0], w.at(25)), "B": (None, None),
                                 "S": (None, None), "L": (None, None)})
        # Another Lens's review rules on its own thread, and leaves the first ruling as it was (issue 2763).
        second = ends(dict(review, run="rb", role="another-lens", status="in_progress", conclusion=None,
                           started_at=w.at(28), began_at=w.at(29)))
        self.assertIn(second["B"][0], ("accepted", "rejected"))
        self.assertEqual(second, dict(first, B=(second["B"][0], w.at(28))))

    def test_a_run_of_an_intent_the_world_does_not_model_breaks_it(self):  # issue 2763
        # No Role declares an adjudication yet (issue 2771), so the world ends none: whoever declares one writes its end.
        w = World(2)
        w.faults = False
        for intent in ("adjudicate-findings", "an-intent-no-world-models"):
            run = {"run": "ow", "item": dict(world.ITEM), "role": "pr-review", "intent": intent,
                   "content_id": w.cid(), "status": "in_progress", "conclusion": None, "started_at": w.at(25)}
            with mock.patch.object(World, "held", lambda self: False), mock.patch.object(World, "agreed", lambda self: True), \
                    self.assertRaisesRegex(world.Broken, "no end for " + intent):
                w.ending(run)

    def test_the_queue_app_resolves_no_thread_behind_a_persons_gate(self):  # issue 1979
        w = World(2)
        w.minute = 30
        lens = {"id": "L", "resolved": False, "opened_by": {"kind": "lens", "name": "pr-review", "can_write": True},
                "category": "functional", "severity": "major", "resolved_by": None, "opened_at": w.at(10),
                "ruling": "accepted"}
        person = {"id": "P", "resolved": False, "opened_by": dict(world.MAINTAINER), "category": "human",
                  "severity": None, "resolved_by": None, "opened_at": w.at(12)}

        def resolving(threads, asked=False):
            w.threads, w.asked = [dict(th) for th in threads], asked
            d = {"outcome": "act", "action": "resolve_thread", "evidence": ["L"], "content_id": w.cid()}
            with mock.patch.object(world, "decide", lambda *a: dict(d)):
                w.apply_action(d)
            return w.threads[0]
        # The person closed their own thread, opened none, or cannot write, as the Kernel reads it: the act goes ahead.
        for clear in ([lens], [lens, dict(person, resolved=True, resolved_by=dict(world.MAINTAINER))],
                      [lens, dict(person, opened_by=dict(world.STRANGER))]):
            self.assertEqual(resolving(clear)["resolved_by"], world.QUEUE_APP)
        # A person's open thread, one only the queue App resolved, or a writer's standing request breaks the world.
        for threads, asked in (([lens, person], False), ([lens, dict(person, opened_by=dict(world.COLLEAGUE))], False),
                               ([lens, person, dict(person, id="Q", resolved=True, resolved_by=dict(world.MAINTAINER))],
                                False),
                               ([lens, dict(person, resolved=True, resolved_by=dict(world.QUEUE_APP))], False),
                               ([lens], True)):
            with self.assertRaises(world.Broken):
                resolving(threads, asked)

    def test_i11_allows_a_review_again_past_a_push_while_an_accepted_security_thread_stands(self):
        # Issue 950, item 6.
        lens = {"kind": "lens", "name": "pr-review", "can_write": True}
        # I-11 lets a Lens's review be asked again on unchanged content past a push while a security Finding's thread
        # its Lens accepted still stands, since the Kernel's `due` leaves no security Finding out, whatever its ruling.
        # An accepted thread of any other category asks nothing again, and the second review breaks I-11.
        def started(category, severity):
            w = World(2)
            w.faults, w.minute = [], 30
            w.last_push = w.at(20)
            done = {"run": "r0", "item": dict(world.ITEM), "role": "pr-review", "intent": "review-change",
                    "content_id": w.cid(), "status": "completed", "conclusion": "success", "started_at": w.at(10)}
            queued = dict(done, run="r1", status="queued", conclusion=None, started_at=w.at(25))
            w.runs = [done, queued]
            w.threads = [{"id": "S1", "resolved": False, "opened_by": dict(lens), "category": category,
                          "severity": severity, "resolved_by": None, "opened_at": w.at(12), "ruling": "accepted"}]
            admitted = {"outcome": "admit", "state": "verifying", "reason": "review_due", "evidence": [],
                        "admit": {"role": "pr-review", "intent": "review-change", "content_id": w.cid()}}
            with mock.patch.object(world, "decide", lambda *a: admitted), mock.patch.object(w, "passed", lambda k: True):
                w.start_next()
            return queued["status"]
        self.assertEqual(started("security", "minor"), "in_progress")
        with self.assertRaises(world.Broken):
            started("functional", "major")
        # A thread the queue App resolved on no accepted ruling stands again once the head is pushed past every review,
        # as kernel/gate.py reads it: the review asked again to refresh it is allowed (the readers of df7b1b1).
        w = World(2)
        w.faults, w.minute = [], 40
        w.last_push = w.at(30)
        done = {"run": "r0", "item": dict(world.ITEM), "role": "pr-review", "intent": "review-change",
                "content_id": w.cid(), "status": "completed", "conclusion": "success", "started_at": w.at(25)}
        queued = dict(done, run="r1", status="queued", conclusion=None, started_at=w.at(35))
        w.runs = [done, queued]
        w.threads = [{"id": "T1", "resolved": True, "opened_by": dict(lens), "category": "functional",
                      "severity": "major", "resolved_by": dict(world.QUEUE_APP), "opened_at": w.at(10), "ruling": None}]
        admitted = {"outcome": "admit", "state": "verifying", "reason": "review_due", "evidence": [],
                    "admit": {"role": "pr-review", "intent": "review-change", "content_id": w.cid()}}
        with mock.patch.object(world, "decide", lambda *a: admitted), mock.patch.object(w, "passed", lambda k: True):
            w.start_next()
        self.assertEqual(queued["status"], "in_progress")

    def test_a_world_a_person_mends_once_the_faults_stop_merges_or_holds(self):  # issue 861
        # The bounded tests leave a pull request the Factory did not open waiting for its author, since no person acts
        # once the faults stop. Here a person does, apart from them: while the world waits, up to MEND_BOUND times, a push
        # as a writer and the Lens's threads resolved by that person's hand. Each such world then ends merged or held, or
        # waits only on what failed after its last mend; never on what the mend was for.
        mended = []
        for seed in SEEDS:
            w = World(seed)
            if w.cls == "agent":
                continue
            for _ in range(150):
                w.step()
            last = w.settle(mend=True)
            self.assertTrue(last["state"] in ("merged", "held") or w.waits_on_what_came_after_the_mend(last),
                            "seed %d rests in %s (%s) after %d mends\n%s" % (seed, last["state"], last["reason"], w.mends,
                                                                               "\n".join(w.trace[-15:])))
            self.assertLessEqual(w.mends, 3, seed)
            if w.mends and last["state"] == "merged":
                mended.append(seed)
        self.assertTrue(mended)
        # The bound is three, by what it does: the pinned world merges on its third mend and no sooner. And a person
        # mends only what waits: a world that merged with nobody's help is pushed to by nobody. A mend is a push, so the
        # contract's person approves the contract again at its head, as after a fix push: a world with a contract merges
        # on its second mend, where it would stop held after the first, on the mend's own push.
        for seed, mends in ((MENDED_SEED, 3), (UNMENDED_SEED, 0), (CONFIRMED_SEED, 2)):
            w = World(seed)
            for _ in range(150):
                w.step()
            self.assertEqual((w.settle(mend=True)["state"], w.mends), ("merged", mends), seed)
        self.assertIsNotNone(w.criteria)
        # The mend is the person's: its push is a writer's, and it resolves the Lens's threads by that person's hand. On
        # the pinned seed the world waits for its author on a Lens's thread, and nothing excuses it before a mend.
        w = World(MENDED_SEED)
        for _ in range(150):
            w.step()
        last = w.settle()
        lens = [th for th in w.threads if th["opened_by"]["kind"] == "lens" and not th["resolved"]]
        self.assertTrue(lens and w.waits_for_its_author(last))
        self.assertFalse(w.waits_on_what_came_after_the_mend(last))
        # An expired Run's thread the queue App resolved once its Lens reviewed again is closed only on what it read, so
        # the person takes it; one on the Lens's accepted ruling stays the queue App's, save a security Finding's. A Lens's
        # thread another person resolved stays theirs, and a person's thread is no Lens's: the mend leaves it open.
        for tid, ruling in (("taken", None), ("ruled", "accepted")):
            # The taken one is an expired Run's, superseded, which the gate takes as closed on what that review read.
            w.threads.append(dict(lens[0], id=tid, resolved=True, resolved_by=dict(world.QUEUE_APP), ruling=ruling,
                                  superseded=ruling is None, expired=ruling is None,
                                  category=ruling and "functional", severity=ruling and lens[0]["severity"]))
        w.threads.append(dict(w.threads[-1], id="secure", category="security"))
        # So does one the gate does not take as closed, whoever resolved it: one without write access, or an App but the
        # queue App on an accepted ruling (Muse).
        w.threads.append(dict(lens[0], id="no writer's", resolved=True, resolved_by=dict(world.STRANGER), ruling=None))
        w.threads.append(dict(lens[0], id="an App's", resolved=True, resolved_by=dict(world.AUTHOR_APP), ruling="accepted"))
        w.threads.append(dict(lens[0], id="theirs", resolved=True, resolved_by=dict(world.COLLEAGUE), ruling=None))
        w.threads.append(dict(lens[0], id="a person's", opened_by=dict(world.STRANGER)))
        w.mend()
        self.assertEqual((w.last_pusher, w.last_writer, w.mended_at, w.mends), (world.MAINTAINER["name"], w.now(), w.now(), 1))
        self.assertTrue(all(th["resolved"] and th["resolved_by"] == world.MAINTAINER for th in lens))
        self.assertEqual([th["resolved_by"] for th in w.threads[-7:]],
                         [world.MAINTAINER, world.QUEUE_APP, world.MAINTAINER, world.MAINTAINER, world.MAINTAINER,
                          world.COLLEAGUE, None])
        self.assertFalse(w.threads[-1]["resolved"])
        # What waits is excused only by what came after the mend: every thread it names opened since, or every check it
        # names concluded since. One older, one of the mend's own minute or one unknown is enough to refuse it, and so
        # is a Run still open or any other reason to wait. (No Run is left open here, so the item waits for its author.)
        w.runs = [dict(r, status="completed") for r in w.runs]
        self.assertTrue(w.runs)
        for tid, minute in (("old", w.minute - 1), ("same", w.minute), ("new", w.minute + 1)):
            w.threads.append(dict(lens[0], id=tid, opened_at=World.at(minute), resolved=False, resolved_by=None))

        def waiting(reason, evidence):
            return w.waits_on_what_came_after_the_mend(
                {"state": terms.ADDRESSING, "reason": reason, "outcome": terms.NOTHING, "evidence": evidence})
        self.assertTrue(waiting("findings_open", ["new"]))
        for evidence in (["old"], ["same"], ["gone"], ["new", "old"], ["old", "new"]):
            self.assertFalse(waiting("findings_open", evidence), evidence)
        first, second = sorted(w.checks)[:2]
        w.completed[first], w.completed[second] = World.at(w.minute + 1), World.at(w.minute + 2)
        self.assertTrue(waiting("check_failed", [first, second]))
        for concluded in (World.at(w.minute - 1), World.at(w.minute), None):
            w.completed[second] = concluded
            self.assertFalse(waiting("check_failed", [first, second]), concluded)
            self.assertFalse(waiting("check_failed", [second, first]), concluded)
        for reason in ("conflict", "human_finding", "acceptance_failed", "check_failed", "findings_open"):
            self.assertFalse(waiting(reason, []), reason)
        for reason in ("conflict", "human_finding", "acceptance_failed"):
            self.assertFalse(waiting(reason, ["new"]), reason)
        # A later mend moves the cutoff: what came between the two mends is what the second was for (Astra).
        w.minute += 5
        w.mend()
        self.assertEqual((w.mended_at, w.mends), (w.now(), 2))
        self.assertFalse(waiting("findings_open", ["new"]))
        w.completed[first], w.completed[second] = World.at(w.minute - 3), World.at(w.minute + 1)
        self.assertFalse(waiting("check_failed", [first, second]))
        w.completed[first] = World.at(w.minute + 1)
        self.assertTrue(waiting("check_failed", [first, second]))
        w.runs[0]["status"] = "in_progress"
        self.assertFalse(waiting("check_failed", [first, second]))

    def test_every_invariant_not_yet_held_names_a_pending_test(self):
        # When a rule is built and its test loses @pending, its invariant here must start to raise too.
        text = (pathlib.Path(__file__).resolve().parent / "test_decide.py").read_text()
        for name in world.NOT_YET_HELD:
            self.assertRegex(text, r"@pending\s+def %s\(" % re.escape(name), name)

    def test_a_quiet_world_merges_or_stops_on_a_ceiling(self):
        ruled = set()
        for seed in SEEDS:
            w = World(seed, faults=False, people=False)
            for _ in range(400):
                w.step()
            last = w.settle()
            # Where an answer waits for its ruling, a person rules (issue 2771): they resolve one thread the evidence
            # names, and the Kernel is asked again. Once each is resolved, the world merges or stops.
            for _ in range(20):
                if (last["state"], last["reason"]) != (terms.ADJUDICATING, "adjudication_needs_person"):
                    break
                named = [th for th in w.threads if th["id"] in last["evidence"] and not th["resolved"]]
                self.assertTrue(named and len(named) == len(last["evidence"]), "seed %d names no thread" % seed)
                ruled.add(seed)
                w.minute += 1
                named[0].update(resolved=True, resolved_by=dict(world.MAINTAINER))
                w.caused("human")
                for _ in range(400):
                    w.step()
                last = decide(w.facts(), w.records(), w.context(), world.CONFIG, w.now())
            if w.waits_for_its_author(last):
                continue
            self.assertIn(last["state"], ("merged", "held"), "seed %d: %s %s" % (seed, last["state"], last["reason"]))
        self.assertTrue(ruled, "no seed waits for a ruling")


if __name__ == "__main__":
    unittest.main()
