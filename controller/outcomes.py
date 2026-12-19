"""The dated outcome files (design section 8.7): how a line at close is derived, and what the writer refuses to write.
Pure: it reads no clock and nothing outside what it is given. `found` assembles a line's Findings from
`adapters/closed.item`'s reads; the daily job that writes the files comes later (issue 1676)."""
from __future__ import annotations

import re

from harness.apply import finding_id

HUMAN = "human"
UNCATEGORISED = "uncategorised"
CRITERION = re.compile(r"[A-Z]+-[0-9]+")     # finding-outcome/1's criterion; finding/1 allows any text


def at_close(item: dict, date: str, ended: str, final, overridden: bool, findings: list, runs: list,
             lenses, *, every_run_read: bool) -> dict:
    """A `close` line for an item merged or closed on `date` at the content `final` (None where unread); `overridden`
    is the pass record's `merged_by_override`; `every_run_read` is `found`'s. A Finding of no configured Lens is left out.
    Given whole reads alone."""
    # A Finding is finding/1's fields, `run`, and two answers of one step, None where unread: `reported_later`, on
    # the next content its Lens read, and `lines_changed`, by the push to it. `runs`: the owner's, `(id, rulings)`.
    kept = [f for f in findings if f["kind"] == HUMAN or f["lens"] in lenses]
    named = [_named(f, lenses) for f in kept]
    ids = [finding_id(lens, f["surface"]) for f, lens in zip(kept, named)]
    adopted = [finding_id(f["adopted_from"]["lens"], f["adopted_from"]["surface"])
               if f.get("adopted_from") and f["kind"] == "role" else None for f in kept]     # adopted by the Role alone
    if ended != "merged" and overridden is not False:
        overridden = None     # an Override of an item that did not merge is no reading
    whole = all(rulings is not None for _, rulings in runs)     # an unread Run may hold an adoption or a Finding
    known = whole and every_run_read     # any Lens's unread Run may hold it too
    first = [_outcome(f, fid, final, overridden, runs, (), whole) for f, fid in zip(kept, ids)]
    # A third-party thread is acted on where a Finding adopting it is.
    outcomes = [_outcome(f, fid, final, overridden, runs, [first[a] for a in range(len(kept)) if adopted[a] == fid],
                         whole) for f, fid in zip(kept, ids)]
    lines = []
    for at, f in enumerate(kept):
        person = f["kind"] == HUMAN
        lines.append({"finding": ids[at], "lens": named[at], "kind": f["kind"],
                      "category": HUMAN if person else f["category"] or UNCATEGORISED,
                      "severity": None if person else f["severity"], "criterion": None if person else f["criterion"],
                      "content_id": f["content_id"], "run": None if person else f["run"], "outcome": outcomes[at],
                      "raised_elsewhere": None if person else _elsewhere(at, kept, named, ids, adopted, known),
                      "later": None})
    return {"schema": "finding-outcome/1", "stage": "close", "date": date,
            "item": {"repo": item["repo"], "number": item["number"]}, "ended": ended, "findings": lines,
            "fix_forward": None, "events": None}


def found(read: dict):
    """`(findings, runs, every_run_read)` for `at_close` from `adapters/closed.item`'s reads of one item: the Findings of
    its Lens Runs and of threads people opened; a third party's waits on its own read (issue 2062). None where the Runs
    were not read whole."""
    if read["runs"] is None:
        return None
    first, last = {}, {}
    for run in read["runs"]:
        for f in (run["applied"] or {}).get("findings", ()):     # an unread Run gives no Finding
            if f["source"]["kind"] == HUMAN or f["source"]["lens"] != run["lens"]:     # a Run is no person, nor another Lens
                continue
            # Keyed as at_close keys it, so that a record's id naming another Lens's Finding takes nothing of it.
            fid = finding_id(f["source"]["lens"], f["surface"])
            first.setdefault(fid, run["run"])
            last[fid] = f
    # One line a Finding: its Run is its first report's, all else its last's. A thread's location is its last report's,
    # with that report's content (design 8.7, "Raised by no other Lens"; decision 0185); its place gives lines_changed.
    findings = []
    for fid, run in first.items():
        f = last[fid]
        surface = f["surface"]
        if surface["type"] == "annotation":
            # `later` answers each annotation by its record's id, its last report's last; an id not its own is unread.
            told = dict(read["later"][fid]) if f["id"] == fid else {"reported_later": None, "lines_changed": None}
        elif surface["type"] == "thread":
            place = (read["places"] or {}).get(surface["key"])     # as adapters/closed.answers reads it
            told = {"reported_later": None, "lines_changed": None if place is None else place["outdated"]}
        else:
            told = {"reported_later": None, "lines_changed": None}
        findings.append(dict({"lens": f["source"]["lens"], "kind": f["source"]["kind"], "surface": surface, "run": run,
                              "category": f["category"], "severity": f["severity"], "content_id": f["content_id"],
                              "criterion": f["criterion"] if CRITERION.fullmatch(f["criterion"] or "") else None,
                              "location": f.get("location"), "adopted_from": f.get("adopted_from")}, **told))
    own = {f["surface"]["key"] for f in last.values() if f["surface"]["type"] == "thread"}
    findings += _people(read["places"], read["opened"], own)
    every_run_read = all(run["applied"] is not None for run in read["runs"])
    return findings, list(read["rulings"]), every_run_read


def _people(places, opened, own) -> list:
    """A person's Finding for each thread a person opened that no Run records, on its opening content (decision 2240)."""
    people = []
    for key, place in (places or {}).items():
        if key in own or place["opened_by"] != {"kind": HUMAN}:
            continue
        people.append({"lens": HUMAN, "kind": HUMAN, "surface": {"type": "thread", "key": key}, "run": None,
                       "category": HUMAN, "severity": None, "criterion": None,
                       "content_id": (opened or {}).get(place["opened_on"]), "location": None, "adopted_from": None,
                       "reported_later": None, "lines_changed": None})
    return people


def _named(finding: dict, lenses) -> str:
    """A person's Finding is of the Lens `human` and names no one; any other is the configured name it equals."""
    if finding["kind"] == HUMAN:
        return HUMAN
    return next(name for name in lenses if name == finding["lens"])


def _outcome(finding: dict, fid: str, final, overridden, runs: list, adopting: list, whole: bool) -> str:
    """Section 8.7's outcome at close. `declined`, `deferred` and `not_applicable` need an author's proposal, which no
    Role records yet, so none is given."""
    kind, surface = finding["kind"], finding["surface"]["type"]
    if kind == HUMAN and finding["content_id"] is None:
        return "unreadable"     # decision 2240
    if kind in (HUMAN, "tool"):
        return "not_scored"
    if surface == "annotation":
        if final is None:
            return "unreadable"
        if finding["content_id"] == final:
            return "standing"
        return _annotation(finding["reported_later"], finding["lines_changed"])
    if surface == "thread" and kind == "role":
        return _ruled(finding["run"], fid, finding["surface"]["key"], overridden, runs)
    if surface == "thread" and kind == "advisory":
        if "acted" in adopting or finding["lines_changed"] is True:
            return "acted"
        if finding["lines_changed"] is not False or "unreadable" in adopting or not whole:
            return "unreadable"
        return "unadopted"
    return "unreadable"


def _annotation(reported_later, lines_changed) -> str:
    """Still reported is `standing`; stopped is `acted` where that push changed its lines, else `dropped`."""
    if reported_later is True:
        return "standing"
    if reported_later is not False or not isinstance(lines_changed, bool):
        return "unreadable"
    return "acted" if lines_changed else "dropped"


def _ruled(run, fid: str, thread: str, overridden, runs: list) -> str:
    """The owner's latest ruling, from the raising Run on: `accepted` is `acted`; else `overridden` or `standing`. A
    Run unread, ruling twice on it, or naming another thread, is `unreadable`."""
    raised = [at for at, (name, _) in enumerate(runs) if name == run]
    if not raised:
        return "unreadable"
    latest = None
    for _, rulings in runs[raised[0]:]:
        if rulings is None:
            return "unreadable"
        said = [r["result"] for r in rulings if r["finding"] == fid]
        if len(said) > 1 or not set(said) <= {"accepted", "rejected"} or \
                any(r["thread"] != thread for r in rulings if r["finding"] == fid):
            return "unreadable"
        latest = said[0] if said else latest
    if latest == "accepted":
        return "acted"
    if not isinstance(overridden, bool):
        return "unreadable"
    return "overridden" if overridden else "standing"


def _elsewhere(at: int, kept: list, named: list, ids: list, adopted: list, known: bool):
    """Another Lens raised it on this content, same path, lines overlapping (decision 0185); an adoption or a person
    is not another Lens. None where it has no lines, or an unread Lens Run leaves a false unknown."""
    place = _lines(kept[at])
    if place is None:
        return None
    for other, f in enumerate(kept):
        there = _lines(f)
        if named[other] in (named[at], HUMAN) or f["content_id"] != kept[at]["content_id"] or ids[at] == adopted[other] \
                or ids[other] == adopted[at] or there is None:
            continue
        if there[0] == place[0] and place[1] <= there[2] and there[1] <= place[2]:
            return True
    return False if known else None


def _lines(finding: dict):
    where = finding.get("location") or {}
    start, end = where.get("start_line"), where.get("end_line")
    if not isinstance(start, int):     # a null line is no line
        return None
    return where["path"], start, end if isinstance(end, int) else start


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
        if finding["finding"] in [f["finding"] for f in findings[:at]]:
            problems.append("$.findings[%d].finding: a Finding is given twice" % at)
        if person and not finding["kind"] == finding["lens"] == finding["category"]:
            problems.append("$.findings[%d]: its kind, Lens and category disagree on whether it is a person's" % at)
        # A person is never scored on the public feed: no outcome but not_scored, unless it could not be read.
        if person and finding["outcome"] not in ("not_scored", "unreadable"):
            problems.append("$.findings[%d].outcome: a person's Finding is given a score" % at)
        if finding["content_id"] is None and finding["outcome"] != "unreadable":
            problems.append("$.findings[%d].content_id: a Finding of no content is given an outcome" % at)
        if finding["content_id"] is None and not person:
            problems.append("$.findings[%d].content_id: a Lens's Finding is given no content" % at)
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
