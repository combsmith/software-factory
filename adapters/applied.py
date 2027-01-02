"""What each Lens recorded on a pull request: the Findings in every completed Run's `applied/1` of a model Lens, read
by the Run's GitHub id, and held against the threads read (design section 3.3, decisions 0038 and 0069, issue 338).

`recorded` reads them. A Run counts when the records port names it, by its run-name, completed, a model Lens's, on an
open pull request of the home repo; its `applied/1` is read through `adapters/artifacts.py`, whatever its conclusion,
since a write may have landed before a later one failed. A Finding it posted on a thread is kept by that thread's id,
its surface key. The list of a pull request's Findings is whole only when the run list was read whole, each counted
Run is named by one GitHub run, and each `applied/1` was read whole and holds no Finding of another Lens than its
Run's. An `applied/1` past the artifact retention is read as recording nothing, whole, as an expired outcome is
(decision 0049): the accepted miss decision 0069 names; its Run is named expired, so that its Lens's review is asked for
again (decision 0096). A Run that succeeded uploaded one whatever it wrote, so one it lists none of was
deleted, and is not whole; a Run that did not succeed may have uploaded none. What else cannot be read is not whole,
never none.

`held` holds the threads read to them, by two rules.

- Every thread a Lens recorded must be in the read, and still opened by that Lens, told by its account
  (`adapters/timeline.Accounts`, decision 0067). GitHub keeps a thread's id when its first comment is deleted, and
  reads its reply as its first comment (trials/P-49.json), so a deletion shows as an opener that is now someone
  else, and a thread that is gone as a missing one. Either leaves the threads read not whole, and the Kernel defers.
  The Lens's own reply read as the opener is still the Lens's: the thread gates, though its Finding's text is lost.
- A Lens's thread takes its category and severity from that Lens's one Finding on it, not its text. One
  matching none or two, or naming a category the authority table does not give that Lens has neither, and the
  Kernel defers on a required Lens's open thread, or one the queue App resolved (`kernel/derive.py`'s
  `unreadable_thread`).

- A Lens's thread takes its ruling from that Lens's own record too (issue 389): the result, accepted or rejected, of
  its latest Run that ruled on the thread's Finding, by when the Run started: a ruling on another Finding is none of
  the thread's. None where no Run of the Lens ruled on it, where
  that latest Run ruled on it twice, where a start cannot be read, where the Lens is not the owner of the thread's
  category, as the category itself says, or where the category is security, which `apply` never takes as accepted. The queue App's resolution closes the thread on an accepted ruling alone.

A thread no Lens recorded, a person's or an outside reviewer's, is left as `adapters/threads.py` read it.

A later review supersedes a Lens's earlier records for the first rule (issue 347): a Lens Run that reviewed the change,
its Intent `review-change` and its conclusion success, whose `applied/1` was read whole, on the pull request's current
content, supersedes every Run of that Lens that started before it. A Run that failed or was cancelled reviewed
nothing, an adjudication re-reads Findings without reviewing the change, and a review whose record is past retention
cannot be read, so none of them supersedes. Its head is
the current head, at or after any earlier Run's, and no other order of heads can be read, so a Run on any other
content supersedes nothing. A thread every Run that recorded it is superseded need not be in the read: a fresh review
releases a pull request held by a thread that is gone, and raises the problem again on a thread of its own if it
stands. A thread the superseding Run also records is still held to its opener; the join is unchanged.
"""
from __future__ import annotations

import datetime
import re
import time

from adapters import artifacts
from adapters.github import Unanswered
from kernel import terms

# A Run's start, as the records port reads it.
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
READS = 50                      # the records one pass reads of them, inside its step's limit; the next reads on
WAIT = 5                        # seconds before the one second look at Runs that did not succeed and list none (issue 709)
APPROVING = "issue-approval"    # the Intent of the approving act, whose record alone vouches for an approval
# The queue App's acts, each by its Intent.
QUEUE = {"enqueue": terms.ENQUEUE_MERGE, "dequeue": terms.DEQUEUE_MERGE, "resolve_thread": terms.RESOLVE_THREAD}
REVIEW = "review-change"       # the Intent that reviews the change, and so may supersede an earlier review


def _finding(found: dict):
    """`(lens, key, category, severity)` of a Finding posted on a thread, or None for one on any other surface."""
    surface = found["surface"]
    if surface["type"] != "thread":
        return None
    return found["source"]["lens"], surface["key"], found["category"], found["severity"]


def recorded(transport, repo: str, runs, numbers: list, lenses: set, authority: dict) -> dict:
    """`{number: (threads, whole, read)}` for each open pull request numbered: `threads` maps each thread a Lens
    recorded to `{lens, category, severity, runs, ruling, ruled_at}`, the category and severity null unless one Finding of that
    Lens alone names it and the authority table gives the Lens that category, `lens` null when two Lenses recorded it,
    `runs` the Runs that recorded it, `ruling` the Lens's latest and `ruled_at` its Run's start; `read` is each Lens Run
    whose `applied/1` was read whole, `{lens, run, content_id, started_at, reviewed}`, `reviewed` whether it is a
    review that succeeded, which `held` reads for a later review, and `expired` true on one whose record is past the
    artifact retention, which the snapshot names so that its Lens's review is asked for again (issue 346). `runs` is the records port's list, `lenses` the model Lenses' names, `authority`
    `config/authority.json`."""
    whole = isinstance(runs, dict) and runs.get("complete") is True
    ids = runs.get("github_ids") if whole else None
    out = {n: ({}, whole and isinstance(ids, dict), []) for n in numbers}
    if not out or not whole or not isinstance(ids, dict):
        return out
    found = {n: {} for n in numbers}
    ruled = {n: {} for n in numbers}
    read = {n: [] for n in numbers}
    for record in runs["runs"]:
        item = record["item"]
        if record["status"] != "completed" or record["role"] not in lenses or item["type"] != "pull_request" \
                or item["repo"] != repo or item["number"] not in out:
            continue
        number, named = item["number"], ids.get(record["run"])
        if not (isinstance(named, list) and len(named) == 1):
            out[number] = ({}, False, [])
            continue
        try:
            # A Run that succeeded uploaded its record whatever it wrote: one it no longer lists was deleted.
            done, read_whole = artifacts.applied(transport, repo, named[0], record["run"],
                                                 required=record["conclusion"] == "success")
        except Unanswered:
            done, read_whole = None, False
        if not read_whole:
            out[number] = ({}, False, [])
            continue
        if done is artifacts.EXPIRED:
            # Past its retention: its Run recorded what can no longer be read, so it reviewed nothing that can be
            # held, and its Lens's review is asked for again (issue 346).
            read[number].append({"lens": record["role"], "run": record["run"], "content_id": record.get("content_id"),
                                 "started_at": record.get("started_at"), "reviewed": False, "expired": True})
            continue
        for posted in (done or {}).get("findings", ()):
            if posted["source"]["lens"] != record["role"]:
                # A Run that records another Lens's Finding, on any surface, contradicts itself: none of it is read.
                out[number] = ({}, False, [])
                break
            held = _finding(posted)
            if held is not None:
                found[number].setdefault(held[1], []).append(held + (record["run"], posted["id"]))
        # A record of an earlier Release holds no rulings: it ruled on nothing, so it closes nothing.
        for ruling in (done or {}).get("rulings", ()):
            ruled[number].setdefault(ruling["thread"], []).append(
                (record["role"], record["run"], record.get("started_at"), ruling["result"], ruling["finding"]))
        read[number].append({"lens": record["role"], "run": record["run"], "content_id": record.get("content_id"),
                             "started_at": record.get("started_at"),
                             "reviewed": record.get("intent") == REVIEW and record.get("conclusion") == "success"})
    owners = authority.get("categories", {}) if isinstance(authority, dict) else {}
    for number, by_key in found.items():
        if not out[number][1]:
            continue
        threads = {}
        for key, held in by_key.items():
            named = {h[0] for h in held}
            lens = named.pop() if len(named) == 1 else None
            category, severity = (held[0][2], held[0][3]) if len(held) == 1 else (None, None)
            if category is not None and (owners.get(category) or {}).get("owner") != lens:
                category, severity = None, None
            # A security Finding is never accepted before the author's proposal can be read, so none of its threads has a
            # ruling the queue App could close it on (decision 0086).
            ruling, ruled_at = _ruling([r for r in ruled[number].get(key, []) if r[4] in {h[5] for h in held}], lens) \
                if category not in (None, "security") else (None, None)
            threads[key] = {"lens": lens, "category": category, "severity": severity,
                            "runs": sorted({h[4] for h in held}), "ruling": ruling, "ruled_at": ruled_at}
        out[number] = (threads, True, read[number])
    return out


def _start(when):
    """A Run's start as the records port reads it, or None where it is no moment."""
    if not isinstance(when, str) or not TIME.fullmatch(when):
        return None
    try:
        datetime.datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None
    return when


def _ruling(rulings: list, lens):
    """`(result, started_at)` of `lens`'s latest Run that ruled on a thread's Finding, of `rulings`, `(lens, run,
    started_at, result, finding)`, each on its Finding; `(None, None)` where it made none, where its latest Run ruled
    twice, or where any of its starts cannot be read."""
    mine = [r for r in rulings if r[0] == lens]
    if not mine or any(_start(r[2]) is None for r in mine):
        return None, None
    latest = max(r[2] for r in mine)
    last = [r for r in mine if r[2] == latest]
    return (last[0][3], latest) if len(last) == 1 else (None, None)


def superseded(read: list, content_id) -> set:
    """The Runs a later review of their own Lens supersedes: each that started before a review of that Lens that
    succeeded, read whole, on the pull request's current content `content_id`. A start that cannot be read, or no
    current content, supersedes nothing."""
    def start(r):
        return _start(r.get("started_at"))
    if not isinstance(content_id, str) or not content_id:
        return set()
    fresh = [r for r in read if r.get("reviewed") is True and r.get("content_id") == content_id
             and start(r) is not None]
    return {r["run"] for r in read if start(r) is not None
            and any(f["lens"] == r["lens"] and f["run"] != r["run"] and start(f) > start(r) for f in fresh)}


def held(found: list, whole: bool, recorded_: tuple, content_id=None) -> tuple:
    """`(threads, whole)`: the threads read with each Lens thread's category and severity joined from its Finding, and
    whole only when the read was and every recorded thread is in it, opened by the Lens that recorded it, but for one
    every Run that recorded it is superseded by a later review of its Lens on `content_id`, the current content."""
    threads, recorded_whole = recorded_[0], recorded_[1]
    later = superseded(recorded_[2] if len(recorded_) > 2 else [], content_id)
    past = {key for key, finding in threads.items()
            if finding.get("runs") and all(run in later for run in finding["runs"])}
    whole = whole and recorded_whole
    by_id = {th["id"]: th for th in found}
    for key, finding in threads.items():
        if key in past:
            continue
        th = by_id.get(key)
        if th is None or th["opened_by"] != {"kind": "lens", "name": finding["lens"], "can_write": False}:
            whole = False
    joined = []
    for th in found:
        finding = threads.get(th["id"])
        if th["opened_by"]["kind"] == "lens" and finding is not None and finding["lens"] == th["opened_by"]["name"]:
            th = dict(th, category=finding["category"], severity=finding["severity"], ruling=finding.get("ruling"),
                      ruled_at=finding.get("ruled_at"))
        joined.append(th)
    return joined, whole


OPENS = "open-pull-request"       # the Intent whose Run opens a pull request for an issue
OPENED = "open_pull_request"      # the Effect that records the pull request it opened
PUSHED = "push_commits"           # the Effect that records the commit it pushed, keyed by that commit's sha
BRANCH = re.compile(terms.WORK_BRANCH)    # the work branch a push names, which it landed on
LANDED = ("applied", "already_applied")   # an Effect's states that say its write is on GitHub
SHA = re.compile(r"[0-9a-f]{40}")


def effects(transport, repo: str, runs, since: str, known, most: int = READS, sleep=time.sleep) -> dict:
    """What each completed Run the records port lists recorded since `since` and has not been read: `{"applied":
    [applied/1], "read": [each Run], "at": {Run: when it started}, "items": {Run: item}, "whole": bool}`, for reconciliation (decisions 0061,
    0112). A Run is read once: `known` is those a record before read. One past its retention recorded nothing
    that can be read, and is read. One whose record cannot be read, and any past the `most` a pass reads, are not, so a later
    pass reads them, and what this one read is not whole. One that did not succeed and lists none is looked at once more,
    after one wait for them all, each look uncached: a completed run uploads nothing more, so one that lists none again
    recorded nothing, and is read, as a pass is (decisions 0190 and 0210); a write it made is then matched to no record,
    which is reconciliation's to alarm on. A record any job could upload could cover a stolen credential's write, so only a
    Run the list names is read, and only the approving act's record vouches for an approval."""
    listed = isinstance(runs, dict) and runs.get("complete") is True and isinstance(runs.get("github_ids"), dict) \
        and isinstance(runs.get("runs"), list)
    out, tried, again = {"applied": [], "read": [], "at": {}, "items": {}, "whole": listed}, 0, []

    def read(record, kept):
        out["read"].append(record["run"])
        if isinstance(kept, dict):
            if record.get("intent") != APPROVING:
                kept = dict(kept, effects=[e for e in kept["effects"] if e["type"] != "approve"])
            # Nor any Run but a queue act's own for that act (issue 381).
            mine = record.get("intent")
            kept = dict(kept, effects=[e for e in kept["effects"] if QUEUE.get(e["type"], mine) == mine])
            out["applied"].append(kept)
            out["at"][record["run"]] = record["started_at"]
            out["items"][record["run"]] = record["item"]
    for record in runs["runs"] if listed else []:
        if record["status"] != "completed" or record["started_at"] < since or record["run"] in known:
            continue
        github, succeeded = runs["github_ids"].get(record["run"]), record.get("conclusion") == "success"
        if type(github) is not list or len(github) != 1:
            out["whole"] = False
            continue
        if tried == most:
            out["whole"] = False
            break
        tried += 1
        try:
            kept, whole = artifacts.applied(transport, repo, github[0], record["run"], required=succeeded, fresh=True)
        except Unanswered:
            kept, whole = None, False
        if not whole:
            out["whole"] = False
        elif kept is None:
            if isinstance(record.get("conclusion"), str):  # with none, it does not say it did not succeed: a later pass asks
                again.append((record, github[0]))
        else:
            read(record, kept)
    # The second look, at each that listed none and may only be lagging in GitHub's list: at most as many looks again as
    # the first. One that succeeded and lists none was deleted, and is not whole above, so none of these succeeded.
    if again:
        sleep(WAIT)
    for record, github_id in again:
        try:
            kept, whole = artifacts.applied(transport, repo, github_id, record["run"], fresh=True)
        except Unanswered:
            kept, whole = None, False
        if not whole:
            out["whole"] = False
            continue
        read(record, kept)
    return out


def opened(transport, repo: str, runs, role) -> dict:
    """What the opening Runs recorded of the pull requests they opened (issue 342): `{"named": {number: [(run,
    issue)]}, "unreadable": {issue}, "whole"}`. A Run counts when the records port names it of `role`, the Role that
    opens pull requests, its Intent `open-pull-request` and its item an issue of `repo`; one not yet completed is
    unreadable, since it may have opened a pull request it has not recorded yet. Its `applied/1`
    names the pull request it opened in a landed `open_pull_request` Effect, keyed by its number. An issue whose
    opening Run cannot be read, is named by more than one GitHub run, or names more than one pull request, or a number
    that is none, is unreadable; the list is whole only when the run list was read whole and lists no Run before its
    name (decision 0036). A Run that did not succeed and uploaded no record names none, as a Lens's does; a pull
    request no Run names is not whole (decision 0097). With no Role named, nothing is read: no Role opens one yet."""
    listed_whole = isinstance(runs, dict) and runs.get("complete") is True
    github_ids = runs.get("github_ids") if listed_whole else None
    out = {"named": {}, "unreadable": set(), "whole": listed_whole and isinstance(github_ids, dict)}
    if role is None or not out["whole"]:
        return out
    # A Run listed before its name may be an opening Run, and cannot be told from one (decision 0036): while one is, no
    # binding by an opening Run is read whole.
    if runs.get("unidentified") != []:
        out["whole"] = False
        return out
    for record in runs["runs"]:
        item = record["item"]
        if record["role"] != role or record.get("intent") != OPENS or item["type"] != "issue" or item["repo"] != repo:
            continue
        # One still running may have opened a pull request whose record it has not yet uploaded.
        if record["status"] != "completed":
            out["unreadable"].add(item["number"])
            continue
        github = github_ids.get(record["run"])
        if not isinstance(github, list) or len(github) != 1:
            out["unreadable"].add(item["number"])
            continue
        try:
            kept, kept_whole = artifacts.applied(transport, repo, github[0], record["run"],
                                                 required=record.get("conclusion") == "success")
        except Unanswered:
            kept, kept_whole = None, False
        # Past its retention, its record is read as recording nothing, as a Lens's is (decision 0097).
        if kept is artifacts.EXPIRED:
            continue
        if not kept_whole:
            out["unreadable"].add(item["number"])
            continue
        keys = [e["key"] for e in (kept or {}).get("effects", ())
                if e["type"] == OPENED and e["state"] in ("applied", "already_applied")]
        # A key longer than a pull request number can be would stop int() and the pass (issue 2165).
        if len(keys) > 1 or any(not isinstance(k, str) or not k.isdigit() or k.startswith("0") or len(k) > 19
                                for k in keys):
            out["unreadable"].add(item["number"])
            continue
        for key in keys:
            out["named"].setdefault(int(key), []).append((record["run"], item["number"]))
    return out



def landed(transport, repo: str, runs, role, number: int, branch: str) -> tuple:
    """`(shas, whole)`: the commits the opening Runs of issue `number` of `repo` recorded as pushed to `branch`, each the
    key of a landed `push_commits` Effect in a Run's `applied/1`, the pushed commit's whole sha, beside the work branch
    it names (design section 3.6, the head match; decision 1208): a push to another branch vouches for none of this one.
    A Run counts as `opened` counts one: the records port names it of `role`, its Intent `open-pull-request`, its item
    this issue; but not one that recorded opening its pull request, whose push is on that pull request's branch. Whole
    only where the run list was read whole and lists no Run before its name, none of these Runs is still in flight, each
    is named by one GitHub run, and each record was read whole and keys every push it reads by a whole sha and names a
    work branch; anything else is not whole, never none. A record past its retention records no push, read whole: a
    commit it pushed is told as none the Factory pushed, and the Kernel holds the issue for a person. With no Role
    named, nothing is read, and nothing is whole. `apply`, asking again, leaves its own Run out of `runs` (I-38)."""
    read_whole = isinstance(runs, dict) and runs.get("complete") is True and isinstance(runs.get("github_ids"), dict) \
        and isinstance(runs.get("runs"), list)
    if role is None or not read_whole or runs.get("unidentified") != []:
        return set(), False
    shas = set()
    mine = [r for r in runs["runs"] if (r["role"], r.get("intent"), r["item"]["type"], r["item"]["repo"],
                                        r["item"]["number"]) == (role, OPENS, "issue", repo, number)]
    for record in mine:
        # One still running may have pushed a commit it has not yet recorded.
        github, succeeded = runs["github_ids"].get(record["run"]), record.get("conclusion") == "success"
        if record["status"] != "completed" or not isinstance(github, list) or len(github) != 1:
            return set(), False
        try:
            kept, whole = artifacts.applied(transport, repo, github[0], record["run"], required=succeeded)
        except Unanswered:
            return set(), False
        if kept is artifacts.EXPIRED:   # past its retention: no push it made can be read
            continue
        if not whole:
            return set(), False
        done = (kept or {}).get("effects", ())
        # A Run that opened its pull request pushed to that pull request's branch, which is never the next one.
        if any(e["type"] == OPENED and e["state"] in LANDED for e in done):
            continue
        for effect in done:
            if effect["type"] == PUSHED and effect["state"] in LANDED:
                if not (isinstance(effect["key"], str) and SHA.fullmatch(effect["key"])) \
                        or not (isinstance(effect.get("branch"), str) and BRANCH.fullmatch(effect["branch"])):
                    return set(), False
                if effect["branch"] == branch:
                    shas.add(effect["key"])
    return shas, True


def pushed(transport, repo: str, runs, role, number: int, branch: str) -> tuple:
    """`(shas, whole)`: the commits issue `number`'s opening and implementing Runs of `role` recorded as pushed to
    `branch`, the draft's (decision 2646); the opener's count. Whole as `landed` reads it; a record past retention
    records none."""
    whole = role is not None and isinstance(runs, dict) and runs.get("complete") is True \
        and isinstance(runs.get("github_ids"), dict) and isinstance(runs.get("runs"), list) \
        and runs.get("unidentified") == []
    if not whole:
        return set(), False
    shas = set()
    rounds = [r for r in runs["runs"] if r["role"] == role and r.get("intent") in (OPENS, terms.IMPLEMENT)
              and (r["item"]["type"], r["item"]["repo"], r["item"]["number"]) == ("issue", repo, number)]
    for record in rounds:
        ids = runs["github_ids"].get(record["run"])
        if record["status"] != "completed" or type(ids) is not list or len(ids) != 1:
            return set(), False
        try:
            kept, read = artifacts.applied(transport, repo, ids[0], record["run"],
                                           required="success" == record.get("conclusion"))
        except Unanswered:
            return set(), False
        if not read:
            return set(), False
        done = [] if kept is artifacts.EXPIRED else [e for e in (kept or {}).get("effects", ())
                                                     if e["type"] == PUSHED and e["state"] in LANDED]
        if not all(isinstance(e["key"], str) and SHA.fullmatch(e["key"]) and isinstance(e.get("branch"), str)
                   and BRANCH.fullmatch(e["branch"]) for e in done):
            return set(), False
        shas |= {e["key"] for e in done if e["branch"] == branch}
    return shas, True
