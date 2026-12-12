"""The advisory early run of the tests a change reaches, of issue 1883 (tools/reach_run.py)."""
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

from tools import reach_run

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
CALC = "def doubled(x):\n    return x * 2\n"
SHOW = "from pkg import calc\n\n\ndef shown(x):\n    return str(calc.doubled(x))\n"
TESTS = ("import unittest\n\nfrom pkg import show\n\n\nclass Shown(unittest.TestCase):\n    def test_two(self):\n"
         "        self.assertEqual(show.shown(1), '2')\n\n\nclass Apart(unittest.TestCase):\n    def test_one(self):\n"
         "        self.assertEqual(1, 1)\n")
NAMED = ("import json\nimport unittest\n\n\nclass Read(unittest.TestCase):\n    def test_read(self):\n"
         "        json.loads(open('config/size.json').read())\n")
TREE = {"pkg/__init__.py": "", "pkg/calc.py": CALC, "pkg/show.py": SHOW, "tests/__init__.py": "",
        "tests/test_show.py": TESTS, "tests/test_named.py": NAMED, "config/size.json": "{}\n",
        "tests/test_simulator.py": TESTS.replace("Shown", "Slow")}


def tree(files: dict) -> tempfile.TemporaryDirectory:
    made = tempfile.TemporaryDirectory()
    for rel, text in dict(TREE, **files).items():
        path = pathlib.Path(made.name) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if text is not None:
            path.write_text(text)
    return made


def git(root: pathlib.Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(root), env=ENV, capture_output=True, text=True, check=True).stdout


def ran(environ: dict, root: pathlib.Path, **given) -> tuple:
    """(what main returned, its printed lines, the reach/1 line read as JSON)."""
    out = io.StringIO()
    with redirect_stdout(out):
        code = reach_run.main(environ, root, **given)
    lines = out.getvalue().splitlines()
    return code, lines, json.loads(lines[-1].partition(" ")[2])


class Select(unittest.TestCase):
    def test_a_class_that_reaches_a_changed_module_at_any_remove_is_run_and_one_that_does_not_is_not(self):
        with tree({}) as at:
            for changed in (("pkg/calc.py",), ("pkg/show.py",)):
                with self.subTest(changed):
                    self.assertEqual(reach_run.select(pathlib.Path(at), changed, {}), ["tests.test_show.Shown"])
            # The modules of SLOW are left to the required checks, and a change nothing imports reaches no test.
            self.assertEqual(reach_run.select(pathlib.Path(at), ("pkg/other.py",), {}), [])

    def test_a_class_reached_through_a_helper_or_a_dotted_name_is_run(self):
        case = "\n\nclass %s(unittest.TestCase):\n    def test_it(self):\n        self.assertTrue(%s)\n"
        with tree({"tests/test_helper.py": "import unittest\n\nfrom pkg import show\n\n\ndef made():\n"
                   "    return show.shown(1)\n" + case % ("H", "made()"),
                   "tests/test_chain.py": "import unittest\n\nimport pkg.show\n" + case % ("C", "pkg.show.shown(1)")}) as at:
            self.assertEqual(reach_run.select(pathlib.Path(at), ("pkg/show.py",), {}),
                             ["tests.test_chain.C", "tests.test_helper.H", "tests.test_show.Shown"])

    def test_a_class_naming_a_changed_file_of_data_is_run(self):
        with tree({"pkg/sizes.py": "PATH = 'config/size.json'\n", "tests/test_sizes.py":
                   "import unittest\n\nfrom pkg import sizes\n\n\nclass S(unittest.TestCase):\n"
                   "    def test_s(self):\n        self.assertTrue(sizes.PATH)\n"}) as at:
            self.assertEqual(reach_run.select(pathlib.Path(at), ("config/size.json",), {}),
                             ["tests.test_named.Read", "tests.test_sizes.S"])

    def test_a_changed_test_module_runs_first_its_touched_classes_or_whole_where_a_line_outside_them_is(self):
        with tree({}) as at:
            changed = ("pkg/calc.py", "tests/test_show.py")
            self.assertEqual(reach_run.select(pathlib.Path(at), changed, {"tests/test_show.py": {13}}),
                             ["tests.test_show.Apart", "tests.test_show.Shown"])
            self.assertEqual(reach_run.select(pathlib.Path(at), changed, {"tests/test_show.py": {3}}),
                             ["tests.test_show"])
        with tree({"tests/test_show.py": TESTS + "\n    def broken(:\n"}) as at:
            self.assertEqual(reach_run.select(pathlib.Path(at), ("tests/test_show.py",), {"tests/test_show.py": {18}}),
                             ["tests.test_show"])

    def test_the_lines_a_hunk_touches_are_the_heads(self):
        diff = ("diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -3,0 +4,2 @@\n+a\n+b\n@@ -9 +11,0 @@\n-c\n"
                "--- a/gone.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-d\n")
        self.assertEqual(reach_run.touched(diff), {"x.py": {4, 5, 11, 12}})


class Run(unittest.TestCase):
    def test_no_run_begins_past_the_budget_and_what_was_not_run_is_said(self):
        times = iter([0.0, 0.0, 9.0])
        started = []

        def one(at, test, seconds):
            started.append(test)
            return (None, "") if test == "tests.b" else (0, "")
        with mock.patch.object(reach_run, "WORKERS", 1):
            done = reach_run.run(pathlib.Path("."), ["tests.a", "tests.b", "tests.c"], 5.0,
                                   clock=lambda: next(times), one=one)
        self.assertEqual(started, ["tests.a", "tests.b"])
        self.assertEqual((done["ran"], done["cut"], done["not_run"], done["findings"]),
                         (["tests.a"], ["tests.b"], ["tests.c"], []))

    def test_a_failed_test_is_red_on_the_line_that_defines_it(self):
        with tree({}) as at:
            out = ("======\nFAIL: test_two (tests.test_show.Shown.test_two)\n------\n"
                   "======\nERROR: test_one (tests.test_show.Apart)\n------\n")
            self.assertEqual(reach_run.failures(pathlib.Path(at), "tests.test_show", 1, out),
                             [{"code": "test_red", "path": "tests/test_show.py", "line": 7},
                              {"code": "test_red", "path": "tests/test_show.py", "line": 12}])
            # A run that fails with no test named is red on its own module; one passed or cut is not.
            self.assertEqual(reach_run.failures(pathlib.Path(at), "tests.test_show.Shown", 1, "Killed"),
                             [{"code": "test_red", "path": "tests/test_show.py", "line": 6}])
            self.assertEqual([reach_run.failures(pathlib.Path(at), "tests.test_show", s, "FAIL: a (b)") for s in (0, None)],
                             [[], []])

    def test_the_heads_tests_are_given_none_of_the_files_the_job_hands_a_step(self):
        probe = ("import os, unittest\n\n\nclass Env(unittest.TestCase):\n    def test_env(self):\n"
                 "        self.assertEqual([n for n in %r if n in os.environ], [])\n"
                 "        self.assertEqual(os.environ.get('MUTATING'), '1')\n") % (reach_run.STEP_FILES,)
        with tree({"tests/test_env.py": probe}) as at, mock.patch.dict(os.environ, {n: "x" for n in reach_run.STEP_FILES}):
            os.environ.pop("MUTATING", None)    # the shards' own setting, given by the tool, not by its parent
            status, output = reach_run.run_one(pathlib.Path(at), "tests.test_env", 60)
        self.assertEqual(status, 0, output)


class Main(unittest.TestCase):
    def test_a_change_s_red_test_is_named_and_the_job_stays_green(self):
        with tree({}) as at:
            root = pathlib.Path(at)
            git(root, "init", "-q", "-b", "main")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "base")
            git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
            (root / "pkg" / "calc.py").write_text(CALC.replace("* 2", "* 3"))
            git(root, "commit", "-q", "-am", "head")
            out = root / "summary.md"
            code, lines, said = ran({"GITHUB_STEP_SUMMARY": str(out)}, root)
            self.assertEqual(code, 0)
            self.assertEqual(lines[:-1], ["::warning file=tests/test_show.py,line=7::test_red"])
            self.assertEqual((said["findings"], said["selected"], said["ran"], said["not_run"], said["unread"]),
                             ([{"code": "test_red", "path": "tests/test_show.py", "line": 7}], 1, 1, [], []))
            self.assertIn("Silence is not clean", out.read_text())

    def test_a_selection_that_fails_says_not_selected_and_runs_nothing(self):
        with tempfile.TemporaryDirectory() as at:
            one = mock.Mock()
            code, lines, said = ran({}, pathlib.Path(at), one=one)
        self.assertEqual((code, lines[0], said["unread"], said["ran"]), (0, "not selected", ["not_selected:Unreadable"], 0))
        one.assert_not_called()
        with tempfile.TemporaryDirectory() as at:
            code, lines, said = ran({"EVENT": "pull_request", "HEAD_SHA": "a" * 40}, pathlib.Path(at), one=one)
        self.assertEqual((lines[0], said["unread"]), ("not selected", ["not_selected:NotSelected"]))
        one.assert_not_called()

    def test_any_event_but_a_pull_request_runs_nothing(self):
        one = mock.Mock()
        code, lines, said = ran({"EVENT": "merge_group"}, pathlib.Path("."), one=one)
        self.assertEqual((code, said), (0, {"unread": ["not_a_pull_request"]}))
        one.assert_not_called()


if __name__ == "__main__":
    unittest.main()
