"""One issue, a fake GitHub around it, and things that go wrong (issue 43).

The issue world beside the pull request's in `world.py`. It drives the real issue Kernel, plays the
poller, the Controller's acts, the three issue Runs and the people, picks what happens next from a
seeded generator, injects five faults on fixed seeds, and checks I-39 to I-44 after every step. It
decides nothing: every decision comes from `kernel/issue.py`. A failure prints its seed.
"""
from __future__ import annotations

import copy
import json
import pathlib
import random

from controller import configuration
from kernel import issue
from kernel import terms as t
from sim.world import (COLLEAGUE, DEFERRING, MACHINE, MAINTAINER, PERMISSIONS, STRANGER, WRITE_ACCESS, Broken, World,
                       ended_person, has_lasted, held_for_a_person, queue_in_lane, spent_no_model, told)
from tools import check_lifecycle
from tools.jsonschema_lite import validate

ROOT = pathlib.Path(__file__).resolve().parent.parent
ITEM = {"repo": "combsmith/software-factory", "type": "issue", "number": 7}
FACTS_SCHEMA = json.loads((ROOT / "schemas" / "issue-facts.schema.json").read_text())
DECISION_SCHEMA = json.loads((ROOT / "schemas" / "issue-decision.schema.json").read_text())
LIFECYCLE = check_lifecycle.load("issue")
DECLARED = check_lifecycle.declared(LIFECYCLE)
# The Apps the configuration names for an issue: the Controller's, which accepts and holds; the readiness Role's, which
# adds factory:ready; the investigating Role's, which comments; and the author's, which opens the pull request.
CONTROLLER = {"kind": "app", "name": "combsmith-sf-controller[bot]", "can_write": True}
READINESS = {"kind": "app", "name": "combsmith-sf-readiness[bot]", "can_write": True}
ANALYST = {"kind": "app", "name": "combsmith-sf-business-analyst[bot]", "can_write": True}
AUTHOR_APP = {"kind": "app", "name": "combsmith-sf-dev-lead[bot]", "can_write": True}
OTHER_APP = {"kind": "app", "name": "some-other-app[bot]", "can_write": True}
QUEUE = {"kind": "queue", "name": "github-merge-queue[bot]", "can_write": True}
# The configuration the world gives the Kernel: the defaults, the issue's own Lifecycle, and issues served, which the
# data file leaves off until the Maintainer turns them on (decisions 0028, 0031). A world that serves nothing tests
# nothing.
SERVED = {"served_from": "2026-01-01T00:00:00Z", "left_out_labels": ["epic", "idea"], "left_out_types": ["Epic"],
          "label_apps": {issue.LABEL_TRIAGE: CONTROLLER["name"], issue.LABEL_READY: READINESS["name"]},
          "intents": {issue.INVESTIGATE: {"role": "business-analyst", "app": ANALYST["name"]},
                      issue.JUDGE_READINESS: {"role": "readiness", "app": READINESS["name"]},
                      issue.OPENING: {"role": "dev-lead", "app": AUTHOR_APP["name"]}}}
# The world names its own author Role, which the data file leaves off until its manifest exists (decision 0189), so
# that its drafts' implementing rounds are reached (issue 2635).
CONFIG = dict(json.loads((ROOT / "config" / "defaults.json").read_text()), lifecycle=LIFECYCLE, issues=SERVED,
              pushers=configuration.pushers(ROOT), author_role="dev-lead")
LIMITS = CONFIG["limits"]
# Each person's permission on the repo, and the permissions that are write access, are the pull request's world's
# (issue 222, decision 0048, issue 299): every actor's write access is built from the one with the other, by `told`.
# The invariants the Kernel does not hold yet, each the name of a test marked @pending in tests/test_issue.py.
NOT_YET_HELD = ()
# On an even seed a person with write access opened the issue; on an odd seed an outsider did, whom the Maintainer
# admits on one odd seed in two (ADMITTED) and never on the other. By the seed alone.
ADMITTED = 1
# The Pause, as the pull request's world draws it: on a span of minutes, on one seed in five; on another in five the
# Pause cannot be read for that span.
PAUSES = {0: True, 3: None}
PAUSE_FOR = 80
# The six faults, each on seeds chosen by a constant, so that every other seed stays as it was, and each is reached
# within the first 40 seeds (tests/test_issue_simulator.py holds that).
# 1. An outsider edits the issue after the Maintainer admitted it: the admission stops counting (I-42).
EDITS_EVERY, EDITS = 7, 1
# 2. A stranger's pull request names the issue: it is in `linked`, unadmitted, and moves nothing (I-39).
STRANGER_PR_EVERY, STRANGER_PR = 6, 2
# 3. Someone without write access reopens the closed issue: it stays declined (row 2, I-41).
REOPENS_EVERY, REOPENS = 8, 3
# 4. A person removes a label while a Run is in flight: the Run's apply writes nothing (I-38).
REMOVES_EVERY, REMOVES = 5, 0
# 5. Run records expire: records older than the retention vanish from what a pass reads, and the investigating App's
# comment, or the readiness App's label or comment, stands in (decision 0031).
EXPIRES_EVERY, EXPIRES = 9, 3
RETENTION = 60      # minutes, the world's own; GitHub keeps a run record 90 days (P-16)
# 6. An edit to a once-merged pull request's description names the issue after the merge (P-46, issue 267): it is in
# `linked`, merged, and closed nothing, and the State with it is the State without it.
LATE_EVERY, LATE = 10, 5     # odd: the outsider's seeds
# 7. Another App that may push plants a branch at the next work branch's name, at a commit no opening Run pushed: the
# opening is held for a person, who deletes the branch, and is never opened from it (decision 1207, issue 1216).
PLANTED_EVERY, PLANTED = 11, 4
# 8. On one seed in five a Run killed past its limit may end on a code only a person can mend, as most do there. It is
# drawn from the seed's own generator, so every other seed stays as it was (issue 1223).
PERSON_EVERY, PERSON = 5, 4
# 9. On one seed in thirteen the timeline stays read short from minute LASTING_FROM for LASTING_FOR minutes, longer than
# the Lifecycle's `deferred_after_minutes`, and no tick is lost in that span: each pass defers on facts read short, and
# once that has lasted past both bounds it calls a person (issue 1457). It draws nothing, so every other seed stays as it
# was.
LASTING_EVERY, LASTING, LASTING_FROM, LASTING_FOR = 13, 9, 5, 60
# 10. Another App, or the machine user, converts the Factory's ready pull request to a draft, which takes nothing back
# (decision 2646). From its own generator.
CONVERTS_EVERY, CONVERTS = 16, 4
# The contract at each head pushed to a draft that asks for one (decision 2632); the port's null is a read fault.
CONTRACTS = ("approved", "not_approved", "changed")
HELD_ROUNDS = ("contract_not_approved", "contract_changed", "draft_contract_unreadable")
# The three Runs: who runs each, and how one ends.
ROLES = {issue.INVESTIGATE: "business-analyst", issue.JUDGE_READINESS: "readiness", issue.OPENING: "dev-lead"}
MOVE_LABELS = (t.LABEL_HOLD, t.LABEL_HANDS_OFF, t.LABEL_ADMIT, issue.LABEL_TRIAGE, issue.LABEL_READY)
# Who the Lifecycle says makes a change of State: a person with write access, the Factory, the platform, or a stranger.
HUMAN, FACTORY, PLATFORM, STRANGER_BY = "human", "factory", "platform", "stranger"



def closed(p: dict, now: str, by: dict) -> list:
    """A linked pull request's closes and reopenings with its close at `now` by `by` after them, a merge's among them:
    GitHub raises a ClosedEvent at the merge too (trials/P-48.json, issue 672)."""
    # GitHub: a_pull_requests_close_and_reopening_are_timed
    return p["close_events"] + [{"action": issue.CLOSED, "by": dict(by), "at": now}]


class IssueWorld:
    def __init__(self, seed: int, faults: bool = True, people: bool = True):
        self.rng = random.Random(seed)
        self.seed, self.faults, self.people = seed, faults, people
        self.minute = 0
        self.author = dict(MAINTAINER if seed % 2 == 0 else STRANGER)
        self.admits = seed % 2 == 1 and seed % 4 == ADMITTED
        self.state = "open"            # as GitHub holds it
        self.life_started = 0          # when the present life began: opened, or last reopened by a writer
        self.reopened_last_by = "never"
        self.closed = None             # when the present life was first closed, from its timeline; None while not
        self.reopened_last = None      # when the issue was last reopened, by anyone; None while never
        self.content = 1
        self.content_changed = 0
        self.type = None
        self.label_names = []
        self.labels = set()            # the control labels on the issue, as GitHub shows them
        self.events = []               # the timeline's labeled and unlabeled events
        self.hold, self.hands_off = False, None
        self.linked = []               # every pull request that names the issue, as the port lists them
        self.comments = []             # the Factory Apps' comments: who and when
        self.last_writer = None if seed % 3 == 0 else self.now()
        self.last_writer_comment = None
        self.acts = 0
        self.last_act = None
        self.runs = []                 # every Run ever, with the minute it started, for the retention
        self.branch_head = None
        self.pushed = {}               # the commit each opening Run pushed, by its id, as its applied/1 records it
        self.planted = set()           # the commits planted at the work branch's name (fault 7)
        self.not_pushed = 0            # passes that held the issue on a planted head
        # Whether this seed plants a branch, drawn from its own generator, so every other seed stays as it was.
        self.planter = random.Random("planted %d" % seed) if seed % PLANTED_EVERY == PLANTED else None
        self.landed_on_an_older_base = False   # an opening Run's apply passed after the default branch moved
        self.served_base = {}                  # the default branch's head the world served when it admitted each Run
        self.pause_from = 10 + seed * 37 % 200 if seed % 5 in PAUSES else None
        self.pause_reading = PAUSES.get(seed % 5)
        self.paused_passes = 0
        self.stopped = []
        self.person_holds = 0          # passes that held the issue for a person, on a Run that ended on their code
        self.persons = random.Random("persons %d" % seed) if seed % PERSON_EVERY == PERSON else None
        self.converter = random.Random("converts %d" % seed) if seed % CONVERTS_EVERY == CONVERTS else None
        # The drafts' own generator, so the others' draws stay as they were (issue 2635).
        self.drafts = random.Random("drafts %d" % seed)
        self.asks = {}                 # whether each draft asks for a contract, by its number, drawn as it opens
        self.rounds = {}               # the implementing passes on a failing draft, by outcome and reason
        self.implemented = {}          # the draft each implementing Run was admitted for, by its id
        self.moved = self.chain = self.minute
        self.gap = False
        self.stale = None
        self.read = None
        self.made = set()
        self.reached = []              # the faults this seed reached, by number
        # What the last pass recorded of a deferral on facts read short, since when and for how many passes, or None
        # where it did not defer so; and the passes that called a person on one that lasted, by minute (fault 9).
        self.deferring = None
        self.lasted = []
        self.deferrals = []            # each pass's (minute, deferred_since, deferred_passes, whether it deferred so)
        self.late = []                 # the pull requests an edit after their merge made name the issue (fault 6)
        self.unheld = []
        self.began = set()             # the States each life began in: the opening's, and a writer's reopenings'
        self.removal_in_flight = None  # the Run a label was taken from under (fault 4), which no kill then hides
        self.trace = []
        self.model_runs = 0
        self.true_state = None
        self.starts()

    # ---- the world's own words
    def starts(self):
        self.true_state = issue.decide(self.facts(), self.records(), self.unpaused(), CONFIG, self.now())["state"]

    def pick(self, options):
        """Choose with random() only, whose sequence is the same on every Python version."""
        options = list(options)
        return options[int(self.rng.random() * len(options))]

    def now(self) -> str:
        return World.at(self.minute)

    def cid(self) -> str:
        return "sha256:%04x" % self.content

    def note(self, what: str):
        self.trace.append("%s %s" % (self.now(), what))

    def check(self, ok: bool, invariant: str):
        if not ok:
            raise Broken("seed %d broke %s\n%s" % (self.seed, invariant, "\n".join(self.trace[-25:])))

    def check_unheld(self, ok: bool, test: str, invariant: str):
        if test not in NOT_YET_HELD:
            self.check(ok, invariant)
        elif not ok:
            self.unheld.append(test)
            self.note("not held yet: %s" % invariant)

    @staticmethod
    def is_person(by: dict) -> bool:
        return by["kind"] == "human" and told(by)["can_write"] is True

    @classmethod
    def by_of(cls, actor: dict) -> str:
        """Who makes what `actor` does, in the Lifecycle's words: a person with write access, the Factory's own Apps,
        the platform (any other App, the machine user), or a stranger, whose change the Lifecycle sends back to `new`."""
        if cls.is_person(actor):
            return HUMAN
        if actor["name"] in (CONTROLLER["name"], READINESS["name"], ANALYST["name"], AUTHOR_APP["name"]):
            return FACTORY
        return PLATFORM if actor["kind"] in (t.APP, t.MACHINE_USER) else STRANGER_BY

    def moves(self):
        self.moved = self.minute

    def writer_acted(self):
        """A person with write access acted: a fresh allowance of attempts and of acts (I-28), and the issue moved."""
        self.last_writer = self.now()
        self.acts = 0
        self.moves()

    def held(self) -> bool:
        return self.hold or self.hands_off is not None

    # ---- the facts, as the port would give them
    def facts(self) -> dict:
        # Every actor's write access, the author's and each label event's among them, is the permission the world
        # serves for them (issue 299).
        return told({
            "schema": "issue-facts/1", "item": dict(ITEM), "state": self.state,
            # GitHub: an_issues_close_and_reopening_say_when
            "closed_first_at": None if self.closed is None else World.at(self.closed),
            "author": dict(self.author),
            # GitHub: a_type_change_is_timed
            "type": self.type, "type_events": [], "label_names": list(self.label_names),
            "assignees": [],
            # GitHub: a_reopening_names_its_actor
            "life_started_at": World.at(self.life_started), "reopened_last_by": self.reopened_last_by,
            "reopened_last_at": None if self.reopened_last is None else World.at(self.reopened_last),
            # GitHub: an_issues_content_time_is_read_apart
            "content_id": self.cid(), "content_changed_at": World.at(self.content_changed),
            # GitHub: a_label_event_names_its_actor
            "label_events": copy.deepcopy(self.events),
            # GitHub: a_closing_reference_is_read_from_any_pull_request
            # GitHub: who_changed_the_draft_flag_is_read
            # GitHub: a_link_by_hand_is_timed
            # GitHub: a_merge_closes_the_issue_it_names_and_an_edit_after_it_closes_nothing
            "linked": copy.deepcopy(self.linked),
            "role_comments": copy.deepcopy(self.comments),
            "last_writer_action_at": self.last_writer, "last_writer_comment_at": self.last_writer_comment,
            # GitHub: the_timeline_shows_each_act
            "acts_since_writer": self.acts, "branch_head": self.branch_head,
            # A head is told pushed where a listed opening Run recorded pushing it: not a planted one (fault 7), nor
            # one whose Run's record expired (decision 1207).
            "branch_pushed": None if self.branch_head is None else self.branch_head in {
                self.pushed.get(r["run"]) for r in self.records() if r["intent"] == issue.OPENING},
            # The default branch moves as the world's clock does: no Run in flight is stopped by it (decision 0226).
            "base_head": "%040x" % (0xba5e0000 + self.minute),
            # The work branch is told at every read here: a short read of it is a short list, below (issue 1059).
            "complete": {"timeline": True, "linked": True, "runs": True, "branch": True}, "timeline_bounded": False,
            "spans_broken": False,
            "read_at": self.now(),
        })

    def records(self) -> list:
        """What the records port lists: every Run, a queued one among them, but none past the retention on a seed
        whose records expire."""
        kept = self.runs
        if self.seed % EXPIRES_EVERY == EXPIRES:
            # GitHub: an_issues_run_record_expires
            kept = [r for r in self.runs if r["minute"] > self.minute - RETENTION]
            if len(kept) < len(self.runs) and 5 not in self.reached:
                self.reached.append(5)
                self.note("a run record expired")
        return [{k: v for k, v in r.items() if k not in ("minute", "head", "base")} for r in copy.deepcopy(kept)]

    def pausing(self) -> bool:
        return self.pause_from is not None and self.pause_from <= self.minute < self.pause_from + PAUSE_FOR

    def context(self) -> dict:
        active = len([r for r in self.runs if r["status"] != "completed"])
        ctx = {"paused": False, "active_runs": active, "model_deferred_until": None,
               "passes_since": World.at(self.chain), "unidentified_runs": [], "github_deferred": []}
        if self.pausing():
            if self.pause_reading is None:
                del ctx["paused"]
            else:
                ctx["paused"] = self.pause_reading
        return ctx

    def unpaused(self) -> dict:
        return dict(self.context(), paused=False)

    def caused(self, by: str):
        """A change was just made by `by`. If it changed the State the Kernel gives what GitHub holds, the Lifecycle
        declares that transition, made by `by` (I-12)."""
        state = issue.decide(self.facts(), self.records(), self.unpaused(), CONFIG, self.now())["state"]
        if state is None:
            return
        if state != self.true_state:
            self.made.add((self.true_state, state, by))
            self.check((self.true_state, state, by) in DECLARED,
                       "I-12 undeclared transition %s -> %s by %s" % (self.true_state, state, by))
        self.true_state = state

    # ---- labels
    def labelling(self, name: str, action: str, by: dict):
        if self.events and self.events[-1]["at"] >= self.now():
            self.minute += 1
        # GitHub: a_label_event_names_its_actor
        self.events.append({"label": name, "action": action, "by": dict(by), "at": self.now()})

    def label(self, name: str, by: dict):
        self.labels.add(name)
        self.labelling(name, "labeled", by)
        if name == t.LABEL_HOLD:
            self.hold = True
        elif name == t.LABEL_HANDS_OFF and not (self.hands_off == "person" and not self.is_person(by)):
            self.hands_off = "person" if self.is_person(by) else "app"
        if self.is_person(by) or by["name"] in SERVED["label_apps"].values():
            self.moves()

    def unlabel(self, name: str, by: dict):
        self.labels.discard(name)
        self.labelling(name, "unlabeled", by)
        if self.is_person(by):
            if name == t.LABEL_HOLD:
                self.hold = False
            elif name == t.LABEL_HANDS_OFF:
                self.hands_off = None
        if self.is_person(by) or by["name"] in SERVED["label_apps"].values():
            self.moves()

    def release(self):
        for name, binds in ((t.LABEL_HOLD, self.hold), (t.LABEL_HANDS_OFF, self.hands_off is not None)):
            if binds:
                if name not in self.labels:
                    self.label(name, MAINTAINER)
                self.unlabel(name, MAINTAINER)

    # ---- the poller
    def overdue(self, state) -> bool:
        """Whether the wait has run past its State's limit by the world's own count: from when the issue last moved,
        and no earlier than the chain of passes began (#165, ruling 8)."""
        limit = LIFECYCLE["stale_after_minutes"].get(state)
        return limit is not None and self.minute - max(self.moved, self.chain) > limit

    def poll(self):
        if self.gap:
            self.chain, self.gap = self.minute, False
        facts, runs = self.facts(), self.records()
        current = exact = True
        fault = self.rng.random() if self.faults else 1.0
        if fault < 0.08 and self.stale is not None:
            # GitHub: a_read_can_be_stale
            facts, runs = self.stale
            current = exact = False
        elif fault < 0.14:
            # GitHub: a_short_list_says_so
            short = self.pick(sorted(facts["complete"]))
            facts["complete"][short] = False
            # The port's bound on a read the facts depend on, the timeline or the linked pull requests, in the draws below
            # 0.11 that read one of them short, by the draw already made: so no other draw moves (decision 0234).
            facts["timeline_bounded"] = short in ("linked", "timeline") and fault < 0.11
            # The records' chain of keyword spans broken, beside the linked list read short alone, in the draws from 0.11 to
            # 0.125, by the draw already made (decision 0253).
            facts["spans_broken"] = short == "linked" and 0.11 <= fault < 0.125
        elif fault < 0.20 and runs:
            # GitHub: a_new_run_is_listed_late
            runs = runs[:-1]
            exact = False
        elif fault < 0.25 and runs:
            # GitHub: a_run_list_stops_short
            runs = runs[self.pick(range(1, len(runs) + 1)):]
            facts["complete"]["runs"] = False
        mine = [p for p in facts["linked"] if p["open"] and p["class"] == "agent" and "contract" in p]
        if self.faults and mine and self.drafts.random() < 0.05:
            # The port cannot tell the draft's contract (issue 2635).
            mine[0]["contract"] = None
        if self.lasting():
            # Before the snapshot, so that a stale read of this pass later reads the timeline short too.
            # GitHub: a_short_list_says_so
            facts["complete"]["timeline"] = False
            self.note("the timeline was read short, as it has been since minute %d" % LASTING_FROM)
        self.stale = (copy.deepcopy(facts), copy.deepcopy(runs))
        facts.update(self.deferral())
        wrong = validate(facts, FACTS_SCHEMA)
        self.check(not wrong, "facts are valid: %s" % "; ".join(wrong))
        ctx = self.context()
        d = issue.decide(facts, runs, ctx, CONFIG, self.now())
        wrong = validate(d, DECISION_SCHEMA)
        self.check(not wrong, "the Decision is valid: %s" % "; ".join(wrong))
        self.note("pass: %s / %s -> %s %s%s" % (d["state"], d["reason"], d["outcome"],
                                                 d.get("action") or d.get("admit", {}).get("intent", ""),
                                                 " [%s]" % d["attention"]))
        self.recorded(facts, d)
        # A Role whose last Run the pass read ended on a person's code is admitted again only once a person acts, or
        # its record expires. A pass that read the list late may miss that Run; a Run admitted so supersedes itself as
        # it starts (issue 1223).
        self.person_holds += d["reason"] == "run_needs_person"
        self.check(d["outcome"] != t.ADMIT
                   or not held_for_a_person(runs, d["admit"]["role"], facts["last_writer_action_at"]),
                   "a Run admitted for a Role held for a person")
        if self.pausing():
            self.paused(facts, runs, d, ctx)
            return
        self.answers(facts, runs, d, current and exact)
        if d["outcome"] == t.ADMIT:
            self.admit(d, facts)
        elif d["outcome"] == t.ACT:
            self.apply_action(d)
        if current and exact:
            self.read = self.unstamped(facts)

    @staticmethod
    def unstamped(facts: dict) -> dict:
        return {k: v for k, v in facts.items() if k not in ("read_at", "deferred_since", "deferred_passes")}

    def lasting(self) -> bool:
        """Whether this is the span of a seed whose timeline stays read short (fault 9)."""
        return self.faults and self.seed % LASTING_EVERY == LASTING and \
            LASTING_FROM <= self.minute < LASTING_FROM + LASTING_FOR

    def deferral(self) -> dict:
        """The two facts the pass writes of a deferral on facts read short, as `controller/pass_.py`'s `deferral` does:
        carried from the last pass, one pass more, while it deferred the issue so; else since now, at one. An issue has
        no head or push to start it again (issue 1457)."""
        if self.deferring is not None:
            return {"deferred_since": self.deferring["since"], "deferred_passes": self.deferring["passes"] + 1}
        return {"deferred_since": self.now(), "deferred_passes": 1}

    def recorded(self, facts: dict, d: dict):
        """What this pass's record says of a deferral on facts read short, for the next pass's `deferral`, and the
        invariant it answers to: it calls a person exactly where it has lasted, as `has_lasted` counts it."""
        deferred = d["outcome"] == t.DEFER and d["reason"] in DEFERRING
        self.deferrals.append((self.minute, facts["deferred_since"], facts["deferred_passes"], deferred))
        self.deferring = {"since": facts["deferred_since"], "passes": facts["deferred_passes"]} if deferred else None
        if not deferred:
            return
        lasted, minutes = has_lasted(facts, self.minute, self.chain, LIFECYCLE)
        self.check((d["reason"] == "facts_incomplete_lasting") == lasted,
                   "a deferral on facts read short for %d passes and %d minutes reads %s" % (
                       facts["deferred_passes"], minutes, d["reason"]))
        self.check((d["attention"] == t.NEEDS_YOU) == lasted,
                   "a deferral on facts read short shown as %s where it %s" % (d["attention"], "lasted" if lasted else "did not last"))
        if lasted:
            self.lasted.append(self.minute)
            if self.lasting() and 9 not in self.reached:
                self.reached.append(9)

    def paused(self, facts: dict, runs: list, d: dict, ctx: dict):
        """Under a Pause, read or not, nothing is admitted and nothing acts, the Hold for unmerged closes included,
        which defers for the Maintainer to see; a Hold the facts establish shows as without one (decision 0003)."""
        self.paused_passes += 1
        self.check(d["outcome"] in (t.DEFER, t.HOLD, t.NOTHING), "I-7 a Pause let %s through" % d["outcome"])
        unpaused = issue.decide(facts, runs, dict(ctx, paused=False), CONFIG, self.now())
        if unpaused["outcome"] in (t.ADMIT, t.ACT):
            self.stopped.append(unpaused.get("action") or t.ADMIT)

    def answers(self, facts: dict, runs: list, d: dict, whole: bool):
        """What the Kernel answered, held to the invariants it can be held to on this read."""
        self.check(d["state"] in DECLARED_STATES or d["state"] is None, "I-44 a State the Lifecycle does not declare")
        # A head no listed opening Run pushed is never opened from, on any read, whatever the admission names: the
        # issue is held for a person (decision 1207). Holds on a planted head are counted apart.
        self.not_pushed += d["reason"] == "branch_not_pushed" and facts["branch_head"] in self.planted
        self.check(d["outcome"] != t.ADMIT or d["admit"]["intent"] != issue.OPENING
                   or (facts["branch_head"] not in self.planted and facts.get("branch_pushed") is not False),
                   "an opening Run admitted on a branch the Factory never pushed")
        # Only a person's conversion takes the Factory's draft back (decision 2646).
        self.check(d["reason"] != "returned_to_draft" or any(
            ev["action"] == issue.DRAFTED and self.is_person(ev["by"])
            for p in facts["linked"] if p["class"] == "agent" for ev in p["draft_events"]),
                   "a draft no person converted read as taken back")
        if d["outcome"] == t.ADMIT and d["admit"]["intent"] == issue.IMPLEMENT or d["reason"] in HELD_ROUNDS:
            key = (d["outcome"], d["reason"])
            self.rounds[key] = self.rounds.get(key, 0) + 1
        if d["outcome"] == t.ADMIT and d["admit"]["intent"] == issue.IMPLEMENT:
            # On the facts the Kernel read, stale or not.
            self.approved(facts["linked"], d["admit"]["pull_request"], "admitted")
        if d["outcome"] == t.ADMIT:
            self.check(not whole or self.accepted(), "I-42 a Run admitted on an issue not accepted now")
            self.check(not whole or not self.held(), "I-21 a Run admitted on a held issue")
            # On a list read whole and current, no second Run is admitted beside one queued or in flight; on a list
            # read late, the second supersedes itself as it starts (I-38, a_new_run_is_listed_late).
            self.check(not whole or not any(r["status"] != "completed" for r in self.runs),
                       "I-44 a second Run admitted on the issue")
            # On a list read late, the investigation just completed is not on it, and the Run admitted in its place
            # supersedes itself as it starts (I-38).
            if d["admit"]["intent"] == issue.INVESTIGATE and whole:
                self.check(self.investigation_due(), "I-42 an investigating Run with nothing to investigate")
        if whole and d["attention"] in (t.REVIEW, t.READY, t.STALE) and d["reason"] not in t.SCOPE_DEFERRALS:
            self.check((d["attention"] == t.STALE) == self.overdue(d["state"]),
                       "I-1 the wait shows %s where the world counts %s minutes since it moved"
                       % (d["attention"], self.minute - max(self.moved, self.chain)))
        # I-39: with the stranger's pull request read out, the State is the same.
        strangers = [p for p in facts["linked"] if p["class"] == "outside" and not issue.admitted_once(p)]
        if strangers:
            without = dict(facts, linked=[p for p in facts["linked"] if p not in strangers])
            self.check(issue.derive(without, runs, CONFIG)["state"] == issue.derive(facts, runs, CONFIG)["state"],
                       "I-39 a stranger's pull request moved the issue")

    def approved(self, linked: list, number: int, how: str):
        """I-29: an implementing Run on the Factory's draft only while its contract in `linked` is a person's approval,
        or none is asked."""
        draft = [p for p in linked if p["number"] == number][0]
        self.check(draft.get("contract") in ("approved", "none"),
                   "I-29 an implementing Run %s on a contract %s" % (how, draft.get("contract")))

    def accepted(self) -> bool:
        """Accepted now, in the world's own words: served, and opened by a person with write access, or admitted by
        one after the content last changed."""
        if self.is_person(self.author):
            return True
        admitted = [ev for ev in self.events if ev["label"] == t.LABEL_ADMIT and self.is_person(ev["by"])]
        if not admitted or admitted[-1]["action"] != "labeled":
            return False
        return admitted[-1]["at"] > World.at(self.content_changed)

    def investigation_due(self) -> bool:
        """Whether an investigating Run may be admitted, in the world's own words (I-42): the content changed or a
        writer acted since the last that succeeded, or the last ended without investigating and the attempts since a
        writer acted are not spent."""
        kept = [r for r in self.records() if r["intent"] == issue.INVESTIGATE]
        after = lambda when: self.last_writer is None or when > self.last_writer
        if kept:
            current = any(r["conclusion"] == "success" and r["content_id"] == self.cid() and after(r["started_at"])
                          for r in kept)
        else:
            # Every record has expired: the analyst's comment since the edit and the writer's act stands in.
            current = any(c["by"] == ANALYST["name"] and c["at"] > World.at(self.content_changed) and after(c["at"])
                          for c in self.comments)
        if current:
            return False
        failed = [r for r in kept if r["status"] == "completed" and after(r["started_at"]) and (
            r["outcome"] == "item" or (r["outcome"] is None and r["conclusion"] in ("failure", "timed_out")))]
        return len(failed) < LIMITS["max_attempts"]

    def admit(self, d: dict, facts: dict):
        intent = d["admit"]["intent"]
        run = {"run": "r%d" % len(self.runs), "item": dict(ITEM), "role": d["admit"]["role"], "intent": intent,
               "content_id": d["admit"]["content_id"], "status": "queued", "conclusion": None, "outcome": None,
               "started_at": self.now(), "minute": self.minute, "head": d["admit"].get("branch_head"),
               "base": d["admit"].get("base_head")}
        self.served_base[run["run"]] = facts.get("base_head")
        if intent == issue.IMPLEMENT:
            self.implemented[run["run"]] = d["admit"]["pull_request"]
        # GitHub: a_queued_run_is_listed
        self.enqueue(run)
        self.moves()
        self.note("run %s: admitted %s %s" % (run["run"], run["role"], intent))
        self.caused(FACTORY)

    def apply_action(self, d: dict):
        """The Controller's act, made only if the Kernel, asked again on what GitHub holds now, still wants it."""
        fresh = issue.decide(self.facts(), self.records(), self.context(), CONFIG, self.now())
        same = fresh["outcome"] == t.ACT and all(fresh.get(k) == d.get(k)
                                                 for k in ("action", "content_id", "pull_request", "branch_head"))
        if d["content_id"] != self.cid() or not same:
            self.note("apply: refused, the issue changed")
            return
        if d["action"] == issue.ACCEPT:
            self.label(issue.LABEL_TRIAGE, CONTROLLER)
            self.note("apply: accepted")
        elif d["action"] == issue.REMOVE_LABEL:
            self.unlabel(d["label"], CONTROLLER)
            self.note("apply: removed %s" % d["label"])
        elif d["action"] == issue.PLACE_HOLD:
            self.label(t.LABEL_HOLD, CONTROLLER)
            self.note("apply: held (%s)" % d["reason"])
        elif d["action"] == issue.MARK_READY:
            p = [p for p in self.linked if p["number"] == d["pull_request"]][0]
            ready = p["draft"] and p.get("checks") == "passing" and p["head"]["sha"] == d["branch_head"]
            self.check(ready and p.get("contract") in ("approved", "none"),
                       "I-29 a draft marked ready on checks %s, a contract %s" % (p.get("checks"), p.get("contract")))
            # GitHub: who_changed_the_draft_flag_is_read
            # GitHub: a_draft_change_is_timed
            p["draft"] = False
            p["draft_events"].append({"action": issue.READIED, "by": dict(CONTROLLER), "at": self.now()})
            self.moves()
            self.note("apply: marked #%d ready" % p["number"])
        self.acts += 1
        self.last_act = d["action"]
        self.caused(FACTORY)

    # ---- the lane: one Run at a time, and each asks the Kernel again as it starts
    def enqueue(self, run: dict):
        """Queue a Run in the issue's concurrency group, by the lane the pull request's world keeps (queue_in_lane)."""
        # GitHub: a_run_waits_its_turn
        queue_in_lane(self.runs, run, self.note)

    def start_next(self):
        if any(r["status"] == "in_progress" for r in self.runs):
            return
        waiting = [r for r in self.runs if r["status"] == "queued"]
        if not waiting:
            return
        run = waiting[0]
        others = [r for r in self.records() if r["run"] != run["run"]]
        ctx = dict(self.context(), active_runs=self.context()["active_runs"] - 1)
        again = issue.decide(self.facts(), others, ctx, CONFIG, self.now())
        wanted = {k: run[k] for k in ("role", "intent", "content_id")}
        if again["outcome"] != t.ADMIT or {k: again["admit"].get(k) for k in wanted} != wanted:
            # GitHub: a_superseded_run_fails
            run.update(status="completed", conclusion="failure", outcome="superseded")
            self.note("run %s: superseded before it started" % run["run"])
            self.caused(FACTORY)
            return
        run["status"] = "in_progress"
        self.check(not held_for_a_person(self.records(), run["role"], self.last_writer),
                   "a Run started for a Role held for a person")
        self.model_runs += 1
        self.note("run %s: started %s" % (run["run"], run["intent"]))
        self.caused(FACTORY)

    def finish_run(self):
        live = [r for r in self.runs if r["status"] == "in_progress"]
        if not live:
            return
        self.ending(live[0])
        self.caused(FACTORY)

    def ending(self, run: dict):
        run["status"] = "completed"
        if self.faults and self.rng.random() < 0.12 and run["run"] != self.removal_in_flight:
            # GitHub: a_run_past_its_limit_fails
            # A Run past a step's own limit fails, its job with it, and apply leaves its outcome, environment: bounded by
            # the pause and the ceiling, no attempt (issue 433). Its Run may leave another, or none where apply is killed
            # too: with none, it is an attempt (issue 286). One cancelled with no outcome is no attempt (P-42, issue 388).
            if self.rng.random() < 0.8:
                run.update(conclusion="failure", outcome=ended_person(self.persons) or self.pick(["item", "capacity", "environment", None]))
            else:
                run.update(conclusion="cancelled", outcome=None)
            spent_no_model(run, len(self.runs))
            self.note("run %s: killed, %s (%s)" % (run["run"], run["conclusion"], run["outcome"]))
            return
        # apply asks the Kernel again with its own Run left out (I-38): a label removed, a Hold added, an edit made or
        # a head moved while the Run was in flight each stop it.
        others = [r for r in self.records() if r["run"] != run["run"]]
        again = issue.decide(self.facts(), others, self.context(), CONFIG, self.now())
        admitted = {"admit": {k: run[k] for k in ("role", "intent", "content_id")}}
        if run["intent"] == issue.IMPLEMENT:
            admitted["admit"].update(pull_request=self.implemented[run["run"]], branch_head=run["head"])
        if run["intent"] == issue.OPENING:
            admitted["admit"]["branch_head"] = run["head"]
            if run["base"] is not None:
                admitted["admit"]["base_head"] = run["base"]
        # The base an opening Run of no branch lands on is the default branch's head the world served when it was
        # admitted, whatever the branch has moved to since.
        self.check(run["intent"] != issue.OPENING or run["head"] is not None
                   or admitted["admit"].get("base_head") == self.served_base[run["run"]],
                   "an opening Run applies on another base than it was admitted for")
        if not issue.still_admitted(admitted, again):
            # GitHub: a_superseded_run_fails
            run.update(conclusion="failure", outcome="superseded")
            self.note("run %s: apply refused, the issue changed (%s / %s)" % (run["run"], again["state"], again["reason"]))
            return
        if admitted["admit"].get("base_head") not in (None, again["admit"].get("base_head")):
            self.landed_on_an_older_base = True
        self.check(not self.held(), "I-21 an Effect on a held issue")
        self.check(not self.pausing(), "I-21 an Effect under a Pause")
        self.check(self.accepted(), "I-42 an Effect on an issue not accepted now")
        if run["intent"] == issue.IMPLEMENT:
            self.approved(self.linked, self.implemented[run["run"]], "applied")
        if self.faults and self.rng.random() < 0.2:
            # The Run ended by a fault of the issue: it investigated nothing, judged nothing, opened nothing.
            run.update(conclusion="failure", outcome="item")
            self.note("run %s: failed for the issue" % run["run"])
            return
        run["conclusion"] = "success"
        if run["intent"] == issue.INVESTIGATE:
            self.comments.append({"by": ANALYST["name"], "at": self.now()})
            self.note("run %s: the analyst commented" % run["run"])
        elif run["intent"] == issue.JUDGE_READINESS:
            if self.rng.random() < 0.7:
                self.check(not self.removed_by_a_person(issue.LABEL_READY),
                           "I-40 factory:ready added again after a person removed it for this content")
                self.label(issue.LABEL_READY, READINESS)
                self.note("run %s: readiness added factory:ready" % run["run"])
            else:
                self.note("run %s: readiness judged, and added nothing" % run["run"])
        elif run["intent"] == issue.IMPLEMENT:
            draft = [p for p in self.linked if p["number"] == self.implemented[run["run"]]][0]
            self.pushes(draft, "%040x" % (0xd0e00000 + self.minute))
            self.note("run %s: pushed to the draft #%d" % (run["run"], draft["number"]))
        elif run["intent"] == issue.OPENING:
            self.check(self.branch_head not in self.planted, "an opening Run applied on a branch the Factory never pushed")
            number = 100 + len(self.linked)
            self.branch_head = self.pushed[run["run"]] = "%040x" % (0xabc0 + number)
            # GitHub: a_closing_reference_is_read_from_any_pull_request
            self.linked.append({"number": number, "class": "agent", "opener": dict(AUTHOR_APP), "open": True,
                                "draft": True, "opened_at": self.now(), "merged_at": None, "closed_at": None,
                                "empty": False, "label_events": [], "closed_issue_at": None,
                                "draft_events": [], "link_events": [], "keyword": True, "keyword_spans": [], "close_events": []})
            self.pushes(self.linked[-1], self.branch_head)
            self.moves()
            self.note("run %s: opened the draft #%d" % (run["run"], number))

    def pushes(self, draft: dict, sha: str):
        """The Factory pushes `sha` to its draft: its checks run again, and its contract stands as drawn there."""
        if draft["number"] not in self.asks:
            self.asks[draft["number"]] = self.drafts.random() < 0.8
        draft.update(head={"sha": sha, "ref": "%s%d-1" % (t.WORK_PREFIX, ITEM["number"])}, checks="pending",
                     contract=CONTRACTS[int(self.drafts.random() * len(CONTRACTS))] if self.asks[draft["number"]] else "none")

    def removed_by_a_person(self, name: str) -> bool:
        return any(ev["label"] == name and ev["action"] == "unlabeled" and self.is_person(ev["by"])
                   and ev["at"] >= World.at(self.content_changed) for ev in self.events)

    # ---- the platform and the people
    def platform(self):
        """The pull request the Factory opened moves on its own Lifecycle; the queue merges it; a stranger's names
        the issue; another App labels."""
        if self.planter is not None and self.faults and self.branch_head is None and self.planter.random() < 0.1:
            # The fault: another App pushes a branch at the next work branch's name, as an App with contents: write
            # may; no opening Run recorded pushing its commit.
            self.branch_head = "%040x" % (0xfeed0000 + self.minute)
            self.planted.add(self.branch_head)
            self.reached.append(7)
            self.note("another App pushed a branch at the work branch's name")
            self.caused(PLATFORM)
            return
        mine = [p for p in self.linked if p["open"] and p["class"] == "agent"]
        if self.converter is not None and self.faults and mine and not mine[0]["draft"] and self.converter.random() < 0.5:
            who = OTHER_APP if self.converter.random() < 0.5 else MACHINE
            # GitHub: a_draft_change_is_timed
            # GitHub: who_changed_the_draft_flag_is_read
            mine[0]["draft"] = True
            mine[0]["draft_events"].append({"action": issue.DRAFTED, "by": dict(who), "at": self.now()})
            self.reached.append(10)
            self.note("%s converted #%d to draft" % (who["name"], mine[0]["number"]))
            self.caused(self.by_of(who))
            return
        if mine and mine[0].get("checks") == "pending" and self.drafts.random() < 0.5:
            # The draft's checks conclude against its head.
            mine[0]["checks"] = "failing" if self.drafts.random() < 0.5 else "passing"
            self.note("#%d checks %s" % (mine[0]["number"], mine[0]["checks"]))
            self.caused(PLATFORM)
            return
        if self.people and mine and mine[0].get("contract") in ("not_approved", "changed") and self.drafts.random() < 0.05:
            # A person approves the contract at its head.
            mine[0]["contract"] = "approved"
            self.note("#%d contract approved by a person" % mine[0]["number"])
            self.caused(HUMAN)
            return
        roll = self.rng.random()
        if mine and roll < 0.3:
            p = mine[0]
            # Only the Kernel's act marks the Factory's draft ready (decision 2646), in `apply_action`.
            if not p["draft"] and roll < 0.2 and self.true_state == "in_review":
                # The merge queue merges the Factory's pull request, after the Factory's approval and enqueue: the
                # change in the facts is the platform's, as the pull request's Lifecycle says of a queued merge. Only
                # while the issue is in review: the Controller dequeues the pull request of an issue a person held or
                # closed (the Maintainer's ruling on issue 227), so no merge lands while the issue is held or
                # declined, nor from new. Were one to land, the Kernel would read it as never done (issue 237).
                p.update(open=False, merged_at=self.now(), closed_at=self.now(), close_events=closed(p, self.now(), QUEUE), empty=False,
                         closed_issue_at=self.closes_the_issue())
                self.moves()
                self.note("#%d merged by the queue" % p["number"])
                self.caused(PLATFORM)
            return
        if self.faults and self.seed % STRANGER_PR_EVERY == STRANGER_PR and roll < 0.4 \
                and not any(p["class"] == "outside" for p in self.linked):
            self.linked.append({"number": 200 + len(self.linked), "class": "outside", "opener": dict(STRANGER),
                                "open": True, "draft": self.rng.random() < 0.5, "opened_at": self.now(),
                                "merged_at": None, "closed_at": None, "empty": False, "label_events": [], "closed_issue_at": None,
                                "draft_events": [], "link_events": [], "keyword": True, "keyword_spans": [], "close_events": []})
            self.reached.append(2)
            self.note("a stranger's pull request names the issue")
            self.caused(STRANGER_BY)
            return
        if self.faults and 0.44 <= roll < 0.45 and t.LABEL_HOLD not in self.labels:
            # GitHub: an_app_can_label
            self.label(t.LABEL_HOLD, OTHER_APP)
            self.note("another App added factory:hold")
            self.caused(PLATFORM)
        elif self.faults and 0.45 <= roll < 0.46 and issue.LABEL_TRIAGE not in self.labels:
            # An App the configuration does not name adds factory:triage: the Kernel counts it for nothing (I-41).
            self.label(issue.LABEL_TRIAGE, OTHER_APP)
            self.note("another App added factory:triage")
            self.caused(PLATFORM)

    def person(self):
        by = self.acting()
        self.caused(by)

    def acting(self) -> str:
        """The Maintainer, a colleague, or the outsider who opened the issue acts."""
        roll = self.rng.random()
        outsider = not self.is_person(self.author)
        if outsider and roll < 0.25:
            return self.outsider_acts()
        who = MAINTAINER if self.rng.random() < 0.7 else COLLEAGUE
        edited = [p for p in self.linked if p["number"] in self.late]
        if edited and roll < 0.5:
            # GitHub: a_merge_closes_the_issue_it_names_and_an_edit_after_it_closes_nothing
            self.linked.remove(edited[0])
            self.note("%s undid the edit, and #%d names the issue no more" % (who["name"], edited[0]["number"]))
            return HUMAN
        if self.state == "closed":
            if roll < 0.5:
                self.reopen(who)
            return HUMAN
        roll = self.rng.random()
        standing = [name for name in (issue.LABEL_TRIAGE, issue.LABEL_READY) if name in self.labels]
        if (self.seed % REMOVES_EVERY == REMOVES and standing and roll < 0.6
                and any(r["status"] == "in_progress" for r in self.runs)):
            # The fault: a person takes a label off while a Run is in flight, whose apply then writes nothing.
            name = standing[0]
            self.unlabel(name, who)
            self.writer_acted()
            self.reached.append(4)
            self.removal_in_flight = next(r["run"] for r in self.runs if r["status"] == "in_progress")
            self.note("%s removed %s while a Run was in flight" % (who["name"], name))
            return HUMAN
        if self.branch_head in self.planted and self.true_state == "held" and roll < 0.1:
            # A person called to the Hold deletes the planted branch: the next opening starts its own (decision 1207).
            self.branch_head = None
            self.note("%s deleted the planted branch" % who["name"])
            return HUMAN
        if self.held() and roll < 0.15:
            # Only a person ends what a label holds, whoever placed it (L-17).
            self.release()
            self.writer_acted()
            self.note("%s released the hold" % who["name"])
        elif not self.held() and roll < 0.06:
            name = t.LABEL_HOLD if self.rng.random() < 0.7 else t.LABEL_HANDS_OFF
            self.label(name, who)
            self.writer_acted()
            self.note("%s added %s" % (who["name"], name))
        elif roll < 0.22:
            self.edit(who)
        elif roll < 0.32:
            self.last_writer_comment = self.now()
            self.writer_acted()
            self.note("%s commented" % who["name"])
        elif roll < 0.42 and outsider and self.admits and t.LABEL_ADMIT not in self.labels:
            self.label(t.LABEL_ADMIT, who)
            self.writer_acted()
            self.note("%s admitted the issue" % who["name"])
        elif roll < 0.52:
            name = self.pick([issue.LABEL_TRIAGE, issue.LABEL_READY])
            if name in self.labels:
                self.unlabel(name, who)
                self.note("%s removed %s" % (who["name"], name))
            else:
                self.label(name, who)
                self.note("%s added %s" % (who["name"], name))
            self.writer_acted()
        elif roll < 0.60:
            self.close(who)
        elif roll < 0.75:
            self.on_the_pull_request(who)
        else:
            # A stranger comments: it changes nothing and renews nothing.
            self.note("a stranger commented")
            return STRANGER_BY
        return HUMAN

    def edit(self, who: dict):
        # GitHub: an_issues_content_time_is_read_apart
        self.content += 1
        self.content_changed = self.minute
        if self.is_person(who):
            self.writer_acted()
        self.note("%s edited the content -> %s" % (who["name"], self.cid()))

    def close(self, who: dict):
        if self.state == "closed":
            return
        self.state = "closed"
        if self.closed is None:
            self.closed = self.minute
        self.writer_acted()
        self.note("%s closed the issue" % who["name"])

    def reopen(self, who: dict):
        """A reopening by a person with write access begins a new life, from the Lifecycle's start, as the issue's
        opening did: `declined` is an end of the life that closed, and the new life's first State is no transition
        from it. A Hold, an admission and hands-off outlast it (section 4.1). By anyone else, the issue stays
        declined."""
        self.state, self.reopened_last = "open", self.minute
        # GitHub: a_reopening_names_its_actor
        if self.is_person(who):
            self.life_started, self.closed = self.minute, None
            self.reopened_last_by = "writer"
            self.writer_acted()
            self.starts()
            self.check(self.true_state in DECLARED_STATES, "I-44 a new life began in an undeclared State")
            self.began.add(self.true_state)
            self.note("%s reopened the issue: a new life, in %s" % (who["name"], self.true_state))
        else:
            self.reopened_last_by = "other"
            self.note("%s reopened the issue, which stays declined" % who["name"])

    def outsider_acts(self) -> str:
        roll = self.rng.random()
        if self.state == "closed" and self.seed % REOPENS_EVERY == REOPENS and roll < 0.6:
            self.reopen(STRANGER)
            self.reached.append(3)
            return STRANGER_BY
        if self.seed % EDITS_EVERY == EDITS and t.LABEL_ADMIT in self.labels and self.accepted() and roll < 0.8:
            # The fault: the admission counted until now, and counts no longer.
            self.edit(STRANGER)
            self.reached.append(1)
            return STRANGER_BY
        lag = LIMITS["max_close_lag_seconds"] // 60 + 1
        if self.faults and self.seed % LATE_EVERY == LATE and roll >= 0.8 and not self.late \
                and self.minute - self.life_started > lag:
            # GitHub: a_merge_closes_the_issue_it_names_and_an_edit_after_it_closes_nothing
            # A pull request of the Factory's that merged at the start of this life, closing nothing here, whose
            # description an edit now makes name the issue, long after the merge, as P-46's edit came a day after.
            number, merged = 400 + len(self.linked), World.at(self.life_started)
            self.linked.append({"number": number, "class": "agent", "opener": dict(AUTHOR_APP), "open": False,
                                "draft": False, "opened_at": merged, "merged_at": merged,
                                "closed_at": merged, "empty": False, "label_events": [], "closed_issue_at": None,
                                "draft_events": [], "link_events": [], "keyword": True, "keyword_spans": [], "close_events": closed({"close_events": []}, merged, QUEUE)})
            self.late.append(number)
            self.reached.append(6)
            self.note("an edit after its merge made #%d name the issue" % number)
            return STRANGER_BY
        self.note("the outsider commented")
        return STRANGER_BY

    def closes_the_issue(self):
        """The close a merge makes now: GitHub closes the open issue its references name, and the issue's timeline
        names the pull request the closer (P-33); an issue already closed it cannot close."""
        # GitHub: a_merge_closes_the_issue_it_names_and_an_edit_after_it_closes_nothing
        return self.now() if self.state == "open" else None

    def on_the_pull_request(self, who: dict):
        """A person acts on the linked pull request: marks the draft ready, converts it back, merges it or closes
        it unmerged; or opens one of their own."""
        theirs = [p for p in self.linked if p["open"] and p["class"] == "outside"]
        if theirs and self.rng.random() < 0.25:
            # A person merges or closes the stranger's pull request: it moves the issue no more than it did open.
            p = theirs[0]
            if self.rng.random() < 0.5:
                p.update(open=False, merged_at=self.now(), closed_at=self.now(), close_events=closed(p, self.now(), who), closed_issue_at=self.closes_the_issue())
                self.note("%s merged the stranger's #%d" % (who["name"], p["number"]))
            else:
                p.update(open=False, closed_at=self.now(), close_events=closed(p, self.now(), who))
                self.note("%s closed the stranger's #%d unmerged" % (who["name"], p["number"]))
            self.writer_acted()
            return
        mine = [p for p in self.linked if p["open"] and p["class"] in issue.MOVING_CLASSES]
        if not mine:
            if self.rng.random() < 0.3:
                self.linked.append({"number": 300 + len(self.linked), "class": "maintainer", "opener": dict(who),
                                    "open": True, "draft": self.rng.random() < 0.5, "opened_at": self.now(),
                                    "merged_at": None, "closed_at": None, "empty": False, "label_events": [], "closed_issue_at": None,
                                    "draft_events": [], "link_events": [], "keyword": True, "keyword_spans": [], "close_events": []})
                self.writer_acted()
                self.note("%s opened a pull request of their own" % who["name"])
            return
        p, roll = mine[0], self.rng.random()
        if roll < 0.3:
            # GitHub: a_draft_change_is_timed
            # GitHub: who_changed_the_draft_flag_is_read
            p["draft"] = not p["draft"]
            p["draft_events"].append({"action": issue.DRAFTED if p["draft"] else issue.READIED, "by": dict(who),
                                      "at": self.now()})
            self.note("%s %s #%d" % (who["name"], "converted to draft" if p["draft"] else "marked ready", p["number"]))
        elif roll < 0.6 and self.true_state != issue.DECLINED and not p["draft"]:
            # GitHub: a_draft_is_not_merged
            # Not while the issue is declined, closed or reopened by an outsider: the Lifecycle lets nothing out of
            # declined, and the Kernel would read the merge as done (issue 237 builds the Hold for it). A person's
            # merge while the issue is held stands: the Lifecycle declares held -> done by a person.
            p.update(open=False, merged_at=self.now(), closed_at=self.now(), close_events=closed(p, self.now(), who), empty=self.rng.random() < 0.1,
                     closed_issue_at=self.closes_the_issue())
            self.note("%s merged #%d" % (who["name"], p["number"]))
        else:
            p.update(open=False, closed_at=self.now(), close_events=closed(p, self.now(), who))
            self.note("%s closed #%d unmerged" % (who["name"], p["number"]))
        self.writer_acted()

    # ---- steps and invariants
    def step(self):
        self.minute += 1
        if self.true_state in (issue.DONE,):
            return
        roll = self.rng.random()
        if roll < 0.40:
            # GitHub: a_tick_can_be_lost
            if not (self.faults and self.rng.random() < 0.3) or self.lasting():
                self.poll()
            else:
                self.gap = True
        elif roll < 0.58:
            self.start_next()
        elif roll < 0.76:
            self.finish_run()
        elif roll < 0.90 or not self.people:
            self.platform()
        else:
            self.person()
        self.invariants()

    def invariants(self):
        self.check(len([r for r in self.runs if r["status"] == "in_progress"]) <= 1, "I-44 two Runs in flight")
        # GitHub: a_run_waits_its_turn
        self.check(len([r for r in self.runs if r["status"] in ("in_progress", "queued")]) <= 2,
                   "the lane holds more than one Run waiting behind the one that holds it")
        # I-40: factory:ready is added by nobody but the readiness App inside its Run, or a person.
        for ev in self.events:
            if ev["label"] == issue.LABEL_READY and ev["action"] == "labeled":
                self.check(self.is_person(ev["by"]) or ev["by"]["name"] == READINESS["name"],
                           "I-40 factory:ready added by %s" % ev["by"]["name"])
        # I-41: a label the Kernel counts was added by a person with write access or by its declared App.
        for state, name, app in (("triage", issue.LABEL_TRIAGE, CONTROLLER), ("ready", issue.LABEL_READY, READINESS)):
            adds = [ev for ev in self.events if ev["label"] == name and ev["action"] == "labeled"]
            if self.true_state == state and adds:
                self.check(self.is_person(adds[-1]["by"]) or adds[-1]["by"]["name"] == app["name"],
                           "I-41 %s counted though %s added it last" % (name, adds[-1]["by"]["name"]))
        # I-41: a Hold a person placed stands until a person removes it; a new life begins only by a writer.
        if self.reopened_last_by == "other":
            self.check(self.true_state in (issue.DECLINED, None),
                       "I-41 a reopening by someone without write access began a new life")
        # I-43: after a linked pull request closes without being done, the Factory opens at most max_unmerged_closes
        # more, until a person removes the Hold or begins a new life; an empty merge is such a close.
        released = [ev["at"] for ev in self.events
                    if ev["label"] == t.LABEL_HOLD and ev["action"] == "unlabeled" and self.is_person(ev["by"])]
        since = max([World.at(self.life_started)] + released)
        closes = [p["closed_at"] for p in self.linked if p["class"] in issue.MOVING_CLASSES and not p["open"]
                  and (p["merged_at"] is None or p["empty"]) and p["closed_at"] >= since]
        opened_after = [p for p in self.linked if p["class"] == "agent" and closes and p["opened_at"] > min(closes)]
        self.check(len(opened_after) <= LIMITS["max_unmerged_closes"], "I-43 the Factory opened past max_unmerged_closes")
        # I-39: with every unadmitted stranger's pull request read out, the State is the same, after every step.
        strangers = [p for p in self.linked if p["class"] == "outside" and not issue.admitted_once(p)]
        if strangers:
            facts = self.facts()
            without = dict(facts, linked=[p for p in facts["linked"] if p not in strangers])
            self.check(issue.derive(without, self.records(), CONFIG)["state"]
                       == issue.derive(facts, self.records(), CONFIG)["state"],
                       "I-39 a stranger's pull request moved the issue")
        # Issue 267: a pull request an edit after its merge made name the issue closed nothing: with it read out the
        # State is the same, or, within max_close_lag_seconds of its merge, the Kernel waits; never done, after every
        # step.
        if [p for p in self.linked if p["number"] in self.late]:
            facts = self.facts()
            without = dict(facts, linked=[p for p in facts["linked"] if p["number"] not in self.late])
            read, past = issue.derive(facts, self.records(), CONFIG), issue.derive(without, self.records(), CONFIG)
            self.check(read["state"] == past["state"] or (read["state"], read["reason"]) == (None, "merge_closing"),
                       "a reference an edit added after a merge moved the issue")
        # I-8: every act since a writer acted is under the ceiling, but the Hold that stops work, by one.
        ceiling = LIMITS["max_acts_per_item"]
        self.check(self.acts <= ceiling or (self.acts == ceiling + 1 and self.last_act == issue.PLACE_HOLD),
                   "I-8 acts since a writer exceed the ceiling")
        since = [r for r in self.runs if (self.last_writer is None or r["started_at"] > self.last_writer)
                 and r["outcome"] != "superseded"]
        # A Role's Run that spent no model, failing before its Engine step or never started, is counted apart (757).
        outside = [r for r in since if (r["outcome"] == "environment" and r.get("engine_started") is False)
                   or (r.get("never_ran") and r["outcome"] is None)]
        self.check(len([r for r in since if r not in outside]) <= LIMITS["max_runs_per_item"] + 1, "run ceiling per item")
        self.check(len(outside) <= LIMITS["max_environment_runs_per_item"] + 1, "Runs that spent no model per item")

    def settle(self, steps: int = 400):
        """Stop the faults and the people, and let the Factory finish."""
        self.faults = self.people = False
        last = None
        for _ in range(steps):
            self.step()
            if self.true_state in (issue.DONE, issue.DECLINED):
                break
        last = issue.decide(self.facts(), self.records(), self.unpaused(), CONFIG, self.now())
        return last


DECLARED_STATES = set(LIFECYCLE["states"])
