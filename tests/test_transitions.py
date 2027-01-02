"""Every change of State the Kernel can make, and who makes it, is one its Lifecycle declares (I-12).

The changes are found, not listed. Every change anyone can make to a pull request (a `Move`) is applied to facts for
each State and reason the Kernel can give (`BASES`), and again to everything one change from there. Each change that
moves the Kernel's State is a transition, made by whoever made the change: a person (`human`), a Lens (`lens`), the
Factory's own Run, act or App (`factory`), or GitHub itself and any App no Role owns (`platform`).

How complete it is. `test_every_reason_the_kernel_gives_with_a_state_has_facts` reads every reason that comes with a
State from the Kernel's source and fails until `BASES` reaches each, so a new reason or State cannot go unchecked. The
moves are every kind of change the facts schema can record, by everyone who can make it; the Factory's Runs and acts are
made only when the Kernel asks for them, as the Controller makes them, and `apply` writes nothing to an item that is
held or changed. Two changes deep reaches a change that needs one to set it up. The seeded simulation runs thousands of
changes deep, and `tests/test_simulator.py::test_invariants_hold_under_faults` fails if it makes a transition this does
not find. The comparison runs both ways: a transition the Lifecycle declares and nothing here makes fails too, unless
`UNREACHED` keeps it with the reason. What it cannot reach: a sequence that needs three changes to set up, which no base
starts nearer to and the seeds miss; a Pause, capacity or concurrency, which keep the State and change only the outcome;
and what no move makes: a rebase that changes the diff's size, a second check run a Lens's own App reports on unchanged
content (a re-run, which is a person's act), and a push by the machine user, which only approves.
"""
from __future__ import annotations

import ast
import copy
import datetime
import json
import marshal
import unittest

from kernel import issue
from kernel import terms as t
from kernel.decide import decide
from kernel.derive import standing_labels
from tests import test_issue as issue_facts
from tests.support import (CONFIG, GREEN, MAINTAINER, OTHER_APP, QUEUE_APP, REPORTER, ROOT, context, contract,
                           evidence, facts, labelled, review, run, thread)
from tests.support import changed as a_file
from tools import check_lifecycle
from tools.jsonschema_lite import validate

FACTS_SCHEMA = json.loads((ROOT / "schemas" / "facts.schema.json").read_text())
LIFECYCLE = check_lifecycle.load("pull_request")
LIMITS = CONFIG["limits"]
START = datetime.datetime(2026, 10, 11, 12, 0, 0)
# Facts are made at minutes before this; every change is made after it, a minute apart.
FIRST_MOVE = 30

COLLEAGUE = {"kind": "human", "name": "a-colleague", "can_write": True}
STRANGER = {"kind": "human", "name": "stranger", "can_write": False}
REVIEWER_APP = {"kind": "lens", "name": "pr-review", "can_write": True}
QUEUE_APP = {"kind": "queue", "name": "combsmith-sf-queue[bot]", "can_write": False}
AUTHOR_APP = {"kind": "app", "name": "combsmith-sf-dev-lead[bot]", "can_write": True}
# An App that is neither a Lens's nor a Role's: any App installed with write access.
ANOTHER_APP = {"kind": "app", "name": "another-app[bot]", "can_write": True}
MACHINE = {"kind": "machine_user", "name": CONFIG["approver"], "can_write": True}
AGENT = {"class": "agent", "author": AUTHOR_APP["name"], "last_pusher": AUTHOR_APP["name"]}
DEPENDENCY = {"class": "dependency", "author": "dependabot[bot]", "last_pusher": "dependabot[bot]"}
OUTSIDE = {"class": "outside", "author": "a-stranger", "last_pusher": "a-stranger"}
PENDING = [dict(c, conclusion="queued", completed_at=None) for c in GREEN]
# A dependency bot's pin of an Action, in the workflow file a Lens is read from: a change to a protected path.
PIN = ".github/workflows/verify.yml"


def at(minute: int) -> str:
    return (START + datetime.timedelta(minutes=minute)).strftime("%Y-%m-%dT%H:%M:%SZ")


def reviewed(content="sha256:aaaa", minute=10, name="r1") -> dict:
    return run(content=content, at=at(minute), name=name)


def fix(minute=20, name="f1", **over) -> dict:
    return run(role=CONFIG["author_role"], intent="fix-findings", at=at(minute), name=name, **over)


def ruling(minute=22, name="o1") -> dict:
    return run(role=CONFIG["owner_role"], intent="adjudicate-findings", at=at(minute), name=name)


def failures(count: int, intent="review-change", outcome="item") -> list:
    return [run(intent=intent, conclusion="failure", outcome=outcome, at=at(11 + i), name="x%d" % i)
            for i in range(count)]


def unstarted(count: int) -> list:
    """`count` Runs that failed for the environment before their Engine step started: each spent no model (0202)."""
    return [dict(r, engine_started=False) for r in failures(count, outcome="environment")]


def base(runs=(), **over) -> dict:
    """A pull request as the Kernel reads it: its facts, its Runs, and the minute of its last change. Each is one the
    Factory opened, for issue 7, as each of the simulator's is: the author Role mends no other (decision 0216), and
    what an item that waits for its author may do is issue 824's to explore."""
    return {"facts": facts(**dict({"opened_for": 7, "issue_stands": "open"}, **over)), "runs": [copy.deepcopy(r) for r in runs],
            "minute": FIRST_MOVE}


PERSONS_THREAD = thread(kind="human", name=MAINTAINER["name"], severity=None)
APPROVED = [review()]
# A Lens's thread its review rejected after the last answer.
REJECTED_THREAD = thread(ruling="rejected", ruled_at=at(28))


def rejected_laps() -> list:
    """`max_rounds` fixes, each followed by the owner Role's review, which makes it a round (2724). REJECTED_THREAD is the
    author's again, so the next fix meets the bound."""
    return [reviewed()] + [r for i in range(LIMITS["max_rounds"])
                           for r in (fix(20 + 2 * i, "a%d" % i), reviewed(minute=21 + 2 * i, name="o%d" % i))]


# Evidence that every criterion of the default contract passes on the default content.
ACCEPTED = [evidence("AC-1"), evidence("AC-2")]
# Facts for every State and reason the Kernel gives with a State, and for the classes of pull request.
BASES = {
    "awaiting_checks": base(checks=PENDING),
    "awaiting_checks, an agent's": base(checks=PENDING, **AGENT),
    "awaiting_review": base(),
    "awaiting_review, an agent's": base(**AGENT),
    "awaiting_review of the author's answer": base([reviewed(), fix()], content_id="sha256:bbbb", threads=[thread()]),
    "a dependency update awaiting its checks": base(checks=PENDING, **DEPENDENCY),
    "a dependency update, approved": base(reviews=APPROVED, **DEPENDENCY),
    # One that changes a workflow's pin: it waits for the model review, and is queued only once reviewed.
    "a dependency update to a workflow's pin, awaiting its review": base(
        changed_paths=[a_file(PIN), a_file("docs/notes.md")], **DEPENDENCY),
    "a dependency update to a workflow's pin, queued": base(
        [reviewed()], reviews=APPROVED, queue=True, acts_since_writer=2,
        changed_paths=[a_file(PIN), a_file("docs/notes.md")], **DEPENDENCY),
    # An agent's change to the review Role's manifest: reviewed, it waits for a person's approval of its head (issue 140).
    "an agent's change to a model Lens's input, awaiting a person": base(
        [reviewed()], changed_paths=[a_file("roles/pr-review.json"), a_file("docs/notes.md")], **AGENT),
    # And to a path only a person decides, which no Lens reads: the same wait, under its own code (issue 746).
    "an agent's change to a path only a person decides, awaiting a person": base(
        [reviewed()], changed_paths=[a_file("release/decision-points.json"), a_file("docs/notes.md")], **AGENT),
    # A dependency bot's rebase at the act ceiling: held, then rebased, then its last check passes, and held again.
    "a dependency update held at the act ceiling": base(content_id="sha256:bbbb", reviews=APPROVED,
                                                        acts_since_writer=LIMITS["max_acts_per_item"], **DEPENDENCY),
    "a dependency update at the act ceiling, awaiting its last check": base(
        content_id="sha256:bbbb", reviews=APPROVED, acts_since_writer=LIMITS["max_acts_per_item"],
        checks=GREEN[:2] + PENDING[2:], **DEPENDENCY),
    "check_unreadable": base(checks=GREEN[:1] + [dict(GREEN[1], conclusion="neutral")] + GREEN[2:]),
    "check_unreadable from another App": base(checks=GREEN + [dict(GREEN[0], app_id=OTHER_APP)]),
    "check_failed": base(checks=[dict(GREEN[0], conclusion="failure")] + GREEN[1:]),
    "check_failed, with a fix Run": base([fix(status="in_progress")], checks=[dict(GREEN[0], conclusion="failure")]
                                         + GREEN[1:]),
    "conflict": base(mergeable=False),
    "conflict, after a review": base([reviewed()], mergeable=False),
    "conflict, on the owner's turn": base([reviewed(), fix()], threads=[thread()], mergeable=False),
    "findings_open": base([reviewed()], threads=[thread()]),
    "findings_open, an agent's": base([reviewed()], threads=[thread()], **AGENT),
    "findings_open, with a fix Run": base([reviewed(), fix(status="in_progress")], threads=[thread()]),
    "human_finding": base([reviewed()], threads=[PERSONS_THREAD]),
    "human_finding, requested by a colleague": base([reviewed()], reviews=[review("changes_requested", **COLLEAGUE)],
                                                    **AGENT),
    "awaiting_human": base([reviewed(), fix()], threads=[PERSONS_THREAD]),
    "security_thread_needs_person": base([reviewed()], threads=[thread(category="security", resolved=True,
                                                                      resolved_by=QUEUE_APP, ruling="accepted")]),
    "adjudication_needs_person": base([reviewed(), fix()], threads=[thread()]),
    "resolve_due": base([reviewed(), fix(), ruling()], threads=[thread(ruling="accepted")]),
    "adjudication_needs_person, with a ruling Run": base([reviewed(), fix(), dict(ruling(), status="in_progress",
                                                                              conclusion=None)], threads=[thread()]),
    "adjudication_needs_person, and a fix Run still running": base(
        [reviewed(), fix(), fix(24, "f2", status="in_progress")], threads=[thread()]),
    "adjudication_needs_person, and a person's thread answered": base(
        [reviewed(), fix()], threads=[thread(), dict(PERSONS_THREAD, id="T2")]),
    "approval_due": base([reviewed()]),
    "approval_due, an agent's": base([reviewed()], **AGENT),
    "approved": base([reviewed()], reviews=APPROVED),
    "approved, an agent's": base([reviewed()], reviews=APPROVED, **AGENT),
    "in_merge_queue": base([reviewed()], reviews=APPROVED, queue=True, acts_since_writer=2),
    "in_merge_queue, at the act ceiling": base([reviewed()], reviews=APPROVED, queue=True,
                                               acts_since_writer=LIMITS["max_acts_per_item"]),
    "in_merge_queue, an agent's": base([reviewed()], reviews=APPROVED, queue=True, acts_since_writer=2, **AGENT),
    "approval_lost": base([reviewed()], queue=True, acts_since_writer=2),
    "gate_open": base([reviewed()], reviews=APPROVED, queue=True, acts_since_writer=2, threads=[PERSONS_THREAD]),
    "human_hold": base([reviewed()], label_events=[labelled(t.LABEL_HOLD)]),
    # Its issue held or closed holds it, and takes a queued one out (decision 0232).
    "issue_stopped, its issue held": base([reviewed()], issue_stands="held"),
    "issue_stopped, its issue closed": base([reviewed()], issue_stands="closed"),
    "issue_stopped, queued": base([reviewed()], reviews=APPROVED, queue=True, acts_since_writer=2, issue_stands="held"),
    "human_hold, from hands-off an App placed": base([reviewed()], label_events=[labelled(t.LABEL_HANDS_OFF,
                                                                                         AUTHOR_APP)]),
    "hands_off": base([reviewed()], label_events=[labelled(t.LABEL_HANDS_OFF)]),
    "hands_off, queued": base([reviewed()], reviews=APPROVED, queue=True, acts_since_writer=2,
                              label_events=[labelled(t.LABEL_HANDS_OFF)]),
    "outside_not_admitted": base(**OUTSIDE),
    "outside, admitted": base(label_events=[labelled(t.LABEL_ADMIT, at=at(5))], **OUTSIDE),
    # An admitted outsider's pull request, reviewed and approved, and queued: the author's own edit of the description
    # holds it until a person approves after the edit (P-58, issue 519).
    "outside, admitted and approved": base([reviewed()], reviews=APPROVED,
                                           label_events=[labelled(t.LABEL_ADMIT, at=at(5))], **OUTSIDE),
    "outside, admitted and approved, its description edited since": base(
        [reviewed()], reviews=APPROVED, description_edited_at=at(30),
        label_events=[labelled(t.LABEL_ADMIT, at=at(5))], **OUTSIDE),
    "outside, admitted and queued": base([reviewed()], reviews=APPROVED, queue=True,
                                         label_events=[labelled(t.LABEL_ADMIT, at=at(5))], **OUTSIDE),
    "empty_diff": base(diff={"files": 0, "lines": 0, "truncated": False}),
    "too_large": base(diff={"files": 2, "lines": 40, "truncated": True}),
    "approver_is_author_or_last_pusher": base([reviewed()], last_pusher=CONFIG["approver"]),
    "attempts_exhausted": base(failures(LIMITS["max_attempts"]), checks=GREEN),
    "attempts_exhausted, of approvals": base([reviewed()] + failures(LIMITS["max_attempts"], "issue-approval")),
    # The simulator's seed 297: a review admitted on a list read one Run short, past its attempts. The item is held
    # while it runs, so `apply` writes nothing and the Run is superseded: it never reports, and the Hold stays.
    "attempts_exhausted, with a review Run": base(
        failures(LIMITS["max_attempts"]) + [dict(reviewed(minute=25, name="r9"), status="in_progress", conclusion=None)]),
    "attempts_exhausted, of approvals, with a Run": base(
        [reviewed()] + failures(LIMITS["max_attempts"], "issue-approval")
        + [dict(reviewed(minute=25, name="r9"), status="in_progress", conclusion=None)]),
    # A Role's last Run ended on a code only a person can mend: held for a person (issue 838).
    "run_needs_person": base(failures(1, outcome="person"), checks=GREEN),
    "run_needs_person, of a fix": base([reviewed(), fix(conclusion="failure", outcome="person")], threads=[thread()]),
    "run_ceiling": base([reviewed()] + failures(LIMITS["max_runs_per_item"] - 1, outcome="capacity"),
                        threads=[thread()]),
    "run_ceiling, one Run short": base([reviewed()] + failures(LIMITS["max_runs_per_item"] - 2, outcome="capacity"),
                                       threads=[thread()]),
    "run_ceiling, awaiting checks": base(failures(LIMITS["max_runs_per_item"], outcome="capacity"),
                                         checks=PENDING),
    "awaiting_review at the Run ceiling, with a review Run": base(
        failures(LIMITS["max_runs_per_item"] - 1, outcome="capacity")
        + [dict(reviewed(minute=25, name="r9"), status="in_progress", conclusion=None)]),
    "check_failed at the Run ceiling, with a review Run": base(
        failures(LIMITS["max_runs_per_item"] - 1, outcome="capacity")
        + [dict(reviewed(minute=25, name="r9"), status="in_progress", conclusion=None)],
        checks=[dict(GREEN[0], conclusion="failure")] + GREEN[1:]),
    "adjudication_needs_person at the Run ceiling, with a ruling Run": base(
        [reviewed(), fix()] + failures(LIMITS["max_runs_per_item"] - 3, outcome="capacity")
        + [dict(ruling(25, "o9"), status="in_progress", conclusion=None)], threads=[thread()]),
    # A Role's Runs that ended `environment` are counted apart, toward a bound of their own (issue 757).
    "environment_ceiling": base([reviewed()] + unstarted(LIMITS["max_environment_runs_per_item"]),
                                threads=[thread()]),
    "environment_ceiling, one Run short": base(
        [reviewed()] + unstarted(LIMITS["max_environment_runs_per_item"] - 1), threads=[thread()]),
    "environment_ceiling, awaiting review, one Run short": base(
        unstarted(LIMITS["max_environment_runs_per_item"] - 1)),
    # Each State that wants no Run, or an act, sits at the bound apart unheld; a change the platform makes then asks
    # for a Run the bound forbids.
    "awaiting_human at the bound apart": base([reviewed(), fix()] + unstarted(LIMITS["max_environment_runs_per_item"]),
                                              threads=[PERSONS_THREAD]),
    "resolve_due at the bound apart": base([reviewed(), fix(), ruling()] + unstarted(LIMITS["max_environment_runs_per_item"]),
                                           threads=[thread(ruling="accepted")]),
    # Once the queue App resolves the first, the Lens's second thread, opened after the fix, asks for the next fix.
    "resolve_due at the bound apart, with a thread opened since the fix": base(
        [reviewed(), fix(), ruling()] + unstarted(LIMITS["max_environment_runs_per_item"]),
        threads=[thread(ruling="accepted"), thread("T2", at=at(50))]),
    "approved at the bound apart": base([reviewed()] + unstarted(LIMITS["max_environment_runs_per_item"]), reviews=APPROVED),
    "in_merge_queue at the bound apart": base([reviewed()] + unstarted(LIMITS["max_environment_runs_per_item"]),
                                              reviews=APPROVED, queue=True, acts_since_writer=2),
    "environment_ceiling, awaiting checks": base(unstarted(LIMITS["max_environment_runs_per_item"]), checks=PENDING),
    "awaiting_review at the bound apart, with a review Run": base(
        unstarted(LIMITS["max_environment_runs_per_item"] - 1)
        + [dict(reviewed(minute=45, name="r9"), status="in_progress", conclusion=None)]),
    "adjudication_needs_person at the bound apart, with a ruling Run": base(
        [reviewed(), fix()] + unstarted(LIMITS["max_environment_runs_per_item"] - 1)
        + [dict(ruling(45, "o9"), status="in_progress", conclusion=None)], threads=[thread()]),
    "adjudication_needs_person, one Run short of the bound apart": base(
        [reviewed(), fix()] + unstarted(LIMITS["max_environment_runs_per_item"] - 1),
        threads=[thread()]),
    "max_rounds": base(rejected_laps(), threads=[REJECTED_THREAD]),
    "act_ceiling": base([reviewed()], acts_since_writer=LIMITS["max_acts_per_item"]),
    # A Hold that leaves on a conflict or a reopened thread, one change from coming back: each starts nearer than two
    # changes from another base would reach.
    "act_ceiling, conflicted": base([reviewed()], acts_since_writer=LIMITS["max_acts_per_item"], mergeable=False),
    "attempts_exhausted, of approvals, conflicted": base([reviewed()] + failures(LIMITS["max_attempts"],
                                                                                "issue-approval"), mergeable=False),
    "approver_is_author_or_last_pusher, conflicted": base([reviewed()], last_pusher=CONFIG["approver"],
                                                          mergeable=False),
    "approver_is_author_or_last_pusher, awaiting review": base(last_pusher=CONFIG["approver"]),
    "adjudication_needs_person at the act ceiling, with a ruling Run": base(
        [reviewed(), fix(), dict(ruling(), status="in_progress", conclusion=None)], threads=[thread()],
        acts_since_writer=LIMITS["max_acts_per_item"]),
    "max_rounds, conflicted": base(rejected_laps(), threads=[REJECTED_THREAD], mergeable=False),
    "act_ceiling, one act short": base([reviewed()], acts_since_writer=LIMITS["max_acts_per_item"] - 1),
    "draft": base(is_draft=True),
    "base_not_protected": base(targets_protected=False),
    "base_not_protected, held": base([reviewed()], targets_protected=False, label_events=[labelled(t.LABEL_HOLD)]),
    "base_not_protected, approved": base([reviewed()], targets_protected=False, reviews=APPROVED),
    "base_not_protected, a draft": base(targets_protected=False, is_draft=True),
    "merged": base(state="merged"),
    "closed": base(state="closed"),
    # An item with an acceptance contract: its evidence not yet given, a criterion failing, and every one passing.
    "acceptance_evidence_missing": base([reviewed()], acceptance=contract()),
    "acceptance_evidence_missing, an agent's": base([reviewed()], acceptance=contract(), **AGENT),
    "acceptance_failed": base([reviewed()], acceptance=contract(results=[evidence("AC-1", "failing")])),
    "acceptance_failed, with a fix Run": base([reviewed(), fix(status="in_progress")],
                                              acceptance=contract(results=[evidence("AC-1", "failing")])),
    "approval_due, with a contract": base([reviewed()], acceptance=contract(results=ACCEPTED)),
    "in_merge_queue, with a contract": base([reviewed()], reviews=APPROVED, queue=True, acts_since_writer=2,
                                            acceptance=contract(results=ACCEPTED)),
    # A contract no person approved, and one changed since a person did: each a Hold before anything admits a Run.
    "contract_not_approved": base([reviewed()], acceptance=contract(results=ACCEPTED, by=None)),
    "contract_not_approved, an agent's": base(acceptance=contract(by=None), **AGENT),
    "contract_changed": base([reviewed()], acceptance=contract(results=ACCEPTED, head="sha256:" + "0" * 64)),
    "contract_changed, queued": base([reviewed()], reviews=APPROVED, queue=True, acts_since_writer=2,
                                     acceptance=contract(results=ACCEPTED, head=None)),
    # A criterion only a person passes, by approving this content, on an agent's pull request.
    "acceptance_needs_person": base([reviewed()], acceptance=contract([("AC-1", "human"), "AC-2"], [evidence("AC-2")]),
                                    **AGENT),
    # A criterion of a kind no Lens may report: a Hold until a person names one or approves a contract without it.
    "acceptance_no_reporter": base([reviewed()],
                                   acceptance=contract([("AC-1", "scenario"), "AC-2"], [evidence("AC-2")])),
}


def now(pr: dict) -> str:
    return at(pr["minute"])


def kernel(pr: dict) -> dict:
    ctx = context(passes_since=now(pr), **pr.get("context", {}))
    return decide(pr["facts"], pr["runs"], ctx, pr.get("config", CONFIG), now(pr))


# Facts for the reasons that keep the State they were given: a Pause, capacity, concurrency, a Run that cannot be told
# whose it is and a count of acts that cannot be read. They change no State, so they are not explored; each must still
# be given.
STILL = {
    "paused": dict(base([reviewed()]), context={"paused": True}),
    "pause_unreadable": dict(base([reviewed()]), context={"paused": None}),
    "capacity": dict(base(), context={"model_deferred_until": "2099-01-01T00:00:00Z"}),
    "capacity_unreadable": dict(base(), context={"active_runs": None}),
    # A Role that pushes waits for GitHub's reset in its installation, or for a wait that can be read (issue 838).
    "github_capacity": dict(base(), context={"github_deferred": [{"role": "pr-review", "owner": "combsmith",
                                                                  "until": "2099-01-01T00:00:00Z"}]},
                            config=dict(CONFIG, pushers=["pr-review"])),
    "github_capacity_unreadable": dict(base(), config=dict(CONFIG, pushers=None)),
    "concurrency": dict(base(), context={"active_runs": CONFIG["limits"]["org_max_active_runs"]}),
    "run_unidentified": dict(base(), context={"unidentified_runs": [{"run": "39086879694", "created_at": at(0),
                                                                     "status": "in_progress"}]}),
    # Past max_unnamed_runs completed Runs unnamed long past the window, every Run waits for a person (issue 270).
    "runs_unnamed": dict(base(), context={"unidentified_runs": [
        {"run": str(7 + i), "created_at": "2026-10-01T00:00:00Z", "status": "completed"}
        for i in range(CONFIG["limits"]["max_unnamed_runs"] + 1)]}),
    "last_pusher_unreadable": base([reviewed()], last_pusher=None),
    # How its issue stands was not read (decision 0232).
    "issue_stands_unreadable": base([reviewed()], issue_stands=None),
    # A count the facts schema refuses, which the Kernel still reads as unreadable.
    "acts_unreadable": base([reviewed()], acts_since_writer=None),
    # A result on this content for a criterion the contract does not name: no State, so nothing to explore from.
    "acceptance_unreadable": base([reviewed()], acceptance=contract(results=ACCEPTED + [evidence("AC-9")])),
    # A path the schema refuses, which the Kernel still reads as unreadable.
    "paths_unreadable": base([reviewed()], changed_paths=[a_file("docs/../lifecycle/issue.json"),
                                                           a_file("docs/notes.md")]),
}


# ---- the changes, each by one actor. A change returns the pull request after it, or None where it cannot be made.

def changed(pr: dict) -> dict:
    """A copy of `pr` a minute later, for a change to be made to."""
    out = marshal.loads(marshal.dumps(pr))     # a deep copy of plain data, and quicker than copy.deepcopy
    out["minute"] += 1
    return out


def open_item(fn):
    """A change that can be made only to a pull request that is open."""
    def move(pr):
        return fn(changed(pr)) if pr["facts"]["state"] == "open" else None
    move.__name__ = fn.__name__
    return move


def push(pr: dict, who: str, writer: bool, diff=None, keep=False) -> dict:
    """A push to the head: new content, or with `keep` a head that leaves the diff as it was, its content id the same, as
    GitHub did on pull request 847 (issue 855). Either way the checks start again on the new head."""
    f = pr["facts"]
    content = f["content_id"] if keep else "sha256:%04x" % pr["minute"]
    diff = f["diff"] if keep else diff or {"files": 2, "lines": 40, "truncated": False, "characters": 1600}
    f.update(content_id=content, last_push_at=now(pr), last_pusher=who, queue=False,
             mergeable=True, checks=copy.deepcopy(PENDING), diff=diff)
    if writer:
        f["last_writer_action_at"] = now(pr)
    pr.pop("rerun", None)
    return pr


def writer_acted(pr: dict) -> dict:
    pr["facts"]["last_writer_action_at"] = now(pr)
    return pr


def label(pr: dict, name: str, by: dict, action="labeled") -> dict:
    pr["facts"]["label_events"].append(labelled(name, by, now(pr), action))
    return writer_acted(pr) if by["kind"] == "human" and by["can_write"] else pr


def new_thread(pr: dict, by: dict, **over) -> dict:
    f = pr["facts"]
    th = thread("T%d" % (len(f["threads"]) + 1), kind=by["kind"], name=by["name"], can_write=by["can_write"],
                at=now(pr), **over)
    f["threads"].append(th)
    return pr


def resolve(pr: dict, by: dict, which) -> dict:
    """`by` resolves every open thread `which` picks."""
    found = [th for th in pr["facts"]["threads"] if not th["resolved"] and which(th)]
    if not found:
        return None
    for th in found:
        th.update(resolved=True, resolved_by=dict(by))
    return pr


def reopen(pr: dict, by: dict) -> dict:
    """`by` marks unresolved again every resolved thread it may: a person any, a Lens's App its own Lens's."""
    found = [th for th in pr["facts"]["threads"] if th["resolved"]
             and (by["kind"] == "human" or th["opened_by"]["name"] == by["name"])]
    if not found:
        return None
    for th in found:
        th.update(resolved=False, resolved_by=None)
    return writer_acted(pr) if by["kind"] == "human" else pr


def person_review(pr: dict, state: str) -> dict:
    f = pr["facts"]
    if COLLEAGUE["name"] in (f["author"], f["last_pusher"]):
        return None
    f["reviews"].append(review(state, content=f["content_id"], at=now(pr), **COLLEAGUE))
    return writer_acted(pr)


def dismiss(pr: dict, by: dict, whose: str) -> dict:
    live = [rv for rv in pr["facts"]["reviews"] if rv["by"]["name"] == whose and rv["state"] != "dismissed"]
    if not live:
        return None
    live[-1].update(state="dismissed", dismissed_from=live[-1]["state"], dismissed_by=dict(by))
    return writer_acted(pr) if by["kind"] == "human" else pr


def check(pr: dict, i: int, conclusion: str, rerun: bool = False) -> dict:
    """The i-th required check reports. On a run a person started again, on unchanged content, the verdict is that
    person's (the ruling on #38): a Lens reports once for each run, and only a person runs a check again."""
    c = pr["facts"]["checks"][i]
    again = pr.get("rerun", [])
    if CONFIG["check_conclusions"].get(c["conclusion"]) != "pending" or (i in again) != rerun:
        return None
    c.update(conclusion=conclusion, completed_at=now(pr))
    pr["rerun"] = [j for j in again if j != i]
    return pr


def ran_again(pr: dict, which) -> dict:
    """A person runs again each required check `which` picks: it is pending until its Lens reports once more, and the
    re-run replaces the run it repeats."""
    checks = pr["facts"]["checks"]
    again = [i for i, c in enumerate(checks) if c["app_id"] != OTHER_APP and which(c)]
    if not again:
        return None
    for i in again:
        checks[i].update(conclusion="queued", completed_at=None)
    pr["rerun"] = sorted(set(pr.get("rerun", [])) | set(again))
    return writer_acted(pr)


def ending(pr: dict, conclusion="success", outcome=None, intent=None) -> dict:
    """The oldest Run not yet completed ends. None when there is none, or it is not of `intent`."""
    live = [r for r in pr["runs"] if r["status"] != "completed"]
    if not live or (intent is not None and live[0]["intent"] != intent):
        return None
    live[0].update(status="completed", conclusion=conclusion, outcome=outcome)
    return pr


def before_engine(pr: dict):
    """The oldest Run not yet completed fails for the environment before its Engine step started, or None."""
    live = [r for r in pr["runs"] if r["status"] != "completed"]
    if ending(pr, "failure", "environment") is None:
        return None
    live[0]["engine_started"] = False
    return pr


def applies(pr: dict, intent: str):
    """The oldest Run not yet completed, of `intent`, succeeds, and `apply` makes its Effects: or None.

    `apply` reads the item again first, and writes nothing to one that is held or whose content changed (decision
    0004); the Run then fails as superseded, which `a Run is superseded` makes.
    """
    live = [r for r in pr["runs"] if r["status"] != "completed"]
    if not live or live[0]["intent"] != intent or live[0]["content_id"] != pr["facts"]["content_id"] \
            or kernel(pr)["state"] == t.HELD:
        return None
    return ending(pr)


def superseded(pr: dict) -> dict:
    """The oldest Run not yet completed fails as superseded: `apply` found the item held or changed."""
    live = [r for r in pr["runs"] if r["status"] != "completed"]
    if not live or (live[0]["content_id"] == pr["facts"]["content_id"] and kernel(pr)["state"] != t.HELD):
        return None
    return ending(pr, "failure", "superseded")


def review_ends(pr: dict, finding: bool) -> dict:
    if applies(pr, "review-change") is None:
        return None
    return new_thread(pr, REVIEWER_APP) if finding else pr


def fix_ends(pr: dict) -> dict:
    if applies(pr, "fix-findings") is None:
        return None
    return push(pr, AUTHOR_APP["name"], writer=False)


def ruling_ends(pr: dict, accepts: bool) -> dict:
    started = [r["started_at"] for r in pr["runs"] if r["status"] != "completed"]
    if applies(pr, "adjudicate-findings") is None:
        return None
    # The owner rules on each Lens thread still open; resolving one it accepted is the Kernel's act (issue 389).
    for th in pr["facts"]["threads"]:
        if th["opened_by"]["kind"] == "lens" and not th["resolved"]:
            th.update(ruling="accepted" if accepts else "rejected", ruled_at=started[0])
    return pr


def admits(pr: dict) -> dict:
    """The Controller starts the Run the Kernel asks for."""
    d = kernel(pr)
    if d["outcome"] != t.ADMIT:
        return None
    pr = changed(pr)
    pr["runs"].append(run(role=d["admit"]["role"], intent=d["admit"]["intent"], content=d["admit"]["content_id"],
                          status="in_progress", at=now(pr), name="n%d" % pr["minute"]))
    return pr


def acts(pr: dict, lands: bool = True) -> dict:
    """The Controller makes the act the Kernel asks for. An approval is a Run with no Engine, which may not land."""
    d = kernel(pr)
    if d["outcome"] != t.ACT:
        return None
    pr = changed(pr)
    f = pr["facts"]
    if d["action"] == "issue_approval":
        pr["runs"].append(run(role=CONFIG["owner_role"], intent=t.ISSUE_APPROVAL, content=f["content_id"],
                              conclusion="success" if lands else "failure", outcome=None if lands else "item",
                              at=now(pr), name="n%d" % pr["minute"]))
        if not lands:
            return pr
        f["reviews"].append(review(content=f["content_id"], at=now(pr)))
    elif not lands:
        return None
    elif d["action"] == "resolve_thread":
        # The queue App resolves the threads the act names (issue 389).
        for th in f["threads"]:
            if th["id"] in d["evidence"]:
                th.update(resolved=True, resolved_by=dict(QUEUE_APP))
    else:
        f["queue"] = d["action"] == "enqueue"
    f["acts_since_writer"] += 1
    return pr


def criteria(f: dict, kind: str = "test") -> list:
    """The ids of the approved contract's criteria of `kind`, or none where there is no contract or no approval."""
    approved = f["acceptance"] and f["acceptance"]["approved"]
    return [c["id"] for c in approved["criteria"] if c["kind"] == kind] if approved else []


def reports(pr: dict, result: str, check=None, kind: str = "test") -> dict:
    """A check reports a result for the first criterion of `kind` with none on this content: by default the check of
    the Lens that reports a criterion of kind test. Or None."""
    f = pr["facts"]
    given = {ev["criterion"] for ev in f["acceptance"]["results"] if ev["content_id"] == f["content_id"]} \
        if f["acceptance"] else set()
    lacking = [c for c in criteria(f, kind) if c not in given]
    if not lacking:
        return None
    f["acceptance"]["results"].append(evidence(lacking[0], result, f["content_id"], check))
    return pr


def edits_the_contract(pr: dict, head) -> dict:
    """A push that changes what the contract's digest covers, the contract or a test it names, to `head`; or deletes
    the contract, `head` None. Or None, where there is no contract or the head already says so."""
    f = pr["facts"]
    if f["acceptance"] is None or f["acceptance"]["head"] == head:
        return None
    f["acceptance"]["head"] = head
    return pr


def approves_the_contract(pr: dict) -> dict:
    """A person approves the contract at the head, with its criteria as they stand. Or None, where there is none to
    approve, or a person already approved this one."""
    f = pr["facts"]
    contract_now = f["acceptance"]
    if contract_now is None or contract_now["head"] is None:
        return None
    approved = contract_now["approved"]
    if approved is not None and approved["digest"] == contract_now["head"] and approved["by"] == MAINTAINER:
        return None
    listed = approved["criteria"] if approved else pr.get("criteria", contract()["approved"]["criteria"])
    commit = "c%d" % pr["minute"]
    f["reviews"].append(review(content=f["content_id"], commit=commit, at=now(pr), **MAINTAINER))
    contract_now["approved"] = {"digest": contract_now["head"], "commit": commit, "by": dict(MAINTAINER),
                                "criteria": listed}
    return writer_acted(pr)


def fix_edits_the_contract(pr: dict) -> dict:
    """A fix Run pushes, and its push edits the contract or a test it names. Or None."""
    out = fix_ends(pr)
    return None if out is None else edits_the_contract(out, "sha256:%064x" % out["minute"])


def withdraws_the_approval(pr: dict) -> dict:
    """A person withdraws the contract's approval: no person's approval of it stands. Or None, where none does."""
    f = pr["facts"]
    if f["acceptance"] is None or f["acceptance"]["approved"] is None:
        return None
    pr["criteria"] = f["acceptance"]["approved"]["criteria"]
    f["acceptance"]["approved"] = None
    return writer_acted(pr)


def reports_again(pr: dict) -> dict:
    """A Lens gives a second result, failing, for the first criterion with a passing one on this content: another check
    suite's run of the same check, which the port reports beside the first. Or None."""
    f = pr["facts"]
    if f["acceptance"] is None:
        return None
    passed = [ev["criterion"] for ev in f["acceptance"]["results"]
              if ev["content_id"] == f["content_id"] and ev["result"] == "passing" and ev["criterion"] in criteria(f)]
    if not passed:
        return None
    f["acceptance"]["results"].append(evidence(passed[0], "failing", f["content_id"]))
    return pr


def expires(pr: dict) -> dict:
    """The oldest result is gone, as an artifact is past its retention: or None when there is none."""
    f = pr["facts"]
    if f["acceptance"] is None or not f["acceptance"]["results"]:
        return None
    del f["acceptance"]["results"][0]
    return pr


def queue_merges(pr: dict) -> dict:
    if not pr["facts"]["queue"]:
        return None
    pr["facts"].update(state="merged", queue=False)
    return pr


def queue_ejects(pr: dict) -> dict:
    if not pr["facts"]["queue"]:
        return None
    pr["facts"]["queue"] = False
    return pr


def rebase(pr: dict) -> dict:
    """A dependency bot rebases its own pull request: new content, of the same size."""
    f = pr["facts"]
    if f["class"] != "dependency" or f["last_pusher"] != f["author"]:
        return None
    return push(pr, f["author"], writer=False, diff=f["diff"])


def pins(pr: dict) -> dict:
    """A dependency bot rebases its own pull request onto a new pin of an Action, in a Lens's workflow file."""
    f = pr["facts"]
    if any(entry["path"] == PIN for entry in f["changed_paths"]):
        return None
    out = rebase(pr)
    if out is not None:
        out["facts"]["changed_paths"] = f["changed_paths"] + [a_file(PIN)]
        out["facts"]["diff"] = dict(f["diff"], files=len(out["facts"]["changed_paths"]))
    return out


def edits_description(pr: dict):
    """An edit of the description now, by whoever the move names: P-58 saw every such edit move its last editedAt."""
    if pr["facts"].get("description_edited_at") == now(pr):
        return None
    pr["facts"]["description_edited_at"] = now(pr)
    return pr


def set_fact(**values):
    def change(pr):
        f = pr["facts"]
        if all(f[k] == v for k, v in values.items()):
            return None
        f.update(values)
        return pr
    return change


def a_persons(fn):
    """A person's change: what a person with write access does is an action of theirs, and renews the allowance."""
    def change(pr):
        out = fn(pr)
        return writer_acted(out) if out is not None else None
    return change


class Move:
    def __init__(self, name: str, by: str, fn, whole: bool = False, when=None):
        """`fn` takes a copy of an open pull request a minute on; with `whole`, the pull request as it stands. `when`,
        if given, says cheaply whether the change can be made at all, so that no copy is made for one that cannot."""
        self.name, self.by = name, by
        make = fn if whole else open_item(fn)
        self.make = make if when is None else (lambda pr: make(pr) if when(pr) else None)


def running(pr: dict) -> bool:
    return any(r["status"] != "completed" for r in pr["runs"])


def checking(i: int, rerun: bool):
    """Whether the i-th required check is pending, on a run a person started again or not."""
    def when(pr):
        c = pr["facts"]["checks"][i]
        return CONFIG["check_conclusions"].get(c["conclusion"]) == "pending" and (i in pr.get("rerun", [])) == rerun
    return when


def resolved(pr: dict) -> bool:
    return any(th["resolved"] for th in pr["facts"]["threads"])


NORMAL = {"files": 2, "lines": 40, "truncated": False, "characters": 1600}
MOVES = [
    # A person with write access.
    Move("a person pushes", "human", lambda pr: push(pr, MAINTAINER["name"], True)),
    Move("a person pushes a head that leaves the diff as it was", "human",
         lambda pr: push(pr, MAINTAINER["name"], True, keep=True)),
    Move("a person pushes an empty diff", "human", lambda pr: push(pr, MAINTAINER["name"], True,
                                                                   {"files": 0, "lines": 0, "truncated": False})),
    Move("a person pushes a diff too large", "human", lambda pr: push(pr, MAINTAINER["name"], True,
                                                                      dict(NORMAL, truncated=True))),
    Move("a person marks it a draft", "human", a_persons(set_fact(is_draft=True, queue=False))),
    Move("a person marks it ready", "human", a_persons(set_fact(is_draft=False))),
    Move("a person adds a Hold", "human", lambda pr: label(pr, t.LABEL_HOLD, MAINTAINER)),
    Move("a person removes a Hold", "human", lambda pr: label(pr, t.LABEL_HOLD, MAINTAINER, "unlabeled")),
    # A person holds, closes or lets go its issue (decision 0232).
    Move("a person holds its issue", "human", set_fact(issue_stands="held")),
    Move("a person closes its issue", "human", set_fact(issue_stands="closed")),
    Move("a person lets its issue go on", "human", set_fact(issue_stands="open")),
    Move("a person adds hands-off", "human", lambda pr: label(pr, t.LABEL_HANDS_OFF, MAINTAINER)),
    Move("a person removes hands-off", "human", lambda pr: label(pr, t.LABEL_HANDS_OFF, MAINTAINER, "unlabeled")),
    Move("a person admits it", "human", lambda pr: label(pr, t.LABEL_ADMIT, MAINTAINER)),
    Move("a person takes its admission off", "human", lambda pr: label(pr, t.LABEL_ADMIT, MAINTAINER, "unlabeled")),
    Move("a person opens a thread", "human", lambda pr: writer_acted(new_thread(pr, MAINTAINER, severity=None))),
    Move("a person marks the resolved threads unresolved", "human", lambda pr: reopen(pr, MAINTAINER), when=resolved),
    Move("a person resolves their threads", "human", a_persons(
        lambda pr: resolve(pr, MAINTAINER, lambda th: th["opened_by"]["name"] == MAINTAINER["name"]))),
    Move("a person resolves a Lens's threads", "human", a_persons(
        lambda pr: resolve(pr, MAINTAINER, lambda th: th["opened_by"]["kind"] == "lens"))),
    Move("a person asks for changes", "human", lambda pr: person_review(pr, "changes_requested")),
    Move("a person approves", "human", lambda pr: person_review(pr, "approved")),
    Move("a person dismisses the approver's approval", "human", lambda pr: dismiss(pr, MAINTAINER, CONFIG["approver"])),
    Move("a person dismisses a request for changes", "human", lambda pr: dismiss(pr, MAINTAINER, COLLEAGUE["name"])),
    Move("a person approves the contract", "human", approves_the_contract),
    Move("a person withdraws the contract's approval", "human", withdraws_the_approval),
    Move("a person pushes an edit to a test the contract names", "human",
         lambda pr: edits_the_contract(push(pr, MAINTAINER["name"], True), "sha256:%064x" % pr["minute"])),
    Move("a person pushes a deletion of the contract", "human",
         lambda pr: edits_the_contract(push(pr, MAINTAINER["name"], True), None)),
    Move("a person runs the checks again", "human", lambda pr: ran_again(pr, lambda c: c["conclusion"] != "success")),
    Move("a person runs a passing check again", "human",
         lambda pr: ran_again(pr, lambda c: c["conclusion"] == "success")),
    *[Move("the check %s a person ran again %s" % (c["name"], said), "human",
           (lambda i, said: lambda pr: check(pr, i, said, rerun=True))(i, said), when=checking(i, True))
      for i, c in enumerate(GREEN) for said in ("success", "failure", "neutral")],
    Move("a person closes it", "human", a_persons(set_fact(state="closed", queue=False))),
    Move("a person merges it", "human", a_persons(set_fact(state="merged", queue=False))),
    Move("a person points it at a base that is not protected", "human",
         a_persons(set_fact(targets_protected=False, queue=False))),
    Move("a person points it at a protected base", "human", a_persons(set_fact(targets_protected=True))),
    # Someone with no write access.
    Move("a stranger comments", "stranger", lambda pr: (pr["facts"]["reviews"].append(
        review("commented", content=pr["facts"]["content_id"], at=now(pr), **STRANGER)) or pr)),
    Move("a stranger opens a thread", "stranger", lambda pr: new_thread(pr, STRANGER, severity=None)),
    # The author's own edit of the description, which may add a closing keyword after the approval (P-58, issue 519).
    Move("the stranger who opened it edits its description", "stranger",
         lambda pr: edits_description(pr) if pr["facts"]["class"] == "outside" else None),
    # A Lens: its check reports, its review Run gives a verdict, its App dismisses a review.
    *[Move("the check %s %s" % (c["name"], said), "lens", (lambda i, said: lambda pr: check(pr, i, said))(i, said),
           when=checking(i, False)) for i, c in enumerate(GREEN) for said in ("success", "failure", "neutral")],
    Move("a Lens's review passes", "lens", lambda pr: review_ends(pr, False), when=running),
    Move("a Lens's review opens a Finding", "lens", lambda pr: review_ends(pr, True), when=running),
    Move("a Lens's App dismisses a person's review", "lens", lambda pr: dismiss(pr, REVIEWER_APP, COLLEAGUE["name"])),
    # A Lens gives the result for a criterion of the acceptance contract, from the check that ran it, on this content.
    *[Move("a Lens reports a criterion %s" % said, "lens", (lambda said: lambda pr: reports(pr, said))(said))
      for said in ("passing", "failing")],
    Move("a Lens gives a criterion a second result, failing", "lens", reports_again),
    Move("a Lens's check reports a criterion only a person passes", "lens",
         lambda pr: reports(pr, "passing", kind="human")),
    # Any App with write access can dismiss a review and place or remove a label (`an_app_can_dismiss_a_review`,
    # `an_app_can_label`), a Lens's among them.
    Move("a Lens's App marks its threads unresolved", "lens", lambda pr: reopen(pr, REVIEWER_APP), when=resolved),
    Move("a Lens's App resolves its own threads", "lens",
         lambda pr: resolve(pr, REVIEWER_APP, lambda th: th["opened_by"]["name"] == REVIEWER_APP["name"])),
    Move("a Lens's App dismisses the approver's approval", "lens",
         lambda pr: dismiss(pr, REVIEWER_APP, CONFIG["approver"])),
    Move("a Lens's App adds a Hold", "lens", lambda pr: label(pr, t.LABEL_HOLD, REVIEWER_APP)),
    Move("a Lens's App edits the description", "lens", edits_description),
    Move("a Lens's App adds hands-off", "lens", lambda pr: label(pr, t.LABEL_HANDS_OFF, REVIEWER_APP)),
    Move("a Lens's App removes a Hold", "lens", lambda pr: label(pr, t.LABEL_HOLD, REVIEWER_APP, "unlabeled")),
    # The Factory: the Runs and acts the Kernel asks for, a Run that fails, and its Apps acting out of turn. A Role's
    # App writes only inside a Run, with a token minted for it (decision 0005).
    Move("the Controller admits a Run", "factory", admits, whole=True),
    Move("the Controller makes an act", "factory", acts, whole=True),
    Move("an approval does not land", "factory", lambda pr: acts(pr, lands=False), whole=True),
    Move("a fix Run pushes", "factory", fix_ends, when=running),
    # The implementing Role's edit to the contract or a test it names: `apply` refusing it waits on harness/ (I-30).
    Move("a fix Run pushes an edit to a test the contract names", "factory",
         fix_edits_the_contract, when=running),
    Move("a fix Run answers with no push", "factory", lambda pr: applies(pr, "fix-findings"), when=running),
    Move("a ruling Run accepts", "factory", lambda pr: ruling_ends(pr, True), when=running),
    Move("a ruling Run rejects", "factory", lambda pr: ruling_ends(pr, False), when=running),
    Move("a Run is superseded", "factory", superseded, when=running),
    Move("a Run fails for the item", "factory", lambda pr: ending(pr, "failure", "item"), when=running),
    Move("a Run fails for the environment", "factory", lambda pr: ending(pr, "failure", "environment"), when=running),
    Move("a Run fails before its Engine step", "factory", before_engine, when=running),
    Move("a Run times out", "factory", lambda pr: ending(pr, "timed_out", "capacity"), when=running),
    Move("a Role's App adds a Hold", "factory", lambda pr: label(pr, t.LABEL_HOLD, AUTHOR_APP)),
    Move("a Role's App removes a Hold", "factory", lambda pr: label(pr, t.LABEL_HOLD, AUTHOR_APP, "unlabeled")),
    Move("a Role's App adds hands-off", "factory", lambda pr: label(pr, t.LABEL_HANDS_OFF, AUTHOR_APP)),
    Move("a Role's App removes hands-off", "factory",
         lambda pr: label(pr, t.LABEL_HANDS_OFF, AUTHOR_APP, "unlabeled")),
    Move("a Role's App marks its draft ready", "factory", set_fact(is_draft=False)),
    Move("a Role's App dismisses the approver's approval", "factory",
         lambda pr: dismiss(pr, AUTHOR_APP, CONFIG["approver"])),
    Move("a Role's App dismisses a person's review", "factory", lambda pr: dismiss(pr, AUTHOR_APP, COLLEAGUE["name"])),
    Move("a Role's App resolves a person's threads", "factory",
         lambda pr: resolve(pr, AUTHOR_APP, lambda th: th["opened_by"]["kind"] == "human")),
    # GitHub itself, and any App that is not the one a Lens is read from: the Kernel cannot tell which.
    Move("another App posts a check under a Lens's name", "platform", lambda pr: (pr["facts"]["checks"].append(
        dict(GREEN[0], app_id=OTHER_APP, completed_at=now(pr))) or pr)),
    Move("another App reports a criterion passing", "platform",
         lambda pr: reports(pr, "passing", dict(REPORTER, app_id=OTHER_APP))),
    Move("the queue merges it", "platform", queue_merges),
    Move("the queue ejects it", "platform", queue_ejects),
    Move("another App adds a Hold", "platform", lambda pr: label(pr, t.LABEL_HOLD, ANOTHER_APP)),
    Move("another App adds hands-off", "platform", lambda pr: label(pr, t.LABEL_HANDS_OFF, ANOTHER_APP)),
    Move("another App removes a Hold", "platform", lambda pr: label(pr, t.LABEL_HOLD, ANOTHER_APP, "unlabeled")),
    Move("another App removes hands-off", "platform",
         lambda pr: label(pr, t.LABEL_HANDS_OFF, ANOTHER_APP, "unlabeled")),
    Move("another App marks a draft ready", "platform", set_fact(is_draft=False)),
    Move("another App dismisses the approver's approval", "platform",
         lambda pr: dismiss(pr, ANOTHER_APP, CONFIG["approver"])),
    # The base moves, whether the item merged cleanly or conflicted: a conflict can clear with no push.
    Move("the base moves", "platform",
         lambda pr: set_fact(mergeable=None)(pr) if pr["facts"]["mergeable"] is not None else None),
    Move("GitHub works out it merges cleanly", "platform",
         lambda pr: set_fact(mergeable=True)(pr) if pr["facts"]["mergeable"] is None else None),
    # The queue drops a pull request that conflicts.
    Move("GitHub works out it conflicts", "platform",
         lambda pr: set_fact(mergeable=False, queue=False)(pr) if pr["facts"]["mergeable"] is None else None),
    # A conflict is worked out within seconds of a base move, so two reads can give true and then false with no unknown
    # between (trial P-40, `trials/P-40.at-once.json`).
    Move("the base moves and GitHub works out at once that it conflicts", "platform",
         lambda pr: set_fact(mergeable=False, queue=False)(pr) if pr["facts"]["mergeable"] is True else None),
    # The base moving again clears a conflict as fast: false and then true, with no unknown between (P-40, issue 962).
    Move("the base moves and GitHub works out at once that it merges", "platform",
         lambda pr: set_fact(mergeable=True)(pr) if pr["facts"]["mergeable"] is False else None),
    Move("GitHub retargets it at the default branch", "platform", set_fact(targets_protected=True)),
    Move("a dependency bot rebases it", "platform", rebase),
    Move("a dependency bot rebases it onto a workflow's pin", "platform", pins),
    # A result is kept as long as the artifact it was read from: GitHub deletes it past its retention, whoever asks.
    Move("a result expires", "platform", expires),
]


def key(item: dict) -> str:
    """What a Work item is, whatever minute it is."""
    return json.dumps({k: v for k, v in item.items() if k != "minute"}, sort_keys=True)


def explore(bases: dict, moves: list, judge=None, depth: int = 2):
    """Every transition the moves make from `bases`, `depth` changes deep, as {(from, to, by): {(reason before, reason
    after): an example}}; and every (State, reason) reached on the way. Any type of Work item: `judge` gives {'state', 'reason'} for one, by default
    the Kernel's Decision on a pull request.

    Facts that give no State, such as a merge state GitHub has not worked out, are passed through: the transition is
    from the last State to the next, made by whoever made the change that gave it.
    """
    judge = judge or kernel
    made, reached, seen = {}, set(), set()
    level = [(how, pr, judge(pr)) for how, pr in bases.items()]
    for deep in range(depth):
        following = []
        for how, pr, before in level:
            k = key(pr) + str(before["state"])
            if k in seen:
                continue
            seen.add(k)
            reached.add((before["state"], before["reason"]))
            for m in moves:
                after_pr = m.make(pr)
                if after_pr is None:
                    continue
                after = judge(after_pr)
                if after["state"] is None:
                    after = dict(after, state=before["state"], reason=before["reason"])
                elif before["state"] is not None and after["state"] != before["state"]:
                    made.setdefault((before["state"], after["state"], m.by), {}).setdefault(
                        (before["reason"], after["reason"]), "%s, then %s" % (how, m.name))
                following.append(("%s, then %s" % (how, m.name), after_pr, after))
        level = following
    reached |= {(after["state"], after["reason"]) for _, _, after in level}
    return made, reached


def state_of(node, where: str, problems: list):
    """The State a node of the Kernel's source writes out: a code from `terms`, a string, or None. Else a problem."""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "t" \
            and isinstance(getattr(t, node.attr, None), str):
        return getattr(t, node.attr)
    if isinstance(node, ast.Constant) and (node.value is None or isinstance(node.value, str)):
        return node.value
    problems.append("%s: a State that is not written out" % where)
    return None


def reason_of(node, where: str, problems: list):
    """The reason a node writes out: a string. Else a problem: a variable or a conditional cannot be read."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    problems.append("%s: a reason that is not written out" % where)
    return None


def sites(sources: dict) -> tuple:
    """Every place the Kernel's source gives a reason, read without running it: ({(State, reason)}, {reason},
    [problem]).

    A State and a reason written together are a pair. A reason given to a Decision derive already made,
    `dict(d, reason=...)`, keeps that Decision's State, so it is a reason alone; so is a reason written out beside
    `state` in `_decision(facts, state, ...)`, which passes on derive's State. `_decision(facts, None, ...)` gives no
    State. Anything else that is not written out, a variable other than derive's own `reason` passed on, or a
    conditional, cannot be read, and is a problem: so is a reason with no State.
    """
    pairs, alone, problems = set(), set(), []
    for rel, text in sources.items():
        tree = ast.parse(text)
        # `_decision` builds a Decision from the State and reason its callers give, which are read where they call it.
        maker = {id(n) for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name == "_decision"
                 for n in ast.walk(f)}
        for node in ast.walk(tree):
            where = "%s:%d" % (rel, getattr(node, "lineno", 0))
            if id(node) in maker:
                continue
            if isinstance(node, ast.Dict):
                fields = {k.value: v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant)}
                if "reason" not in fields:
                    continue
                if "state" not in fields:
                    problems.append("%s: a reason with no State" % where)
                    continue
                state, reason = state_of(fields["state"], where, problems), reason_of(fields["reason"], where, problems)
                if state is not None and reason is not None:
                    pairs.add((state, reason))
            elif isinstance(node, ast.Call) and getattr(node.func, "id", None) == "dict":
                for kw in node.keywords:
                    if kw.arg == "state":
                        problems.append("%s: a State given to a Decision already made" % where)
                    elif kw.arg == "reason" and reason_of(kw.value, where, problems) is not None:
                        alone.add(kw.value.value)
            elif isinstance(node, ast.Call) and getattr(node.func, "id", None) == "_decision":
                given, said = node.args[1], node.args[2]
                if (isinstance(given, ast.Name) and given.id == "state") or \
                        (isinstance(given, ast.Constant) and given.value is None):
                    # derive's State, or none, passed on: with derive's reason, or with one of its own written out,
                    # which keeps derive's State and so is a reason alone.
                    if not (isinstance(said, ast.Name) and said.id == "reason"):
                        reason = reason_of(said, where, problems)
                        if reason is not None and isinstance(given, ast.Name):
                            alone.add(reason)
                    continue
                state, reason = state_of(given, where, problems), reason_of(said, where, problems)
                if state is not None and reason is not None:
                    pairs.add((state, reason))
    return pairs, alone, problems


def kernel_sites() -> tuple:
    return sites({rel: (ROOT / rel).read_text() for rel in ("kernel/derive.py", "kernel/decide.py", "kernel/brakes.py")})


def uncovered(pairs: set, alone: set, decisions: list) -> list:
    """Each pair, and each reason alone, that no Decision in `decisions` gives."""
    given = {(d["state"], d["reason"]) for d in decisions}
    return sorted(pairs - given) + sorted(alone - {reason for _, reason in given})


def example(pairs: dict) -> str:
    (before, after), how = sorted(pairs.items())[0]
    return "%s (%s -> %s)" % (how, before, after)


EXPLORED = {}


def explored():
    if not EXPLORED:
        EXPLORED["made"], EXPLORED["reached"] = explore(BASES, MOVES)
    return EXPLORED["made"], EXPLORED["reached"]


# What bounds a Hold that no person makes, by the reason it gives: the ceiling it was reached at, whose counter only a
# writer's action renews; or, for a label, a person, since only a person ends what a label holds, whoever placed it.
# The Hold of I-26 ends only by a push: a person's, or a fix Run's, after which the Role's App is the last pusher. On a
# lap through it that a Lens or the platform makes, the only work the Factory does is that Run, which the Run ceiling
# counts, so it is bound as the at-ceiling laps are: by the counter of the Factory's own work on the lap. A contract no
# person approved, or one changed since, holds until a person approves it at the head (I-29).
HOLD_BOUNDS = {"run_ceiling": "max_runs_per_item", "environment_ceiling": "max_environment_runs_per_item",
               "attempts_exhausted": "max_attempts", "max_rounds": "max_rounds",
               "run_needs_person": "max_runs_per_item",
               "act_ceiling": "max_acts_per_item", "human_hold": check_lifecycle.PERSON,
               "issue_stopped": check_lifecycle.PERSON,
               "hands_off": check_lifecycle.PERSON, "approver_is_author_or_last_pusher": "max_runs_per_item",
               "contract_not_approved": check_lifecycle.PERSON, "contract_changed": check_lifecycle.PERSON,
               "description_edited_after_approval": check_lifecycle.PERSON,
               "acceptance_no_reporter": check_lifecycle.PERSON}
# What a label holds.
LABEL_HOLDS = ("human_hold", "hands_off")
# Transitions the Lifecycle declares that nothing here makes, each with why it is kept.
UNREACHED = {
    (t.HELD, t.CONVERGED, "platform"): "a conflict asks for no Run until issue 2723 builds its fix (issue 2735)",
    (t.HELD, t.ADJUDICATING, "platform"): "the same",
}
# Holds the Lifecycle declares for the platform that nothing here makes, each with why it is kept.
HOLDS_UNREACHED = {(start, t.HELD, "platform", bound): UNREACHED[(t.HELD, t.CONVERGED, "platform")]
                   for start, bound in ((t.VERIFYING, "max_runs_per_item"), (t.VERIFYING, "max_environment_runs_per_item"),
                                        (t.ADJUDICATING, "max_environment_runs_per_item"),
                                        (t.CONVERGED, "max_environment_runs_per_item"),
                                        (t.QUEUED, "max_environment_runs_per_item"))}


def entered_through_a_person(lifecycle: dict) -> set:
    """The States every way into is a person's, or from another such State. An item may start in one, as in a draft,
    but a cycle through one passes through a person, so what leaves it needs no bound."""
    found, more = set(), True
    while more:
        more = False
        for state in set(lifecycle["states"]) - found:
            ways_in = [tr for tr in lifecycle["transitions"] if tr["to"] == state]
            if ways_in and all(tr["by"] == "human" or tr["from"] in found for tr in ways_in):
                found.add(state)
                more = True
    return found


def holds_made_by_no_person(made: dict, lifecycle: dict = LIFECYCLE) -> dict:
    """Each Hold made by anyone but a person, from a State not entered only through a person, as {(from, held, by,
    bound): an example}."""
    through = entered_through_a_person(lifecycle)
    out = {}
    for (start, end, by), pairs in made.items():
        if end == t.HELD and by != "human" and start not in through:
            for (before, after), how in sorted(pairs.items()):
                out.setdefault((start, end, by, HOLD_BOUNDS.get(after)), "%s (%s -> %s)" % (how, before, after))
    return out


class Transitions(unittest.TestCase):
    def test_every_set_of_facts_made_here_is_valid(self):
        for name, pr in BASES.items():
            self.assertEqual(validate(pr["facts"], FACTS_SCHEMA), [], name)
            self.assertIsNotNone(kernel(pr)["state"], name)
        for m in MOVES:
            for name, pr in BASES.items():
                out = m.make(pr)
                if out is not None:
                    self.assertEqual(validate(out["facts"], FACTS_SCHEMA), [], (name, m.name))

    def test_every_state_and_reason_the_kernel_gives_has_facts(self):
        pairs, alone, problems = kernel_sites()
        self.assertEqual(problems, [], "write each State and reason out, so that this test can read it")
        decisions = [kernel(pr) for pr in list(BASES.values()) + list(STILL.values())]
        self.assertEqual(uncovered(pairs, alone, decisions), [], "add facts to BASES, or STILL, that give each of these")
        self.assertEqual(sorted({s for s, _ in pairs} - set(LIFECYCLE["states"])), [])

    def test_a_state_or_reason_the_source_does_not_write_out_fails(self):
        # A State the Lifecycle does not know, given with a reason the Kernel already gives elsewhere, is a pair no
        # facts give.
        decisions = [kernel(pr) for pr in BASES.values()]
        pairs, alone, problems = sites({"x.py": 'r = {"state": "frozen", "reason": "too_large"}\n'})
        self.assertEqual((uncovered(pairs, alone, decisions), problems), ([("frozen", "too_large")], []))
        # A reason or a State that is not written out cannot be read at all.
        for code in ('{"state": t.HELD, "reason": why}', '{"state": t.HELD, "reason": "a" if x else "b"}',
                     '{"state": s, "reason": "too_large"}', '{"reason": "too_large"}', 'dict(d, reason=why)',
                     'dict(d, state=t.HELD)', '_decision(facts, t.HELD, why, [], t.HOLD)',
                     '_decision(facts, t.HELD if x else t.DRAFT, "draft", [], t.HOLD)'):
            _, _, problems = sites({"x.py": "r = %s\n" % code})
            self.assertEqual(len(problems), 1, code)
        # A reason of its own beside derive's State is a reason alone, which facts must give; a variable there is
        # unreadable, but derive's own reason passed on is not.
        pairs, alone, problems = sites({"x.py": 'r = _decision(facts, state, "untested_reason", [], t.HOLD)\n'})
        self.assertEqual((uncovered(pairs, alone, decisions), problems), (["untested_reason"], []))
        for code in ("_decision(facts, state, why, [], t.DEFER)", "_decision(facts, None, why, [], t.DEFER)"):
            self.assertEqual(len(sites({"x.py": "r = %s\n" % code})[2]), 1, code)
        pairs, alone, problems = sites({"x.py": "r = _decision(facts, state, reason, [], t.DEFER)\n"
                                                "r = _decision(facts, None, reason, [], t.DEFER)\n"})
        self.assertEqual((pairs, alone, problems), (set(), set(), []))

    def test_every_state_reached_is_one_the_lifecycle_declares(self):
        _, reached = explored()
        self.assertEqual(sorted({s for s, _ in reached if s is not None} - set(LIFECYCLE["states"])), [])

    def test_every_change_of_state_is_declared_with_who_makes_it(self):  # I-12
        made, _ = explored()
        missing = check_lifecycle.undeclared(LIFECYCLE, made)
        self.assertEqual(missing, [], "\n".join("%s -> %s by %s: %s" % (*m, example(made[m])) for m in missing))

    def test_a_hold_no_person_makes_names_what_bounds_it(self):  # I-14
        # The ceiling it was reached at, or for a label, a person. Never a counter that did not advance to it.
        made, _ = explored()
        declared = {(tr["from"], tr["to"], tr["by"], tr["bound"]) for tr in LIFECYCLE["transitions"]}
        holds = holds_made_by_no_person(made)
        self.assertEqual(sorted(h for h in holds if h[3] is None), [], "a Hold with nothing behind it")
        missing = sorted(set(holds) - declared)
        self.assertEqual(missing, [], "\n".join("%s -> %s by %s, bound %s: %s" % (*h, holds[h]) for h in missing))
        # And no such Hold is declared with a bound that nothing here reaches it at.
        through = entered_through_a_person(LIFECYCLE)
        self.assertEqual(through, {t.NOT_SERVED, t.DRAFT, t.CLOSED})
        unfound = {h for h in declared if h[1] == t.HELD and h[2] != "human" and h[0] not in through} - set(holds)
        self.assertEqual(sorted(unfound - set(HOLDS_UNREACHED)), [])
        self.assertEqual(sorted(set(HOLDS_UNREACHED) - unfound), [])

    def test_only_a_person_ends_what_a_label_holds(self):  # I-6, L-02, L-17
        # The queue can still merge a held item before a pass takes it out: that race ends the item, not the Hold.
        made, _ = explored()
        ended = sorted("%s -> %s by %s: %s" % (start, end, by, how) for (start, end, by), pairs in made.items()
                       if start == t.HELD and by != "human" and end not in LIFECYCLE["terminal"]
                       for (before, _), how in pairs.items() if before in LABEL_HOLDS)
        self.assertEqual(ended, [])

    def test_every_transition_declared_is_found_or_kept_for_a_reason(self):
        made, _ = explored()
        declared = check_lifecycle.declared(LIFECYCLE)
        self.assertEqual(sorted(declared - set(made) - set(UNREACHED)), [], "remove it, or say in UNREACHED why not")
        # Nothing is kept that is found, or not declared.
        self.assertEqual(sorted(set(UNREACHED) - (declared - set(made))), [])

    def test_a_conflict_worked_out_at_once_is_explored(self):  # issue 811
        # A conflict read straight after a head that merges, with no unknown between, is one move: so the explorer, two
        # moves deep, reads what follows it. A conflict asks for no Run (issue 2735), so when the Lens's review passes at
        # the Run ceiling, nothing holds it, at once or through unknown; a failed check still asks for one.
        moves = {m.name: m for m in MOVES}
        at_once = ("the base moves and GitHub works out at once that it conflicts", "a Lens's review passes")
        through = ("the base moves", "GitHub works out it conflicts", "a Lens's review passes")
        for steps in (at_once, through):
            item, readings = BASES["awaiting_review at the Run ceiling, with a review Run"], []
            for step in steps:
                item = moves[step].make(item)
                self.assertIsNotNone(item, step)
                readings.append(tuple(kernel(item)[k] for k in ("state", "reason")))
            self.assertEqual(readings[-2:], [(t.ADDRESSING, "conflict")] * 2, steps)
        held = (t.ADDRESSING, t.HELD, "lens", "max_runs_per_item")
        start = {k: BASES[k] for k in ("awaiting_review at the Run ceiling, with a review Run",)}
        # The conflict's own steps alone: another move from here may make that Hold for a reason of its own.
        steps = [moves[step] for step in sorted(set(at_once + through))]
        made = explore(start, steps, depth=len(through))[0]
        self.assertIn((t.VERIFYING, t.ADDRESSING, "platform"), made)        # it did reach the conflict
        self.assertNotIn(held, holds_made_by_no_person(made))
        start = {k: BASES[k] for k in ("check_failed at the Run ceiling, with a review Run",)}
        self.assertIn(held, holds_made_by_no_person(explore(start, MOVES)[0]))
        # From a merge state not worked out, the move is not made: that is the slow way, through unknown.
        unknown = dict(BASES["conflict"], facts=dict(BASES["conflict"]["facts"], mergeable=None))
        self.assertIsNone(moves[at_once[0]].make(unknown))
        # The queue drops a queued pull request that conflicts at once, as it drops one worked out through unknown (Astra).
        queued = BASES["approval_lost"]
        self.assertEqual((queued["facts"]["queue"], queued["facts"]["mergeable"]), (True, True))
        after = moves[at_once[0]].make(queued)["facts"]
        self.assertEqual((after["mergeable"], after["queue"]), (False, False))

    def test_a_conflict_that_clears_at_once_is_explored(self):  # issue 962
        # A conflict the base's next move clears at once is one move too. A ceiling Hold is derived only while a Run is
        # wanted, and a conflict asks for none (issue 2735): so at the bound apart no conflict holds the approved item,
        # nor the one whose thread is due, and no clearing takes either on. UNREACHED keeps those rows.
        moves = {m.name: m for m in MOVES}
        clears = "the base moves and GitHub works out at once that it merges"
        for base, key in (("approved at the bound apart", (t.HELD, t.CONVERGED, "platform")),
                          ("resolve_due at the bound apart", (t.HELD, t.ADJUDICATING, "platform"))):
            start = {base: BASES[base]}
            found = set(explore(start, MOVES)[0])
            without = set(explore(start, [m for m in MOVES if m.name != clears])[0])
            self.assertEqual(sorted(k for k in found - without if k[0] == t.HELD), [], base)
            # The explorer does make the clearing move: it alone takes the item from its conflict back to where it was.
            self.assertIn((t.ADDRESSING, key[1], "platform"), found - without, base)
            self.assertIn(key, UNREACHED)
            self.assertIn(key, check_lifecycle.declared(LIFECYCLE))
        # From a merge state not worked out, or one that merges, the move is not made; from a conflict it changes the
        # merge state alone, as every move takes a minute.
        for mergeable in (None, True):
            self.assertIsNone(moves[clears].make(dict(BASES["conflict"], facts=dict(BASES["conflict"]["facts"],
                                                                                   mergeable=mergeable))))
        after = moves[clears].make(BASES["conflict"])
        self.assertEqual(after["facts"], dict(BASES["conflict"]["facts"], mergeable=True))
        self.assertEqual({k: v for k, v in after.items() if k not in ("facts", "minute")},
                         {k: v for k, v in BASES["conflict"].items() if k not in ("facts", "minute")})

    def test_a_push_that_leaves_the_diff_as_it_was_asks_a_gating_lens_again(self):  # issue 855, decision 0212
        # A head pushed with the diff as it was keeps its content id, and its checks start again. While a Lens's own thread
        # gates, that Lens's review is asked again once they pass, on the same content; where none gates and the content
        # was reviewed, the item goes on to its approval.
        moves = {m.name: m for m in MOVES}
        passed = ("the check verify success", "the check Secret scan (gitleaks) success", "the check CodeQL success")
        readings = {}
        for base in ("findings_open", "conflict, after a review"):
            # A diff unlike the one a push of new content gives, so that keeping it shows.
            start = copy.deepcopy(BASES[base])
            start["facts"]["diff"] = {"files": 2, "lines": 41, "truncated": False, "characters": 1700}
            item = moves["a person pushes a head that leaves the diff as it was"].make(start)
            self.assertEqual(item["facts"]["content_id"], start["facts"]["content_id"], base)
            self.assertEqual(item["facts"]["diff"], start["facts"]["diff"], base)
            self.assertEqual(item["facts"]["last_push_at"], now(item), base)
            self.assertEqual(kernel(item)["reason"], "awaiting_checks", base)
            for step in passed:
                item = moves[step].make(item)
            readings[base] = tuple(kernel(item)[k] for k in ("state", "reason", "evidence"))
        self.assertEqual(readings["findings_open"], (t.VERIFYING, "awaiting_review", ["pr-review"]))
        self.assertEqual(readings["conflict, after a review"][:2], (t.CONVERGED, "approval_due"))
        # And the explorer makes the push: from addressing, it alone takes the item to verifying, by a person.
        alone = [moves["a person pushes a head that leaves the diff as it was"]]
        made, _ = explore({"findings_open": BASES["findings_open"]}, alone, depth=1)
        self.assertIn(("findings_open", "awaiting_checks"), made[(t.ADDRESSING, t.VERIFYING, "human")])
        self.assertIn(alone[0], MOVES)

    def test_a_pause_changes_no_hold(self):  # decision 0003, §4.1
        # A Hold is a reading and no act, and a Pause leaves each item where it is: whatever Hold the Kernel gives
        # unpaused, it gives unchanged under a Pause or one that cannot be read, with a Run of the item in flight or none.
        waiting = dict(reviewed(minute=FIRST_MOVE - 1, name="q9"), status="queued", conclusion=None)
        holds = set()
        for name, pr in BASES.items():
            settled = [r for r in pr["runs"] if r["status"] == "completed"]
            for runs in (settled, pr["runs"] if len(pr["runs"]) > len(settled) else settled + [waiting]):
                free = decide(pr["facts"], runs, context(passes_since=now(pr)), CONFIG, now(pr))
                if free["outcome"] != t.HOLD:
                    continue
                holds.add((free["reason"], len(runs) > len(settled)))
                for paused in (True, None):
                    d = decide(pr["facts"], runs, context(passes_since=now(pr), paused=paused), CONFIG, now(pr))
                    self.assertEqual(d, free, (name, [r["run"] for r in runs], paused))
        # Not empty: each Hold of the brakes is among them, and the counts of Runs with a Run in flight and without.
        self.assertLessEqual({"attempts_exhausted", "run_ceiling", "max_rounds", "act_ceiling"}, {r for r, _ in holds})
        # The laps of a Lens's reviews are read only with no Run in flight (issue 2724), and no base holds spent rulings.
        for reason, flights in (("attempts_exhausted", {True, False}), ("run_ceiling", {True, False}), ("max_rounds", {False})):
            self.assertEqual({flight for r, flight in holds if r == reason}, flights, reason)

    def test_a_stranger_only_stops_an_item_into_a_hold_a_person_ends(self):  # I-28, issue 519
        # Only the author or a writer can edit a description, so a stranger here is an outsider editing their own pull
        # request: the edit may hold it until a person looks, and nothing a stranger does moves an item on.
        made, _ = explored()
        moved = sorted(m for m in made if m[2] == "stranger")
        self.assertEqual(moved, [("converged", "held", "stranger"), ("queued", "held", "stranger")])
        holds = holds_made_by_no_person(made)
        self.assertEqual(sorted(h for h in holds if h[2] == "stranger"),
                         [("converged", "held", "stranger", check_lifecycle.PERSON),
                          ("queued", "held", "stranger", check_lifecycle.PERSON)])

    def test_the_states_that_admit_nothing_include_every_end_and_not_only_the_ends(self):
        self.assertLessEqual(set(LIFECYCLE["terminal"]), t.ADMITS_NOTHING)
        # Not served admits nothing, and is no end: GitHub serves the item again when it retargets it.
        self.assertEqual(t.ADMITS_NOTHING - set(LIFECYCLE["terminal"]), {t.NOT_SERVED})
        for state in t.ADMITS_NOTHING:
            self.assertIn(state, LIFECYCLE["states"])

    def test_a_person_a_lens_the_factory_and_the_platform_each_change_some_state(self):
        # The exploration is not empty: each who may change a State is seen to, a stranger only by stopping an item.
        made, _ = explored()
        self.assertEqual({by for _, _, by in made}, {"human", "lens", "factory", "platform", "stranger"})


# ---- an issue (design §4.1), explored as a pull request is: real facts, built with tests/test_issue.py's builders, and
# every change anyone can make to them, judged by the Kernel's own `issue.decide`. Its facts and its changes are its
# own, so they are written here apart from the pull request's.

ISSUE_CONFIG = issue_facts.config()


def issue_item(f: dict, runs=()) -> dict:
    return {"facts": f, "runs": [copy.deepcopy(r) for r in runs], "minute": FIRST_MOVE, "admits": {}}


def issue_kernel(item: dict, runs=None) -> dict:
    """The Kernel's Decision on an issue, issues served and every Intent declared; `runs` in place of its own."""
    when = now(item)
    return issue.decide(item["facts"], item["runs"] if runs is None else runs, context(passes_since=when),
                        ISSUE_CONFIG, when)


def issue_spent(intent: str, count: int, role: str, first: int = 4) -> list:
    """`count` Runs of `intent` that failed for capacity: each spends, and none is an attempt."""
    return [issue_facts.failed(intent, first + i, "s%d" % i, outcome="capacity", role=role) for i in range(count)]


ISSUE_RUNS = LIMITS["max_runs_per_item"]
INVESTIGATED = [issue_facts.investigated()]
# A writer's issue triaged and investigated, and an outsider's the Maintainer admitted, triaged and investigated.
TRIAGED_ISSUE = issue_facts.facts(label_events=issue_facts.ACCEPTED)
INVESTIGATED_ISSUE = issue_facts.facts(label_events=issue_facts.ACCEPTED,
                                       role_comments=[issue_facts.comment(issue_facts.ANALYST, 3)])
OUTSIDERS_ISSUE = issue_facts.outsiders(
    label_events=[issue_facts.labelled(issue_facts.ADMIT, issue_facts.WRITER, 1),
                  issue_facts.labelled(issue_facts.TRIAGE, issue_facts.CONTROLLER, 2)],
    last_writer_action_at=issue_facts.at(1), role_comments=[issue_facts.comment(issue_facts.ANALYST, 3)])
ISSUE_BASES = {
    "a writer's issue, new": issue_item(issue_facts.facts()),
    "triage, before any investigation": issue_item(TRIAGED_ISSUE),
    "triage, investigated": issue_item(INVESTIGATED_ISSUE, INVESTIGATED),
    "triage, investigated, one Run short of the ceiling": issue_item(
        INVESTIGATED_ISSUE, INVESTIGATED + issue_spent(issue_facts.JUDGE, ISSUE_RUNS - 2, "readiness")),
    "triage, one investigation attempt short": issue_item(TRIAGED_ISSUE, [
        issue_facts.failed(issue_facts.INVESTIGATE, 1 + i, "f%d" % i) for i in range(LIMITS["max_attempts"] - 1)]),
    "ready by a person's label, one Run short": issue_item(
        issue_facts.facts(label_events=issue_facts.READIED_BY_A_PERSON),
        issue_spent(issue_facts.OPEN, ISSUE_RUNS - 1, "dev-lead")),
    "an outsider's admitted issue, investigated, one Run short": issue_item(
        OUTSIDERS_ISSUE, INVESTIGATED + issue_spent(issue_facts.JUDGE, ISSUE_RUNS - 2, "readiness")),
    # The bound apart, for an issue as for a pull request (decision 0202): Runs that failed before their Engine step.
    "an outsider's admitted issue, investigated, one Run short of the bound apart": issue_item(
        OUTSIDERS_ISSUE, INVESTIGATED + [dict(issue_facts.failed(issue_facts.JUDGE, 4 + i, "u%d" % i, outcome="environment",
                                                                 role="readiness"), engine_started=False)
                                         for i in range(LIMITS["max_environment_runs_per_item"] - 1)]),
    "new, one act short": issue_item(issue_facts.facts(acts_since_writer=LIMITS["max_acts_per_item"] - 1)),
    # The act ceiling from new (issue 202): a factory:ready the readiness App added with no Run that judged it does not
    # count, and the Controller's removal of it is the last act.
    "new, one act short, with a factory:ready no Run judged": issue_item(issue_facts.facts(
        acts_since_writer=LIMITS["max_acts_per_item"] - 1,
        label_events=[issue_facts.labelled(issue_facts.READY, issue_facts.READINESS, 2)])),
    # The Factory's pull request open and ready on an issue a person triaged and readied: a person who removes
    # factory:ready and closes it unmerged sends the issue back to triage.
    "in review, triaged and ready": issue_item(issue_facts.facts(
        label_events=issue_facts.ACCEPTED + issue_facts.READIED_BY_A_PERSON, linked=[issue_facts.agents()])),
    # An outsider's pull request a person admitted, open and ready: the queue's merge of it closes the issue, and a
    # person decides whether it is done (issue 280, trials/P-48.json).
    "in review, an admitted outsider's pull request ready": issue_item(issue_facts.facts(
        label_events=issue_facts.ACCEPTED + issue_facts.READIED_BY_A_PERSON,
        linked=[issue_facts.strangers(admitted=True)])),
    # P-48's own case: a keyword added after the approval names an issue the Controller does not watch, here an
    # outsider's issue not yet accepted.
    "new, an admitted outsider's pull request ready": issue_item(issue_facts.outsiders(
        linked=[issue_facts.strangers(admitted=True)])),
}


def issue_label(item: dict, name: str, by: dict, action: str = "labeled") -> dict:
    f = item["facts"]
    f["label_events"].append({"label": name, "action": action, "by": dict(by), "at": now(item)})
    names = [n for n in f["label_names"] if n != name]
    f["label_names"] = names + [name] if action == "labeled" else names
    return item


def issue_stands(item: dict, name: str) -> bool:
    """Whether the label `name` is on the issue, so that it can be removed and not added again."""
    if name in t.CONTROL_LABELS:
        return name in standing_labels(item["facts"])
    return bool(issue.latest_adds(item["facts"]["label_events"], name))


def a_writers(fn):
    """A change a person with write access makes: their action renews every count (I-8, I-28)."""
    def change(item):
        item = fn(item)
        if item is not None:
            item["facts"].update(last_writer_action_at=now(item), acts_since_writer=0)
        return item
    return change


def writer_labels(name: str, action: str):
    def change(item):
        if issue_stands(item, name) == (action == "labeled"):
            return None
        return issue_label(item, name, issue_facts.WRITER, action)
    return a_writers(change)


def writer_comments(item: dict) -> dict:
    item["facts"]["last_writer_comment_at"] = now(item)
    return item


def linked_pull_request(how: str):
    """A person marks the linked draft ready, converts the ready one back to a draft, closes the linked pull request
    unmerged, merges it, or merges it with an empty diff."""
    def change(item):
        live = [p for p in item["facts"]["linked"] if p["open"]]
        if not live or (how == "ready" and not live[0]["draft"]) or (how == "draft" and live[0]["draft"]) \
                or (how in ("merge", "empty") and live[0]["draft"]):
            return None
        p = live[0]
        if how == "ready":
            p["draft"] = False
            p["draft_events"].append({"action": issue.READIED, "by": dict(issue_facts.WRITER), "at": now(item)})
        elif how == "draft":
            p["draft"] = True
            p["draft_events"].append({"action": issue.DRAFTED, "by": dict(issue_facts.WRITER), "at": now(item)})
        else:
            p.update(open=False, closed_at=now(item), close_events=p["close_events"] + issue_facts.closes(now(item)),
                     merged_at=now(item) if how != "close" else None,
                     empty=how == "empty", closed_issue_at=closes_the_issue(item) if how != "close" else None)
        return item
    return a_writers(change)


def opens_own(draft: bool, by_hand: bool = False):
    """A person opens a pull request of their own that closes the issue, a draft or ready; one at a time. By hand, it
    is linked in the issue's Development box as it opens, and its link carries that time (issue 551)."""
    def change(item):
        f = item["facts"]
        if any(p["open"] and p["class"] == "maintainer" for p in f["linked"]):
            return None
        f["linked"].append(dict(issue_facts.pr(number=30 + len(f["linked"]), draft=draft), opened_at=now(item),
                                link_events=[{"action": issue.CONNECTED, "at": now(item)}] if by_hand else []))
        return item
    return a_writers(change)


def links_by_hand(item: dict):
    """A person links the Factory's open pull request to the issue by hand as well as by its closing keyword, which
    carries no time: the link then carries one (issue 551)."""
    live = [p for p in item["facts"]["linked"] if p["open"] and p["class"] == "agent" and not p["link_events"]]
    if not live:
        return None
    live[0]["link_events"].append({"action": issue.CONNECTED, "at": now(item)})
    return item


def closes_issue(item: dict):
    """A person closes the issue: the first close of its present life, since no change here reopens one."""
    if item["facts"]["state"] != "open":
        return None
    item["facts"]["state"] = "closed"
    item["facts"]["closed_first_at"] = now(item)
    return item


def app_marks_ready(item: dict):
    """The Factory's author App marks its own draft ready: no person acted, so no count is renewed."""
    live = [p for p in item["facts"]["linked"] if p["open"] and p["class"] == "agent" and p["draft"]]
    if not live:
        return None
    live[0]["draft"] = False
    live[0]["draft_events"].append({"action": issue.READIED, "by": dict(AUTHOR_APP), "at": now(item)})
    return item


def app_converts(item: dict):
    """Another App converts the Factory's ready pull request back to a draft: no person took it back (issue 2692)."""
    live = [p for p in item["facts"]["linked"] if p["open"] and p["class"] == "agent" and not p["draft"]]
    if not live:
        return None
    live[0]["draft"] = True
    live[0]["draft_events"].append({"action": issue.DRAFTED, "by": dict(issue_facts.OTHER_APP), "at": now(item)})
    return item


def queue_merges_issue(item: dict, kind: str = "agent"):
    """The merge queue merges the Factory's ready pull request, after the Factory's approval and enqueue: while the
    issue is in review, since the Controller dequeues on a person's hold or close (issue 227). An admitted outsider's
    may name in its description, after the approval, an issue the Controller does not watch, so it merges while that
    issue is new too (P-48, issue 280). It merges too where row 1 reads the State at the merge, which then stays, since
    only a person ends it (issue 522): held by a Hold on the issue, the race of a pass that has not yet dequeued; and
    not served by a person's hands-off on the issue, under which the Factory leaves a queued item to merge; and held
    by two links each made by hand, which carry their times (issue 551). Under a linked draft's Hold or hands-off, from
    two links one of which is a closing keyword's no pass has timed, or on an issue the Consumer entry leaves out, row 1
    reads as before (decision 0141). Every keyword time is null here until the issue port gives them (issue 552)."""
    live = [p for p in item["facts"]["linked"] if p["open"] and p["class"] == kind and not p["draft"]]
    d = issue_kernel(item)
    by_hand = [p for p in item["facts"]["linked"] if p["open"] and p["link_events"]
               and p["link_events"][-1]["action"] == issue.CONNECTED]
    kept = (d["reason"] == "human_hold" and issue_stands(item, t.LABEL_HOLD)) or \
        (d["reason"] == "hands_off" and issue_stands(item, t.LABEL_HANDS_OFF)) or \
        (d["reason"] == "linked_twice" and len(by_hand) > 1)
    if not live or not (d["state"] in (("in_review", "new") if kind == "outside" else ("in_review",)) or kept):
        return None
    live[0].update(open=False, closed_at=now(item), close_events=live[0]["close_events"] + issue_facts.closes(now(item)),
                   merged_at=now(item), closed_issue_at=closes_the_issue(item))
    return item


def closes_the_issue(item: dict):
    """The close a merge makes: GitHub closes the open issue, and its timeline names the pull request the closer
    (trials/P-33.json); a closed issue it cannot close."""
    return now(item) if item["facts"]["state"] == "open" else None


def outsider_edits(item: dict):
    """The outsider who opened the issue edits it: new content, from now."""
    f = item["facts"]
    if f["author"]["can_write"]:
        return None
    f.update(content_id="sha256:%04x" % (0xe000 + item["minute"]), content_changed_at=now(item))
    return item


def issue_queues(item: dict, admit: dict) -> dict:
    name = "q%d" % len(item["runs"])
    item["runs"].append({"run": name, "item": dict(item["facts"]["item"]), "role": admit["role"],
                         "intent": admit["intent"], "content_id": admit["content_id"], "status": "queued",
                         "conclusion": None, "outcome": None, "started_at": now(item)})
    item["admits"][name] = admit
    return item


def controller_does(item: dict):
    """The Controller admits the Run the Kernel asks for, or makes the act it asks for, each act counted."""
    d = issue_kernel(item)
    if d["outcome"] == t.ADMIT:
        return issue_queues(item, d["admit"])
    if d["outcome"] != t.ACT:
        return None
    item["facts"]["acts_since_writer"] += 1
    if d["action"] == issue.ACCEPT:
        return issue_label(item, issue.LABEL_TRIAGE, issue_facts.CONTROLLER)
    if d["action"] == issue.REMOVE_LABEL:
        return issue_label(item, d["label"], issue_facts.CONTROLLER, "unlabeled")
    return issue_label(item, t.LABEL_HOLD, issue_facts.CONTROLLER)


def admitted_again(item: dict):
    """A Run listed late, or without its name, is not seen by the next pass, which admits it again (P-22, P-17): with
    the newest Run in flight left out, the Kernel admits the same Intent."""
    live = [r for r in item["runs"] if r["status"] != "completed"]
    if not live:
        return None
    newest = live[-1]
    d = issue_kernel(item, [r for r in item["runs"] if r is not newest])
    if d["outcome"] != t.ADMIT or d["admit"]["intent"] != newest["intent"]:
        return None
    return issue_queues(item, d["admit"])


def issue_ends_before_engine(item):
    """The oldest Run in flight fails for the environment before its Engine step started, or None (decision 0202)."""
    live = [r for r in item["runs"] if r["status"] != "completed"]
    if issue_run_ends("environment")(item) is None:
        return None
    live[0]["engine_started"] = False
    return item


def issue_run_ends(how: str):
    """The oldest Run in flight ends. One that succeeds passes through `apply`'s question, with its own Run left out
    (I-38): unless the Kernel admits the same Run again, it concludes as superseded, and otherwise its Effects are made."""
    def change(item):
        live = [r for r in item["runs"] if r["status"] != "completed"]
        if not live:
            return None
        r = live[0]
        if how != "success":
            r.update(status="completed", conclusion="failure", outcome=how)
            return item
        again = issue_kernel(item, [x for x in item["runs"] if x is not r])
        if not issue.still_admitted({"admit": item["admits"][r["run"]]}, again):
            r.update(status="completed", conclusion="failure", outcome="superseded")
            return item
        r.update(status="completed", conclusion="success")
        f = item["facts"]
        if r["intent"] == issue.INVESTIGATE:
            app = issue_facts.ANALYST["name"]
            f["role_comments"] = [c for c in f["role_comments"] if c["by"] != app] + [{"by": app, "at": now(item)}]
        elif r["intent"] == issue.JUDGE_READINESS:
            issue_label(item, issue.LABEL_READY, issue_facts.READINESS)
        else:
            f["linked"].append(dict(issue_facts.agents(number=20 + len(f["linked"]), draft=True),
                                    opened_at=now(item)))
        return item
    return change


ISSUE_MOVES = [Move("a person adds %s" % name, "human", writer_labels(name, "labeled"))
               for name in (issue.LABEL_READY, issue.LABEL_TRIAGE, t.LABEL_HOLD, t.LABEL_HANDS_OFF)] + \
              [Move("a person removes %s" % name, "human", writer_labels(name, "unlabeled"))
               for name in (issue.LABEL_READY, issue.LABEL_TRIAGE, t.LABEL_HOLD, t.LABEL_HANDS_OFF)] + [
    Move("a person comments", "human", a_writers(writer_comments)),
    Move("a person closes the issue", "human", a_writers(closes_issue)),
    Move("a person marks the linked draft ready", "human", linked_pull_request("ready")),
    Move("a person converts the linked pull request to a draft", "human", linked_pull_request("draft")),
    Move("a person closes the linked pull request", "human", linked_pull_request("close")),
    Move("a person merges the linked pull request", "human", linked_pull_request("merge")),
    Move("a person merges the linked pull request with an empty diff", "human", linked_pull_request("empty")),
    Move("a person opens a draft of their own", "human", opens_own(True)),
    Move("a person opens a pull request of their own", "human", opens_own(False)),
    Move("a person opens a pull request of their own, linked by hand", "human", opens_own(False, by_hand=True)),
    Move("a person links the Factory's pull request by hand", "human", a_writers(links_by_hand)),
    Move("the author App marks its draft ready", "factory", app_marks_ready),
    Move("another App converts the Factory's pull request to a draft", "platform", app_converts),
    Move("the queue merges the Factory's pull request", "platform", queue_merges_issue),
    Move("the queue merges an admitted outsider's pull request", "platform",
         lambda item: queue_merges_issue(item, "outside")),
    Move("the outsider edits the issue", "stranger", outsider_edits),
    Move("another App adds factory:hold", "platform",
         lambda item: None if issue_stands(item, t.LABEL_HOLD) else issue_label(item, t.LABEL_HOLD,
                                                                                issue_facts.OTHER_APP)),
    Move("the Controller does what the Kernel asks", "factory", controller_does),
    Move("a Run listed late is admitted again", "factory", admitted_again),
    Move("the oldest Run in flight succeeds", "factory", issue_run_ends("success")),
    Move("the oldest Run in flight fails for the issue", "factory", issue_run_ends("item")),
    Move("the oldest Run in flight fails for the environment", "factory", issue_run_ends("environment")),
    Move("the oldest Run in flight fails for capacity", "factory", issue_run_ends("capacity")),
    Move("the oldest Run in flight fails before its Engine step", "factory", issue_ends_before_engine),
]
# The Holds of the brakes, which are readings: an outsider's edit, after which the issue is not accepted, reads past
# them, as it never reads past a Hold a label or more than one open link makes.
BRAKES_HOLDS = {"run_ceiling", "environment_ceiling", "attempts_exhausted", "act_ceiling"}
# Rows the issue Lifecycle declares that the exploration does not reach, each with why it is kept, as UNREACHED keeps
# the pull request's. A closed issue is a dead end here (a writer's reopening is a new life, not a transition), and
# a person cannot merge a draft, so a person brings an issue to done from in review alone.
ISSUE_UNREACHED = {
    ("in_progress", "done", "human"): "a draft cannot be merged; declared for a person's own ready pull request beside "
                                      "the Factory's draft, which the Kernel holds first as two links (issue 228)",
    ("ready", "done", "human"): "a pull request linked to the issue only after it merged, by an edit to its description, "
                                "which the exploration does not make",
    ("triage", "done", "human"): "the same, from triage",
    ("in_review", "held", "factory"): "declared with the bound of unmerged closes; the close that reaches it is a "
                                      "person's act, so the exploration finds it as the person's",
    ("in_review", "ready", "factory"): "the same",
    ("in_review", "triage", "factory"): "the same",
    ("new", "in_progress", "factory"): "a Run admitted on a stale read of the facts (I-38), which the exploration does "
                                       "not make and the world makes on a seed past its fixed ones (issue 232)",
}
ISSUE_EXPLORED = {}


def issue_explored():
    """The exploration of every change of an issue, four deep, computed once a process: the simulator's test holds the
    world to it too."""
    if not ISSUE_EXPLORED:
        ISSUE_EXPLORED["made"], ISSUE_EXPLORED["reached"] = explore(ISSUE_BASES, ISSUE_MOVES, issue_kernel, depth=4)
    return ISSUE_EXPLORED["made"], ISSUE_EXPLORED["reached"]
# The real case of issue 171: the outsider's issue one Run short of the ceiling, its readiness Run admitted twice and
# the first failing, which reaches the ceiling; then the outsider edits it while the second waits.
REAL_CASE = ("an outsider's admitted issue, investigated, one Run short",
             ("the Controller does what the Kernel asks", "a Run listed late is admitted again",
              "the oldest Run in flight fails for capacity", "the outsider edits the issue"))


class AnyLifecycle(unittest.TestCase):
    """The exploration and the comparison serve any Lifecycle: an issue's needs only its own facts, changes and
    judge."""

    def test_an_issue_explored_is_held_to_the_issue_lifecycle(self):  # I-12, decision 0003
        lc = check_lifecycle.load("issue")
        for name, item in ISSUE_BASES.items():
            self.assertEqual(validate(item["facts"], issue_facts.SCHEMA), [], name)
        made, _ = issue_explored()
        # Every change of State anyone makes is declared, with who makes it: an outsider's too; and every row the
        # Lifecycle declares is reached, or named above with why it is kept.
        missing = check_lifecycle.undeclared(lc, made)
        self.assertEqual(missing, [], "\n".join("%s -> %s by %s: %s" % (*m, example(made[m])) for m in missing))
        self.assertEqual({by for _, _, by in made}, {"human", "factory", "platform", "stranger"})
        declared = check_lifecycle.declared(lc)
        self.assertEqual(sorted(declared - set(made) - set(ISSUE_UNREACHED)), [], "reach it, or say in ISSUE_UNREACHED why not")
        self.assertEqual(sorted(set(ISSUE_UNREACHED) - (declared - set(made))), [], "reached now, or undeclared: take it off")
        # A person who closes the ready pull request unmerged, factory:ready removed, sends the issue back to triage.
        self.assertIn(("linked_ready", "triage"), made[("in_review", "triage", "human")])
        # An outsider moves an issue only to new, its acceptance lapsed, which needs a person: only a person admits it
        # again. It may so leave a Hold of the brakes (decision 0037), and never a Hold a label or a link makes.
        strangers = {(m, before, after) for m, pairs in made.items() if m[2] == "stranger" for before, after in pairs}
        self.assertTrue(strangers)
        self.assertEqual({(m[1], after) for m, _, after in strangers}, {("new", "acceptance_lapsed")})
        self.assertIn("acceptance_lapsed", issue.NEEDS_YOU_REASONS)
        self.assertLessEqual({before for m, before, _ in strangers if m[0] == t.HELD}, BRAKES_HOLDS)
        self.assertEqual({tr["bound"] for tr in lc["transitions"] if tr["by"] == "stranger"}, {check_lifecycle.PERSON})
        # The real case is explored, and read as the Run the issue wants: while its second Run waits the issue is held
        # at the Run ceiling, and once the outsider edits it, it wants no Run and is held by nothing.
        name, steps = REAL_CASE
        item, readings = ISSUE_BASES[name], []
        moves = {m.name: m for m in ISSUE_MOVES}
        for step in steps:
            item = moves[step].make(item)
            self.assertIsNotNone(item, step)
            d = issue_kernel(item)
            readings.append((d["state"], d["reason"], d["outcome"], d["attention"]))
        self.assertEqual(readings, [("triage", "triage", "nothing", "working"), ("triage", "triage", "nothing", "working"),
                                    ("held", "run_ceiling", "hold", "needs_you"),
                                    ("new", "acceptance_lapsed", "nothing", "working")])
        self.assertIn(("run_ceiling", "acceptance_lapsed"), made[("held", "new", "stranger")])
        # An issue reaches the bound apart too, by the Factory's own Hold from triage, which a person alone ends.
        self.assertIn("environment_ceiling", {after for pairs in made.values() for _, after in pairs})
        self.assertIn(("triage", "held", "factory"), check_lifecycle.declared(lc))
        # A Run that failed for the environment counts toward the ceiling too, unless it says its Engine step never
        # started: then it spent no model, and is counted apart (issue 757).
        item = ISSUE_BASES[name]
        for step in steps[:2] + ("the oldest Run in flight fails for the environment",):
            item = moves[step].make(item)
        self.assertEqual(issue_kernel(item)["reason"], "run_ceiling")
        for r in item["runs"]:
            if r["outcome"] == "environment":
                r["engine_started"] = False
        self.assertEqual([issue_kernel(item)[k] for k in ("state", "reason", "outcome", "attention")],
                         ["triage", "triage", "nothing", "working"])

    def test_the_queues_merge_from_held_or_not_served_keeps_the_state(self):  # issue 522
        # The queue merges from held and not served too, each case explored: the State a person set stays, and only a
        # person's removal of hands-off then lets the merge read on to done.
        made, reached = issue_explored()
        self.assertLessEqual({("not_served", "merged_while_hands_off"), ("held", "merged_while_held")}, reached)
        # It merges from held by two links each made by hand too, and the State stays (issue 551): no platform exit from
        # held, as asserted below. Held by two links is reached before the merge as well, so this alone does not show the
        # merge; the mutant "two links by hand at the merge are read as before, in the exploration" does, which only a
        # merge from it kills.
        self.assertIn(("held", "linked_twice"), reached)
        self.assertIn(("merged_while_hands_off", "merged"), made[("not_served", "done", "human")])
        self.assertEqual([m for m in made if m[0] in (t.HELD, t.NOT_SERVED) and m[2] == "platform"], [])

    def test_a_transition_declared_by_someone_else_is_undeclared(self):
        for name in ("pull_request", "issue"):
            lc = check_lifecycle.load(name)
            tr = lc["transitions"][0]
            made = {(tr["from"], tr["to"], tr["by"]): "declared"}
            self.assertEqual(check_lifecycle.undeclared(lc, made), [], name)
            others = sorted({"human", "lens", "factory", "platform"} - {tr["by"]})
            for by in others:
                if (tr["from"], tr["to"], by) not in check_lifecycle.declared(lc):
                    made = {(tr["from"], tr["to"], by): "another"}
                    self.assertEqual(check_lifecycle.undeclared(lc, made), [(tr["from"], tr["to"], by)], name)
            self.assertEqual(check_lifecycle.undeclared(lc, {(lc["states"][0], "nowhere", "human"): "x"}),
                             [(lc["states"][0], "nowhere", "human")], name)


if __name__ == "__main__":
    unittest.main()
