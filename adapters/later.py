"""What the later merges of a merge M show of it, for the `later` line of `controller/outcomes.py` (design section 8.7,
issue 1675; trial P-86): which reverted M, which reached M's lines or a Finding's, and which fixed M forward. Each of
the three answers carries a flag; an answer not whole is None, never told as absent (decision 2474).

The caller lists the later merges, from `closed.listed`; each diff is a compare of a merge's parent and its commit, as
`closed.compared` reads it. A revert is told by content, asked only of a merge whose counts are M's swapped. A fix is
told by place and a person's label: closing references read whole, an issue created after M, and the latest event of
the defect label made by a User who can write, no App acting. No message, title, body or comment is read.
"""
from __future__ import annotations

import datetime
import re

from adapters import closed, timeline
from adapters.github import Unanswered, request
from kernel import gate

WINDOW = 60 * 86400     # seconds after M in which a later merge counts (design section 8.7)
BOUND = 3000     # later merges of one M read at most; more is not whole (the Maintainer's to set)
REFS, LABELS = 25, 50     # closing references on their one page, and an issue's labels; more is not whole
SHA = re.compile(r"[0-9a-f]{40}")
QUERY = """query LaterClosing($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      closingIssuesReferences(first: %d) {
        totalCount
        pageInfo { hasNextPage }
        nodes { number createdAt repository { nameWithOwner } labels(first: %d) { totalCount nodes { name } } }
      }
    }
  }
}""" % (REFS, LABELS)


def _parsed(text: str):
    """`{path: (removed, added, kind)}` of a diff, each side its lines' text in order, `kind` one of text, created,
    deleted or binary; None for a diff that cannot be read, or renames."""
    files, path, old, new = {}, None, 0, 0
    for line in text.split("\n"):
        if old or new:
            mark = line[:1]
            if mark == "\\":
                continue
            if mark not in (" ", "-", "+"):
                return None
            old, new = old - (mark != "+"), new - (mark != "-")
            if mark != " ":
                files[path][0 if mark == "-" else 1].append(line[1:])
            continue
        if line.startswith("diff --git "):
            named = closed.GIT.fullmatch(line)
            if named is None or named.group(1) != named.group(2) or named.group(2) in files:
                return None
            path = named.group(2)
            files[path] = ([], [], "text")
            continue
        if not line or line.startswith("\\"):
            continue
        if path is None:
            return None
        hunk = closed.HEADER.match(line)
        if hunk:
            old, new = [1 if n is None else int(n) for n in hunk.group(2, 4)]
        elif line.startswith(("new file mode", "deleted file mode")):
            files[path] = files[path][:2] + ("created" if line.startswith("new") else "deleted",)
        elif line.startswith("Binary files "):
            files[path] = files[path][:2] + ("binary",)
    return None if old or new else files


def sides(text: str):
    """`{path: (removed lines, added lines)}` of a diff, a created or deleted file read too, a binary file None; None
    for a diff that cannot be read."""
    found = _parsed(text)
    return None if found is None else _sides(found)


def _sides(shapes: dict) -> dict:
    return {p: None if f[2] == "binary" else f[:2] for p, f in shapes.items()}


def inverse(ours: dict, theirs: dict) -> bool:
    """Whether diff `theirs` is the exact inverse of `ours`: the same files, each one's removed lines the other's
    added lines and the reverse, as sequences. An empty diff is the inverse of none."""
    return bool(ours) and set(ours) == set(theirs) and all(
        ours[p] is not None and theirs[p] is not None and ours[p][0] == theirs[p][1] and ours[p][1] == theirs[p][0]
        for p in ours)


def reached(hunks: list, lines: list) -> tuple:
    """`(carried, reached)`: the new numbers of `lines` a diff's hunks keep, and those of `lines` they reach: one
    removed or replaced, or one a line is put next to. A line only moved is not reached."""
    held, carried, hit, o, n = set(lines), [], set(), 1, 1
    for first, born, marks in hunks:
        carried += [line + born - first for line in sorted(held) if o <= line < first]
        o, n, put = first, born, False
        for mark in marks:
            if mark == "+":
                hit.update({o - 1} & held)
                n, put = n + 1, True
                continue
            if put and o in held or mark == "-" and o in held:
                hit.add(o)
            if mark == " " and o in held:
                carried.append(n)
            o, n, put = o + 1, n + (mark == " "), False
        if put and o in held:
            hit.add(o)
    carried += [line + n - o for line in sorted(held) if line >= o]
    return carried, sorted(hit)


def _hunks(found: dict, shapes: dict) -> dict:
    """Each file's hunks, a created or deleted file's one hunk of its lines, a file of a mode change alone none; None
    for a file whose lines cannot be placed."""
    out = {}
    for path, (removed, added, kind) in shapes.items():
        if found.get(path) is not None:
            out[path] = found[path]
        elif kind in ("created", "deleted"):
            out[path] = [(1, 1, ["+"] * len(added) if kind == "created" else ["-"] * len(removed))]
        else:
            out[path] = [] if kind == "text" and not removed and not added else None
    return out


def _diff(transport, repo: str, parent: str, sha: str, held: dict):
    """`(sides, hunks)` of a merge's diff, read once a job; None where it never can be read (decision 1997)."""
    if (parent, sha) not in held:
        got = closed.compared(transport, repo, parent, sha)
        shapes = None if got is None else _parsed(got[0])
        held[(parent, sha)] = None if shapes is None else (_sides(shapes), _hunks(got[1], shapes))
    return held[(parent, sha)]


def _forward(hunks: dict, tracks: dict):
    """`(tracks, hit)`: lines `{path: lines}` mapped past a diff, and the `(path, line)` it reached; None where a file
    tracked cannot be placed."""
    moved, hit = {}, set()
    for path, lines in tracks.items():
        if path not in hunks:
            moved[path] = lines
            continue
        if hunks[path] is None:
            return None
        moved[path], touched = reached(hunks[path], lines)
        hit.update((path, line) for line in touched)
    return moved, hit


def _added(hunks: list) -> list:
    lines, n = [], 0
    for _, born, marks in hunks:
        n = born
        for mark in marks:
            if mark == "+":
                lines.append(n)
            n += mark != "-"
    return lines


def _at(when: str) -> datetime.datetime:
    return datetime.datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ")


COUNTS = ("changed_files", "additions", "deletions")


def _given(merged: dict, after: list, spans: list, now: str) -> None:
    """Refuses a read before M's window has closed, or later merges outside it, on another base, out of order or named
    twice; merges of one second may come in either order, the chain holding them."""
    for one in [merged] + after:
        if not (isinstance(one, dict) and type(one.get("number")) is int and closed._moment(one.get("merged_at"))
                and all(isinstance(one.get(k), str) and SHA.fullmatch(one[k]) for k in ("merge_commit", "parent"))
                and all(type(one.get(k)) is int and one[k] >= 0 for k in COUNTS)
                and isinstance(one.get("base"), str) and one["base"]):
            raise Unanswered("a merge is given that cannot be read")
    if not closed._moment(now) or (_at(now) - _at(merged["merged_at"])).total_seconds() < WINDOW:
        raise Unanswered("the window of merge %d has not closed" % merged["number"])
    last, seen = merged, set()
    for f in after:
        if f["base"] != merged["base"] or f["merged_at"] < last["merged_at"] or f["merged_at"] == merged["merged_at"] \
                or (_at(f["merged_at"]) - _at(merged["merged_at"])).total_seconds() > WINDOW \
                or seen & {f["number"], f["merge_commit"]} or f["number"] == merged["number"]:
            raise Unanswered("merge %d is not a later merge of merge %d" % (f["number"], merged["number"]))
        last = f
        seen |= {f["number"], f["merge_commit"]}
    if not all(isinstance(s, (list, tuple)) and len(s) == 3 and isinstance(s[0], str)
               and all(type(n) is int for n in s[1:]) and 1 <= s[1] <= s[2] for s in spans):
        raise Unanswered("a Finding's lines cannot be read")


def _stands(events: list, label: str, accounts: timeline.Accounts) -> tuple:
    """`(listed, a person's)`: whether the label stands after the timeline, by its latest event, a removal first in a
    second, and whether a User who can write placed it, with no App acting for them."""
    found = []
    for event in events:
        event = timeline._object(event, "the timeline")
        if event.get("event") in timeline.LABELS:
            name = event.get("label").get("name") if isinstance(event.get("label"), dict) else None
            if not isinstance(name, str) or not name:
                raise Unanswered("a label event names no label")
            if name == label:
                found.append((timeline._time(event.get("created_at")), event["event"] == "labeled", event))
    if not found:
        return False, False
    last = sorted(found, key=lambda f: f[:2])[-1]
    if not last[1]:
        return False, False
    return True, gate.is_person(accounts.acted(last[2]))


def _defect(transport, repo: str, number: int, label: str, since: str, accounts: timeline.Accounts) -> tuple:
    """`(issue, fixed)`: the lowest issue merge `number` closes that is a defect, created after `since` and labelled by a
    person; `fixed` None where that never can be read whole."""
    owner, name = repo.split("/")
    answer = transport.send(request("POST", "/graphql", body={"query": QUERY, "variables": {
        "owner": owner, "name": name, "number": number}}))
    body = answer["body"] if isinstance(answer["body"], dict) and not answer["body"].get("errors") else {}
    refs = body
    for key in ("data", "repository", "pullRequest", "closingIssuesReferences"):
        refs = refs.get(key) if isinstance(refs, dict) else None
    if answer["status"] != 200 or not isinstance(refs, dict) or not isinstance(refs.get("nodes"), list) \
            or type(refs.get("totalCount")) is not int or not isinstance(refs.get("pageInfo"), dict) \
            or type(refs["pageInfo"].get("hasNextPage")) is not bool:
        raise Unanswered("the closing references of %d answered %d" % (number, answer["status"]))
    nodes = refs["nodes"]
    if refs["pageInfo"]["hasNextPage"] or refs["totalCount"] != len(nodes):
        return None, None
    numbers = [n.get("number") if isinstance(n, dict) else None for n in nodes]
    if len(set(numbers)) != len(numbers) or not all(type(n) is int and n >= 1 for n in numbers):
        return None, None
    unknown = False
    for node in sorted(nodes, key=lambda n: n["number"]):
        labels = node.get("labels") if isinstance(node.get("labels"), dict) else {}
        names = labels.get("nodes")
        owned = node["repository"].get("nameWithOwner") if isinstance(node.get("repository"), dict) else None
        if owned != repo or not isinstance(names, list) \
                or labels.get("totalCount") != len(names):
            unknown = True
            continue
        if not closed._moment(node.get("createdAt")) or not all(isinstance(n, dict) and isinstance(n.get("name"), str)
                                                              for n in names):
            raise Unanswered("issue %s cannot be read" % node["number"])
        if node["createdAt"] <= since:
            continue
        events, whole, cut = timeline.bounded(transport, {"number": node["number"], "base": {"repo": {"full_name": repo}}})
        if cut:
            unknown = True
            continue
        if not whole:
            raise Unanswered("the timeline of issue %d was not read whole" % node["number"])
        listed, person = _stands(events, label, accounts)
        if listed != any(n["name"] == label for n in names):
            raise Unanswered("the labels of issue %d are at odds with its timeline" % node["number"])
        if person:
            return (None, None) if unknown else (node["number"], True)
    return None, None if unknown else False


def read(transport, repo: str, merged: dict, after: list, spans: list, defect_label, accounts, now: str, held: dict):
    """The later merges' facts of `merged`, `{complete, measured, lines, by}`; None where M's own diff never can be
    read. `Unanswered` where a read may yet be whole, so the date is skipped (decision 1994)."""
    _given(merged, after, spans, now)
    mine = _diff(transport, repo, merged["parent"], merged["merge_commit"], held)
    if mine is None:
        return None
    ours, hunks = mine
    measured = defect_label is not None
    # A file M changed whose lines cannot be placed leaves M's lines untold from the start.
    # M's counts, as the caller lists them, are held to its diff before any F is told a revert by them.
    told = [len(ours), sum(len(s[1]) for s in ours.values() if s),
            sum(len(s[0]) for s in ours.values() if s)] == [merged[k] for k in COUNTS]
    complete = {"reverted": told,
                "lines": all(h is not None or ours[p] is None or not ours[p][1] for p, h in hunks.items()),
                "defect": measured}
    complete["defect"] = complete["defect"] and complete["lines"]
    tracks = {p: _added(h) for p, h in hunks.items() if h is not None and ours[p] is not None}
    lines = sum(map(len, tracks.values()))
    places = [{path: list(range(start, end + 1))} for path, start, end in spans]
    if len(after) > BOUND:
        complete, after = {k: False for k in complete}, after[:BOUND]
    by, chained = [], merged["merge_commit"]
    for f in after:
        if f["parent"] != chained:     # a commit that is no listed merge moved lines unseen
            complete["lines"] = complete["defect"] = False
        chained = f["merge_commit"]
        swapped = told and [f[k] for k in COUNTS] == [merged[k] for k in ("changed_files", "deletions",
                                                                                           "additions")]
        mapping = complete["lines"]
        theirs = _diff(transport, repo, f["parent"], f["merge_commit"], held) if swapped or mapping else None
        entry = {"number": f["number"], "reverted": False, "reached": None, "at": [None] * len(spans),
                 "issue": None, "defect": None}
        if swapped:
            entry["reverted"] = None if theirs is None or None in ours.values() else inverse(ours, theirs[0])
            complete["reverted"] = complete["reverted"] and entry["reverted"] is not None
        moved = _forward(theirs[1], tracks) if mapping and theirs is not None else None
        again = [_forward(theirs[1], place) for place in places] if moved is not None else []
        if moved is None or None in again:
            complete["lines"] = complete["defect"] = False
        else:
            tracks, hit = moved
            entry["reached"], entry["at"] = len(hit), [bool(a[1]) for a in again]
            places = [a[0] for a in again]
        if complete["defect"] and entry["reached"] and entry["reverted"] is not True:
            entry["issue"], entry["defect"] = _defect(transport, repo, f["number"], defect_label, merged["merged_at"],
                                                      accounts)
            complete["defect"] = entry["defect"] is not None
        elif complete["defect"]:
            entry["defect"] = False
        if entry["reverted"] is not False or entry["reached"] or True in entry["at"] or mapping and (
                entry["reached"] is None or measured and entry["defect"] is None):
            by.append(entry)
    return {"complete": complete, "measured": measured, "lines": lines, "by": by}
