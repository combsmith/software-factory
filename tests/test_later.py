"""The later merges of a merge, as `adapters/later.py` reads them (issue 1675, design section 8.7; decision 2474)."""
import datetime
import hashlib
import json
import pathlib
import re
import unittest
from unittest import mock

from adapters import github, later, timeline
from adapters.github import Answered, Unanswered
from controller import outcome_reads

REPO = "combsmith/example"
AT = "2026-12-01T10:00:00Z"     # M merged
NOW = "2027-01-30T10:00:00Z"     # sixty days after, the window closed
MAINTAINER = {"login": "maint", "id": 7, "type": "User"}
TRIAGER = {"login": "triager", "id": 8, "type": "User"}


def sha(name: str) -> str:
    return hashlib.sha1(name.encode()).hexdigest()


def text(path: str, *hunks) -> tuple:
    """A file's diff and its compare entry: each hunk `(old start, new start, lines)` as git heads it."""
    out = "diff --git a/%s b/%s\nindex 1111111..2222222 100644\n--- a/%s\n+++ b/%s\n" % (path, path, path, path)
    adds = dels = 0
    for o, n, lines in hunks:
        old, new = sum(x[0] != "+" for x in lines), sum(x[0] != "-" for x in lines)
        out += "@@ -%d,%d +%d,%d @@\n" % (o, old, n, new) + "".join(x + "\n" for x in lines)
        adds, dels = adds + sum(x[0] == "+" for x in lines), dels + sum(x[0] == "-" for x in lines)
    return out, {"filename": path, "additions": adds, "deletions": dels}


def created(path: str, *lines) -> tuple:
    out = "diff --git a/%s b/%s\nnew file mode 100644\nindex 0000000..1111111\n--- /dev/null\n+++ b/%s\n" \
          "@@ -0,0 +1,%d @@\n" % (path, path, path, len(lines)) + "".join("+%s\n" % x for x in lines)
    return out, {"filename": path, "additions": len(lines), "deletions": 0}


def deleted(path: str, *lines) -> tuple:
    out = "diff --git a/%s b/%s\ndeleted file mode 100644\nindex 1111111..0000000\n--- a/%s\n+++ /dev/null\n" \
          "@@ -1,%d +0,0 @@\n" % (path, path, path, len(lines)) + "".join("-%s\n" % x for x in lines)
    return out, {"filename": path, "additions": 0, "deletions": len(lines)}


def binary(path: str) -> tuple:
    out = "diff --git a/%s b/%s\nindex 1111111..2222222 100644\nBinary files a/%s and b/%s differ\n" % (
        path, path, path, path)
    return out, {"filename": path, "additions": 0, "deletions": 0}


class Fake:
    """GitHub as these tests need it: compares, closing references, issue timelines and permissions."""

    def __init__(self):
        self.compares, self.refs, self.timelines, self.asked = {}, {}, {}, []
        self.permissions = {"maint": "write", "triager": "triage"}

    def send(self, request):
        self.asked.append(request)
        path = request["path"]
        if path == "/graphql":
            number, asked = request["body"]["variables"]["number"], request["body"]["variables"]
            if "%s/%s" % (asked["owner"], asked["name"]) != REPO:     # another repo's are only those a test gave it
                return self.refs[("%s/%s" % (asked["owner"], asked["name"]), number)]
            return self.refs.get(number) or self.closes(number) or self.refs[number]
        compare = re.fullmatch(r"/repos/([^/]+/[^/]+)/compare/(\w+)\.\.\.(\w+)", path)
        if compare:     # another repo's answers are only those a test gave it
            repo, pair = compare.group(1), compare.groups()[1:]
            files, diff = self.compares.get(pair, ([], "")) if repo == REPO else self.compares[(repo,) + pair]
            if request["accept"] == "application/vnd.github.diff":
                return diff if isinstance(diff, dict) else {"status": 200, "body": diff, "headers": {}}
            return {"status": 200, "headers": {}, "body": {
                "status": "ahead", "behind_by": 0, "merge_base_commit": {"sha": pair[0]}, "files": files}}
        issue = re.fullmatch(r"/repos/([^/]+/[^/]+)/issues/(\d+)/timeline\?per_page=100(?:&page=\d+)?", path)
        if issue:
            repo, number = issue.group(1), int(issue.group(2))
            if repo != REPO:
                return self.timelines[(repo, number)]
            return self.timelines.get(number, {"status": 200, "body": [], "headers": {}})
        repo, login = re.fullmatch(r"/repos/([^/]+/[^/]+)/collaborators/(\w+)/permission", path).groups()
        user = {"maint": MAINTAINER, "triager": TRIAGER}[login]
        held = self.permissions[login if repo == REPO else (repo, login)]     # another repo's only as a test gave it
        return {"status": 200, "headers": {}, "body": {"permission": held,
                                                       "user": {"id": user["id"], "type": "User"}}}

    def merge(self, number: int, at: str, parent: str, *files, diff=None) -> dict:
        """A merge whose diff is `files`, its compare read as GitHub answers it, or as `diff` answers."""
        commit = sha("m%d" % number)
        self.compares[(parent, commit)] = ([f[1] for f in files], diff or "".join(f[0] for f in files))
        return {"number": number, "merged_at": at, "merge_commit": commit, "parent": parent, "base": "main",
                "changed_files": len(files), "additions": sum(f[1]["additions"] for f in files),
                "deletions": sum(f[1]["deletions"] for f in files)}

    def closes(self, number: int, *issues, more=False, count=None, repo=REPO):
        nodes = [{"number": n, "createdAt": made, "repository": {"nameWithOwner": repo},
                  "labels": {"totalCount": len(names), "nodes": [{"name": x} for x in names]}}
                 for n, made, repo, names in issues]
        self.refs[number if repo == REPO else (repo, number)] = {"status": 200, "headers": {}, "body": {"data": {"repository": {"pullRequest": {
            "closingIssuesReferences": {"totalCount": len(nodes) if count is None else count,
                                        "pageInfo": {"hasNextPage": more}, "nodes": nodes}}}}}}

    def labelled(self, issue: int, *events, cut=False, repo=REPO):
        listed = [{"event": kind, "created_at": at, "actor": who, "label": {"name": name},
                   "performed_via_github_app": app} for kind, at, who, name, app in events]
        self.timelines[issue if repo == REPO else (repo, issue)] = {"status": 200, "body": listed,
            "headers": {"link": '<https://api.github.com/x?page=2>; rel="next"'} if cut else {}}


# M: line 2 of a.md replaced by two lines, and line 9 removed: one file, two lines added, two removed.
M_FILE = text("a.md", (2, 2, ["-b", "+B", "+C"]), (9, 9, ["-i"]))
# Its revert: the same file, each side the other's.
R_FILE = text("a.md", (2, 2, ["-B", "-C", "+b"]), (9, 9, ["+i"]))
# The counts of the revert, two removed and two added, but other lines: no revert.
SAME_COUNTS = text("a.md", (20, 20, ["-t", "+T"]), (30, 30, ["-u", "+U"]))
LATER, LATEST = "2026-12-05T10:00:00Z", "2026-12-09T10:00:00Z"
FIXING = text("a.md", (3, 3, ["-C", "+c"]))     # a merge at M's line 3
BUG = (20, LATER, REPO, ["bug"])     # an issue of the repo, made after M, carrying the label
PUT = ("labeled", LATER, MAINTAINER, "bug", None)     # the label, put by a writing User
TOO_LARGE = {"status": 406, "body": {"message": "too large"}, "headers": {}}


class Later(unittest.TestCase):

    def setUp(self):
        self.fake = Fake()
        self.accounts = timeline.Accounts(self.fake, REPO, (9, "User"), {})
        self.m = self.fake.merge(10, AT, sha("p10"), M_FILE)

    def read(self, after, spans=(), label="bug", now=NOW, held=None):
        return later.read(self.fake, REPO, self.m, list(after), list(spans), label, self.accounts, now,
                          {} if held is None else held)

    def chain(self, *made):
        """Later merges, each on the one before: `(number, at, files...)`."""
        out, parent = [], self.m["merge_commit"]
        for number, at, *files in made:
            out.append(self.fake.merge(number, at, parent, *files))
            parent = out[-1]["merge_commit"]
        return out

    def asked(self) -> str:
        return " ".join(r["path"] for r in self.fake.asked)

    def unread(self, merge):
        key = (merge["parent"], merge["merge_commit"])
        self.fake.compares[key] = (self.fake.compares[key][0], TOO_LARGE)

    def node(self) -> dict:
        return self.fake.refs[11]["body"]["data"]["repository"]["pullRequest"]["closingIssuesReferences"]["nodes"][0]

    def entry(self, found, number):
        return [e for e in found["by"] if e["number"] == number][0]

    def test_a_revert_is_told_by_content_of_swapped_counts(self):
        after = self.chain((11, LATER, SAME_COUNTS), (12, LATEST, R_FILE))
        found = self.read(after)
        self.assertNotIn("/graphql", self.asked())     # a revert is no fix: its references are not asked
        self.assertEqual([(e["number"], e["reverted"], e["defect"]) for e in found["by"]], [(12, True, False)])
        self.assertEqual(found["complete"], {"reverted": True, "lines": True, "defect": True})
        self.assertEqual((found["lines"], self.entry(found, 12)["reached"]), (2, 2))

    def test_other_counts_are_read_for_lines_alone(self):
        after = self.chain((11, LATER, text("b.md", (1, 1, ["-x", "+y"]))))
        self.unread(after[0])
        found = self.read(after)
        self.assertEqual(self.entry(found, 11)["reverted"], False)
        self.assertEqual(found["complete"], {"reverted": True, "lines": False, "defect": False})

    def test_a_revert_never_read_is_none_under_a_false_flag(self):
        after = self.chain((11, LATER, R_FILE))
        self.unread(after[0])
        found = self.read(after)
        self.assertEqual((self.entry(found, 11)["reverted"], found["complete"]["reverted"]), (None, False))

    def test_ms_counts_off_its_diff_tell_no_revert_nor_fix(self):
        self.m["additions"] += 1
        found = self.read(self.chain((11, LATER, R_FILE), (12, LATEST, SAME_COUNTS)))
        self.assertEqual(found["complete"], {"reverted": False, "lines": True, "defect": False})
        self.assertEqual([(e["number"], e["reverted"], e["defect"]) for e in found["by"]], [(11, None, None)])
        self.assertNotIn("/graphql", self.asked())
        self.assertEqual(self.read(self.chain((12, LATEST, SAME_COUNTS)))["complete"]["defect"], False)

    def test_a_binary_or_lineless_m_tells_no_revert_nor_fix(self):
        self.m = self.fake.merge(10, AT, sha("p10"), M_FILE, binary("x.png"))
        self.fake.closes(11)
        found = self.read(self.chain((11, LATER, R_FILE, binary("x.png"))))
        self.assertEqual([self.entry(found, 11)[k] for k in ("reverted", "reached", "defect")], [None, 2, None])
        self.assertEqual(found["complete"], {"reverted": False, "lines": True, "defect": False})
        mode = ("diff --git a/s.sh b/s.sh\nold mode 100644\nnew mode 100755\n",
                {"filename": "s.sh", "additions": 0, "deletions": 0})
        self.m = self.fake.merge(10, AT, sha("p10"), mode)
        found = self.read(self.chain((11, LATER, mode)))
        self.assertEqual((self.entry(found, 11)["reverted"], found["lines"]), (None, 0))

    def test_an_m_whose_lines_cannot_be_placed_counts_none(self):
        held = {("diff", REPO, self.m["parent"], self.m["merge_commit"]): (later.sides(M_FILE[0]), {"a.md": None})}
        found = self.read([], held=held)
        self.assertEqual((found["lines"], found["complete"]), (None, {"reverted": True, "lines": False,
                                                                      "defect": False}))

    def test_the_inverse_swaps_each_files_sides_in_order(self):
        ours, theirs = later.sides(M_FILE[0]), later.sides(R_FILE[0])
        self.assertTrue(later.inverse(ours, theirs))
        self.assertFalse(later.inverse(ours, later.sides(SAME_COUNTS[0])))
        self.assertFalse(later.inverse(ours, ours))
        self.assertFalse(later.inverse({}, {}))
        swapped = text("a.md", (2, 2, ["-C", "-B", "+b"]), (9, 9, ["+i"]))
        self.assertFalse(later.inverse(ours, later.sides(swapped[0])))
        self.assertIsNone(later.sides(binary("x.png")[0])["x.png"])
        self.assertFalse(later.inverse({"x.png": None}, {"x.png": None}))

    def test_a_created_file_is_reverted_by_its_deletion(self):
        made = created("n.md", "one", "two")
        self.m = self.fake.merge(10, AT, sha("p10"), M_FILE, made)
        after = self.chain((11, LATER, R_FILE, deleted("n.md", "one", "two")))
        self.assertEqual(self.entry(self.read(after), 11)["reverted"], True)
        self.assertEqual(later.sides(made[0]), {"n.md": ([], ["one", "two"])})

    def test_a_chain_break_leaves_lines_and_fix_untold(self):
        after = [self.fake.merge(11, LATER, sha("elsewhere"), R_FILE)]
        found = self.read(after)
        self.assertEqual(found["complete"], {"reverted": True, "lines": False, "defect": False})
        self.assertEqual(self.entry(found, 11)["reverted"], True)

    def test_a_chain_break_reads_no_diff_of_a_merge_not_swapped(self):
        after = [self.fake.merge(11, LATER, sha("elsewhere"), text("b.md", (1, 1, ["-x", "+y"])))]
        self.assertEqual(self.read(after)["by"], [])
        self.assertNotIn(after[0]["merge_commit"], self.asked())

    # The window: sixty days from M, read once it has closed.
    def test_the_window_is_read_to_its_end_once_closed(self):
        self.read(self.chain((11, NOW, SAME_COUNTS)))
        with self.assertRaises(Unanswered):
            self.read(self.chain((12, "2027-01-30T10:00:01Z", SAME_COUNTS)))
        with self.assertRaises(Unanswered):
            self.read([], now="2027-01-30T09:59:59Z")

    def test_merges_out_of_order_twice_or_off_base_are_refused(self):
        first, second = self.chain((11, LATEST, SAME_COUNTS), (12, LATER, SAME_COUNTS))
        tied = dict(second, merged_at=LATEST)
        self.read([first, tied])
        self.read([dict(first, merged_at=AT), dict(second, merged_at=AT)])     # M's own second, on the chain
        for after in ([first, second], [first, dict(tied, number=11)], [dict(first, base="other")],
                      [dict(first, merged_at=AT, parent=sha("elsewhere"))], [dict(first, number=10)],
                      [dict(first, merge_commit=self.m["merge_commit"])],
                      [first, dict(tied, merge_commit=first["merge_commit"])]):
            with self.assertRaises(Unanswered):
                self.read(after)
        with self.assertRaises(Unanswered):
            self.read([], spans=[("a.md", 0, 1)])

    def test_more_merges_than_the_bound_are_not_whole(self):
        after = self.chain((11, LATER, SAME_COUNTS), (12, LATEST, SAME_COUNTS), (13, LATEST, SAME_COUNTS))
        with mock.patch.object(later, "BOUND", 3):
            self.assertEqual(self.read(after)["complete"], {"reverted": True, "lines": True, "defect": True})
        self.fake.asked = []
        with mock.patch.object(later, "BOUND", 2):
            found = self.read(after)
        self.assertEqual(found["complete"], {"reverted": False, "lines": False, "defect": False})
        self.assertNotIn(after[2]["merge_commit"], self.asked())
        after = self.chain((11, LATER, SAME_COUNTS), (12, LATEST, FIXING))     # the last merge within it is read
        self.fake.closes(12, BUG)
        self.fake.labelled(20, PUT)
        with mock.patch.object(later, "BOUND", 2):
            found = self.read(after)
        self.assertEqual((found["complete"], [(e["number"], e["issue"], e["defect"]) for e in found["by"]]),
                         ({"reverted": True, "lines": True, "defect": True}, [(12, 20, True)]))

    def test_merges_within_the_bound_are_mapped_and_measured_past_it(self):  # issue 2480
        self.fake.closes(11, BUG)
        self.fake.labelled(20, PUT)
        for first, told in ((R_FILE, (True, 2, None, False)), (FIXING, (False, 1, 20, True))):
            after = self.chain((11, LATER, first), (12, LATEST, SAME_COUNTS), (13, LATEST, SAME_COUNTS))
            with mock.patch.object(later, "BOUND", 2):
                found = self.read(after)
            self.assertEqual(found["complete"], {"reverted": False, "lines": False, "defect": False})
            self.assertEqual(tuple(self.entry(found, 11)[k] for k in ("reverted", "reached", "issue", "defect")), told)

    def test_a_line_is_reached_at_or_beside_never_by_a_move(self):
        hunks = [(2, 2, [" ", " ", "+", " "])]
        self.assertEqual(later.reached(hunks, [1, 2, 3, 4, 10]), ([1, 2, 3, 5, 11], [3, 4]))
        self.assertEqual(later.reached([(3, 3, ["-"])], [3, 4]), ([3], [3]))
        self.assertEqual(later.reached([(6, 6, ["+"])], [5, 6, 7]), ([5, 7, 8], [5, 6]))
        self.assertEqual(later.reached([(3, 3, ["-", "+", "+"])], [2, 3, 4]), ([2, 5], [3]))

    def test_lines_are_mapped_through_each_merge(self):
        moving = text("a.md", (0, 1, ["+top"]))
        after = self.chain((11, LATER, moving), (12, LATEST, text("a.md", (4, 4, ["-C", "+c"]))))
        self.fake.closes(12)
        found = self.read(after, spans=[("a.md", 3, 3), ("a.md", 20, 21)])
        self.assertEqual([e["number"] for e in found["by"]], [12])     # a merge that reached nothing is not listed
        self.assertEqual([self.entry(found, 12)[k] for k in ("reached", "at", "defect")], [1, [True, False], False])

    def test_a_file_with_no_lines_left_is_passed_where_a_later_diff_cannot_place_it(self):  # issue 2480
        self.m = self.fake.merge(10, AT, sha("p10"), M_FILE, deleted("b.md", "old"))
        after = self.chain((11, LATER, binary("b.md")), (12, LATEST, FIXING))
        self.fake.closes(12, BUG)
        self.fake.labelled(20, PUT)
        found = self.read(after)
        self.assertEqual(found["complete"], {"reverted": True, "lines": True, "defect": True})
        self.assertEqual((self.entry(found, 12)["issue"], self.entry(found, 12)["defect"]), (20, True))

    def test_a_binary_or_renamed_later_diff_leaves_lines_untold(self):
        after = self.chain((11, LATER, binary("a.md")))
        self.assertEqual(self.read(after)["complete"], {"reverted": True, "lines": False, "defect": False})
        renames = "diff --git a/a.md b/z.md\nsimilarity index 100%\nrename from a.md\nrename to z.md\n"
        files = [{"filename": "z.md", "additions": 0, "deletions": 0, "status": "renamed"}]
        self.fake.compares[(after[0]["parent"], after[0]["merge_commit"])] = (files, renames)
        self.assertEqual(self.read(after)["complete"]["lines"], False)

    def fixing(self, *issues, events=(PUT,), cut=False):
        after = self.chain((11, LATER, FIXING))
        self.fake.closes(11, *issues)
        for issue in issues:
            self.fake.labelled(issue[0], *events, cut=cut)
        return self.entry(self.read(after), 11)

    def test_another_repo_or_label_is_passed_over(self):
        found = self.fixing((15, LATER, "combsmith/elsewhere", ["bug"]), (20, LATER, REPO.upper(), ["bug"]))
        self.assertEqual((found["issue"], found["defect"]), (20, True))
        self.fake.asked = []
        self.assertEqual(self.fixing((20, LATER, REPO, ["defect"]))["defect"], False)
        self.assertNotIn("/timeline", self.asked())

    def test_an_issue_made_as_m_merged_is_no_fix(self):
        self.assertEqual(self.fixing((20, AT, REPO, ["bug"]))["defect"], False)

    def test_a_label_an_app_or_a_reader_placed_is_no_persons(self):
        for who, app in ((MAINTAINER, {"id": 5, "slug": "an-app"}), (TRIAGER, None)):
            self.assertEqual(self.fixing(BUG, events=(("labeled", LATER, who, "bug", app),))["defect"], False)

    def test_the_label_is_put_at_its_last_event_in_order(self):
        put, off = PUT, ("unlabeled", LATER, MAINTAINER, "bug", None)
        self.assertEqual(self.fixing(BUG, events=(off, put))["defect"], True)
        late = ("unlabeled", LATEST, MAINTAINER, "bug", None)
        other = ("unlabeled", LATEST, MAINTAINER, "wontfix", None)
        self.assertEqual(self.fixing(BUG, events=(put, other))["defect"], True)
        for events in ((put, off), ()):
            self.assertEqual(self.fixing(BUG, events=events)["defect"], None)
        with self.assertRaises(Unanswered):
            self.fixing(BUG, events=(late, put))

    def test_a_timeline_with_a_label_out_of_order_is_asked_again(self):  # issue 2515
        held, after = {}, self.chain((11, LATER, FIXING))
        self.fake.closes(11, BUG)
        early, late = ("labeled", AT, MAINTAINER, "bug", None), ("labeled", LATEST, MAINTAINER, "bug", None)
        off = ("unlabeled", LATER, MAINTAINER, "bug", None)
        for events in ((off, early, late), (PUT, ("labeled", LATEST, MAINTAINER, "wontfix", None),
                                            ("unlabeled", LATER, MAINTAINER, "wontfix", None))):
            self.fake.labelled(20, *events)
            with self.assertRaises(Unanswered):
                self.read(after, held=held)
        self.fake.labelled(20, PUT, off)     # in order, though the label does not stand: held
        self.assertEqual(self.entry(self.read(after, held=held), 11)["defect"], None)
        self.fake.asked = []
        self.assertEqual(self.entry(self.read(after, held=held), 11)["defect"], None)
        self.assertNotIn("/timeline", self.asked())

    def test_a_persons_label_is_told_after_a_fix_left_untold(self):  # issue 2480
        after = self.chain((11, LATER, FIXING), (12, LATEST, text("a.md", (2, 2, ["-B", "+b"]))))
        self.fake.closes(11, (21, LATER, REPO, ["bug"]))
        self.fake.labelled(21, PUT, cut=True)
        self.fake.closes(12, BUG)
        self.fake.labelled(20, PUT)
        found = self.read(after)
        self.assertEqual([(e["number"], e["issue"], e["defect"]) for e in found["by"]],
                         [(11, None, None), (12, 20, True)])
        self.assertEqual(found["complete"]["defect"], False)

    def test_a_fix_told_false_leaves_the_flag_whole(self):  # issue 2480
        found = self.read(self.chain((11, LATER, FIXING)))     # it closes no issue
        self.assertEqual((self.entry(found, 11)["defect"], found["complete"]["defect"]), (False, True))

    def test_lists_not_whole_leave_the_fix_untold(self):
        self.assertEqual(self.fixing(BUG, cut=True)["defect"], None)
        after = self.chain((11, LATER, FIXING))
        self.fake.labelled(20, PUT)
        for more, count, twice in ((True, None, False), (False, 2, False), (False, None, True)):
            self.fake.closes(11, *[BUG] * (1 + twice), more=more, count=count)
            found = self.read(after)
            self.assertEqual((self.entry(found, 11)["defect"], found["complete"]["defect"]), (None, False))
        self.fake.closes(11, BUG)
        self.node()["labels"]["totalCount"] = 51
        self.assertEqual(self.entry(self.read(after), 11)["defect"], None)

    def test_a_reference_of_a_wrong_shape_is_unanswered(self):
        after = self.chain((11, LATER, FIXING))
        for change in ({"number": 0}, {"repository": None}, {"labels": {"totalCount": "1", "nodes": []}}):
            self.fake.closes(11, BUG)
            self.node().update(change)
            with self.assertRaises(Unanswered):
                self.read(after)
        self.fake.refs[11] = TOO_LARGE
        with self.assertRaises(Unanswered) as raised:
            self.read(after)
        self.assertEqual(getattr(raised.exception, "status", None), 406)
        for body in ({"errors": [{"message": "failed"}]}, {"data": None}):     # a 200 that is no answer may yet be one
            self.fake.refs[11] = {"status": 200, "headers": {}, "body": body}
            with self.assertRaises(Unanswered) as raised:
                self.read(after)
            self.assertNotIsInstance(raised.exception, Answered)
        self.fake.closes(11, BUG)     # whole data beside an error is no answer
        self.fake.labelled(20, PUT)
        self.fake.refs[11]["body"]["errors"] = [{"message": "partial"}]
        with self.assertRaises(Unanswered) as raised:
            self.read(after)
        self.assertNotIsInstance(raised.exception, Answered)

    def test_a_rate_limited_answer_stops_the_run_as_github_unavailable(self):  # issue 2487
        after = self.chain((11, LATER, FIXING))
        for errors in ([{"type": "RATE_LIMITED"}], [{"type": "OTHER"}, {"type": "RATE_LIMITED", "message": "x"}]):
            self.fake.refs[11] = {"status": 200, "headers": {}, "body": {"errors": errors}}
            with self.assertRaises(Unanswered) as raised:
                self.read(after)
            self.assertEqual(outcome_reads.code(raised.exception), outcome_reads.UNAVAILABLE)
        for errors in ([{"type": "rate_limited"}], [{"type": "NOT_RATE_LIMITED"}], [{"message": "RATE_LIMITED"}], ["RATE_LIMITED"],
                       {"type": "RATE_LIMITED"}):
            self.fake.refs[11] = {"status": 200, "headers": {}, "body": {"errors": errors}}
            with self.assertRaises(Unanswered) as raised:
                self.read(after)
            self.assertEqual(outcome_reads.code(raised.exception), outcome_reads.UNANSWERED)

    def test_no_label_configured_measures_no_fix(self):
        after = self.chain((11, LATER, FIXING))
        found = self.read(after, label=None)
        self.assertEqual((found["measured"], found["complete"]["defect"]), (False, False))
        self.assertNotIn("/graphql", self.asked())

    # Each diff is read once a job, whoever asks it.
    def test_each_diff_is_read_once_for_all_its_readers(self):
        held, after = {}, self.chain((11, LATER, SAME_COUNTS))
        self.read(after, held=held)
        asked = len(self.fake.asked)
        self.read(after, held=held)
        self.assertEqual(len(self.fake.asked), asked)

    def test_each_merges_references_and_each_issues_timeline_are_read_once_for_all_its_readers(self):  # issue 2477
        held, after = {}, self.chain((11, LATER, FIXING))
        self.fake.closes(11, BUG)
        self.fake.labelled(20, PUT)
        first = self.read(after, held=held)
        self.assertEqual([(e["issue"], e["defect"]) for e in first["by"]], [(20, True)])
        self.fake.asked = []
        self.assertEqual(self.read(after, held=held), first)
        self.assertNotIn("/graphql", self.asked())
        self.assertNotIn("/timeline", self.asked())

    def test_references_or_a_timeline_not_read_whole_are_asked_again(self):  # issue 2477
        held, after = {}, self.chain((11, LATER, FIXING))
        self.fake.labelled(20, PUT)
        readable = {"event": "labeled", "label": {"name": "wontfix"}, "created_at": LATER, "actor": MAINTAINER,
                    "performed_via_github_app": None}     # each case below breaks this event in one field alone
        bad = {"item": ["no object"], "kind": [dict(readable, event=None)], "number": [dict(readable, event=7)], "name": [dict(readable, label={})],
               "time": [dict(readable, created_at="soon")], "actor": [dict(readable, actor={})],
               "login": [dict(readable, actor=dict(MAINTAINER, login="maint[bot]"))],
               "app": [dict(readable, performed_via_github_app="an app")]}
        self.assertEqual(later._labels([readable]), [(LATER, readable)])
        for unread in ("refs", "limited", "shape", "node", "timelines", "item", "kind", "number", "name", "time",
                       "actor", "login", "app"):
            if unread in ("refs", "limited", "shape"):
                self.fake.refs[11] = {"status": 502, "headers": {}, "body": {}} if unread == "refs" else \
                    {"status": 200, "headers": {}, "body": {"errors": [{"type": "RATE_LIMITED"}]} if unread == "limited"
                     else {"data": None}}
            elif unread == "node":
                self.fake.closes(11, BUG)
                self.node()["number"] = 0
            else:
                self.fake.closes(11, BUG)
                self.fake.timelines[20] = {"status": 200, "headers": {}, "body": bad.get(unread, {})}     # {}: not whole
            with self.assertRaises(Unanswered):
                self.read(after, held=held)
        self.fake.labelled(20, PUT)
        found = self.read(after, held=held)
        self.assertEqual([(e["issue"], e["defect"]) for e in found["by"]], [(20, True)])

    def test_answers_held_for_one_m_are_passed_over_by_anothers_own_time(self):  # issue 2477
        at, closed = "2026-12-06T10:00:00Z", "2027-03-01T10:00:00Z"     # a second M, after the issue; both windows closed
        after = self.chain((11, at, text("a.md", (6, 6, ["-f", "+F"]))),
                           (12, LATEST, text("a.md", (3, 3, ["-C", "+c"]), (6, 6, ["-F", "+f"]))))     # reaches both
        held = {}
        self.fake.closes(12, BUG)     # made at LATER: after M, before the second M
        self.fake.labelled(20, PUT)
        first = self.read(after, now=closed, held=held)
        self.assertEqual((self.entry(first, 12)["issue"], self.entry(first, 12)["defect"]), (20, True))
        self.m = after[0]
        self.fake.asked = []
        second = self.read(after[1:], now=closed, held=held)
        self.assertEqual((self.entry(second, 12)["issue"], self.entry(second, 12)["defect"]), (None, False))
        self.assertEqual(self.fake.asked, [])

    def test_answers_held_for_one_repo_are_asked_again_for_another(self):  # issue 2477
        held, other = {}, "combsmith/other"
        self.fake.closes(11, BUG)
        self.fake.labelled(20, PUT)
        self.read(self.chain((11, LATER, FIXING)), held=held)     # this repo's references and issue 20, held
        self.fake.closes(11, (20, LATER, other, ["bug"]), repo=other)
        self.fake.labelled(20, PUT, repo=other)
        self.fake.permissions[(other, "maint")] = "triage"     # the labeller writes here, not there
        self.fake.asked = []
        theirs = timeline.Accounts(self.fake, other, (9, "User"), {})
        self.assertEqual(later._defect(self.fake, other, 11, "bug", AT, theirs, held), (None, False))
        self.assertIn("/graphql", self.asked())
        self.assertIn("/repos/%s/issues/20/timeline" % other, self.asked())
        self.assertIn("/repos/%s/collaborators/maint/permission" % other, self.asked())

    def test_references_at_odds_with_their_count_are_asked_again(self):  # issue 2506
        held, after = {}, self.chain((11, LATER, FIXING))
        self.fake.labelled(20, PUT)
        page = [BUG] + [(n, LATER, REPO, []) for n in range(21, 21 + later.REFS - 1)]     # a full page
        for issues, odd in (([BUG], {"count": 2}), ([BUG, BUG], {}), ([BUG], {"more": True, "count": 5}),
                            (page, {"more": True, "count": later.REFS})):     # short, twice, cut short, cut at its count
            self.fake.closes(11, *issues, **odd)
            self.assertEqual(self.entry(self.read(after, held=held), 11)["defect"], None)
        self.fake.closes(11, BUG)
        self.assertEqual(self.entry(self.read(after, held=held), 11)["defect"], True)

    def test_a_last_page_past_the_bound_is_asked_again(self):  # issue 2515
        held, after = {}, self.chain((11, LATER, FIXING))
        self.fake.labelled(20, PUT)
        self.fake.closes(11, BUG, *[(n, LATER, REPO, []) for n in range(21, 21 + later.REFS)])     # one past a page
        self.read(after, held=held)
        self.fake.asked = []
        self.read(after, held=held)
        self.assertIn("/graphql", self.asked())

    def test_a_cut_page_of_references_is_held(self):  # issue 2506
        held, after = {}, self.chain((11, LATER, FIXING))
        self.fake.closes(11, BUG, *[(n, LATER, REPO, []) for n in range(21, 21 + later.REFS - 1)], more=True,
                         count=later.REFS + 5)     # a full page, cut at the bound
        self.read(after, held=held)
        self.fake.asked = []
        self.assertEqual(self.entry(self.read(after, held=held), 11)["defect"], None)
        self.assertNotIn("/graphql", self.asked())

    def test_one_issue_two_merges_close_is_asked_once(self):  # issue 2506
        held, after = {}, self.chain((11, LATER, text("a.md", (2, 2, ["-B", "+b"]))), (12, LATEST, FIXING))
        self.fake.closes(11, BUG)
        self.fake.closes(12, BUG)
        self.fake.labelled(20, PUT)
        found = self.read(after, held=held)
        self.assertEqual([(e["number"], e["issue"], e["defect"]) for e in found["by"]], [(11, 20, True), (12, 20, True)])
        self.assertEqual(self.asked().count("/issues/20/timeline"), 1)

    def test_answers_are_held_for_a_repo_named_in_any_case(self):  # issue 2506
        held, after = {}, self.chain((11, LATER, FIXING))
        self.fake.closes(11, BUG)
        self.fake.labelled(20, PUT)
        first = self.read(after, held=held)
        self.fake.asked = []
        self.assertEqual(later.read(self.fake, REPO.title(), self.m, after, [], "bug", self.accounts, NOW, held), first)
        self.assertEqual(self.fake.asked, [])

    def test_a_diff_held_for_one_repo_is_asked_again_for_another(self):  # issue 2506
        held, other = {}, "combsmith/other"
        self.unread(self.m)
        self.assertIsNone(self.read([], held=held))
        self.fake.compares[(other, self.m["parent"], self.m["merge_commit"])] = ([M_FILE[1]], M_FILE[0])
        self.assertIsNotNone(later._diff(self.fake, other, self.m["parent"], self.m["merge_commit"], held))

    def test_ms_own_diff_never_read_is_none(self):
        self.unread(self.m)
        self.assertIsNone(self.read([]))


class Replayed(unittest.TestCase):
    """P-86.port: the port's own compares of the trial's merges, replayed. No defect label is named, as the Maintainer
    has named none yet: no fix is measured (decision 2474, Limits)."""

    def test_p86_tells_both_reverts_by_content_and_bs_reach(self):
        fixture = json.loads((pathlib.Path(__file__).resolve().parent.parent / "trials/P-86.port.json").read_text())
        listed = fixture["exchanges"][0]["response"]["body"]["data"]["repository"]
        pulls = {p["number"]: p for p in listed["pullRequests"]["nodes"]}
        merges = {n: {"number": n, "merged_at": p["mergedAt"], "merge_commit": p["mergeCommit"]["oid"],
                      "parent": p["mergeCommit"]["parents"]["nodes"][0]["oid"], "base": p["baseRefName"],
                      "changed_files": p["changedFiles"], "additions": p["additions"], "deletions": p["deletions"]}
                  for n, p in pulls.items()}
        order = sorted(merges, key=lambda n: merges[n]["merged_at"])
        self.assertFalse(listed["pullRequests"]["pageInfo"]["hasNextPage"])
        self.assertEqual({p["mergeCommit"]["parents"]["totalCount"] for p in pulls.values()}, {1})
        self.assertEqual((order, listed["defaultBranchRef"]["target"]["oid"]),
                         ([144, 145, 146, 155, 157, 154], merges[154]["merge_commit"]))
        transport, held, found = github.Replay(fixture["exchanges"][1:]), {}, {}
        for m, spans in ((144, []), (145, []), (146, [("p80/merged.md", 2, 2)])):
            closes = later._at(merges[m]["merged_at"]) + datetime.timedelta(seconds=later.WINDOW)
            found[m] = later.read(transport, fixture["repo"], merges[m], [merges[n] for n in order[order.index(m) + 1:]],
                                  spans, None, None, closes.strftime("%Y-%m-%dT%H:%M:%SZ"), held)
        whole = {"reverted": True, "lines": True, "defect": False}
        self.assertEqual([(f["complete"], f["measured"], f["lines"]) for f in found.values()],
                         [(whole, False, 4), (whole, False, 1), (whole, False, 4)])
        self.assertEqual(transport._left, [])     # every recorded read was asked
        told = {m: [(e["number"], e["reverted"], e["reached"], e["at"], e["defect"]) for e in f["by"]]
                for m, f in found.items()}
        self.assertEqual(told, {144: [(145, True, 4, [], None)], 145: [(146, True, 1, [], None)],
                                146: [(154, False, 1, [True], None)]})


if __name__ == "__main__":
    unittest.main()
