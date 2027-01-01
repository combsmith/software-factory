"""The Kernel's half of the brakes (decision 0003): Admission refuses at a ceiling or under a Pause.

The human Pause, the Run ceiling and the loop counts are evaluated here and nowhere else, and decide.py asks them before
every act and Run. Design §2.2's Brakes, outside `kernel/` and holding when Factory code is broken, wait on
`controller/`. Each brake is given `_decision`, Admission's maker of a Decision, and gives the deferral or the Hold it
makes, or None when it lets the act or the Run through. A brake works out no State and imports nothing of the Kernel
but its codes (tools/check_purity.py). Every limit is read from `config`.
"""
from __future__ import annotations

from kernel import terms as t


def paused(_decision, facts, state, evidence, context: dict, **extra):
    """The deferral a Pause makes of this act, or None. It stops every act; one that cannot be read, too."""
    if context.get("paused") is False:
        return None
    if context.get("paused"):
        return _decision(facts, state, "paused", evidence, t.DEFER, **extra)
    return _decision(facts, state, "pause_unreadable", evidence, t.DEFER, **extra)


def _attempts(recent: list, intent: str) -> list:
    """Runs of this Intent that failed by a fault of the item. Only those are attempts (I-23). A Run that ran and left
    no outcome, failed or timed out, is the item's: killed, out of memory or crashed in its own step, it is the loop the
    attempts bound. One cancelled, by a person or its concurrency group, with no outcome is none, and so is a job that
    never started, which the records port reads as cancelled (issue 286's ruling)."""
    return [r for r in recent if r["intent"] == intent and r["status"] == "completed" and r["conclusion"] != "success"
            and (r.get("outcome") == "item" or (r.get("outcome") is None and r["conclusion"] in t.RAN_AND_DIED))]


def _outside(recent: list) -> list:
    """A Role's Runs that spent no model, counted apart toward `max_environment_runs_per_item` (issue 757): one that
    ended `environment` and says its Engine step never started (`engine_started` false, decision 0201), and one
    GitHub started no job of, with no outcome (decision 0116). A Run that reached the Engine, or does not say, counts
    toward the Run ceiling whatever its reason, since an item can slow its own Run to a timeout. An approval's,
    resolution's, enqueue's or dequeue's job is neither, whatever its fault: the Run ceiling bounds it, since the
    automatic pause stops no act."""
    return [r for r in recent if r["intent"] not in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)
            and ((r.get("outcome") == "environment" and r.get("engine_started") is False)
                 or (r.get("never_ran") is not None and r.get("outcome") is None))]


def _spent(recent: list) -> list:
    """The Runs that count toward the Run ceiling: every Run but an approval or a resolution that landed, and those
    counted apart (_outside).

    A landed approval spends no model and is counted as an act, and so is a landed resolution (_landed), and a landed
    enqueue or dequeue, which the timeline counts (issue 381). One that did
    not land, whatever the fault, is no act, so the Run ceiling is what bounds it: an approval failing for a cause
    outside the item, such as an expired token, is not issued for ever.
    """
    apart = _outside(recent)
    return [r for r in recent if not (r["intent"] in (t.ISSUE_APPROVAL, t.RESOLVE_THREAD, t.ENQUEUE_MERGE, t.DEQUEUE_MERGE)
                                      and r["conclusion"] == "success") and r not in apart]


def _landed(since: list) -> int:
    """The resolutions that landed since a writer last acted, in its own second too (`acted`, from acted_since_writer): the queue App's jobs of Intent resolve-thread that
    succeeded. A resolution is no timeline event, so the port's count of acts never sees one, and each is read from the
    run records at every call instead (decision 0086, issue 381)."""
    return sum(1 for r in since if r["intent"] == t.RESOLVE_THREAD and r["status"] == "completed"
               and r["conclusion"] == "success")


def on_act(_decision, facts: dict, state: str, evidence: list, context: dict, action: str, since: list,
           limits: dict, acted: list):
    """The deferral or Hold the brakes make of an act that moves work on, or None.

    An approval is a Run with no Engine: its attempts, and the Run ceiling, bound one that does not land. Every act that
    lands is counted since a writer acted: on GitHub's timeline, or, for a resolution, in the run records; and the count
    is held to the act ceiling. A count
    spent holds the item before the Pause is read: a Hold is a reading and no act, and a Pause changes none (issue 169).
    The Pause then stops the act, and a count of acts that cannot be read defers it. An act that stops work is not
    braked here: of the brakes only the Pause stops it. Removing an issue's label that does not count stops no work,
    and is braked here as any act (`kernel/issue.py`, issue 1251).
    """
    # Each act a Run makes, by the Intent of that Run: its jobs that do not land are held to its attempts and the Run
    # ceiling, as an approval's are.
    run_acts = {"issue_approval": t.ISSUE_APPROVAL, "resolve_thread": t.RESOLVE_THREAD}
    if action in run_acts:
        held = approval_ceilings(_decision, facts, since, limits, run_acts[action])
        if held:
            return held
    if action == "enqueue":
        held = enqueue_ceilings(_decision, facts, since, limits)
        if held:
            return held
    acts = facts.get("acts_since_writer")
    readable = type(acts) is int and acts >= 0
    if readable and acts + _landed(acted) >= limits["max_acts_per_item"]:
        return _decision(facts, t.HELD, "act_ceiling", [], t.HOLD)
    stopped = paused(_decision, facts, state, evidence, context)
    if stopped:
        return stopped
    if not readable:
        return _decision(facts, state, "acts_unreadable", evidence, t.DEFER)
    return None


def on_run(_decision, facts: dict, state: str, evidence: list, context: dict, intent: str, recent: list,
           limits: dict):
    """The deferral or Hold the brakes make of a Run of this Intent, or None.

    Its attempts, its rounds and the Run ceiling stop it, and then the Pause: a count spent holds the item under a Pause
    as without one, since a Hold is a reading and no act (issue 169). `recent` is the Runs on the item since a person
    with write access acted, whose action renews every count.
    """
    held = run_ceilings(_decision, facts, evidence, intent, recent, limits)
    if held:
        return held
    pause = paused(_decision, facts, state, evidence, context)
    if pause:
        return pause
    return None


def approval_ceilings(_decision, facts: dict, since: list, limits: dict, intent: str):
    """The Hold an act made by a Run meets at its attempts or the Run ceiling, or None: an approval, or a resolution
    (`intent` resolve-thread, issue 381), whose job that does not land is no act and is bounded here. No deferral is
    read here."""
    failed = _attempts(since, intent)
    if len(failed) >= limits["max_attempts"]:
        return _decision(facts, t.HELD, "attempts_exhausted", [r["run"] for r in failed], t.HOLD)
    if len(_spent(since)) >= limits["max_runs_per_item"]:
        return _decision(facts, t.HELD, "run_ceiling", [], t.HOLD)
    return None


def enqueue_ceilings(_decision, facts: dict, since: list, limits: dict):
    """The Hold an enqueue meets once the queue App's jobs that make it keep failing, or None (issue 381). An approved
    item's enqueue spends no model, so the Run ceiling other Runs spent never holds it (FR-39): its own jobs alone are
    counted, the item's failures to its attempts and every one that did not land to the Run ceiling."""
    failed = _attempts(since, t.ENQUEUE_MERGE)
    if len(failed) >= limits["max_attempts"]:
        return _decision(facts, t.HELD, "attempts_exhausted", [r["run"] for r in failed], t.HOLD)
    unlanded = [r for r in since if r["intent"] == t.ENQUEUE_MERGE and r["status"] == "completed" and r["conclusion"] != "success"]
    if len(unlanded) >= limits["max_runs_per_item"]:
        return _decision(facts, t.HELD, "run_ceiling", [], t.HOLD)
    return None


def dequeue_ceiling(_decision, facts: dict, since: list, limits: dict):
    """The Hold a dequeue meets once the queue App's jobs that make it keep failing, or None (issue 381). A dequeue stops
    work and is never refused at the act ceiling; but a job that cannot land is not sent for ever: once as many of its
    own as the Run ceiling did not land, the item is held, and the Maintainer stops the merge."""
    unlanded = [r for r in since if r["intent"] == t.DEQUEUE_MERGE and r["status"] == "completed" and r["conclusion"] != "success"]
    if len(unlanded) >= limits["max_runs_per_item"]:
        return _decision(facts, t.HELD, "run_ceiling", [], t.HOLD)
    return None


def implementing_rounds(_decision, facts: dict, recent: list, limits: dict, unreadable: dict):
    """The Hold an issue's implementing rounds meet, or None (decision 0217, issue 874). Every implementing Run that
    completed since a person with write access acted is a round, whatever it concluded, since the checks it left failing
    are what admit the next: so a count of failed Runs alone, as the attempts are, would never stop the loop. At
    `max_implementing_rounds` rounds or past them the issue is held, with those Runs as evidence. That limit is the
    rounds' own and read here alone (decision 0242, issue 1038): one missing, or no whole number of at least one, holds
    the issue with the Hold it is handed, `unreadable` (an issue's reason), and is never read from another key. A Run in flight is no round."""
    bound = limits.get("max_implementing_rounds")
    if not (type(bound) is int and bound >= 1):
        return unreadable
    rounds = [r for r in recent if r["intent"] == t.IMPLEMENT and r["status"] == "completed"]
    if len(rounds) >= bound:
        return _decision(facts, t.HELD, "attempts_exhausted", [r["run"] for r in rounds], t.HOLD)
    return None


def fix_rounds(_decision, facts: dict, reason: str, evidence: list, recent: list, limits: dict, owner):
    """The `max_rounds` Hold of a fix of a Lens's open Findings, or None (2724). A lap is a successful review by `owner`
    after a successful fix begun after the first Lens thread opened, resolved or not."""
    if reason != "findings_open":
        return None
    opened = [th["opened_at"] for th in facts["threads"] if th["opened_by"]["kind"] == "lens"]
    done = [r for r in recent if r["status"] == "completed" and r["conclusion"] == "success"]
    fixed = [r["started_at"] for r in done
             if r["intent"] == "fix-findings" and opened and r["started_at"] > min(opened)]
    laps = [r for r in done if r["intent"] == "review-change" and r["role"] == owner
            and fixed and r["started_at"] > min(fixed)]
    if len(laps) >= limits["max_rounds"]:
        return _decision(facts, t.HELD, "max_rounds", evidence, t.HOLD)
    return None


def run_ceilings(_decision, facts: dict, evidence: list, intent: str, recent: list, limits: dict):
    """The Hold a Run of this Intent meets at its attempts, its rounds or the Run ceiling, or None. No deferral is read
    here: decide.py asks it alone while a Run is in flight, when a spent count holds the item whatever would defer."""
    attempts = _attempts(recent, intent)
    if len(attempts) >= limits["max_attempts"]:
        return _decision(facts, t.HELD, "attempts_exhausted", [r["run"] for r in attempts], t.HOLD)
    if intent == "adjudicate-findings":
        rounds = [r for r in recent if r["intent"] == intent and r["status"] == "completed"]
        if len(rounds) >= limits["max_rounds"]:
            return _decision(facts, t.HELD, "max_rounds", evidence, t.HOLD)
    # The Run ceiling is the cost ceiling (FR-39). A landed approval spent no model, and is counted as an act.
    if len(_spent(recent)) >= limits["max_runs_per_item"]:
        return _decision(facts, t.HELD, "run_ceiling", [], t.HOLD)
    # Runs that spent no model are bound apart: the automatic pause slows an outage across items, and this
    # ends one that never lapses on an item alone, which the pause cannot see.
    if len(_outside(recent)) >= limits["max_environment_runs_per_item"]:
        return _decision(facts, t.HELD, "environment_ceiling", [], t.HOLD)
    return None
