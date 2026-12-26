"""What a pass reads, held to its schemas before anything is decided from it: the pass records before it, the records
port's list, each item's facts and the Controller's configuration. What cannot be read is unreadable, never guessed:
the records before it are None, the list is not listed, an item is left out, and a configuration is refused."""
from __future__ import annotations

import re

from controller.shared import Refused, errors, key, moment

DIGITS = frozenset("0123456789")


def previous_records(previous):
    """The pass records before this one, or None if they could not be read or one of them is not a pass record."""
    if not isinstance(previous, list) or any(errors(r, "pass") or stamped_late(r) for r in previous):
        return None
    return previous


def stamped_late(record: dict) -> list:
    """What pass/1's schema cannot say of a record that validates: a waiting issue stamped after the record's own `now`,
    or on no real date, which would count that issue whole while its writes go unread (issue 1802)."""
    # The schema's pattern lets a day 31 into every month: a stamp passes only once it parses, so not as text.
    now, waiting = moment(record["now"]), record.get("reconciled", {}).get("waiting_issues", [])
    return ["$.reconciled.waiting_issues[%d].at: no time at or before the record's now" % at
            for at, entry in enumerate(waiting) if not _not_later(moment(entry["at"]), now)]


def _not_later(stamp, now) -> bool:
    return None not in (stamp, now) and stamp <= now


def run_records(records) -> tuple:
    """`(listed, whole)`: whether the records port's list can be read at all, every run record a run record, every
    unidentified Run a GitHub id with its record's creation and status (issue 270) and every read a date and an age,
    one of them at least a read of the list itself (an outcome read is no read of the list); and whether it was also
    read whole."""
    if not isinstance(records, dict):
        return False, False
    runs, unidentified, reads = records.get("runs"), records.get("unidentified"), records.get("reads")
    listed = (isinstance(runs, list) and not any(errors(r, "run-record") for r in runs)
              and isinstance(unidentified, list)
              and all(isinstance(i, dict) and set(i) == {"run", "created_at", "status"}
                      and isinstance(i["run"], str) and i["run"] != "" and set(i["run"]) <= DIGITS
                      and moment(i["created_at"]) is not None and i["status"] in ("queued", "in_progress", "completed")
                      for i in unidentified)
              and isinstance(reads, list) and all(_read(r) for r in reads)
              and any(r["read"] == "runs" for r in reads))
    return listed, listed and records.get("complete") is True


def _read(entry) -> bool:
    """One read of the list, as the pass record keeps it: `runs`, `outcome` for a Run's outcome the records port
    read (#285), or `advice_cost` for a review Run's advisory cost (decision 0224), a date and an age in whole
    seconds."""
    return (isinstance(entry, dict) and set(entry) == {"read", "date", "age"}
            and entry["read"] in ("runs", "outcome", "advice_cost")
            and moment(entry["date"]) is not None and type(entry["age"]) is int and entry["age"] >= 0)


def items(entries, kind: str) -> tuple:
    """`(kept, left_out, why)`: the entries whose facts are facts of `kind`, the item of each that is not, as one list,
    and why each is left out, as `pass/1` keeps it (#658): listed twice; else the facts port's word for a read that
    failed, the entry's `unread`; else facts that are not facts. An item listed twice is left out every time it is
    listed, so that one pass never decides it twice."""
    if not isinstance(entries, list):
        # A list of items that could not be read is no evidence that there are none: a pass that wrote an empty feed
        # from it would look healthy. It is refused, and the not-run alert reports it.
        raise Refused("the list of %s could not be read" % ("pull requests" if kind == "facts" else "issues"))
    readable = [e for e in entries if isinstance(e, dict) and not errors(e.get("facts"), kind)]
    # An issue the budget left unread, and the issues' list read short, are the issues' alone (decision 0234).
    codes = UNREAD + (ISSUE_UNREAD if kind == "issue-facts" else ())
    # An item listed twice is counted wherever it can be named, readable or not, so a bad copy leaves the good one out.
    seen = [_named(e) for e in entries]
    kept = [e for e in readable if seen.count(key(e["facts"]["item"])) == 1]
    out = [e for e in entries if not any(e is k for k in kept)]
    left_out = [e.get("facts", {}).get("item") if isinstance(e, dict) and isinstance(e.get("facts"), dict) else None
                for e in out]
    why = [TWICE if _named(e) is not None and seen.count(_named(e)) > 1
           else e["unread"] if isinstance(e, dict) and e.get("unread") in codes else NOT_FACTS for e in out]
    return kept, [i if isinstance(i, dict) else None for i in left_out], why


# Why an item is left out of a pass (#658): a read that moved while it was read, which earns one pass's grace; one GitHub
# did not answer; facts that are not facts; an item listed twice.
MOVED, UNANSWERED, NOT_FACTS, TWICE = "pull_moved", "facts_unanswered", "not_facts", "listed_twice"
UNREAD = (MOVED, UNANSWERED)
# An issue the pass's budget of issue requests left unread; and, naming no item, an issue list read short, when the pass
# read no issue at all (decision 0234). Neither is a fault of the facts: each has its own alert.
BUDGET, UNLISTED = "issue_budget", "issue_list_unreadable"
ISSUE_UNREAD = (BUDGET, UNLISTED)
# The alert of a pass that served no issue; and the codes whose `left_out` entry carries an issue's spans (issue 985).
ISSUE_APPS = "issue_apps_unreadable"
CARRYING = (BUDGET, MOVED, UNANSWERED)
# The one entry of `left_out` a pass whose issue list was read short writes, naming no item.
UNLISTED_ENTRY = {"item": None, "code": UNLISTED}
# The daily full mutant run unread, and each conclusion GitHub gives a completed run, for `adapters/daily.py` and the pass,
# which imports nothing that reaches out (issue 2531).
DAILY_UNREAD = {"run": None, "conclusion": None, "code": "mutants_daily_unread"}
DAILY_CONCLUSIONS = ("success", "failure", "cancelled", "skipped", "timed_out", "action_required", "neutral", "stale",
                     "startup_failure")


# A repo's name as a pass record keeps one, which admits no space (issue 913).
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def item(found):
    """`found` if it is an item as a pass record keeps one, a repo by its name; None otherwise."""
    return found if (isinstance(found, dict) and set(found) == {"repo", "type", "number"}
                     and isinstance(found["repo"], str) and REPO.fullmatch(found["repo"])
                     and found["type"] in ("pull_request", "issue")
                     and type(found["number"]) is int and found["number"] >= 1) else None


def daily_unread() -> dict:
    """A fresh copy of `DAILY_UNREAD`, so that no caller can change it for the next."""
    return dict(DAILY_UNREAD)


def _named(entry):
    """The item an entry names, as its page, wherever it can be read; None otherwise."""
    item = entry.get("facts", {}).get("item") if isinstance(entry, dict) and isinstance(entry.get("facts"), dict) else None
    if not (isinstance(item, dict) and isinstance(item.get("repo"), str) and item.get("type") in ("pull_request", "issue")
            and type(item.get("number")) is int):
        return None
    return key(item)


def configured(controller: dict) -> dict:
    """The Controller's configuration, if it is a `controller/1`; otherwise refused, since no pass can be told without
    it what started it or when to wait."""
    problems = errors(controller, "controller")
    if problems:
        raise Refused("controller/1: %s" % "; ".join(problems))
    return controller
