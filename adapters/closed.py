"""What the outcome job reads of a pull request that merged or closed, for `controller/outcomes.at_close` (design
section 8.7, issue 1676). None of it is in `facts/1`, so none reaches the Kernel; a read never whole is None, never fewer.

- `places`: each thread's `isOutdated`, `path`, `line`, opener. Outdated means a later push changed its line; `line` is the
  head's, null once outdated (trials/P-88.json, P-88.existing.json). A thread of several lines has no location (P-88).
- `contents`: the content of each commit a kept opener's thread was opened on.
- `recorded`: each Lens Run's `applied/1`, by its start; None where it will never be read, as past retention.
- `posted_on`: each Run's head.
- `override`: the first pass after the merge reconciles it against the last before (`controller/reconcile.py`) and
  names an Override `merged_by_override`. Not an Override needs both records read, that last pass to have read the
  item, and the first's reconciliation whole.
"""
from __future__ import annotations

import datetime
import json
import re
import time
import urllib.parse

from adapters import artifacts, passes, pull, records
from adapters.github import DIFF, PASSED, Answered, Unanswered, limited, request
from harness.apply import finding_id
from tools.jsonschema_lite import validate

PAGE, PAGES = 100, 10        # threads on one page, and the pages read; more is not whole
SPAN = 3600                  # seconds of passes listed on each side of a merge; a pass further off is not looked for
RECORDS = 6                  # the pass records read for one merge; more is not whole
NOT_SUCCEEDED = ("failure", "cancelled", "timed_out")     # a Run that may have uploaded no record
BRANCH = re.compile(r"[^\x00-\x20~^:?*\[\\\x7f]{1,255}")     # a branch's name as git allows it, roughly, and bounded
DESCENDS = ("ahead", "identical")     # a compare's status where the later head descends from the earlier
SETTLED = ("diverged", "behind")     # a compare's status where the later head never will descend (decision 1994)
FILES = 300     # a compare's files listed at most; at that many the diff cannot be checked against them (decision 1997)
OPENED = 100     # opening commits of one item read at most (decision 2189; the Maintainer's to set)
GIT = re.compile(r"diff --git a/(\S+) b/(\S+)")
HEADER = re.compile(r"@@ -([0-9]{1,10})(?:,([0-9]{1,10}))? \+([0-9]{1,10})(?:,([0-9]{1,10}))? @@")
NONE = {"reported_later": None, "lines_changed": None}
CONTENT = re.compile(r"sha256:[0-9a-f]{64}")
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
QUERY = """query OutcomeThreads($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: %d, after: $after) {
        totalCount
        pageInfo { hasNextPage endCursor }
        nodes {
          id isOutdated path line startLine diffSide originalLine originalStartLine
          comments(first: 1) {
            nodes {
              replyTo { id }
              author { __typename login ... on User { databaseId } ... on Bot { databaseId } }
              originalCommit { oid }
            }
          }
        }
      }
    }
  }
}""" % PAGE
CHECK_RUN = """query RunHead($id: ID!) {
  node(id: $id) { __typename ... on CheckRun { id checkSuite { commit { oid } } } }
}"""
LANDED = ("applied", "already_applied")     # an Effect's states once it landed
LISTED, LISTED_PAGES = 100, 50     # closed pull requests on one page of `listed`, and its pages read at most (issue 2025)
LISTED_TRIES, LISTED_WAIT = 3, 5     # walks of the closed list at most, and the seconds waited before each again
CLOSED = ("query ClosedPullRequests($owner: String!, $name: String!, $first: Int!, $after: String) {\n"
          "  repository(owner: $owner, name: $name) {\n"
          "    nameWithOwner\n"
          "    pullRequests(states: [MERGED, CLOSED], orderBy: {field: UPDATED_AT, direction: DESC}, "
          "first: $first, after: $after) {\n"
          "      totalCount\n"
          "      pageInfo { hasNextPage endCursor }\n"
          "      nodes { number state createdAt updatedAt closedAt mergedAt headRefOid baseRefName baseRefOid "
          "changedFiles additions deletions mergeCommit { oid parents(first: 1) { nodes { oid } } } }\n"
          "    }\n"
          "  }\n"
          "}")


def _place(node, accounts) -> tuple:
    """`(id, place)` of one thread, or None where a part cannot be read."""
    if not isinstance(node, dict) or not all(k in node for k in ("line", "startLine", "diffSide", "originalLine",
                                                                  "originalStartLine")):
        return None
    ident, outdated, path, line = node.get("id"), node.get("isOutdated"), node.get("path"), node.get("line")
    start = node["startLine"]
    if not isinstance(ident, str) or not ident or type(outdated) is not bool or not isinstance(path, str) or not path \
            or not all(at is None or (type(at) is int and at >= 1)
                       for at in (line, start, node["originalLine"], node["originalStartLine"])):
        return None
    first = node.get("comments")
    first = first.get("nodes") if isinstance(first, dict) else None
    first = first[0] if isinstance(first, list) and len(first) == 1 else None
    if not isinstance(first, dict) or not all(k in first for k in ("replyTo", "author", "originalCommit")):
        return None
    if first["replyTo"] is not None:     # never trialled: P-108 read null once the parent was deleted
        return None
    commit = first["originalCommit"]
    oid = commit.get("oid") if isinstance(commit, dict) else None
    if commit is not None and not (isinstance(oid, str) and pull.SHA.fullmatch(oid)):
        return None
    return ident, {"outdated": outdated, "path": path, "line": line, "start": start, "side": node["diffSide"],
                   "original_line": node["originalLine"], "original_start": node["originalStartLine"],
                   "opened_on": oid, "opened_by": _opener(first["author"], accounts)}


def _opener(author, accounts):
    """`human` for a person who can write, a configured Lens's App as that Lens, by id; else None (design 3.3)."""
    if author is None:
        return None
    kind = author.get("__typename") if isinstance(author, dict) else None
    if not isinstance(kind, str) or not kind:
        raise Unanswered("a thread's opener cannot be read")
    if kind not in ("User", "Bot"):
        return None
    login, ident = author.get("login"), author.get("databaseId")
    if not isinstance(login, str) or not login or type(ident) is not int or ident < 1:
        raise Unanswered("a thread's opener cannot be read")
    if kind == "Bot":
        return {"kind": "lens", "name": accounts.lenses[(ident, kind)]} if (ident, kind) in accounts.lenses else None
    if (ident, kind) == accounts.approver:     # the machine user is no person
        return None
    seen = accounts.actor({"login": login, "id": ident, "type": kind})
    # The permission read answers an account by the login asked; one that answers another id or type cannot be read,
    # and skips the date.
    if accounts.typed(login, ident) != "User":
        raise Unanswered("a thread's opener answers as another account")
    return {"kind": "human"} if seen["can_write"] else None


def places(transport, repo: str, number: int, accounts):
    """`{thread id: place}` of every review thread, with its opening lines, commit and opener (decision 2208), the
    opener read by `accounts`; None for more than are read."""
    if accounts.repo != repo:
        raise ValueError("an opener's write access is read on another repo")
    owner, _, name = repo.partition("/")
    found, after, total, cursors = {}, None, None, set()
    for _ in range(PAGES):
        variables = {"owner": owner, "name": name, "number": number, "after": after}
        answer = transport.send(request("POST", "/graphql", body={"query": QUERY, "variables": variables}))
        if answer["status"] != 200:
            raise Answered(answer["status"], "the threads of %d" % number)
        limited(answer, "the threads of %d" % number)
        listed = answer["body"]
        for field in ("data", "repository", "pullRequest", "reviewThreads"):
            listed = listed.get(field) if isinstance(listed, dict) else None
        if not isinstance(answer["body"], dict) or answer["body"].get("errors") or not isinstance(listed, dict) \
                or not isinstance(listed.get("nodes"), list) or not isinstance(listed.get("pageInfo"), dict) \
                or len(listed["nodes"]) > PAGE:
            raise Unanswered("the threads of %d were not read whole" % number)
        counted, page = listed.get("totalCount"), listed["pageInfo"]
        total = counted if total is None else total
        if type(counted) is not int or counted != total:
            raise Unanswered("the threads of %d were counted twice apart" % number)
        for node in listed["nodes"]:
            held = _place(node, accounts)
            if held is None or held[0] in found:
                raise Unanswered("a thread of %d was not read whole" % number)
            found[held[0]] = held[1]
        if page.get("hasNextPage") is False and len(found) == total:
            return found
        cursor = page.get("endCursor")
        if page.get("hasNextPage") is not True or not isinstance(cursor, str) or not cursor or cursor in cursors:
            raise Unanswered("the threads of %d were not read whole" % number)
        cursors.add(cursor)
        after = cursor
    if total > PAGE * PAGES:     # threads past the pages read never are read
        return None
    raise Unanswered("the threads of %d were not read whole" % number)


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
    """Each Run of `lenses` on the item by start, with its `applied/1`, None where it will never be read; by name if
    starts tie. None for a list not whole; `Unanswered` where a read may yet be whole (decision 1994)."""
    if not isinstance(runs, dict) or runs.get("complete") is not True or not isinstance(runs.get("github_ids"), dict) \
            or not isinstance(runs.get("runs"), list):
        return None
    item = {"repo": repo, "type": "pull_request", "number": number}
    names = [r["run"] for r in runs["runs"]]     # a name on two items, or two Lenses, is no one Run's
    mine = [r for r in runs["runs"] if r["role"] in lenses and r["item"] == item]
    starts = [r.get("started_at") for r in mine]
    if not all(_moment(s) for s in starts) or len(set(starts)) != len(starts):
        if any(r["status"] != "completed" for r in mine):
            raise Unanswered("a Run of the item has not completed")
        return [{"lens": r["role"], "run": r["run"], "content_id": r.get("content_id"), "applied": None}
                for r in sorted(mine, key=lambda r: r["run"])]
    out = []
    for record in sorted(mine, key=lambda r: r["started_at"]):
        named, done = runs["github_ids"].get(record["run"]), None
        if names.count(record["run"]) == 1 and not (isinstance(named, list) and len(named) > 1):
            if record["status"] != "completed" or not isinstance(named, list) or len(named) != 1:
                raise Unanswered("run %s has not completed or no GitHub run names it" % record["run"])
            passing = []
            try:
                held, whole = artifacts.applied(transport, repo, named[0], record["run"], passing=passing,
                                                required=record["conclusion"] not in NOT_SUCCEEDED)
            except Answered as answered:
                if answered.status != 404 or not answered.listing:
                    raise
                held, whole = None, False     # its run is gone
            if passing:
                raise Unanswered("the record of run %s was not read whole" % record["run"])
            if whole and held is not artifacts.EXPIRED:
                done = held or {"findings": [], "rulings": []}
            if done is not None and any(f["source"]["lens"] != record["role"] for f in done.get("findings", ())):
                done = None
        out.append({"lens": record["role"], "run": record["run"], "content_id": record.get("content_id"),
                    "applied": done})
    return out


def posted_on(transport, read) -> dict:
    """`{run: head}` of each Run `later` compares: the head its record keeps (decision 2153), else its landed check
    run's commit; else None, settled (decision 2068). `Unanswered` where a check run is not read whole."""
    out = {}
    for at in range(len(read or ())):
        after = _compared(read, at)[1]
        for run in (read[at], after) if after is not None else ():     # a Run no compare reads needs no head
            if run["run"] in out:
                continue
            kept = (run["applied"] or {}).get("head")
            if isinstance(kept, str) and pull.SHA.fullmatch(kept):
                out[run["run"]] = kept
                continue
            keys = dict.fromkeys(e["key"] for e in (run["applied"] or {}).get("effects", ())
                                 if e["type"] == "create_check_run" and e["state"] in LANDED)
            found = {_commit(transport, key) for key in keys}
            if len(found) > 1:
                raise Unanswered("the check runs of run %s are on two heads" % run["run"])
            out[run["run"]] = found.pop() if found else None
    return out


def _commit(transport, key) -> str:
    """The commit of the check run whose node id is `key` (P-90); `Unanswered` where not read whole."""
    if not isinstance(key, str) or not key:
        raise Unanswered("a landed check run names no node id")
    answer = transport.send(request("POST", "/graphql", body={"query": CHECK_RUN, "variables": {"id": key}}))
    if answer["status"] != 200:
        raise Answered(answer["status"], "the check run %s" % key)
    limited(answer, "the check run %s" % key)
    node = answer["body"]
    for field in ("data", "node"):
        node = node.get(field) if isinstance(node, dict) else None
    oid = node
    for field in ("checkSuite", "commit", "oid"):
        oid = oid.get(field) if isinstance(oid, dict) else None
    if not isinstance(node, dict) or node.get("__typename") != "CheckRun" or answer["body"].get("errors") \
            or node.get("id") != key or not isinstance(oid, str) or not pull.SHA.fullmatch(oid):
        raise Unanswered("the check run %s was not read whole" % key)
    return oid


def rulings(read: list, owner: str) -> list:
    """The owner's Runs, as `at_close` is given them: `(run, its rulings)`, None where its record was not read. A record
    of an earlier Release holds no rulings: it ruled on nothing."""
    if read is None:     # the Runs were not read whole
        return None
    return [(r["run"], None if r["applied"] is None else list(r["applied"].get("rulings", ())))
            for r in read if r["lens"] == owner]


def _record(transport, repo: str, row: dict):
    """A pass's record, `passes.PASSED_OVER` for one that lists none and says it ran no step, or None if unread."""
    told, passing = [], []
    try:
        held, whole = artifacts.read(transport, repo, row["id"], name=passes.NAME, member=passes.MEMBER,
                                     zipped_most=PASSED, held_most=passes.HELD, expired=told, passing=passing)
    except Answered as answered:
        if not answered.listing or answered.status != 404:
            raise
        return None     # its run is gone: `override` listed it in this same call
    if passing:
        raise Unanswered("the record of pass %d was not read whole" % row["id"])
    if not whole:     # over its bounds, or a bad zip
        return None
    if held is None:
        # Past retention or failed, it may have recorded: unread. Cancelled or stepless, the next pass reads past it.
        said = row.get("conclusion")
        return passes.PASSED_OVER if isinstance(said, str) and said in passes.PASSED_OVER and not told else None
    try:
        record = json.loads(held.decode("utf-8"))
        return None if validate(record, artifacts.SCHEMAS["pass"], schemas=artifacts.SCHEMAS) else record
    except (ValueError, RecursionError):
        return None


def _shifted(at: str, seconds: int) -> str:
    moment = datetime.datetime.strptime(at, "%Y-%m-%dT%H:%M:%SZ") + datetime.timedelta(seconds=seconds)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def override(transport, repo: str, branch: str, poller: str, number: int, merged_at: str, now: str):
    """Whether the merge was an Override, as the pass records say; None where it never can be told. `merged_at` is the
    time of the timeline's `merged` event, which reconciliation reads; `now`, the job's."""
    if not _moment(merged_at) or not _moment(now):
        raise Unanswered("the merge's time or the job's is not known")
    try:
        since, until = _shifted(merged_at, -SPAN), _shifted(merged_at, SPAN)
    except OverflowError:
        raise Unanswered("the merge's time is past the calendar") from None
    # A pass not yet made may be the first after the merge.
    if now < until:
        raise Unanswered("the passes around the merge may yet run")
    answer = transport.send(request(
        "GET", "/repos/%s/actions/workflows/%s/runs?branch=%s&created=%s..%s&per_page=%d"
        % (repo, poller, urllib.parse.quote(branch, safe=""), since, until, passes.PAGE),
        headers={"Cache-Control": "no-cache"}))
    if answer["status"] != 200:
        raise Answered(answer["status"], "the passes around the merge")
    body = answer["body"] if isinstance(answer["body"], dict) else {}
    listed, total = body.get("workflow_runs"), body.get("total_count")
    # The rows a page shows are read whole before its count settles the date (issue 2154).
    if not isinstance(listed, list) or type(total) is not int or len(listed) > passes.PAGE \
            or not all(isinstance(r, dict) and passes._id(r.get("id")) and passes._id(r.get("run_attempt"))
                       and _moment(r.get("created_at"))
                       for r in listed) \
            or len({r["id"] for r in listed}) != len(listed):
        raise Unanswered("the passes around the merge were not read whole")
    if total > passes.PAGE == len(listed):
        return None     # more passes than one page lists
    if total != len(listed):
        raise Unanswered("the passes around the merge were not read whole")
    # A pass made in the window, still queued or running, may yet be the first after the merge.
    if any(passes._is_run_of(r, repo, branch, poller) and r.get("status") != "completed" for r in listed):
        raise Unanswered("a pass around the merge has not completed")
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
    """`{path: hunks}` of a compare's diff, a hunk `(old start, new start, marks)`; a file added, deleted, binary or of
    another mode is None. None for a diff unread, or one that renames, which moves a file off its path."""
    files, ends, path, old, new = {}, {}, None, 0, 0
    for line in text.split("\n"):
        if old or new:
            mark = line[:1]
            if mark == "\\":
                continue
            if mark not in (" ", "-", "+"):
                return None
            old, new = old - (mark != "+"), new - (mark != "-")     # past its counts, a hunk never ends: None
            if files[path] is not None:
                files[path][-1][2].append(mark)
                ends[path] = (ends[path][0] + (mark != "+"), ends[path][1] + (mark != "-"))
            continue
        if line.startswith("diff --git "):
            named = GIT.fullmatch(line)
            if named is None or named.group(1) != named.group(2) or named.group(2) in files:
                return None
            path = named.group(2)
            files[path], ends[path] = [], (1, 1)
            continue
        hunk = HEADER.match(line)
        if not line or line.startswith("\\"):     # the diff's last newline, or a hunk's last line's
            continue
        if path is None:
            return None
        if hunk:
            first, born = int(hunk.group(1)), int(hunk.group(3))
            old, new = [1 if n is None else int(n) for n in hunk.group(2, 4)]
            # A side of no lines names the line before it.
            first, born = first + (old == 0), born + (new == 0)
            # Lines before a hunk are the same lines on both sides, never fewer than none.
            if files[path] is not None and (first - ends[path][0] != born - ends[path][1] or first < ends[path][0]):
                return None
            if files[path] is not None:
                files[path].append((first, born, []))
                ends[path] = (first, born)
        elif files[path] is not None and not line.startswith(("index ", "--- a/", "+++ b/")):
            files[path] = None
    # A file named with no hunk shows no change of its text.
    return None if old or new else {k: v or None for k, v in files.items()}


def mapped(hunks, start: int, end: int):
    """`(lines, changed)` of lines `start` to `end` mapped forward: `(first, last)`, or None where all were removed;
    changed where one was removed or replaced, or a line put between two. None for an unmapped file."""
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
                if start <= o <= end:
                    kept.append(n)
                o, n, touched = o + 1, n + 1, False
            elif mark == "-":
                touched = touched or start <= o <= end
                changed, o = changed or start <= o <= end, o + 1
            else:
                if touched or start < o <= end:
                    changed = True
                    kept.append(n)
                n += 1
    if max(start, o) <= end:
        kept += [max(start, o) + n - o, end + n - o]
    return ((min(kept), max(kept)) if kept else None), changed


def pushed(transport, repo: str, earlier: str, later: str):
    """`changes` from head `earlier` to `later` by their compare; None where it never can be read (P-89: a force push;
    decision 1997). `Unanswered` where a read may yet be whole, as `Answered` for the compare's status."""
    read = compared(transport, repo, earlier, later)
    return None if read is None else read[1]


def compared(transport, repo: str, earlier: str, later: str):
    """`(diff text, changes)` as `pushed` reads them, for a reader of the text too (`adapters/later.py`)."""
    if not all(isinstance(at, str) and pull.SHA.fullmatch(at) for at in (earlier, later)):
        raise Unanswered("a head is not known")
    path = "/repos/%s/compare/%s...%s" % (repo, earlier, later)
    answer = transport.send(request("GET", path))
    if answer["status"] != 200:
        raise Answered(answer["status"], "the compare of %s" % later)
    body = answer["body"] if isinstance(answer["body"], dict) else {}
    files, base = body.get("files"), body.get("merge_base_commit")
    if body.get("status") in SETTLED and earlier != later and type(body.get("behind_by")) is int and body["behind_by"] > 0:
        return None
    if body.get("status") not in DESCENDS or (body["status"] == "identical") != (earlier == later) or type(body.get("behind_by")) is not int or body["behind_by"] != 0 or not isinstance(base, dict) \
            or base.get("sha") != earlier or not isinstance(files, list) \
            or not all(isinstance(f, dict) and isinstance(f.get("filename"), str)
                       and all(type(f.get(k)) is int and f[k] >= 0 for k in ("additions", "deletions"))
                       for f in files):
        raise Unanswered("the compare of %s was not read whole" % later)
    if len(files) >= FILES:
        return None
    text = transport.send(request("GET", path, accept=DIFF))
    if text["status"] == 406:     # a diff GitHub will not serve, too large
        return None
    if text["status"] != 200 or not isinstance(text["body"], str):
        raise Unanswered("the diff of %s answered %d" % (later, text["status"]))     # never settled: no Answered
    found = changes(text["body"])
    if found is None and _lasting(text["body"], files):
        return None
    # Under FILES, the JSON and the diff list the same files. A file not mapped needs no count.
    if found is None or sorted(found) != sorted(f["filename"] for f in files) \
            or any(found[f["filename"]] is not None and [sum(m == k for h in found[f["filename"]] for m in h[2])
                                                         for k in "+-"] != [f["additions"], f["deletions"]] for f in files):
        raise Unanswered("the diff of %s was not read whole" % later)
    return text["body"], found


def _lasting(text: str, files: list) -> bool:
    """Whether a diff names a path `changes` never reads (decision 1997), or renames a file its compare says renamed."""
    named = [GIT.fullmatch(line) for line in text.split("\n") if line.startswith("diff --git ")]
    renamed = any(f.get("status") == "renamed" for f in files)
    return any(m is None or renamed and m.group(1) != m.group(2) for m in named)


def _reviewed(transport, repo: str, runs: dict, run: str) -> bool:
    """Whether the Run left `outcome/1` saying it succeeded; `Unanswered` where the read may yet be whole."""
    named = runs["github_ids"].get(run)
    if not isinstance(named, list) or not named:
        raise Unanswered("no GitHub run names run %s" % run)
    if len(named) != 1:
        return False
    passing = []
    try:
        held, whole = artifacts.read(transport, repo, named[0], passing=passing)
    except Answered as answered:
        if answered.status != 404 or not answered.listing or runs.get("complete") is not True:
            raise
        return False     # its run is gone
    if passing:
        raise Unanswered("the outcome of run %s was not read whole" % run)
    try:
        record = json.loads(held.decode("utf-8")) if held is not None else None
    except (ValueError, RecursionError):
        return False
    return whole and isinstance(record, dict) and not validate(record, artifacts.SCHEMA) and record["run"] == run \
        and record["outcome"] is None


def later(transport, repo: str, runs: dict, read: list, heads: dict) -> dict:
    """`{finding id: {reported_later, lines_changed}}` of each owned annotation in `recorded`'s list, against its Lens's next
    Run's report over its mapped lines (decision 0185); None where settled, `Unanswered` where a read may yet be whole
    (decision 1994). `runs` is this job's."""
    # `heads`: `posted_on`'s. A Run absent is a head not known; one given None kept none and posted no check run: settled.
    if read is None:
        return None
    if not isinstance(heads, dict):     # a head not known may yet be read: no Run is settled without one (decision 1994)
        raise Unanswered("the Runs' heads are not known")
    out = {}
    for at, run in enumerate(read or ()):
        notes, after = _compared(read, at)
        if after is None:
            out.update({f["id"]: NONE for f in notes})
            continue
        if run["run"] not in heads or after["run"] not in heads:
            raise Unanswered("a compared Run's head is not known")
        if heads.get(run["run"]) is None:     # its annotations are on its check run, so it has a head
            raise Unanswered("run %s has annotations and no head" % run["run"])
        try:
            # A later Run that kept no head and posted no check run has none: nothing is mapped (decision 2068).
            found = None if heads.get(after["run"]) is None else pushed(transport, repo, heads[run["run"]],
                                                                         heads[after["run"]])
        except Answered as answered:
            if answered.status != 404 or runs.get("complete") is not True:
                raise
            found = None     # a head force-pushed away and collected
        shown = after["applied"]
        # A later Run shows all it found only where it uploaded applied/1, each Effect landed and it ended as it should.
        if shown is None or found is None or "effects" not in shown \
                or any(e["state"] not in ("applied", "already_applied") for e in shown["effects"]) \
                or not _reviewed(transport, repo, runs, after["run"]):
            shown = None
        shown = shown and {"findings": _owned(shown)}
        for f in notes:
            out[f["id"]] = _answers(f.get("location") or {}, found, shown)
    return out


def _compared(read: list, at: int):
    """`read[at]`'s annotations, and the Run `later` compares them against; None where it compares them with none."""
    run = read[at]
    notes = [f for f in _owned(run["applied"]) if f["surface"]["type"] == "annotation"]
    # The next content its Lens read: a re-run on the same content is passed over; an unread content tells nothing.
    after = next((r for r in read[at + 1:] if r["lens"] == run["lens"]
                  and r["content_id"] != run["content_id"]), None)
    if not notes or after is None or after["content_id"] is None or run["content_id"] is None:
        return notes, None
    return notes, after


def _answers(where, found, shown) -> dict:
    start, end = _span(where)
    moved = mapped(found.get(where["path"], []), start, end) if found is not None and start is not None else None
    if moved is None:
        return {"reported_later": None, "lines_changed": None}
    lines, changed = moved
    if shown is None:
        return {"reported_later": None, "lines_changed": changed}
    again = lines is not None and any(
        (g.get("location") or {}).get("path") == where["path"] and _span(g.get("location"))[0] is not None
        and _span(g["location"])[0] <= lines[1] and lines[0] <= _span(g["location"])[1] for g in shown["findings"])
    return {"reported_later": again, "lines_changed": changed}


def _owned(applied) -> list:
    """A Run's own Findings: each by its derived id, an annotation on a check run it posted (issue 2075), one that
    landed (decision 2068)."""
    posted = {e["key"] for e in (applied or {}).get("effects", ())
              if e["type"] == "create_check_run" and e["state"] in LANDED}
    return [f for f in (applied or {}).get("findings", ()) if f["id"] == finding_id(f["source"]["lens"], f["surface"])
            and (f["surface"]["type"] != "annotation" or f["surface"]["key"].rpartition(":")[0] in posted)]


def _span(where) -> tuple:
    """A location's first and last lines, `(None, None)` where it has none or they run backwards."""
    start = where.get("start_line") if isinstance(where, dict) else None
    end = where.get("end_line", start) if isinstance(start, int) else None
    return (start, end) if isinstance(end, int) and start <= end else (None, None)


def contents(transport, repo: str, runs: dict, end: dict, found, read) -> dict:
    """`{commit: content id or None}` of each commit a kept opener's thread, not a Run's own, was opened on (decision 2189)."""
    head, final, against = (end.get(k, False) if isinstance(end, dict) else False for k in ("head", "final", "against"))
    if not (isinstance(head, str) and pull.SHA.fullmatch(head)) or not (final is None or isinstance(final, str)
                                                                         and CONTENT.fullmatch(final)) \
            or not (against is None or isinstance(against, str) and pull.SHA.fullmatch(against)) \
            or against is None and final is not None:     # no final is read with no base (decision 2013)
        raise Unanswered("the item's head, final content or base cannot be read")
    if found is None:
        return None
    own = {f["surface"]["key"] for r in read or () if r["applied"] for f in r["applied"].get("findings", ())
           if f["surface"]["type"] == "thread" and f["source"]["kind"] != "human" and f["source"]["lens"] == r["lens"]}
    commits = sorted({p["opened_on"] for t, p in found.items()
                      if p["opened_by"] is not None and p["opened_on"] is not None and t not in own})
    if len(commits) > OPENED:
        return None
    return {c: final if c == head else None if against is None else _opened(transport, repo, runs, against, c)
            for c in commits}


def _opened(transport, repo: str, runs: dict, against: str, commit: str):
    """The content id of `commit` diffed from `against`, held to their compare's counts (P-89)."""
    path = "/repos/%s/compare/%s...%s" % (repo, against, commit)
    answer = transport.send(request("GET", path))
    if answer["status"] == 404:
        gone = transport.send(request("GET", path, accept=DIFF))
        if gone["status"] != 404 or runs.get("complete") is not True:
            raise Unanswered("a compare not found whose diff answers %d" % gone["status"])
        return None     # gone, as both reads say, in the job that listed the Runs whole (decision 1994)
    if answer["status"] != 200:
        raise Answered(answer["status"], "the compare of %s" % commit)
    files = _rows(answer, commit)

    def settle(binary: bool):
        """Unanswered unless the compare a none rests on reads alike twice (decision 2147), each row by a blob."""
        if _rows(transport.send(request("GET", path)), commit) != files or binary and not all(_blobbed(f) for f in files):
            raise Unanswered("the compare of %s moved between reads, or names a file by no blob" % commit)
    if len(files) >= FILES:
        settle(False)
        return None
    shaped = {"head": {"sha": commit}, "base": {"repo": {"full_name": repo}}, "changed_files": len(files),
              "additions": sum(f[1] for f in files), "deletions": sum(f[2] for f in files)}
    # The blobs a binary file's id is made whole from: this one list's, as `pull.named` keeps them, but a removed row's,
    # which names no content after (issue 2195).
    blobs = tuple((f[4] if isinstance(f[4], str) else f[0], f[0], f[3]) for f in files if f[5] != "removed")
    try:
        return _content(transport, shaped, against, settle, blobs)
    except Answered as answered:
        raise Unanswered("the diff of %s answered %d, though its compare was read" % (commit, answered.status)) from None


def _blobbed(f) -> bool:
    """Whether a compare's row names its file by a blob: a whole id, all zeros only where removed, unverified by any
    trial, and a rename or a copy by the path it had (issue 2195)."""
    return isinstance(f[3], str) and pull.BLOB.fullmatch(f[3]) is not None and (f[5] == "removed" or set(f[3]) != {"0"}) \
        and (f[5] not in ("renamed", "copied") or isinstance(f[4], str) and f[4] != "")


def _rows(answer: dict, commit: str) -> list:
    """The compare's files, each its name, counts and blob; `Unanswered` unless read whole."""
    files = answer["body"].get("files") if answer["status"] == 200 and isinstance(answer["body"], dict) else None
    if not isinstance(files, list) or not all(isinstance(f, dict) and isinstance(f.get("filename"), str) and f["filename"] and all(
            type(f.get(k)) is int and f[k] >= 0 for k in ("additions", "deletions")) for f in files) \
            or len({f["filename"] for f in files}) != len(files):
        raise Unanswered("the compare of %s was not read whole" % commit)
    return [(f["filename"], f["additions"], f["deletions"], f.get("sha"), f.get("previous_filename"), f.get("status"))
            for f in files]


def item(transport, repo: str, branch: str, workflows: list, dispatcher: tuple, poller: str, number: int,
         created: str, merged_at, now: str, lenses, owner: str, accounts, end: dict, sleep=time.sleep) -> dict:
    """`recorded`, the owner's `rulings`, `later` on the heads `posted_on` reads, `places` and `override` of one pull
    request, at the job's `now`; `merged_at` None where it closed unmerged. `Unanswered` where a read may yet be whole
    (decision 1994); `opened` against `end`."""
    if not isinstance(end, dict) or type(end.get("number")) is not int or end["number"] != number:
        raise Unanswered("the item's end is not its own")
    floor = records.floor([created], now)
    if floor is None:     # with no floor the list would be read past its slices, and never whole
        raise Unanswered("the item's creation or the job's time is not known")
    # Listed here, with the transport and repo the reads below use: only then is a 404 on a run or a compare lasting.
    runs = records.runs(transport, repo, branch, workflows, dispatcher, sleep=sleep, floor=floor, outcomes=False)
    if runs.get("complete") is not True:     # a Run listed short may yet be read: no settled none is written of it
        raise Unanswered("the item's Runs were not listed whole")
    if runs.get("unidentified") != []:     # one listed under its workflow's name may be this item's, as in `applied`
        raise Unanswered("a Run of the item's list is not yet named")
    read = recorded(transport, repo, runs, number, lenses)
    after = later(transport, repo, runs, read, posted_on(transport, read))
    found = places(transport, repo, number, accounts)
    return {"runs": read, "rulings": rulings(read, owner), "later": after, "places": found,
            "opened": contents(transport, repo, runs, end, found, read),
            "overridden": None if merged_at is None
            else override(transport, repo, branch, poller, number, merged_at, now)}


def _closed_page(transport, repo: str, first: int, after) -> dict:
    """One page of the closed list; `Unanswered` where it is another repo's, has errors or is not a page."""
    owner, _, name = repo.partition("/")
    answer = transport.send(request("POST", "/graphql", body={"query": CLOSED, "variables": {
        "owner": owner, "name": name, "first": first, "after": after}}))
    if answer["status"] != 200:
        raise Answered(answer["status"], "the closed pull requests of %s" % repo)
    limited(answer, "the closed pull requests of %s" % repo)
    body = answer["body"]
    found = body.get("data") if isinstance(body, dict) and "errors" not in body else None
    found = found.get("repository") if isinstance(found, dict) else None
    page = found.get("pullRequests") if isinstance(found, dict) and found.get("nameWithOwner") == repo else None
    if not isinstance(page, dict) or type(page.get("totalCount")) is not int or not isinstance(page.get("nodes"), list) \
            or not isinstance(page.get("pageInfo"), dict) or type(page["pageInfo"].get("hasNextPage")) is not bool \
            or len(page["nodes"]) > first:
        raise Unanswered("the closed pull requests of %s could not be read" % repo)
    return page


def _ended(node) -> bool:
    """Whether a node is a merged or closed pull request whose times read, its update at or after its close."""
    if not isinstance(node, dict) or type(node.get("number")) is not int or node["number"] < 1 or "mergedAt" not in node:
        return False
    merged = node.get("state") == "MERGED"
    times = (node.get("updatedAt"), node.get("closedAt")) + ((node.get("mergedAt"),) if merged else ())
    return node.get("state") in ("MERGED", "CLOSED") and (merged or node.get("mergedAt") is None) \
        and all(_moment(at) for at in times) and times[0] >= max(times[1:])


class _Moved(Unanswered):
    """A closed list that moved while it was walked: a walk again may find it still."""


class PastBound(Unanswered):
    """A closed list that goes on past the pages read and stayed put: no walk again in the call ends it, so the date is
    skipped, and the caller may tell it (decision 2020)."""


# A date `ended` did not read past, the list past its pages and unmoved: its caller tells it `past_bound`.
PAST_BOUND = object()


def listed(transport, repo: str, since: str, sleep=time.sleep) -> list:
    """Every pull request of `repo` that merged or closed and was updated at or after `since`, newest updated first, its
    number, state and times alone checked; `Unanswered` where the list may not be whole (decision 2010)."""
    found, reached = _walked(transport, repo, since, sleep)
    if reached is not None:
        raise PastBound("the closed pull requests of %s go on past the pages read" % repo)
    return found


def _walked(transport, repo: str, since: str, sleep) -> tuple:
    """`_walk`'s `(found, reached)`, walked again while the list moved."""
    if not _moment(since):
        raise Unanswered("the time the closed list is read back to is no time")
    for tried in range(LISTED_TRIES):     # a list that moved may stay put a few seconds later (decision 2018)
        if tried:
            sleep(LISTED_WAIT)
        try:
            return _walk(transport, repo, since)
        except _Moved:
            if tried == LISTED_TRIES - 1:
                raise
    raise Unanswered("the closed list was walked no time")


def _walk(transport, repo: str, since: str) -> tuple:
    """One walk of `listed`: `(found, reached)`, `reached` None where it read back to `since`, else the oldest update
    read, the list going on past the pages read; `_Moved` where the list moved while it was walked."""
    found, seen, count, after, head, last, ended = [], set(), None, None, [], None, False
    for _ in range(LISTED_PAGES):
        page = _closed_page(transport, repo, LISTED, after)
        count = page["totalCount"] if count is None else count
        if page["totalCount"] != count or len(seen) + len(page["nodes"]) > count:
            raise _Moved("the closed pull requests of %s were counted twice apart, or past their count" % repo)
        for node in page["nodes"]:
            if not _ended(node):
                raise Unanswered("a closed pull request of %s cannot be read" % repo)
            if node["number"] in seen or last is not None and node["updatedAt"] > last:
                raise _Moved("the closed pull requests of %s were not listed once each, newest first" % repo)
            if not head or head[-1][1] == head[0][1]:     # the nodes tied with the top, and the one after them
                head.append((node["number"], node["updatedAt"]))
            seen.add(node["number"])
            last = node["updatedAt"]
            ended = ended or last < since     # the rest of its page is still held to the order
            if not ended:
                found.append(node)
        if ended:
            return _unmoved(transport, repo, count, head, found), None
        after = page["pageInfo"].get("endCursor")
        if not page["pageInfo"]["hasNextPage"]:
            if len(seen) != count:
                raise _Moved("the closed pull requests of %s were fewer than counted" % repo)
            return _unmoved(transport, repo, count, head, found), None
        if not isinstance(after, str) or not after:
            raise Unanswered("the closed pull requests of %s name no next page" % repo)
    if len(seen) == LISTED * LISTED_PAGES and len(seen) < count:     # every page full, and more counted
        return _unmoved(transport, repo, count, head, found), last
    raise Unanswered("the closed pull requests of %s were listed short of the pages read" % repo)


def _unmoved(transport, repo: str, count: int, head: list, found: list) -> list:
    """`found`, once a re-read of the list's head gives the walk's count and `head`. A pull request updated during the
    walk moves to the top, past the pages read (trials/P-102.json); in the top's second it may sit below it."""
    if len(head) > LISTED:
        raise Unanswered("the closed pull requests of %s tie past a page at the top" % repo)
    page = _closed_page(transport, repo, max(1, len(head)), None)
    again = [(n["number"], n["updatedAt"]) if _ended(n) else None for n in page["nodes"]]
    if None in again:
        raise Unanswered("a closed pull request of %s cannot be read again" % repo)
    if page["totalCount"] != count or again != head:
        raise _Moved("the closed pull requests of %s moved while they were listed" % repo)
    return found


def ended_on(transport, repo: str, date: str, sleep=time.sleep) -> list:
    """`{number, created, ended, merged_at, final, head, base}` of each pull request merged, by `mergedAt`, or closed
    unmerged, by `closedAt`, on the UTC `date`; `final` None if unread (decision 2013). `Unanswered` where it
    may yet be whole; `against` is `final`'s base."""
    got = _by_date(transport, repo, [date], sleep)[date]
    if got is PAST_BOUND:
        raise PastBound("the closed pull requests of %s go on past the pages read before %s" % (repo, date))
    if isinstance(got, Unanswered):
        raise got
    return got


def ended(transport, repo: str, dates: list, sleep=time.sleep) -> dict:
    """`{date: ended_on's list, or PAST_BOUND}` of each UTC date of `dates`, from one walk to the oldest (issue
    2025). A date that may yet be read is left out alone; `Unanswered` where the walk or a date may not be."""
    return {date: got for date, got in _by_date(transport, repo, dates, sleep).items() if not isinstance(got, Unanswered)}


def _by_date(transport, repo: str, dates: list, sleep) -> dict:
    """`ended`, each date left out there given its `Unanswered`."""
    spans = {}
    for date in dates:
        try:
            day = datetime.date.fromisoformat(date)
            if day.isoformat() != date:     # as each Python reads it: 3.11 reads more forms than 3.9
                raise ValueError(date)
            spans[date] = tuple("%sT00:00:00Z" % at.isoformat() for at in (day, day + datetime.timedelta(days=1)))
        except (TypeError, ValueError, OverflowError):
            raise Unanswered("the date the closed pull requests ended on is no date") from None
    if not spans:
        return {}
    nodes, reached = _walked(transport, repo, min(since for since, _ in spans.values()), sleep)
    # A date is whole where the walk read past its first second: an update tied with the last read may go on past it.
    out = {date: [] if reached is None or since > reached else PAST_BOUND for date, (since, _) in spans.items()}
    for node in nodes:
        merged = node["state"] == "MERGED"
        at = node["mergedAt"] if merged else node["closedAt"]
        for date, (since, until) in spans.items():
            if since <= at < until and isinstance(out[date], list):
                try:
                    out[date].append(_item(transport, repo, node, at, merged))
                except Unanswered as unanswered:
                    out[date] = unanswered
    return out


def _item(transport, repo: str, node: dict, at: str, merged: bool) -> dict:
    created, base = node.get("createdAt"), node.get("baseRefName")
    if not _moment(created) or created > at \
            or not isinstance(base, str) or not BRANCH.fullmatch(base):
        raise Unanswered("a closed pull request's creation or base branch cannot be read")
    against = _against(node, merged)
    return {"number": node["number"], "created": created, "ended": "merged" if merged else "closed",
            "merged_at": node["mergedAt"], "final": _final(transport, repo, node, against),
            "head": node.get("headRefOid"), "base": base, "against": against}


def _against(node: dict, merged: bool):
    """The commit `final` is read against: its merge commit's first parent, or `baseRefOid` if unmerged; None where the
    merge settles none (decision 2013)."""
    head = node.get("headRefOid")
    if not isinstance(head, str) or not pull.SHA.fullmatch(head):
        raise Unanswered("a closed pull request's head cannot be read")
    if merged:
        commit = node.get("mergeCommit", False)
        if commit is None:
            return None     # merged with no merge commit GitHub names
        parents = commit.get("parents") if isinstance(commit, dict) else None
        parents = parents.get("nodes") if isinstance(parents, dict) else None
        if not isinstance(parents, list) or len(parents) > 1 or not isinstance(commit.get("oid"), str) \
                or not pull.SHA.fullmatch(commit["oid"]) or not all(isinstance(p, dict) for p in parents):
            raise Unanswered("a merged pull request's merge commit cannot be read")
        if not parents or commit["oid"] == head:
            return None     # no first parent to read the diff from, or the head itself merged by a fast forward
        base = parents[0].get("oid")
    else:
        base = node.get("baseRefOid")
    if not isinstance(base, str) or not pull.SHA.fullmatch(base):
        raise Unanswered("a closed pull request's base commit cannot be read")
    return base


def _final(transport, repo: str, node: dict, base):
    """The content id of the head's diff from `base`; None where it never can be read (decision 2013)."""
    if base is None:
        return None
    head = node["headRefOid"]
    shaped = {"head": {"sha": head}, "base": {"repo": {"full_name": repo}}, "changed_files": node.get("changedFiles"),
              "additions": node.get("additions"), "deletions": node.get("deletions")}
    try:
        return _content(transport, shaped, base)
    except Answered:     # the diff's 404, which alone a strict read raises so
        gone = transport.send(request("GET", "/repos/%s/compare/%s...%s" % (repo, base, head)))     # as `pushed` reads it
        if gone["status"] != 404:
            raise Unanswered("a diff not found whose compare answers %d" % gone["status"]) from None
        return None


def _content(transport, shaped: dict, base: str, settle=None, blobs=None):
    """The content id of `shaped`'s head diffed from `base`, held to its counts; None where settled (decision 2013)."""
    read = pull.diff(transport, shaped, base, strict=True, rows=blobs)
    # Its counts first: a diff at odds is read twice before either rule settles it (decision 2147).
    if read["complete"] is not True:
        try:
            again = pull.diff(transport, shaped, base, strict=True, rows=blobs)
        except Answered:     # served a moment before: no commit gone
            raise Unanswered("a diff read once and then not found") from None
        if again["content_id"] != read["content_id"]:
            raise Unanswered("a closed pull request's diff disagrees with its counts, not alike twice")
        if settle is not None:
            settle(bool(read.get("uncut")))
        return None     # read twice alike, and at odds with its counts
    if read.get("uncut"):
        if settle is not None:
            settle(True)
        return None     # a binary file the compare's files, read whole, name no row of
    return read["content_id"]
