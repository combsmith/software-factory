"""The advisory early check of issue 1883: a stale mutant and an unheld record row, named on their lines
(tools/reach_early.py)."""
from __future__ import annotations

import io
import json
import os
import pathlib
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tools import reach_early
from tools.check_decisions import Unreadable

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
TARGET = "pkg/calc.py"
CALC = "def doubled(x):\n    return x * 2\n"
OWNER = "tools/mutants_of/pkg_calc.py"
# A runner as the head holds it: its lists, the file that holds each and the text each finds in its target.
RUNNER = ('GROUPS = [(%r, [\n'
          '    ("a doubled value is tripled", %r, "x * 2", "x * 3", ("tests.test_calc.C.test_d",)),\n'
          '    ("a doubled value is halved", %r, "x / 2", "x * 2", ("tests.test_calc.C.test_d",)),\n'
          '])]\nMUTANTS = [m for _, held in GROUPS for m in held]\n') % (OWNER, TARGET, TARGET)
HOLDER = ('"""The mutants of pkg/calc.py."""\n\nMUTANTS = [\n    ("a doubled value is tripled", ...),\n'
          '    ("a doubled value is halved", ...),\n]\n')
RECORD = ("# 0001. One thing\n\nStatus: accepted.\n\n## Decision\n\nWe do one thing.\n\n## Why\n\nIt is asked.\n\n"
          "## Boundaries\n\n| Boundary | Check |\n|---|---|\n"
          "| One thing | `pkg/calc.py`, `tests/test_calc.py::test_d`, mutant: \"a doubled value is tripled\" |\n"
          "| Another thing | `pkg/calc.py`, `tests/test_calc.py::test_d`, mutant: \"gone\" |\n")
TESTS = "import unittest\n\n\nclass C(unittest.TestCase):\n    def test_d(self):\n        pass\n"
REL = "docs/decisions/0001-a-record.md"


def head(files: dict) -> tempfile.TemporaryDirectory:
    made = tempfile.TemporaryDirectory()
    for rel, text in dict({"tools/__init__.py": "", "tools/mutants.py": RUNNER, OWNER: HOLDER, TARGET: CALC,
                           "tests/test_calc.py": TESTS}, **files).items():
        path = pathlib.Path(made.name) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if text is not None:
            path.write_text(text)
    return made


def git(root: pathlib.Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(root), env=ENV, capture_output=True, text=True, check=True).stdout


def ran(environ: dict, root: pathlib.Path) -> tuple:
    """(what main returned, its printed lines, the reach/1 line read as JSON)."""
    out = io.StringIO()
    with redirect_stdout(out):
        code = reach_early.main(environ, root, clock=iter([0.0, 2.5]).__next__)
    lines = out.getvalue().splitlines()
    return code, lines, json.loads(lines[-1].partition(" ")[2])


class Stale(unittest.TestCase):
    def test_a_mutant_whose_text_is_not_in_its_target_once_is_named_on_its_line(self):
        with head({}) as at:
            listed, files = reach_early.listed(pathlib.Path(at))
            self.assertEqual(files, [])
            self.assertEqual([m[1] for m in listed], ["a doubled value is tripled", "a doubled value is halved"])
            # Found once: quiet. Not found: named on the line of the file that holds it.
            self.assertEqual(reach_early.stale(pathlib.Path(at), listed),
                             [{"code": "stale_mutant", "path": OWNER, "line": 5}])
            # A name quoted the other way, with a quote inside, is found on its own line too.
            self.assertEqual(reach_early._line("y = 1\nx = ('it\\'s here', 2)\n", "it's here"), 2)
            self.assertEqual(reach_early._line("y = 'caf'\nx = (\"a caf\u00e9\", 2)\n", "a caf\u00e9"), 2)
        for calc in ("def doubled(x):\n    return x * 2 + x * 2\n", None):    # twice, and a target gone
            with self.subTest(calc), head({TARGET: calc}) as at:
                found = reach_early.stale(pathlib.Path(at), reach_early.listed(pathlib.Path(at))[0])
                self.assertEqual([(f["code"], f["line"]) for f in found], [("stale_mutant", 4), ("stale_mutant", 5)])

    def test_a_runner_that_prints_no_list_of_mutants_is_unreadable(self):
        for runner in ("raise SystemExit(3)\n", "GROUPS = []\n", 'GROUPS = [("x", [("a", 1, "b", "c", ())])]\n'):
            with self.subTest(runner), head({"tools/mutants.py": runner}) as at:
                with self.assertRaisesRegex(Unreadable, "^mutants_unreadable:no_list$"):
                    reach_early.listed(pathlib.Path(at))
        # A path the head gives that is not plain, or that leaves the tree, is read as nothing and never named.
        with head({"tools/mutants.py": RUNNER.replace(repr(OWNER), repr(OWNER + "\n::error::x"))}) as at:
            self.assertEqual(reach_early.stale(pathlib.Path(at), reach_early.listed(pathlib.Path(at))[0]), [])
        with head({}) as at:
            outside = pathlib.Path(at) / "pkg" / "out.py"
            outside.symlink_to("/etc/hosts")
            for rel in ("pkg/out.py", "/etc/hosts", "pkg/../../x", TARGET + ",line=1"):
                self.assertIsNone(reach_early._read(pathlib.Path(at), rel), rel)
            self.assertEqual(reach_early._read(pathlib.Path(at), TARGET), CALC)
            (pathlib.Path(at) / ".github").mkdir()
            (pathlib.Path(at) / ".github" / "x.yml").write_text("on: push\n")
            self.assertEqual(reach_early._read(pathlib.Path(at), ".github/x.yml"), "on: push\n")
            for rel in ("./x", "pkg/./calc.py", "..", "a/.."):
                self.assertIsNone(reach_early.SAFE.fullmatch(rel), rel)
        # Every group is read, and the child is given none of this process's environment.
        second = ('import os\nGROUPS = [("tools/mutants_of/a.py", []), (os.environ.get("REACH_T", %r), [\n'
                  '    ("a doubled value is halved", %r, "x / 2", "x * 2", ())])]\n') % (OWNER, TARGET)
        with head({"tools/mutants.py": second}) as at, mock.patch.dict(os.environ, {"REACH_T": "leaked"}):
            found = reach_early.stale(pathlib.Path(at), reach_early.listed(pathlib.Path(at))[0])
            self.assertEqual(found, [{"code": "stale_mutant", "path": OWNER, "line": 5}])
        # A target that cannot be read is stale, even for a mutant whose text is empty; an empty file is read.
        with head({TARGET: ""}) as at:
            self.assertEqual(reach_early.stale(pathlib.Path(at), [[OWNER, "zz-a", TARGET, ""], [OWNER, "zz-b", "gone.py", ""]]),
                             [{"code": "stale_mutant", "path": OWNER, "line": 1}])
        # A file of mutants the runner cannot read is named, even with no other list; one not plain is not.
        cannot = 'UNREAD = ["tools/mutants_of/b.py: is not data: x", "../x.py: y"]\n'
        for runner in (RUNNER + cannot, "GROUPS = []\n" + cannot):
            with self.subTest(runner), head({"tools/mutants.py": runner}) as at:
                found = reach_early.check(pathlib.Path(at), later=lambda root: [])
                self.assertEqual(found["findings"][0],
                                 {"code": "mutants_unread", "path": "tools/mutants_of/b.py", "line": 1})
                self.assertEqual(len(found["findings"]), 2 if runner.startswith("GROUPS = [(") else 1)
        # What the runner prints before its list is not read.
        with head({"tools/mutants.py": 'print("noise")\n' + RUNNER}) as at:
            self.assertEqual(len(reach_early.listed(pathlib.Path(at))[0]), 2)


class Unheld(unittest.TestCase):
    def test_a_row_later_judges_is_named_on_its_own_line_once(self):
        said = [REL + ', boundary 2: names mutant "gone", which tools/mutants.py does not hold',
                REL + ', boundary 2: another fault of the same row', REL + ", boundary 9: past the table"]
        with head({REL: RECORD}) as at:
            self.assertEqual(reach_early.unheld(pathlib.Path(at), lambda root: said), ([
                {"code": "row_unheld", "path": REL, "line": 18}, {"code": "row_unheld", "path": REL, "line": 1}], []))
            self.assertEqual(reach_early._row_line(RECORD, 1), 17)
            self.assertEqual(reach_early._row_line("# no table\n", 1), 1)
            # A record whose name is not plain is never named.
            self.assertEqual(reach_early.unheld(pathlib.Path(at), lambda root: [
                "docs/decisions/0001-a`|b.md, boundary 2: x"]), ([], []))
            # A fenced table under Boundaries is not the table its rows are counted in.
            fenced = RECORD.replace("## Boundaries\n\n", "## Boundaries\n\n```\n| A | B |\n|---|---|\n| x | y |\n```\n\n")
            self.assertEqual(reach_early._row_line(fenced, 1), 23)
            # A runner later could not read judges no further row: that is said, and the rows judged before it named.
            told = [REL + ", boundary 2: x", REL + ", boundary 1: mutants_unreadable" + reach_early.UNLISTED]
            self.assertEqual(reach_early.unheld(pathlib.Path(at), lambda root: told),
                             ([{"code": "row_unheld", "path": REL, "line": 18}], ["rows_unreadable"]))
            # The real later, on a record whose mutant the runner lacks.
            self.assertEqual(reach_early.unheld(pathlib.Path(at)),
                             ([{"code": "row_unheld", "path": REL, "line": 18}], []))
        # The real later, on a runner it cannot read, judges no row: that is said, not named as a row.
        with head({REL: RECORD, "tools/mutants.py": "raise SystemExit(3)\n"}) as at:
            self.assertEqual(reach_early.unheld(pathlib.Path(at)), ([], ["rows_unreadable"]))

    def test_a_part_that_cannot_be_read_is_named_and_the_other_judged_all_the_same(self):
        def unreadable(root):
            raise Unreadable("mutants_unreadable:no_list")
        with head({REL: RECORD}) as at:
            found = reach_early.check(pathlib.Path(at), read=unreadable, later=lambda root: [REL + ", boundary 2: x"])
            self.assertEqual(found, {"findings": [{"code": "row_unheld", "path": REL, "line": 18}],
                                     "unread": ["mutants_unreadable:no_list"]})
            found = reach_early.check(pathlib.Path(at), later=unreadable)
            self.assertEqual(found, {"findings": [{"code": "stale_mutant", "path": OWNER, "line": 5}],
                                     "unread": ["rows_unreadable"]})

            def broken(root):
                raise OSError("x")
            found = reach_early.check(pathlib.Path(at), read=broken, later=broken)
            self.assertEqual(found, {"findings": [], "unread": ["mutants_unreadable:OSError", "rows_unreadable"]})
            found = reach_early.check(pathlib.Path(at), later=lambda root: [REL + ", boundary 2: x", "y" + reach_early.UNLISTED])
            self.assertEqual(found["unread"], ["rows_unreadable"])
            self.assertEqual(len(found["findings"]), 2)


class Report(unittest.TestCase):
    def test_each_line_named_is_a_warning_and_the_last_line_is_codes_alone(self):
        found = {"findings": [{"code": "stale_mutant", "path": OWNER, "line": 5}], "unread": ["rows_unreadable"]}
        log, summary = reach_early.report(found, 2.04)
        self.assertEqual(log[0], "::warning file=%s,line=5::stale_mutant" % OWNER)
        self.assertTrue(log[-1].startswith(reach_early.SUMMARY + " "))
        self.assertEqual(json.loads(log[-1].partition(" ")[2]), {
            "counts": {"mutants_unread": 0, "row_unheld": 0, "stale_mutant": 1}, "findings": found["findings"],
            "unread": ["rows_unreadable"], "seconds": 2.0})
        self.assertIn(reach_early.SILENCE, summary)
        self.assertIn("| stale_mutant | `%s` | 5 |" % OWNER, summary)
        self.assertIn("Not read: rows_unreadable", summary)
        # Nothing named still says silence is not clean.
        log, summary = reach_early.report({"findings": [], "unread": []}, 0)
        self.assertEqual(len(log), 1)
        self.assertIn(reach_early.SILENCE, summary)
        self.assertIn("Nothing named.", summary)
        self.assertNotIn("Not read", summary)


class Main(unittest.TestCase):
    def test_a_pull_request_s_head_is_read_and_the_job_stays_green(self):
        with head({TARGET: "def doubled(x):\n    return x + x\n"}) as at:
            root = pathlib.Path(at)
            git(root, "init", "-q", "-b", "main")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "head")
            sha = git(root, "rev-parse", "HEAD").strip()
            (root / TARGET).write_text(CALC)     # the working tree is not what is read
            with tempfile.TemporaryDirectory() as out:
                summary = pathlib.Path(out) / "summary.md"
                code, lines, said = ran({"EVENT": "pull_request", "HEAD_SHA": sha, "GITHUB_STEP_SUMMARY": str(summary)},
                                        root)
                self.assertIn(reach_early.SILENCE, summary.read_text())
            self.assertEqual(code, 0)
            self.assertEqual(said["counts"], {"mutants_unread": 0, "row_unheld": 0, "stale_mutant": 2})
            self.assertEqual((said["unread"], said["seconds"]), ([], 2.5))
            self.assertEqual(lines[:-1], ["::warning file=%s,line=%d::stale_mutant" % (OWNER, n) for n in (4, 5)])
            # At a desk, with no event, HEAD is read and the summary printed ahead of the last line.
            code, lines, said = ran({}, root)
            self.assertEqual((code, said["counts"]["stale_mutant"]), (0, 2))
            self.assertIn(reach_early.SILENCE, lines)
            # A head that cannot be exported is named, and the job stays green.
            code, lines, said = ran({"EVENT": "pull_request", "HEAD_SHA": "0" * 40}, root)
            self.assertEqual((code, said["findings"], said["unread"]), (0, [], ["head_unreadable:Unreadable"]))
            # A pull request with no head named is not read at the checkout's HEAD.
            code, lines, said = ran({"EVENT": "pull_request"}, root)
            self.assertEqual((code, said["findings"], said["unread"]), (0, [], ["head_unreadable:Unreadable"]))
            # Nor does a full disk turn the job red.
            with mock.patch.object(reach_early.tempfile, "mkdtemp", side_effect=OSError(28, "full")):
                code, lines, said = ran({"EVENT": "pull_request", "HEAD_SHA": sha}, root)
            self.assertEqual((code, said["unread"]), (0, ["head_unreadable:OSError"]))
            # A head holding a file the archive's own name is read whole.
            (root / "head.tar").write_text("x * 2\n")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "tar")
            code, lines, said = ran({"EVENT": "pull_request", "HEAD_SHA": git(root, "rev-parse", "HEAD").strip()}, root)
            self.assertEqual((said["unread"], said["counts"]["stale_mutant"]), ([], 1))
            with tempfile.TemporaryDirectory() as out:
                reach_early.export(root, "HEAD", pathlib.Path(out) / "tree")
                self.assertEqual(((pathlib.Path(out) / "tree" / "head.tar").read_text(), os.listdir(out)),
                                 ("x * 2\n", ["tree"]))

    def test_any_event_but_a_pull_request_reads_nothing(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(reach_early.main({"EVENT": "merge_group"}, pathlib.Path("/nonexistent")), 0)
        self.assertEqual(out.getvalue(), 'reach/1 {"unread": ["not_a_pull_request"]}\n')


if __name__ == "__main__":
    unittest.main()
