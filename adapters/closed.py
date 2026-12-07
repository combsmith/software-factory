"""What the outcome job reads of a pull request that merged or closed, for `controller/outcomes.at_close` (design
section 8.7, issue 1676). None of it is in `facts/1`, so none reaches the Kernel; a read not whole is None, never fewer.

- `places`: each thread's `isOutdated`, `path` and `line`. Outdated means a later push changed its line; `line` is the
  head's, null once outdated (trials/P-88.json, P-88.existing.json). `startLine` reads as `line` on one line (P-88);
  a thread whose `startLine` differs has no location, since P-88 read no thread of several lines.
- `recorded`: each Lens Run's `applied/1`, by its start; None where unread or past retention.
- `override`: the first pass after the merge reconciles it against the last before (`controller/reconcile.py`) and
  names an Override `merged_by_override`. Not an Override needs both records read, that last pass to have read the
  item, and the first's reconciliation whole.
"""
from __future__ import annotations

import datetime
import json
import re
import urllib.parse

from adapters import artifacts, passes
from adapters.github import PASSED, Unanswered, request
from tools.jsonschema_lite import validate

PAGE, PAGES = 100, 10        # threads on one page, and the pages read; more is not whole
SPAN = 3600                  # seconds of passes listed on each side of a merge; a pass further off is not looked for
RECORDS = 6                  # the pass records read for one merge; more is not whole
NOT_SUCCEEDED = ("failure", "cancelled", "timed_out")     # a Run that may have uploaded no record
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
QUERY = """query OutcomeThreads($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: %d, after: $after) {
        totalCount
        pageInfo { hasNextPage endCursor }
        nodes { id isOutdated path line startLine diffSide }
      }
    }
  }
}""" % PAGE


def _place(node) -> tuple:
    """`(id, {outdated, path, line, start, side})` of one thread, or None where a part cannot be read."""
    if not isinstance(node, dict) or not all(k in node for k in ("line", "startLine", "diffSide")):
        return None
    ident, outdated, path, line = node.get("id"), node.get("isOutdated"), node.get("path"), node.get("line")
    start = node["startLine"]
    if not isinstance(ident, str) or not ident or type(outdated) is not bool or not isinstance(path, str) or not path \
            or not all(at is None or (type(at) is int and at >= 1) for at in (line, start)):
        return None
    return ident, {"outdated": outdated, "path": path, "line": line, "start": start, "side": node["diffSide"]}


def places(transport, repo: str, number: int):
    """`{thread id: {outdated, path, line}}` of every review thread of the pull request, or None if not read whole."""
    owner, _, name = repo.partition("/")
    found, after, total, cursors = {}, None, None, set()
    for _ in range(PAGES):
        variables = {"owner": owner, "name": name, "number": number, "after": after}
        try:
            answer = transport.send(request("POST", "/graphql", body={"query": QUERY, "variables": variables}))
        except Unanswered:
            return None
        listed = answer["body"] if answer["status"] == 200 else None
        for field in ("data", "repository", "pullRequest", "reviewThreads"):
            listed = listed.get(field) if isinstance(listed, dict) else None
        if not isinstance(answer["body"], dict) or answer["body"].get("errors") or not isinstance(listed, dict) \
                or not isinstance(listed.get("nodes"), list) or not isinstance(listed.get("pageInfo"), dict):
            return None
        counted, page = listed.get("totalCount"), listed["pageInfo"]
        total = counted if total is None else total
        if type(counted) is not int or counted != total:
            return None
        for node in listed["nodes"]:
            held = _place(node)
            if held is None or held[0] in found:
                return None
            found[held[0]] = held[1]
        if page.get("hasNextPage") is False:
            return found if len(found) == total else None
        cursor = page.get("endCursor")
        if page.get("hasNextPage") is not True or not isinstance(cursor, str) or not cursor or cursor in cursors:
            return None
        cursors.add(cursor)
        after = cursor
    return None


def answers(read, thread: str) -> dict:
    """What `at_close` is given of a thread: `lines_changed`, its being outdated, and its location on the head, each
    None where the read did not hold it. An outdated thread has no line on the head, nor one of several lines."""
    place = read.get(thread) if isinstance(read, dict) else None
    if place is None:
        return {"lines_changed": None, "location": None}
    # A line of the base (LEFT) is no line of the head.
    line = None if place["outdated"] or place["side"] != "RIGHT" or place["start"] not in (None, place["line"]) \
        else place["line"]
    return {"lines_changed": place["outdated"],
            "location": {"path": place["path"], "start_line": line, "end_line": line} if line is not None else None}


def _moment(when) -> bool:
    if not isinstance(when, str) or not TIME.fullmatch(when):
        return False
    try:
        datetime.datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def recorded(transport, repo: str, runs, number: int, lenses) -> list:
    """Each Run of `lenses` on the item by start, with its `applied/1`: None where unread, unfinished, expired, named
    twice or holding another Lens's Finding. None for a short list or tied starts."""
    if not isinstance(runs, dict) or runs.get("complete") is not True or not isinstance(runs.get("github_ids"), dict) \
            or not isinstance(runs.get("runs"), list):
        return None
    item = {"repo": repo, "type": "pull_request", "number": number}
    names = [r["run"] for r in runs["runs"]]     # a name on two items, or two Lenses, is no one Run's
    mine = [r for r in runs["runs"] if r["role"] in lenses and r["item"] == item]
    starts = [r.get("started_at") for r in mine]
    if not all(_moment(s) for s in starts) or len(set(starts)) != len(starts):
        return None
    out = []
    for record in sorted(mine, key=lambda r: r["started_at"]):
        named, done = runs["github_ids"].get(record["run"]), None
        if record["status"] == "completed" and names.count(record["run"]) == 1 and isinstance(named, list) \
                and len(named) == 1:
            try:
                held, whole = artifacts.applied(transport, repo, named[0], record["run"],
                                                required=record["conclusion"] not in NOT_SUCCEEDED)
            except Unanswered:
                held, whole = None, False
            if whole and held is not artifacts.EXPIRED:
                done = held or {"findings": [], "rulings": []}
            if done is not None and any(f["source"]["lens"] != record["role"] for f in done.get("findings", ())):
                done = None
        out.append({"lens": record["role"], "run": record["run"], "content_id": record.get("content_id"),
                    "applied": done})
    return out


def rulings(read: list, owner: str) -> list:
    """The owner's Runs, as `at_close` is given them: `(run, its rulings)`, None where its record was not read. A record
    of an earlier Release holds no rulings: it ruled on nothing."""
    if read is None:     # the Runs were not read whole
        return None
    return [(r["run"], None if r["applied"] is None else list(r["applied"].get("rulings", ())))
            for r in read if r["lens"] == owner]


def _record(transport, repo: str, row: dict):
    """A pass's record, `passes.PASSED_OVER` for one that lists none and says it ran no step, or None if unread."""
    told = []
    try:
        held, whole = artifacts.read(transport, repo, row["id"], name=passes.NAME, member=passes.MEMBER,
                                     zipped_most=PASSED, held_most=passes.HELD, expired=told)
        record = json.loads(held.decode("utf-8")) if held is not None else None
    except (Unanswered, ValueError, RecursionError):
        return None
    if not whole:
        return None
    if held is None:
        # Past retention or failed, it may have recorded: unread. Cancelled or stepless, the next pass reads past it.
        return passes.PASSED_OVER if row.get("conclusion") in passes.PASSED_OVER and not told else None
    if validate(record, artifacts.SCHEMAS["pass"], schemas=artifacts.SCHEMAS):
        return None
    return record


def _shifted(at: str, seconds: int) -> str:
    moment = datetime.datetime.strptime(at, "%Y-%m-%dT%H:%M:%SZ") + datetime.timedelta(seconds=seconds)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def override(transport, repo: str, branch: str, poller: str, number: int, merged_at: str):
    """Whether the merge was an Override, as the pass records say; None if unread. `merged_at` is the time of the
    timeline's `merged` event, which reconciliation reads."""
    if not _moment(merged_at):
        return None
    try:
        answer = transport.send(request(
            "GET", "/repos/%s/actions/workflows/%s/runs?branch=%s&status=completed&created=%s..%s&per_page=%d"
            % (repo, poller, urllib.parse.quote(branch, safe=""), _shifted(merged_at, -SPAN), _shifted(merged_at, SPAN),
               passes.PAGE), headers={"Cache-Control": "no-cache"}))
    except (Unanswered, OverflowError):
        return None
    body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else {}
    listed, total = body.get("workflow_runs"), body.get("total_count")
    if not isinstance(listed, list) or type(total) is not int or total != len(listed) \
            or not all(isinstance(r, dict) and type(r.get("id")) is int and _moment(r.get("created_at"))
                       for r in listed) \
            or len({r["id"] for r in listed}) != len(listed):
        return None
    rows = sorted((r for r in listed if passes._is_pass(r, repo, branch, poller, 0)),
                  key=lambda r: (r["created_at"], r["id"]))
    # The poller's one queue runs passes in the order made, but a re-run reads later than it was made.
    if any(r.get("run_attempt") != 1 for r in rows):
        return None
    # A pass reads after it is made, so the last pass before the merge was made before it. Read outward from the
    # merge until both sides are found.
    earlier = [r for r in rows if r["created_at"] < merged_at][::-1]
    later = [r for r in rows if r["created_at"] >= merged_at]
    last = first = None
    asked = 0
    for row in earlier + later:
        if last is not None and first is not None and first["now"] <= row["created_at"]:
            break
        if last is not None and row["created_at"] < merged_at:
            continue
        if asked == RECORDS:
            return None
        asked += 1
        record = _record(transport, repo, row)
        if record is None:
            return None
        if record is passes.PASSED_OVER:
            continue
        if record["now"] < row["created_at"] or record["now"] == merged_at:     # a runner clock behind GitHub's,
            return None     # or a read in the merge's second: whether it saw the merge cannot be told
        if record["now"] < merged_at:
            last = last or record
        elif first is None or record["now"] < first["now"]:
            first = record
    if last is None or first is None:
        return None
    page = "https://github.com/%s/pull/%d" % (repo, number)
    if any(e["alert"] == "merged_by_override" and e["item"] == page
           for e in first.get("reconciliation", ())):
        return True
    def lists(record) -> bool:
        return any((p["facts"]["item"]["repo"], p["facts"]["item"]["type"], p["facts"]["item"]["number"])
                   == (repo, "pull_request", number) for p in record["pull_requests"])
    # A first pass that still read it open read GitHub before the merge reached it, and reconciled no merge.
    whole = "reconciliation" in first and isinstance(first.get("alerts"), list) and not lists(first) \
        and "reconciliation_unreadable" not in first["alerts"] and first["context"]["passes_since"] is not None
    return False if lists(last) and whole else None
