"""What the outcome job reads of a pull request that merged or closed, for `controller/outcomes.at_close` (design
section 8.7, issue 1676). None of it is in `facts/1`, so none reaches the Kernel; a read not whole is None, never fewer.

- `places`: each thread's `isOutdated`, `path` and `line`. Outdated means a later push changed its line; `line` is the
  head's, null once outdated (trials/P-88.json, P-88.existing.json). `startLine` reads as `line` on one line (P-88),
  so a thread of several lines is read as one, and overlaps less than it should.
- `recorded`: each Lens Run's `applied/1`, by its start; None where unread or past retention.
- `override`: the first pass after the merge reconciles it against the last before (`controller/reconcile.py`) and
  names an Override `merged_by_override`. Not an Override needs both records read, that last pass to have read the
  item, and the first's reconciliation whole.
"""
from __future__ import annotations

import datetime
import json
import re

from adapters import artifacts, passes
from adapters.github import PASSED, Unanswered, request
from tools.jsonschema_lite import validate

PAGE, PAGES = 100, 10        # threads on one page, and the pages read; more is not whole
SPAN = 3600                  # seconds of passes listed on each side of a merge; a pass further off is not looked for
RECORDS = 6                  # the pass records read for one merge; more is not whole
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
QUERY = """query OutcomeThreads($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: %d, after: $after) {
        totalCount
        pageInfo { hasNextPage endCursor }
        nodes { id isOutdated path line }
      }
    }
  }
}""" % PAGE


def _place(node) -> tuple:
    """`(id, {outdated, path, line})` of one thread, or None where a part cannot be read."""
    if not isinstance(node, dict):
        return None
    ident, outdated, path, line = node.get("id"), node.get("isOutdated"), node.get("path"), node.get("line")
    if not isinstance(ident, str) or not ident or type(outdated) is not bool or not isinstance(path, str) or not path \
            or not (line is None or (type(line) is int and line >= 1)):
        return None
    return ident, {"outdated": outdated, "path": path, "line": line}


def places(transport, repo: str, number: int):
    """`{thread id: {outdated, path, line}}` of every review thread of the pull request, or None if not read whole."""
    owner, name = repo.split("/")
    found, after, total, cursors = {}, None, None, set()
    for _ in range(PAGES):
        variables = {"owner": owner, "name": name, "number": number, "after": after}
        try:
            answer = transport.send(request("POST", "/graphql", body={"query": QUERY, "variables": variables}))
        except Unanswered:
            return None
        body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else {}
        listed = (((body.get("data") or {}).get("repository") or {}).get("pullRequest") or {}).get("reviewThreads")
        if body.get("errors") or not isinstance(listed, dict) or not isinstance(listed.get("nodes"), list) \
                or not isinstance(listed.get("pageInfo"), dict):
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
    None where the read did not hold it. An outdated thread has no line on the head."""
    place = read.get(thread) if isinstance(read, dict) else None
    if place is None:
        return {"lines_changed": None, "location": None}
    line = None if place["outdated"] else place["line"]
    return {"lines_changed": place["outdated"],
            "location": {"path": place["path"], "start_line": line, "end_line": line} if line is not None else None}


def _start(when) -> bool:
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
    if not isinstance(runs, dict) or runs.get("complete") is not True or not isinstance(runs.get("github_ids"), dict):
        return None
    item = {"repo": repo, "type": "pull_request", "number": number}
    mine = [r for r in runs["runs"] if r["role"] in lenses and r["item"] == item]
    starts = [r.get("started_at") for r in mine]
    if not all(_start(s) for s in starts) or len(set(starts)) != len(starts):
        return None
    names = [r["run"] for r in mine]
    out = []
    for record in sorted(mine, key=lambda r: r["started_at"]):
        named, done = runs["github_ids"].get(record["run"]), None
        if record["status"] == "completed" and names.count(record["run"]) == 1 and isinstance(named, list) \
                and len(named) == 1:
            try:
                held, whole = artifacts.applied(transport, repo, named[0], record["run"],
                                                required=record["conclusion"] == "success")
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
    return [(r["run"], None if r["applied"] is None else list(r["applied"].get("rulings", ())))
            for r in read if r["lens"] == owner]


def _record(transport, repo: str, row: dict):
    """A pass's record, `passes.PASSED_OVER` for one that lists none and says it ran no step, or None if unread."""
    try:
        held, whole = artifacts.read(transport, repo, row["id"], name=passes.NAME, member=passes.MEMBER,
                                     zipped_most=PASSED, held_most=passes.HELD)
        record = json.loads(held.decode("utf-8")) if held is not None else None
    except (Unanswered, ValueError, RecursionError):
        return None
    if not whole:
        return None
    if record is None:
        # Past retention, failed or a re-run, it may have recorded: unread. Cancelled or stepless, it is passed over.
        said, attempt = row.get("conclusion"), row.get("run_attempt")
        return passes.PASSED_OVER if said in passes.PASSED_OVER and attempt == 1 else None
    if validate(record, artifacts.SCHEMAS["pass"], schemas=artifacts.SCHEMAS):
        return None
    return record


def _shifted(at: str, seconds: int) -> str:
    moment = datetime.datetime.strptime(at, "%Y-%m-%dT%H:%M:%SZ") + datetime.timedelta(seconds=seconds)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def override(transport, repo: str, branch: str, poller: str, number: int, merged_at: str):
    """Whether the pull request's merge at `merged_at` was an Override, as the pass records say it; None if unread."""
    if not _start(merged_at):
        return None
    try:
        answer = transport.send(request(
            "GET", "/repos/%s/actions/workflows/%s/runs?branch=%s&status=completed&created=%s..%s&per_page=%d"
            % (repo, poller, branch, _shifted(merged_at, -SPAN), _shifted(merged_at, SPAN), passes.PAGE),
            headers={"Cache-Control": "no-cache"}))
    except Unanswered:
        return None
    body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else {}
    listed, total = body.get("workflow_runs"), body.get("total_count")
    if not isinstance(listed, list) or type(total) is not int or total != len(listed) \
            or not all(isinstance(r, dict) and type(r.get("id")) is int and _start(r.get("created_at"))
                       for r in listed) \
            or len({r["id"] for r in listed}) != len(listed):
        return None
    rows = sorted((r for r in listed if passes._is_pass(r, repo, branch, poller, 0)),
                  key=lambda r: (r["created_at"], r["id"]))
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
        if record["now"] < merged_at:
            last = last or record
        elif first is None or record["now"] < first["now"]:
            first = record
    if last is None or first is None:
        return None
    page = "https://github.com/%s/pull/%d" % (repo, number)
    if any(e["alert"] == "merged_by_override" and e["item"] == page
           for r in (last, first) for e in r.get("reconciliation", ())):
        return True
    read = any((p["facts"]["item"]["repo"], p["facts"]["item"]["type"], p["facts"]["item"]["number"])
               == (repo, "pull_request", number) for p in last["pull_requests"])
    whole = "reconciliation" in first and isinstance(first.get("alerts"), list) \
        and "reconciliation_unreadable" not in first["alerts"] and first["context"]["passes_since"] is not None
    return False if read and whole else None
