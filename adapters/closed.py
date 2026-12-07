"""What the outcome job reads of a pull request that merged or closed, for `controller/outcomes.at_close` (design
section 8.7, issue 1676). None of it is in `facts/1`, so none reaches the Kernel; a read not whole is None, never fewer.

- `places`: each thread's `isOutdated`, `path` and `line`. Outdated means a later push changed its line; `line` is the
  head's, null once outdated (trials/P-88.json, P-88.existing.json). `startLine` reads as `line` on one line (P-88);
  a thread whose `startLine` differs has no location, since P-88 read no thread of several lines.
- `recorded`: each Lens Run's `applied/1`, by its start; None where unread or past retention.
- `override`: the first pass after the merge reconciles it against the last before (`controller/reconcile.py`) and
  names an Override `merged_by_override`. Not an Override needs both records read, that last pass to have read the
  item, and the first's reconciliation whole.
- `later`: each annotation's two answers against the next Run of its Lens (issue 1710): its lines mapped through the
  compare of the two Runs' heads, read only where the later descends from the earlier (trials/P-89.json). A Run's
  head is its check run's commit, which apply posts on: neither the run record nor `applied/1` keeps one.
"""
from __future__ import annotations

import datetime
import json
import re
import urllib.parse

from adapters import artifacts, passes, pull
from adapters.github import DIFF, PASSED, Unanswered, request
from tools.jsonschema_lite import validate

PAGE, PAGES = 100, 10        # threads on one page, and the pages read; more is not whole
SPAN = 3600                  # seconds of passes listed on each side of a merge; a pass further off is not looked for
RECORDS = 6                  # the pass records read for one merge; more is not whole
NOT_SUCCEEDED = ("failure", "cancelled", "timed_out")     # a Run that may have uploaded no record
COMPARED = 300               # the files a compare lists at most; one that lists so many may hold more
DESCENDS = ("ahead", "identical")     # a compare's status where the later head descends from the earlier
GIT = re.compile(r"diff --git a/(\S+) b/(\S+)")
HEADER = re.compile(r"@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@")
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


def changes(text: str):
    """`{path: hunks}` of each file a compare's diff names, a hunk `(old start, new start, marks)`; None for a file
    added, deleted, binary or of another mode (P-89 saw none). None for a diff unread, or one that renames or copies,
    which can move an annotation's file out of its path."""
    files, path, old, new = {}, None, 0, 0
    for line in text.split("\n"):
        if old or new:
            mark = line[:1]
            if mark == "\\":
                continue
            if mark not in (" ", "-", "+"):
                return None
            old, new = old - (mark != "+"), new - (mark != "-")
            if old < 0 or new < 0:
                return None
            if files[path] is not None:
                files[path][-1][2].append(mark)
            continue
        if line.startswith("diff --git "):
            named = GIT.fullmatch(line)
            if named is None or named.group(1) != named.group(2) or named.group(2) in files:
                return None
            path = named.group(2)
            files[path] = []
            continue
        hunk = HEADER.match(line)
        if not line:     # the diff's last newline
            continue
        if path is None:
            return None
        if hunk:
            first, born = int(hunk.group(1)), int(hunk.group(3))
            old, new = [1 if n is None else int(n) for n in hunk.group(2, 4)]
            # A side of no lines names the line before it.
            if files[path] is not None:
                files[path].append((first + (old == 0), born + (new == 0), []))
        elif files[path] is not None and not line.startswith(("index ", "--- a/", "+++ b/")):
            files[path] = None
    return None if old or new else files


def mapped(hunks, start: int, end: int):
    """`(lines, changed)` of the earlier head's lines `start` to `end` at the later: `(first, last)`, None where every
    one was removed; changed where one was removed or replaced, or a line was put between two of them. None for a file
    `changes` cannot map."""
    if hunks is None:
        return None
    kept, changed, o, n = [], False, 1, 1
    for first, born, marks in hunks:
        # Lines between hunks only move.
        if max(start, o) < min(end + 1, first):
            kept += [max(start, o) + n - o, min(end, first - 1) + n - o]
        o, n, touched = first, born, False
        for mark in marks:
            if mark == " ":
                kept += [n] if start <= o <= end else []
                o, n, touched = o + 1, n + 1, False
            elif mark == "-":
                touched = touched or start <= o <= end
                changed, o = changed or start <= o <= end, o + 1
            else:
                if touched or start < o <= end:
                    changed, kept = True, kept + [n]
                n += 1
    if max(start, o) <= end:
        kept += [max(start, o) + n - o, end + n - o]
    return ((min(kept), max(kept)) if kept else None), changed


def pushed(transport, repo: str, earlier: str, later: str):
    """`changes` from the head `earlier` to `later`, by their compare, read as JSON and as a diff; None unless the later
    descends from the earlier (P-89: a force push reads `diverged`, and its diff adds each file whole) and both reads
    name the same files with the same counts."""
    if not all(isinstance(at, str) and pull.SHA.match(at) for at in (earlier, later)):
        return None
    path = "/repos/%s/compare/%s...%s" % (repo, earlier, later)
    try:
        answer = transport.send(request("GET", path))
        body = answer["body"] if answer["status"] == 200 and isinstance(answer["body"], dict) else {}
        files, base = body.get("files"), body.get("merge_base_commit")
        if body.get("status") not in DESCENDS or body.get("behind_by") != 0 or not isinstance(base, dict) \
                or base.get("sha") != earlier or not isinstance(files, list) or len(files) >= COMPARED \
                or not all(isinstance(f, dict) and isinstance(f.get("filename"), str)
                           and all(type(f.get(k)) is int and f[k] >= 0 for k in ("additions", "deletions"))
                           for f in files):
            return None
        text = transport.send(request("GET", path, accept=DIFF))
    except Unanswered:
        return None
    if text["status"] != 200 or not isinstance(text["body"], str):
        return None
    found = changes(text["body"])
    counts = (len(files), sum(f["additions"] for f in files), sum(f["deletions"] for f in files))
    if found is None or sorted(found) != sorted(f["filename"] for f in files) or pull._counts(text["body"]) != counts:
        return None
    return found


def _reviewed(transport, repo: str, runs: dict, run: str) -> bool:
    """Whether the Run left `outcome/1` saying it succeeded: one that ended otherwise reported nothing it read."""
    named = runs["github_ids"].get(run)
    if not isinstance(named, list) or len(named) != 1:
        return False
    try:
        held, whole = artifacts.read(transport, repo, named[0])
        record = json.loads(held.decode("utf-8")) if held is not None else None
    except (Unanswered, ValueError, RecursionError):
        return False
    return whole and isinstance(record, dict) and not validate(record, artifacts.SCHEMA) and record["run"] == run \
        and record["outcome"] is None


def later(transport, repo: str, runs: dict, read: list, heads: dict) -> dict:
    """`{finding id: {reported_later, lines_changed}}` of each annotation of a Run in `read`, `recorded`'s list, against
    the next Run of its Lens: by decision 0185, that Run reports a Finding on its path over its lines mapped forward.
    `heads` names each Run's head commit. Each answer is None where it cannot be read."""
    out = {}
    for at, run in enumerate(read or ()):
        notes = [f for f in (run["applied"] or {}).get("findings", ()) if f["surface"]["type"] == "annotation"]
        after = next((r for r in read[at + 1:] if r["lens"] == run["lens"]), None)
        if not notes or after is None:
            out.update({f["id"]: {"reported_later": None, "lines_changed": None} for f in notes})
            continue
        found = pushed(transport, repo, heads.get(run["run"]), heads.get(after["run"]))
        shown = after["applied"]
        # A later Run shows all it found only where each Effect it asked for landed and it ended as it should.
        if shown is None or found is None \
                or any(e["state"] not in ("applied", "already_applied") for e in shown["effects"]) \
                or not _reviewed(transport, repo, runs, after["run"]):
            shown = None
        for f in notes:
            out[f["id"]] = _answers(f["location"], found, shown)
    return out


def _answers(where: dict, found, shown) -> dict:
    start = where.get("start_line")
    moved = mapped(found.get(where["path"], []), start, where.get("end_line", start)) \
        if found is not None and isinstance(start, int) else None
    if moved is None:
        return {"reported_later": None, "lines_changed": None}
    lines, changed = moved
    if shown is None:
        return {"reported_later": None, "lines_changed": changed}
    again = lines is not None and any(
        g["location"]["path"] == where["path"] and isinstance(g["location"].get("start_line"), int)
        and g["location"]["start_line"] <= lines[1] and lines[0] <= g["location"].get("end_line", g["location"]["start_line"])
        for g in shown["findings"])
    return {"reported_later": again, "lines_changed": changed}
