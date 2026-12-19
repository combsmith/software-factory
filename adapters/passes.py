"""The pass records before this one, and the pass's own run (#193's ruling 10 for PR 2; #196's PR 2; decisions 0043
and 0045).

A pass is a run of the poller's workflow file in the Factory's repo, from its default branch, started by one of the
events that start a pass: the schedule, a dispatch or the end of a run. Its record is the one artifact named `pass` it
lists, a zip of one file, `pass.json`, read through `adapters/artifacts.py` in bounds of its own: 1 MiB zipped, as
listed and as downloaded, the one download the transport bounds wider than 64 KiB (decision 0045's row of #196), and
8 MiB read out of the zip. The pass reads the last two passes' records alone, which is all the read gap,
`passes_since`, the not-run alert and the successor read.

One page of a hundred runs is read, whatever their status, newest first by when their latest attempt started (trial
P-94); the completed ones are walked, the pass's own run passed over, until two records are found. A pass that lists
none makes the records None, unless it is a first attempt whose conclusion says it
ran no step or was cancelled: it is no record and is passed over. One that failed or timed out ran steps, and is unread
until two later passes record; so is a re-run's attempt that lists none, or a record made before it started.
A first attempt past its retention ends the reading, since every run before it is older still. What cannot be
read makes the records None, never fewer: the pass then waits the whole read gap and knows no chain
(`controller/pass_.py`). Each record is handed
back as its JSON, oldest first; whether it is a `pass/1` is `controller/reads.previous_records`'s to say. With them
unread, `behind` reads the newest records behind, fewer at worst, for the Runs cache alone (issue 1491, part 2).

What started the pass is read from its own run, by its id, never from anything a dispatch carries (decision 0043): its
event, its actor by id and type, and its attempt.
"""
from __future__ import annotations

import json
import re
import time

from adapters import artifacts
from adapters.github import PASSED, Unanswered, request
from tools.jsonschema_lite import validate

NAME = "pass"                 # the artifact the pass job uploads
MEMBER = "pass.json"          # its one file
HELD = 8 * 1024 * 1024        # bytes the file may be, as the zip says and as read out of it
WANTED = 2                    # the records read: the last two passes'
# The runs read, newest first, to find them. Cancelled passes list no record, and they once filled a page of twenty, so
# a pass read none, waited the whole gap and read every Run afresh, past its step's limit (issue 1491).
PAGE = 100
FOUND_PAGE = 20               # the runs a Run reads to find the pass that dispatched it, as before
WRITTEN = "written"           # the artifact the pass job's last step uploads
WRITTEN_MEMBER = "written.json"
WINDOW_PAGE, WINDOW_PAGES = 100, 10  # the runs read for reconciliation's window, newest first; more is read short
READS = 50                    # the records one pass reads of them, inside its step's limit; the next reads on
WAIT = 5                      # seconds before the one second look at passes that did not succeed and list none (decision 0190)
EVENTS = {"schedule", "workflow_dispatch", "workflow_run"}
# The conclusions that say a pass ran no step or was cancelled: one that lists no record is passed over (issue 1368).
# Any other, "failure", "timed_out", "neutral", "" or one GitHub adds later, may hide a pass that told a yes before it
# stopped, and its missing record is unread (the Solution Architect, 2026-12-02).
PASSED_OVER = frozenset({"cancelled", "startup_failure", "skipped", "stale", "action_required"})
RUN_ID = re.compile(r"[1-9][0-9]{0,18}")
STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")   # GitHub's form, ordered as text


def _id(value) -> bool:
    return type(value) is int and value >= 1


def _repo(value):
    """The full name a run's repository object gives, or None for anything that is not one."""
    return value.get("full_name") if isinstance(value, dict) else None


def _is_run_of(row, repo: str, branch: str, poller: str) -> bool:
    """Whether a listed run is one of this repo's poller from its default branch, by an event that starts a pass."""
    path, _, ref = str(row.get("path", "")).partition("@")
    return (path == ".github/workflows/%s" % poller and ref in ("", "refs/heads/" + branch)
            and isinstance(row.get("event"), str) and row.get("event") in EVENTS and row.get("head_branch") == branch
            and _repo(row.get("repository")) == repo and _repo(row.get("head_repository")) == repo)


def _is_pass(row, repo: str, branch: str, poller: str, own: int) -> bool:
    """Whether a listed run is a completed pass of this repo's poller from its default branch, other than this one."""
    return _is_run_of(row, repo, branch, poller) and row.get("status") == "completed" and row.get("id") != own


def _timed(row) -> bool:
    return (all(isinstance(row.get(k), str) and STAMP.fullmatch(row[k]) for k in ("run_started_at", "created_at"))
            and isinstance(row.get("status"), str) and _id(row.get("run_attempt")))


def _newest_first(rows: list, repo: str, branch: str, poller: str) -> list:
    """A re-run keeps its place by creation in GitHub's list (trial P-94); nothing bounds what moves `updated_at`."""
    ours = [row for row in rows if _is_run_of(row, repo, branch, poller)]
    return sorted(ours, key=lambda row: (row["run_started_at"], row["id"]), reverse=True)


def _expired(seen: list) -> bool:
    """Whether the artifact list read, whole, lists the record past its retention."""
    listed = seen[-1]["body"].get("artifacts") if seen and isinstance(seen[-1].get("body"), dict) else None
    return isinstance(listed, list) and any(isinstance(a, dict) and a.get("expired") is True for a in listed)


def records(transport, repo: str, branch: str, poller: str, own: int):
    """The last two passes' records before the pass whose run GitHub numbers `own`, oldest first, as their JSON; None
    if they cannot be read, or a pass that lists none within its retention does not say it ran no step or was
    cancelled. A re-run gets the passes before it, never its first attempt's record; the Controller reads them as
    unread."""
    try:
        answer = transport.send(request(
            "GET", "/repos/%s/actions/workflows/%s/runs?branch=%s&per_page=%d"
            % (repo, poller, branch, PAGE), headers={"Cache-Control": "no-cache"}))
    except Unanswered:
        return None
    body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else {}
    listed, total = body.get("workflow_runs"), body.get("total_count")
    if not isinstance(listed, list) or type(total) is not int or total < len(listed) or len(listed) < min(total, PAGE):
        return None
    if len(listed) > PAGE:      # past the page asked for: a run beyond it may sort first
        return None
    for row in listed:
        if not isinstance(row, dict) or not _id(row.get("id")):
            return None
        if _is_run_of(row, repo, branch, poller) and not _timed(row):
            return None
    ours = _newest_first(listed, repo, branch, poller)
    me = next((row for row in ours if row["id"] == own), None)
    if me is None:
        return None
    if len({row["id"] for row in ours}) != len(ours):
        return None
    for row in ours:
        # A re-run or an older pass unfinished may yet record.
        if row["id"] != own and row["status"] != "completed" and not (
                row["run_attempt"] == 1 == me["run_attempt"] and row["created_at"] > me["created_at"]):
            return None
    found = []
    for row in ours:
        if not _is_pass(row, repo, branch, poller, own):
            continue
        seen = []
        try:
            held, whole = artifacts.read(transport, repo, row["id"], seen.append, name=NAME, member=MEMBER,
                                         zipped_most=PASSED, held_most=HELD)
        except Unanswered:
            return None
        if not whole:
            return None
        if held is None:
            # A re-run's attempt that lists none, past its retention or not, may hide a first that recorded and wrote.
            if row["run_attempt"] > 1:
                return None
            if _expired(seen):      # past its retention: every run before it is older still
                break
            # A pass that succeeded uploaded its record before it wrote: one it does not list is unread, never skipped
            # (issue 1368). So is one whose conclusion is not in PASSED_OVER, failed or timed out among them. One
            # cancelled, or that ran no step, and lists none is passed over.
            said = row.get("conclusion")
            if not isinstance(said, str) or said not in PASSED_OVER:
                return None
            continue
        try:
            record = json.loads(held.decode("utf-8"))
        except (ValueError, RecursionError):
            return None
        # The artifact is read by run, not attempt: a record made before its run's latest attempt started is an
        # earlier attempt's, never the newest.
        made = record.get("now") if isinstance(record, dict) else None
        if not isinstance(made, str) or made < row["run_started_at"]:
            return None
        found.append(record)
        if len(found) == WANTED:
            break
    else:
        if len(found) < WANTED and total > len(listed):
            return None
    return list(reversed(found))


def behind(transport, repo: str, branch: str, poller: str, own: int) -> list:
    """The newest records behind passes that list none, oldest first, two at most, as their JSON, for the Runs cache
    alone when `records` cannot be read (issue 1491, part 2). The same page and order are read, with no deferral; any
    pass that lists no record is passed over. What cannot be read ends the reading and keeps what was found before it,
    so the answer is a list, empty at worst."""
    try:
        answer = transport.send(request(
            "GET", "/repos/%s/actions/workflows/%s/runs?branch=%s&per_page=%d"
            % (repo, poller, branch, PAGE), headers={"Cache-Control": "no-cache"}))
    except Unanswered:
        return []
    body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else {}
    listed = body.get("workflow_runs")
    found, rows = [], []
    for row in listed[:PAGE] if isinstance(listed, list) else []:     # the page asked for, whatever came (Astra)
        if not isinstance(row, dict) or not _id(row.get("id")):
            break
        if _is_run_of(row, repo, branch, poller) and not _timed(row):
            break
        rows.append(row)
    for row in _newest_first(rows, repo, branch, poller):
        if not _is_pass(row, repo, branch, poller, own):
            continue
        seen = []
        try:
            held, whole = artifacts.read(transport, repo, row["id"], seen.append, name=NAME, member=MEMBER, held_most=HELD,
                                         zipped_most=PASSED)
        except Unanswered:
            break
        if not whole or (held is None and _expired(seen)):
            break
        if held is None:
            continue
        try:
            found.append(json.loads(held.decode("utf-8")))
        except (ValueError, RecursionError):
            break
        if len(found) == WANTED:
            break
    return list(reversed(found))


def _recorded(transport, repo: str, row: dict) -> tuple:
    """One look at what a pass recorded of its writes: `(its written/1 or None, whether the look read it, whether the
    record is past its retention)`. One that succeeded and lists none, a list or a record that cannot be read, and a
    record that is not `written/1`, are not read. The list is asked uncached, so a second look is not the first's answer."""
    told, held = [], None
    try:
        held, whole = artifacts.read(transport, repo, row["id"], name=WRITTEN, member=WRITTEN_MEMBER,
                                     held_most=artifacts.APPLIED_MOST, required=row.get("conclusion") == "success",
                                     expired=told, fresh=True)
        done = json.loads(held.decode("utf-8")) if held is not None else None
    except (Unanswered, ValueError, RecursionError):
        whole, done = False, None
    if not whole or (held is not None and validate(done, artifacts.SCHEMAS["written"], schemas=artifacts.SCHEMAS)):
        return None, False, False
    return done, True, bool(told)


def written(transport, repo: str, branch: str, poller: str, own: int, since: str, known, most: int = READS,
            sleep=time.sleep) -> dict:
    """What each completed pass since `since` recorded of its writes and has not been read: `{"written": [written/1],
    "read": [{"id", "attempt"}], "at": {pass: when it was made}, "whole": bool}`, for reconciliation (decisions 0061, 0112).
    An attempt is read once: `known` holds the `(id, attempt)` a record before this one read. One that succeeded and lists
    no record, one whose record cannot be read or is not `written/1`, and any past the `most` a pass reads, are not read, so
    a later pass reads them, and what this one read is not whole. One whose conclusion says it did not succeed and that lists
    none is looked at once more, after one wait for them all: a completed run uploads nothing more, so one that lists none
    again recorded nothing, and is read (decision 0190). A write it made is then matched to no record, which is
    reconciliation's to alarm on. The list is held as the records port holds its own: each run once, one count."""
    out, page, rows, counts = {"written": [], "read": [], "at": {}, "whole": True}, 1, [], set()
    while True:
        try:
            answer = transport.send(request(
                "GET", "/repos/%s/actions/workflows/%s/runs?branch=%s&status=completed&created=%%3E%%3D%s&per_page=%d&page=%d"
                % (repo, poller, branch, since, WINDOW_PAGE, page), headers={"Cache-Control": "no-cache"}))
        except Unanswered:
            break
        body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else {}
        listed, total = body.get("workflow_runs"), body.get("total_count")
        if not isinstance(listed, list) or type(total) is not int or total < 0:
            break
        rows, counts = rows + listed, counts | {total}
        if len(rows) >= total or not listed or page == WINDOW_PAGES:
            break
        page += 1
    # Short of the count it gave, or with none, for whatever reason it stopped.
    ids = [row.get("id") if isinstance(row, dict) else None for row in rows]
    if len(counts) != 1 or len(rows) != next(iter(counts)) or len(set(map(str, ids))) != len(ids):
        out["whole"] = False
    tried, done_ids, again = 0, set(), []

    def read(row, attempt, made, done):
        out["read"].append({"id": row["id"], "attempt": attempt})
        if done is not None:
            out["written"].append(done)
            out["at"][done["pass"]] = made
    for row in rows:
        if not isinstance(row, dict) or not _id(row.get("id")):
            out["whole"] = False
            continue
        if row["id"] in done_ids or not _is_pass(row, repo, branch, poller, own):
            continue
        made = row.get("created_at")
        if not isinstance(made, str) or made < since:     # the list's own filter is GitHub's: this holds it
            out["whole"] = out["whole"] and isinstance(made, str)
            continue
        done_ids.add(row["id"])
        attempt = row.get("run_attempt")
        if not _id(attempt):
            out["whole"] = False
            continue
        if (row["id"], attempt) in known:
            continue
        if tried == most:
            out["whole"] = False
            break
        tried += 1
        done, whole, gone = _recorded(transport, repo, row)
        if not whole:
            out["whole"] = False
        elif done is None and not gone:
            if isinstance(row.get("conclusion"), str):  # with none, it does not say it did not succeed: a later pass asks
                again.append((row, attempt, made))
        else:
            read(row, attempt, made, done)
    # The second look, at each that listed none and may only be lagging in GitHub's list: at most as many looks again as
    # the first.
    if again:
        sleep(WAIT)
    for row, attempt, made in again:
        done, whole, _ = _recorded(transport, repo, row)
        if not whole:
            out["whole"] = False
            continue
        read(row, attempt, made, done)
    return out


PASS_ID = re.compile(r"p_[0-9A-Z]{6,26}")


def find(transport, repo: str, branch: str, poller: str, pass_id: str):
    """The pass record named `pass_id`, as its JSON, from the poller's runs newest first, one page, whatever their
    status, since a Run may start before the pass that dispatched it ends; None if it is not among them. What cannot
    be read, the list or a pass's artifact, raises `Unanswered`: a read that failed is the environment's, never a Run
    that no Decision admitted. A Run is started from the record it names, and from nothing else (design section 3.5)."""
    if not isinstance(pass_id, str) or not PASS_ID.fullmatch(pass_id):
        return None
    answer = transport.send(request(
        "GET", "/repos/%s/actions/workflows/%s/runs?branch=%s&per_page=%d" % (repo, poller, branch, FOUND_PAGE),
        headers={"Cache-Control": "no-cache"}))
    body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else {}
    listed = body.get("workflow_runs")
    if not isinstance(listed, list):
        raise Unanswered("the poller's runs cannot be read")
    for row in listed:
        if not isinstance(row, dict) or not _id(row.get("id")) or not _is_run_of(row, repo, branch, poller):
            continue
        held, whole = artifacts.read(transport, repo, row["id"], name=NAME, member=MEMBER, zipped_most=PASSED,
                                     held_most=HELD)
        if not whole:
            raise Unanswered("a pass's record cannot be read")
        try:
            record = json.loads(held.decode("utf-8")) if held is not None else None
        except (ValueError, RecursionError):
            raise Unanswered("a pass's record is not JSON") from None
        if isinstance(record, dict) and record.get("pass") == pass_id:
            return record
    return None


def started(transport, repo: str, run_id):
    """The pass's own run, as `controller/pass_.started_by` reads it: `{"event", "actor": {"id", "type"} or None,
    "attempt"}`; None if it cannot be read, which `started_by` reads as a dispatch."""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        return None
    try:
        answer = transport.send(request("GET", "/repos/%s/actions/runs/%s" % (repo, run_id)))
    except Unanswered:
        return None
    body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else {}
    actor = body.get("actor")
    if body.get("id") != int(run_id) or _repo(body.get("repository")) != repo \
            or not isinstance(body.get("event"), str) or not _id(body.get("run_attempt")):
        return None
    who = None
    if isinstance(actor, dict) and _id(actor.get("id")) and actor.get("type") in ("User", "Bot"):
        who = {"id": actor["id"], "type": actor["type"]}
    return {"event": body["event"], "actor": who, "attempt": body["run_attempt"]}
