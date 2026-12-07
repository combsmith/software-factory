"""The writer of the dated outcome files (design section 8.7): what it refuses to write. Pure: it reads no clock and
nothing outside what it is given. How an outcome is derived, and the daily job that writes the files, come later
(issue 1676)."""
from __future__ import annotations

HUMAN = "human"


def unsuited(line: dict) -> list:
    """What finding-outcome/1's schema cannot say of a line that validates, as `$.place: problem` lines: section 8.7's
    refusals. A line is refused whole, so that a file never holds what its writer cannot state."""
    problems = []
    findings, events = line["findings"], line["events"]
    settled = line["stage"] == "close" or line["ended"] == "closed"
    if line["stage"] == "later" and line["ended"] == "closed":
        problems.append("$.stage: a later line for an item that did not merge")     # view/later holds merges alone
    if settled and (line["fix_forward"] is not None or events is not None):
        problems.append("$: a close line, or a closed item's, carries a later measure")
    if not settled and (line["fix_forward"] is None or events is None):
        problems.append("$: a merged item's later line leaves a later measure null")
    codes = [event["code"] for event in events or []] + [finding["later"] for finding in findings if not _person(finding)]
    if not settled and "fixed_forward" in codes and line["fix_forward"] == "not_measured":
        problems.append("$.fix_forward: a fix forward is given where it is not measured")
    if not settled and "not_measured" in codes and line["fix_forward"] == "measured":
        problems.append("$.fix_forward: a fix forward is said not measured where it is measured")
    for at, finding in enumerate(findings):
        person = _person(finding)
        if person and not finding["kind"] == finding["lens"] == finding["category"]:
            problems.append("$.findings[%d]: its kind, Lens and category disagree on whether it is a person's" % at)
        # A person is never scored on the public feed: no outcome but not_scored, unless it could not be read.
        if person and finding["outcome"] not in ("not_scored", "unreadable"):
            problems.append("$.findings[%d].outcome: a person's Finding is given a score" % at)
        # A later code on a person's Finding is a verdict on one person, per item (Amendment 3 of issue 1674).
        if person and finding["later"] is not None:
            problems.append("$.findings[%d].later: a person's Finding is given a later code" % at)
        if not person and settled and finding["later"] is not None:
            problems.append("$.findings[%d].later: a close line, or a closed item's, carries a later code" % at)
        if not person and not settled and finding["later"] is None:
            problems.append("$.findings[%d].later: a merged item's later line leaves it null" % at)
    for at, event in enumerate(events or []):
        if (event["code"] == "fixed_forward") != (event["issue"] is not None):
            problems.append("$.events[%d].issue: a fix forward names no issue, or a revert names one" % at)
        if any(verdict["lens"] == HUMAN for verdict in event["lenses"]):
            problems.append("$.events[%d].lenses: the Lens human is given a verdict" % at)
    return problems


def _person(finding: dict) -> bool:
    """A person's Finding: its kind, its Lens or its category says human, so that one saying it is never scored."""
    return HUMAN in (finding["kind"], finding["lens"], finding["category"])
