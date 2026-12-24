"""The later merges of a merge, as `adapters/later.py` reads them (issue 1675, design section 8.7; decision 0000)."""
import hashlib
import re
import unittest
from unittest import mock

from adapters import later, timeline
from adapters.github import Unanswered

REPO = "combsmith/software-factory-canary"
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
            return self.refs[request["body"]["variables"]["number"]]
        compare = re.fullmatch(r"/repos/%s/compare/(\w+)\.\.\.(\w+)" % REPO, path)
        if compare:
            files, diff = self.compares[compare.groups()]
            if request["accept"] == "application/vnd.github.diff":
                return diff if isinstance(diff, dict) else {"status": 200, "body": diff, "headers": {}}
            return {"status": 200, "headers": {}, "body": {
                "status": "ahead", "behind_by": 0, "merge_base_commit": {"sha": compare.group(1)}, "files": files}}
        issue = re.fullmatch(r"/repos/%s/issues/(\d+)/timeline\?per_page=100(?:&page=\d+)?" % REPO, path)
        if issue:
            return self.timelines[int(issue.group(1))]
        login = re.fullmatch(r"/repos/%s/collaborators/(\w+)/permission" % REPO, path).group(1)
        user = {"maint": MAINTAINER, "triager": TRIAGER}[login]
        return {"status": 200, "headers": {}, "body": {"permission": self.permissions[login],
                                                       "user": {"id": user["id"], "type": "User"}}}

    def merge(self, number: int, at: str, parent: str, *files, diff=None) -> dict:
        """A merge whose diff is `files`, its compare read as GitHub answers it, or as `diff` answers."""
        commit = sha("m%d" % number)
        self.compares[(parent, commit)] = ([f[1] for f in files], diff or "".join(f[0] for f in files))
        return {"number": number, "merged_at": at, "merge_commit": commit, "parent": parent, "base": "main",
                "changed_files": len(files), "additions": sum(f[1]["additions"] for f in files),
                "deletions": sum(f[1]["deletions"] for f in files)}

    def closes(self, number: int, *issues, more=False, count=None):
        nodes = [{"number": n, "createdAt": made, "repository": {"nameWithOwner": repo},
                  "labels": {"totalCount": len(names), "nodes": [{"name": x} for x in names]}}
                 for n, made, repo, names in issues]
        self.refs[number] = {"status": 200, "headers": {}, "body": {"data": {"repository": {"pullRequest": {
            "closingIssuesReferences": {"totalCount": len(nodes) if count is None else count,
                                        "pageInfo": {"hasNextPage": more}, "nodes": nodes}}}}}}

    def labelled(self, issue: int, *events, cut=False):
        listed = [{"event": kind, "created_at": at, "actor": who, "label": {"name": name},
                   "performed_via_github_app": app} for kind, at, who, name, app in events]
        self.timelines[issue] = {"status": 200, "body": listed,
                                 "headers": {"link": '<https://api.github.com/x?page=2>; rel="next"'} if cut else {}}


# M: line 2 of a.md replaced by two lines, and line 9 removed: one file, two lines added, two removed.
M_FILE = text("a.md", (2, 2, ["-b", "+B", "+C"]), (9, 9, ["-i"]))
# Its revert: the same file, each side the other's.
R_FILE = text("a.md", (2, 2, ["-B", "-C", "+b"]), (9, 9, ["+i"]))
# The counts of the revert, two removed and two added, but other lines: no revert.
SAME_COUNTS = text("a.md", (20, 20, ["-t", "+T"]), (30, 30, ["-u", "+U"]))
LATER, LATEST = "2026-12-05T10:00:00Z", "2026-12-09T10:00:00Z"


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

    def entry(self, found, number):
        return [e for e in found["by"] if e["number"] == number][0]

    # A revert is told by content, and asked only where its counts are M's swapped.
    def test_a_revert_is_told_by_content_where_its_counts_are_swapped(self):
        after = self.chain((11, LATER, SAME_COUNTS), (12, LATEST, R_FILE))
        self.fake.closes(12)
        found = self.read(after)
        self.assertEqual([(e["number"], e["reverted"]) for e in found["by"]], [(12, True)])
        self.assertEqual(found["complete"], {"reverted": True, "lines": True, "defect": True})
        self.assertEqual((found["lines"], self.entry(found, 12)["reached"]), (2, 2))

    def test_a_merge_of_other_counts_is_never_a_revert_and_its_diff_is_read_for_its_lines_alone(self):
        after = self.chain((11, LATER, text("b.md", (1, 1, ["-x", "+y"]))))
        self.fake.compares[(after[0]["parent"], after[0]["merge_commit"])] = (
            [text("b.md", (1, 1, ["-x", "+y"]))[1]], {"status": 406, "body": {"message": "too large"}, "headers": {}})
        found = self.read(after)
        self.assertEqual(self.entry(found, 11)["reverted"], False)
        self.assertEqual(found["complete"], {"reverted": True, "lines": False, "defect": False})

    def test_a_revert_whose_diff_never_can_be_read_is_none_under_a_false_flag(self):
        after = self.chain((11, LATER, R_FILE))
        self.fake.compares[(after[0]["parent"], after[0]["merge_commit"])] = (
            [R_FILE[1]], {"status": 406, "body": {"message": "too large"}, "headers": {}})
        found = self.read(after)
        self.assertEqual((self.entry(found, 11)["reverted"], found["complete"]["reverted"]), (None, False))

    def test_ms_counts_not_held_to_its_diff_tell_no_revert(self):
        self.m["additions"] += 1
        after = self.chain((11, LATER, R_FILE))
        self.fake.closes(11)
        found = self.read(after)
        self.assertEqual(found["complete"]["reverted"], False)
        self.assertEqual(self.entry(found, 11)["reverted"], False)

    def test_the_inverse_is_of_the_same_files_each_side_the_others_as_sequences(self):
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

    # The later merges form a chain from M: a commit between them moved M's lines unseen.
    def test_a_chain_break_leaves_the_lines_and_the_fix_untold_but_not_the_revert(self):
        after = [self.fake.merge(11, LATER, sha("elsewhere"), R_FILE)]
        found = self.read(after)
        self.assertEqual(found["complete"], {"reverted": True, "lines": False, "defect": False})
        self.assertEqual(self.entry(found, 11)["reverted"], True)

    def test_a_chain_break_reads_no_diff_of_a_merge_not_swapped(self):
        after = [self.fake.merge(11, LATER, sha("elsewhere"), text("b.md", (1, 1, ["-x", "+y"])))]
        self.assertEqual(self.read(after)["by"], [])
        self.assertNotIn(after[0]["merge_commit"], " ".join(r["path"] for r in self.fake.asked))

    # The window: sixty days from M, read once it has closed.
    def test_a_later_merge_is_read_to_the_windows_end_and_the_window_once_it_closed(self):
        self.read(self.chain((11, "2027-01-30T10:00:00Z", SAME_COUNTS)))
        with self.assertRaises(Unanswered):
            self.read(self.chain((12, "2027-01-30T10:00:01Z", SAME_COUNTS)))
        with self.assertRaises(Unanswered):
            self.read([], now="2027-01-30T09:59:59Z")

    def test_later_merges_out_of_order_named_twice_or_on_another_base_are_refused(self):
        first, second = self.chain((11, LATEST, SAME_COUNTS), (12, LATER, SAME_COUNTS))
        tied = dict(second, merged_at=LATEST)
        self.read([first, tied])
        for after in ([first, second], [first, dict(tied, number=11)], [dict(first, base="other")],
                      [dict(first, merged_at=AT)], [first, dict(tied, merge_commit=first["merge_commit"])]):
            with self.assertRaises(Unanswered):
                self.read(after)
        with self.assertRaises(Unanswered):
            self.read([], spans=[("a.md", 0, 1)])

    def test_more_merges_than_the_bound_are_not_whole(self):
        after = self.chain((11, LATER, SAME_COUNTS), (12, LATEST, SAME_COUNTS), (13, LATEST, SAME_COUNTS))
        self.fake.closes(11)
        self.fake.closes(12)
        with mock.patch.object(later, "BOUND", 3):
            self.assertEqual(self.read(after)["complete"], {"reverted": True, "lines": True, "defect": True})
        self.fake.asked = []
        with mock.patch.object(later, "BOUND", 2):
            found = self.read(after)
        self.assertEqual(found["complete"], {"reverted": False, "lines": False, "defect": False})
        self.assertNotIn(after[2]["merge_commit"], " ".join(r["path"] for r in self.fake.asked))

    # A line is reached where removed or replaced or a line is put next to it; one only moved is not.
    def test_a_line_is_reached_by_a_change_at_it_or_beside_it_never_by_a_move(self):
        hunks = [(2, 2, [" ", " ", "+", " "])]
        self.assertEqual(later.reached(hunks, [1, 2, 3, 4, 10]), ([1, 2, 3, 5, 11], [3, 4]))
        self.assertEqual(later.reached([(3, 3, ["-"])], [3, 4]), ([3], [3]))

    def test_a_findings_lines_and_ms_are_mapped_through_each_later_merge(self):
        moving = text("a.md", (0, 1, ["+top"]))
        after = self.chain((11, LATER, moving), (12, LATEST, text("a.md", (4, 4, ["-C", "+c"]))))
        self.fake.closes(12)
        found = self.read(after, spans=[("a.md", 3, 3), ("a.md", 20, 21)])
        self.assertEqual([e["number"] for e in found["by"]], [12])     # a merge that reached nothing is not listed
        self.assertEqual([self.entry(found, 12)[k] for k in ("reached", "at", "defect")], [1, [True, False], False])

    def test_a_tracked_file_whose_later_diff_is_binary_or_renamed_leaves_the_lines_untold(self):
        after = self.chain((11, LATER, binary("a.md")))
        self.assertEqual(self.read(after)["complete"], {"reverted": True, "lines": False, "defect": False})
        renames = "diff --git a/a.md b/z.md\nsimilarity index 100%\nrename from a.md\nrename to z.md\n"
        files = [{"filename": "z.md", "additions": 0, "deletions": 0, "status": "renamed"}]
        self.fake.compares[(after[0]["parent"], after[0]["merge_commit"])] = (files, renames)
        self.assertEqual(self.read(after)["complete"]["lines"], False)

    # A fix: at M's lines, closing an issue of the repo made after M, the label's latest event a person's.
    def fixing(self, *issues, events=(("labeled", LATER, MAINTAINER, "bug", None),), cut=False):
        after = self.chain((11, LATER, text("a.md", (3, 3, ["-C", "+c"]))))
        self.fake.closes(11, *issues)
        for issue in issues:
            self.fake.labelled(issue[0], *events, cut=cut)
        return self.entry(self.read(after), 11)

    def test_a_fix_is_an_issue_of_the_repo_made_after_m_and_labelled_by_a_person(self):
        found = self.fixing((20, LATER, REPO, ["bug"]))
        self.assertEqual((found["issue"], found["defect"]), (20, True))

    def test_another_repos_issue_leaves_the_fix_untold(self):
        found = self.fixing((15, LATER, "combsmith/elsewhere", ["bug"]), (20, LATER, REPO, ["bug"]))
        self.assertEqual((found["issue"], found["defect"]), (None, None))

    def test_an_issue_made_as_m_merged_is_no_fix(self):
        self.assertEqual(self.fixing((20, AT, REPO, ["bug"]))["defect"], False)

    def test_a_label_an_app_or_a_reader_placed_is_no_persons(self):
        app = {"id": 5, "slug": "an-app"}
        self.assertEqual(self.fixing((20, LATER, REPO, ["bug"]),
                                     events=(("labeled", LATER, MAINTAINER, "bug", app),))["defect"], False)
        self.assertEqual(self.fixing((20, LATER, REPO, ["bug"]),
                                     events=(("labeled", LATER, TRIAGER, "bug", None),))["defect"], False)

    def test_the_labels_latest_event_stands_a_removal_first_in_a_second(self):
        events = (("labeled", LATER, MAINTAINER, "bug", None), ("unlabeled", LATEST, MAINTAINER, "bug", None))
        self.assertEqual(self.fixing((20, LATER, REPO, []), events=events)["defect"], False)
        tied = (("labeled", LATER, MAINTAINER, "bug", None), ("unlabeled", LATER, MAINTAINER, "bug", None))
        self.assertEqual(self.fixing((20, LATER, REPO, ["bug"]), events=tied)["defect"], True)
        with self.assertRaises(Unanswered):
            self.fixing((20, LATER, REPO, []))

    def test_a_cut_timeline_or_references_not_whole_leave_the_fix_untold(self):
        self.assertEqual(self.fixing((20, LATER, REPO, ["bug"]), cut=True)["defect"], None)
        after = self.chain((11, LATER, text("a.md", (3, 3, ["-C", "+c"]))))
        self.fake.labelled(20, ("labeled", LATER, MAINTAINER, "bug", None))
        for more, count in ((True, None), (False, 2)):
            self.fake.closes(11, (20, LATER, REPO, ["bug"]), more=more, count=count)
            found = self.read(after)
            self.assertEqual((self.entry(found, 11)["defect"], found["complete"]["defect"]), (None, False))

    def test_no_label_configured_measures_no_fix(self):
        after = self.chain((11, LATER, text("a.md", (3, 3, ["-C", "+c"]))))
        found = self.read(after, label=None)
        self.assertEqual((found["measured"], found["complete"]["defect"]), (False, False))
        self.assertNotIn("/graphql", [r["path"] for r in self.fake.asked])

    # Each diff is read once a job, whoever asks it.
    def test_each_diff_is_read_once_for_all_its_readers(self):
        held, after = {}, self.chain((11, LATER, SAME_COUNTS))
        self.read(after, held=held)
        asked = len(self.fake.asked)
        self.read(after, held=held)
        self.assertEqual(len(self.fake.asked), asked)

    def test_ms_own_diff_never_read_is_none(self):
        self.fake.compares[(self.m["parent"], self.m["merge_commit"])] = (
            [M_FILE[1]], {"status": 406, "body": {"message": "too large"}, "headers": {}})
        self.assertIsNone(self.read([]))


if __name__ == "__main__":
    unittest.main()
