"""What the later merges of a merge M show of it, for the `later` line of `controller/outcomes.py` (design section 8.7,
issue 1675; trial P-86): which reverted M, which reached M's lines or a Finding's, and which fixed M forward. Each of
the three answers has a flag; one not whole is None, never told as absent (decision 2474).

The caller lists the later merges, from `closed.listed`; each diff is the compare of a merge's parent and commit, by
`closed.compared`. A revert is told by content, asked only of a merge whose counts are M's swapped. A fix is
told by place and a person's label: an issue of the repo created after M that it closes, carrying the defect label a
writing User put, no App acting. A closing reference, from the author's keyword or a hand link, is trusted only so. No
message, title or comment is read.
"""
from __future__ import annotations

import datetime
import re

from adapters import closed, timeline
from adapters.github import Answered, Unanswered, limited, request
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
    """`(carried, reached)`: the new numbers of `lines` a diff's hunks keep, and those they reach: one removed, or beside
    an insertion alone; a replacement reaches no neighbour, and a line only moved none."""
    held, carried, hit, o, n = set(lines), [], set(), 1, 1
    for first, born, marks in hunks:
        carried += [line + born - first for line in sorted(held) if o <= line < first]
        o, n, replacing = first, born, False
        for mark in marks:
            if mark == "+":
                hit.update(set() if replacing else {o - 1, o} & held)
                n += 1
                continue
            if mark == " " and o in held:
                carried.append(n)
            elif mark == "-" and o in held:
                hit.add(o)
            o, n, replacing = o + 1, n + (mark == " "), mark == "-"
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
    pair = ("diff", repo.lower(), parent, sha)     # a pair of commits is one repo's
    if pair not in held:
        got = closed.compared(transport, repo, parent, sha)
        shapes = None if got is None else _parsed(got[0])
        held[pair] = None if shapes is None else (_sides(shapes), _hunks(got[1], shapes))
    return held[pair]


def _forward(hunks: dict, tracks: dict):
    """`(tracks, hit)`: lines `{path: lines}` mapped past a diff, and the `(path, line)` it reached; None where a file
    tracked cannot be placed."""
    moved, hit = {}, set()
    for path, lines in tracks.items():
        if path not in hunks or not lines:     # a file with no lines left has none to place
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
    twice, M too; one of M's own second is later only by the chain."""
    for one in [merged] + after:
        if not (isinstance(one, dict) and type(one.get("number")) is int and closed._moment(one.get("merged_at"))
                and all(isinstance(one.get(k), str) and SHA.fullmatch(one[k]) for k in ("merge_commit", "parent"))
                and all(type(one.get(k)) is int and one[k] >= 0 for k in COUNTS)
                and isinstance(one.get("base"), str) and one["base"]):
            raise Unanswered("a merge is given that cannot be read")
    if not closed._moment(now) or (_at(now) - _at(merged["merged_at"])).total_seconds() < WINDOW:
        raise Unanswered("the window of merge %d has not closed" % merged["number"])
    last, seen = merged, {merged["number"], merged["merge_commit"]}
    for f in after:
        if f["base"] != merged["base"] or f["merged_at"] < last["merged_at"] \
                or f["merged_at"] == merged["merged_at"] and f["parent"] not in seen \
                or (_at(f["merged_at"]) - _at(merged["merged_at"])).total_seconds() > WINDOW \
                or seen & {f["number"], f["merge_commit"]}:
            raise Unanswered("merge %d is not a later merge of merge %d" % (f["number"], merged["number"]))
        last = f
        seen |= {f["number"], f["merge_commit"]}
    if not all(isinstance(s, (list, tuple)) and len(s) == 3 and isinstance(s[0], str)
               and all(type(n) is int for n in s[1:]) and 1 <= s[1] <= s[2] for s in spans):
        raise Unanswered("a Finding's lines cannot be read")


def _labels(events: list) -> list:
    """`[(at, event)]`: a timeline's label events, each read: an object of a kind, naming its label, its actor, a
    User by a login GitHub gives, and any App, at a time that can be read, each label's in order."""
    out, last = [], {}
    for event in events:
        event = timeline._kind(timeline._object(event, "the timeline"))
        if event["event"] in timeline.LABELS:
            name = event.get("label").get("name") if isinstance(event.get("label"), dict) else None
            if not isinstance(name, str) or not name:
                raise Unanswered("a label event names no label")
            login, _, kind = timeline.Accounts.account(event.get("actor"))     # who put it, read before holding
            if kind == "User":
                timeline._user(login)
            timeline.via_app(event)
            at = timeline._time(event.get("created_at"))
            if at < last.get(name, at):
                raise Unanswered("a label's events are out of time order")
            last[name] = at
            out.append((at, event))
    return out


def _stands(labelled: list, label: str, accounts: timeline.Accounts):
    """Whether a writing User, no App acting, put the label at its last event; None where none is."""
    found = [(at, event) for at, event in labelled if event["label"]["name"] == label]
    if not found or found[-1][1]["event"] != "labeled":
        return None
    return gate.is_person(accounts.acted(found[-1][1]))


def _issue(node, repo: str) -> tuple:
    """`(repo, number)` of a closing reference, the repo without case."""
    labels = node.get("labels") if isinstance(node, dict) else None
    owned = node.get("repository") if isinstance(node, dict) else None
    if not (isinstance(labels, dict) and isinstance(labels.get("nodes"), list) and type(labels.get("totalCount")) is int
            and all(isinstance(n, dict) and isinstance(n.get("name"), str) for n in labels["nodes"])
            and isinstance(owned, dict) and isinstance(owned.get("nameWithOwner"), str)
            and type(node.get("number")) is int and node["number"] >= 1 and closed._moment(node.get("createdAt"))):
        raise Unanswered("a closing reference of %s cannot be read" % repo)
    return owned["nameWithOwner"].lower(), node["number"]


def _references(transport, repo: str, number: int, held: dict) -> tuple:
    """`(refs, keys)`: merge `number`'s closing references as GitHub answers, read once a job, or again until read.
    Each M passes over them by its own time, so the answer is held, not what an M made of it."""
    kept = ("references", repo.lower(), number)     # a number is one repo's
    if kept in held:
        return held[kept]
    owner, name = repo.split("/")
    answer = transport.send(request("POST", "/graphql", body={"query": QUERY, "variables": {
        "owner": owner, "name": name, "number": number}}))
    if answer["status"] != 200:
        raise Answered(answer["status"], "the closing references of %d" % number)
    limited(answer, "the closing references of %d" % number)
    refs = answer["body"] if isinstance(answer["body"], dict) and not answer["body"].get("errors") else {}
    for key in ("data", "repository", "pullRequest", "closingIssuesReferences"):
        refs = refs.get(key) if isinstance(refs, dict) else None
    if not isinstance(refs, dict) or not isinstance(refs.get("nodes"), list) \
            or type(refs.get("totalCount")) is not int or not isinstance(refs.get("pageInfo"), dict) \
            or type(refs["pageInfo"].get("hasNextPage")) is not bool:
        raise Unanswered("the closing references of %d could not be read" % number)
    read = refs, [_issue(node, repo) for node in refs["nodes"]]
    nodes, more = refs["nodes"], refs["pageInfo"]["hasNextPage"]
    if len(set(read[1])) == len(nodes) <= REFS and (len(nodes) == REFS < refs["totalCount"] if more else
                                                     refs["totalCount"] == len(nodes)):
        held[kept] = read     # whole, or a full page cut at the bound; one at odds with itself is asked again
    return read


def _defect(transport, repo: str, number: int, label: str, since: str, accounts: timeline.Accounts,
            held: dict) -> tuple:
    """`(issue, fixed)`: the lowest issue of the repo merge `number` closes, created after `since`, carrying the label a
    person put; `(None, None)` where never whole."""
    refs, keys = _references(transport, repo, number, held)
    nodes = refs["nodes"]
    if refs["pageInfo"]["hasNextPage"] or refs["totalCount"] != len(nodes) or len(set(keys)) != len(keys):
        return None, None
    for (owned, issue), node in sorted(zip(keys, nodes), key=lambda k: k[0][1]):
        if owned != repo.lower() or node["createdAt"] <= since:
            continue     # another repo's issue, or one made before M, is passed over
        if node["labels"]["totalCount"] != len(node["labels"]["nodes"]):
            return None, None
        if label not in [n["name"] for n in node["labels"]["nodes"]]:
            continue
        listed = ("timeline", repo.lower(), issue)     # held once read whole, or cut; any other is asked again
        if listed not in held:
            events, whole, cut = timeline.bounded(transport, {"number": issue, "base": {"repo": {"full_name": repo}}})
            if not whole and not cut:
                raise Unanswered("the timeline of issue %d was not read whole" % issue)
            held[listed] = (None if cut else _labels(events)), cut
        labelled, cut = held[listed]
        person = None if cut else _stands(labelled, label, accounts)
        if person is None:
            return None, None
        if person:
            return issue, True
    return None, False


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
    blind = None in ours.values() or not any(s[0] or s[1] for s in ours.values())     # no lines to invert
    placed = all(h is not None or ours[p] is None or not ours[p][1] for p, h in hunks.items())
    # Where M's counts are not its diff's, no revert is asked and no fix measured.
    complete = {"reverted": told, "lines": placed, "defect": measured and placed and told}
    tracks = {p: _added(h) for p, h in hunks.items() if h is not None and ours[p] is not None}
    lines = sum(map(len, tracks.values())) if placed else None
    places = [{path: list(range(start, end + 1))} for path, start, end in spans]
    # Past the bound, the merges within it are still read; no flag holds.
    whole, after = len(after) <= BOUND, after[:BOUND]
    by, chained = [], merged["merge_commit"]
    for f in after:
        if f["parent"] != chained:     # a commit that is no listed merge moved lines unseen
            complete["lines"] = complete["defect"] = False
        chained = f["merge_commit"]
        swapped = told and [f[k] for k in COUNTS] == [merged[k] for k in ("changed_files", "deletions",
                                                                                           "additions")]
        mapping = complete["lines"]
        theirs = _diff(transport, repo, f["parent"], f["merge_commit"], held) if swapped or mapping else None
        entry = {"number": f["number"], "reverted": False if told else None, "reached": None,
                 "at": [None] * len(spans), "issue": None, "defect": None}
        if swapped:
            entry["reverted"] = None if theirs is None or blind else inverse(ours, theirs[0])
            complete["reverted"] = complete["reverted"] and entry["reverted"] is not None
        moved = _forward(theirs[1], tracks) if mapping and theirs is not None else None
        again = [_forward(theirs[1], place) for place in places] if moved is not None else []
        if moved is None or None in again:
            complete["lines"] = complete["defect"] = False
        else:
            tracks, hit = moved
            entry["reached"], entry["at"] = len(hit), [bool(a[1]) for a in again]
            places = [a[0] for a in again]
        if not measured or entry["reached"] is None:
            pass
        elif not entry["reached"] or entry["reverted"] is True:
            entry["defect"] = False
        elif entry["reverted"] is None:
            complete["defect"] = False     # where its revert is untold, so is its fix
        else:
            entry["issue"], entry["defect"] = _defect(transport, repo, f["number"], defect_label, merged["merged_at"],
                                                      accounts, held)
            complete["defect"] = complete["defect"] and entry["defect"] is not None
        if swapped and entry["reverted"] is not False or entry["reached"] or True in entry["at"] \
                or mapping and entry["reached"] is None:
            by.append(entry)
    return {"complete": {k: v and whole for k, v in complete.items()}, "measured": measured, "lines": lines, "by": by}
