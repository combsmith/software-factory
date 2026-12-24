"""The advisory run of the tests a change reaches, of issue 1883 (tools/reach_run.py)."""
from __future__ import annotations

import ast
import io
import json
import os
import pathlib
import re
import signal
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tools import reach_run

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
WORKFLOWS = pathlib.Path(__file__).resolve().parent.parent / ".github" / "workflows"
BASE = "${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}"
CALC = "def doubled(x):\n    return x * 2\n"
SHOW = "from pkg import calc\n\n\ndef shown(x):\n    return str(calc.doubled(x))\n"
TESTS = ("import unittest\n\nfrom pkg import show\n\n\nclass Shown(unittest.TestCase):\n    def test_two(self):\n"
         "        self.assertEqual(show.shown(1), '2')\n\n\nclass Within(unittest.TestCase):\n    def test_one(self):\n"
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
    tag, _, body = lines[-1].partition(" ")
    return code, lines, json.loads(body) if tag == "reach/1" else None


def alive(pid: int) -> bool:
    """Whether `pid` runs still, other than as a zombie not yet reaped."""
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")


class Select(unittest.TestCase):
    def test_a_class_that_reaches_a_changed_module_at_any_remove_is_run_and_one_that_does_not_is_not(self):
        with tree({}) as at:
            for changed in (("pkg/calc.py",), ("pkg/show.py",)):
                with self.subTest(changed):
                    self.assertEqual(reach_run.select(pathlib.Path(at), changed, {}), ["tests.test_show.Shown"])
            # The modules of SLOW are left to the required checks, and a change nothing imports reaches no test.
            self.assertEqual(reach_run.select(pathlib.Path(at), ("pkg/other.py",), {}), [])
            self.assertEqual(reach_run.select(pathlib.Path(at), ("tests/test_simulator.py",),
                                              {"tests/test_simulator.py": {3}}), [])

    def test_a_class_reached_through_a_helper_or_a_dotted_name_is_run(self):
        case = "\n\nclass %s(unittest.TestCase):\n    def test_it(self):\n        self.assertTrue(%s)\n"
        with tree({"tests/test_helper.py": "import unittest\n\nfrom pkg import show\n\n\ndef made():\n"
                   "    return show.shown(1)\n" + case % ("H", "made()"),
                   "tests/test_chain.py": "import unittest\n\nimport pkg.show\n" + case % ("C", "pkg.show.shown(1)")}) as at:
            self.assertEqual(reach_run.select(pathlib.Path(at), ("pkg/show.py",), {}),
                             ["tests.test_chain.C", "tests.test_helper.H", "tests.test_show.Shown"])

    def test_a_class_read_as_a_case_carries_a_change_to_the_classes_that_call_it(self):
        # A function binds Parent to a TestCase, so Helper may be a case; it may be a helper only, and Real calls it.
        # value() makes the change take a second round to reach Real; so does an edit in Helper.
        helped = ("import unittest\n\nfrom pkg import calc\nfrom pkg.parent import Parent\n\n\ndef loaded():\n"
                  "    from unittest import TestCase as Parent\n    return Parent\n\n\ndef value():\n"
                  "    return calc.doubled(1)\n\n\nclass Helper(Parent):\n    def test_value(self):\n"
                  "        return value()\n\n\nclass Real(unittest.TestCase):\n    def test_real(self):\n"
                  "        self.assertEqual(Helper().test_value(), 2)\n")
        with tree({"pkg/parent.py": "class Parent:\n    pass\n", "tests/test_helped.py": helped}) as at:
            at = pathlib.Path(at)
            self.assertEqual(reach_run.select(at, ("pkg/calc.py",), {}),
                             ["tests.test_helped.Helper", "tests.test_helped.Real", "tests.test_show.Shown"])
            self.assertEqual(reach_run.select(at, ("tests/test_helped.py",), {"tests/test_helped.py": {18}}),
                             ["tests.test_helped.Helper", "tests.test_helped.Real"])

    def test_a_class_reached_through_a_name_assigned_at_the_top_or_a_dotted_import_is_run(self):
        case = "\n\nclass %s(unittest.TestCase):\n    def test_it(self):\n        self.assertTrue(%s)\n"
        with tree({"tests/test_bound.py": "import unittest\n\nfrom pkg import calc\n\nD = calc.doubled\n"
                   "SIZE: str = open('config/size.json').read()\n\n\ndef twice():\n    return D(D(1))\n"
                   + case % ("B", "twice()") + case % ("S", "SIZE"),
                   "pkg/whole.py": "import pkg.calc\n", "tests/test_whole.py": "import unittest\n\nfrom pkg import whole"
                   "\n" + case % ("W", "whole")}) as at:
            self.assertEqual(reach_run.select(pathlib.Path(at), ("pkg/calc.py",), {}),
                             ["tests.test_bound.B", "tests.test_show.Shown", "tests.test_whole.W"])
            self.assertEqual(reach_run.select(pathlib.Path(at), ("config/size.json",), {}),
                             ["tests.test_bound.S", "tests.test_named.Read"])

    def test_a_class_naming_a_changed_file_of_data_is_run(self):
        with tree({"pkg/sizes.py": "PATH = 'config/size.json'\n", "tests/test_sizes.py":
                   "import unittest\n\nfrom pkg import sizes\n\n\nclass S(unittest.TestCase):\n"
                   "    def test_s(self):\n        self.assertTrue(sizes.PATH)\n\n\nclass Last(unittest.TestCase):\n"
                   "    def test_l(self):\n        self.assertTrue('size.json')\n\n\nclass Prefixed(unittest.TestCase):\n"
                   "    def test_p(self):\n        self.assertTrue('/srv/config/size.json')\n"}) as at:
            self.assertEqual(reach_run.select(pathlib.Path(at), ("config/size.json",), {}),
                             ["tests.test_named.Read", "tests.test_sizes.S", "tests.test_sizes.Last",
                              "tests.test_sizes.Prefixed"])

    def test_a_class_that_inherits_its_tests_is_run_and_a_mixin_of_tests_alone_is_not(self):
        base = ("import unittest\n\nfrom pkg import cases, show\nfrom tests import test_far\n\n\nclass Mixin:\n    def test_shown(self):\n"
                "        self.assertEqual(show.shown(1), '2')\n\n\nclass Mixed(Mixin, unittest.TestCase):\n    pass\n\n\n"
                "class Base(unittest.TestCase):\n    PATH = 'config/size.json'\n\n    def test_path(self):\n"
                "        self.assertTrue(self.PATH)\n\n\nclass Child(Base):\n    PATH = 'config/other.json'\n\n\n"
                "class Bare(unittest.TestCase):\n    PATH = 'config/size.json'\n\n\nclass Back(test_far.Loop):\n    pass\n"
                "\n\nclass Used(cases.Helper):\n    VALUE = show.shown\n")
        case = "\n\nclass %s:\n    %sdef test_it(self):\n        self.assertTrue('config/far.json')\n"
        far = ("from unittest import IsolatedAsyncioTestCase, TestCase\nfrom unittest.case import TestCase as Plain\n"
               "from unittest.mock import Mock\n\nfrom outside import Outer\nfrom tests import test_base\n\n\n"
               "class Far(test_base.Base):\n    PATH = 'config/far.json'\n"
               + case % ("Own(TestCase)", "") + case % ("Loop(test_base.Back)", "")
               + case % ("Waits(IsolatedAsyncioTestCase)", "async ") + case % ("Deep(Plain)", "")
               + case % ("TestCase(TestCase)", "") + case % ("Again(test_base.Mixed)", "")
               + case % ("Fancy(Outer)", "") + case % ("Mocked(Mock)", "") + "\n\nclass Further(Far):\n    pass\n")
        helper = "import unittest\n\n\nclass Helper(unittest.TestCase):\n    def test_it(self):\n        self.assertTrue(self.VALUE)\n"
        with tree({"tests/test_base.py": base, "tests/test_far.py": far, "pkg/cases.py": helper}) as at:
            at = pathlib.Path(at)
            # A base in another module carries a change to its subclass; a base not found may be a TestCase.
            for changed, run in ((("pkg/show.py",), ["tests.test_base.Mixed", "tests.test_base.Used", "tests.test_far.Far",
                                                     "tests.test_far.Again", "tests.test_far.Further",
                                                     "tests.test_show.Shown"]),
                                 (("config/other.json",), ["tests.test_base.Child"]),
                                 (("config/far.json",), ["tests.test_far.Far", "tests.test_far.Own", "tests.test_far.Waits",
                                                         "tests.test_far.Deep", "tests.test_far.TestCase",
                                                         "tests.test_far.Again", "tests.test_far.Fancy",
                                                         "tests.test_far.Further"]),
                                 (("config/size.json",), ["tests.test_base.Base", "tests.test_base.Child",
                                                          "tests.test_far.Far", "tests.test_far.Further",
                                                          "tests.test_named.Read"])):
                with self.subTest(changed):
                    self.assertEqual(reach_run.select(at, changed, {}), run)
            self.assertEqual(reach_run.select(at, ("pkg/show.py", "tests/test_far.py"), {"tests/test_far.py": {1}}),
                             ["tests.test_far", "tests.test_base.Mixed", "tests.test_base.Used",
                              "tests.test_show.Shown"])
            # An edit inside a base runs its subclasses too, which run the edited test.
            line = base.splitlines().index("        self.assertTrue(self.PATH)") + 1
            self.assertEqual(reach_run.select(at, ("tests/test_base.py",), {"tests/test_base.py": {line}}),
                             ["tests.test_base.Base", "tests.test_base.Child", "tests.test_far.Far",
                              "tests.test_far.Again", "tests.test_far.Further"])

    def test_a_long_chain_of_bases_is_read_whole(self):
        parsed = {"tests/test_m%d.py" % at: ast.parse("from tests.test_m%d import C%d\n\n\nclass C%d(C%d):\n    pass\n"
                                                     % (at - 1, at - 1, at, at - 1)) for at in range(3000, 0, -1)}
        parsed["tests/test_m0.py"] = ast.parse("import unittest\n\n\nclass C0(unittest.TestCase):\n"
                                               "    def test_it(self):\n        pass\n")
        self.assertEqual(len(reach_run._cases(parsed)[0]), 3001)

    def test_a_class_naming_a_changed_script_by_its_path_is_run_and_one_naming_only_its_last_part_is_not(self):
        case = "\n\nclass %s(unittest.TestCase):\n    def test_it(self):\n        self.assertTrue(%s)\n"
        path = "pathlib.Path(%s) / 'stub.py'"
        with tree({"tools/jobs/stub.py": "print(1)\n", "pkg/runner.py": "SCRIPT = 'tools/jobs/stub.py'\n",
                   "tests/test_runner.py": "import unittest\n\nfrom pkg import runner\n" + case % ("Runs", "runner.SCRIPT"),
                   "tests/test_script.py": "import pathlib\nimport unittest\n"
                   + case % ("Whole", "'tools/jobs/stub.py'") + case % ("Prefixed", "'/x/tools/jobs/stub.py'")
                   + case % ("Parts", path % "'tools') / ('jobs'") + case % ("Grouped", path % "'tools/jobs'")
                   + case % ("Split", "pathlib.Path('tools') / 'jobs/stub.py'")
                   + case % ("Last", "'stub.py'") + case % ("Partial", path % "'tools'")
                   + case % ("Other", path % "'pkg/jobs'") + case % ("Longer", "'mytools/jobs/stub.py'")
                   + case % ("Sibling", "pathlib.Path('tools/jobs') / 'other.py'")}) as at:
            # A module of code naming a script does not reach it: only a test class's own strings do.
            self.assertEqual(reach_run.select(pathlib.Path(at), ("tools/jobs/stub.py",), {}),
                             ["tests.test_script.Whole", "tests.test_script.Prefixed", "tests.test_script.Parts",
                              "tests.test_script.Grouped", "tests.test_script.Split"])

    def test_a_test_module_carries_a_change_to_the_test_modules_that_import_it(self):
        case = "\n\nclass %s(unittest.TestCase):\n    def test_it(self):\n        self.assertTrue(%s)\n"
        with tree({"tests/test_low.py": "import unittest\n\nLOW = 1\n" + case % ("Low", "LOW"),
                   "tests/test_mid.py": "import unittest\n\nfrom tests.test_low import LOW\n\nMID = LOW\n"
                   + case % ("Mid", "MID"),
                   "tests/test_top.py": "import unittest\n\nfrom tests import test_mid\n\n\nSIZE = 'config/size.json'\n"
                   + case % ("Top", "test_mid.MID") + case % ("Apart", "SIZE"),
                   "tests/test_far.py": "import unittest\n\nfrom tests import test_top\n"
                   + case % ("Far", "test_top.SIZE")}) as at:
            self.assertEqual(reach_run.select(pathlib.Path(at), ("tests/test_low.py",), {"tests/test_low.py": {3}}),
                             ["tests.test_low", "tests.test_far.Far", "tests.test_mid.Mid", "tests.test_top.Top"])
            # A test module naming a changed file reaches its own classes only, never the modules importing it.
            self.assertEqual(reach_run.select(pathlib.Path(at), ("config/size.json",), {}),
                             ["tests.test_named.Read", "tests.test_top.Apart"])

    def test_a_changed_test_module_runs_first_its_touched_classes_or_whole_where_a_line_outside_them_is(self):
        with tree({}) as at:
            changed = ("pkg/calc.py", "tests/test_show.py")
            self.assertEqual(reach_run.select(pathlib.Path(at), changed, {"tests/test_show.py": {13}}),
                             ["tests.test_show.Within", "tests.test_show.Shown"])
            self.assertEqual(reach_run.select(pathlib.Path(at), changed, {"tests/test_show.py": {3}}),
                             ["tests.test_show"])
        with tree({"tests/test_show.py": TESTS + "\n    def broken(:\n"}) as at:
            self.assertEqual(reach_run.select(pathlib.Path(at), ("tests/test_show.py",), {"tests/test_show.py": {18}}),
                             ["tests.test_show"])
        # Nor does a change with no lines read, or a module that is not UTF-8, run less than the whole module.
        with tree({}) as at:
            (pathlib.Path(at) / "tests" / "test_show.py").write_bytes(b"# -*- coding: latin-1 -*-\n# \xe9\n")
            self.assertEqual(reach_run.select(pathlib.Path(at), ("tests/test_show.py", "tests/test_named.py"),
                                              {"tests/test_show.py": {2}}), ["tests.test_named", "tests.test_show"])

    def test_a_removal_after_a_test_modules_last_class_runs_the_module_whole(self):
        lasts = ("import unittest\n\n\nclass First(unittest.TestCase):\n    def test_f(self):\n        pass\n\n\n"
                 "class Last(unittest.TestCase):\n    def test_l(self):\n        pass\n")
        with tree({"tests/test_lasts.py": lasts}) as at:
            self.assertEqual(reach_run.select(pathlib.Path(at), ("tests/test_lasts.py",), {"tests/test_lasts.py": {11, 12}}),
                             ["tests.test_lasts"])
            self.assertEqual(reach_run.select(pathlib.Path(at), ("tests/test_lasts.py",), {"tests/test_lasts.py": {11}}),
                             ["tests.test_lasts.Last"])

    def test_a_removal_between_two_classes_folded_into_an_edit_runs_the_module_whole(self):  # issue 2108
        # `SHARED = 1` at line 7, between First and Mid, is removed with Mid's header changed, or lines added to First.
        base = ("import unittest\n\n\nclass First(unittest.TestCase):\n    def test_f(self):\n        pass\n"
                "class Mid(unittest.TestCase):\n    def test_m(self):\n        pass\n\n\n"
                "class Uses(unittest.TestCase):\n    def test_u(self):\n        self.assertEqual(SHARED, 1)\n")
        header = "diff --git a/tests/test_folded.py b/tests/test_folded.py\n--- a/tests/test_folded.py\n+++ b/tests/test_folded.py\n"
        for hunk, head in (("@@ -7,2 +7 @@\n-SHARED = 1\n-class Mid(unittest.TestCase):\n+class Mid(unittest.TestCase):  # m\n",
                            base.replace("class Mid(unittest.TestCase):", "class Mid(unittest.TestCase):  # m")),
                           ("@@ -7 +7 @@\n-SHARED = 1\n+        pass\n", base.replace("class Mid", "        pass\nclass Mid")),
                           # A removal replaced by more lines than it removed touches its sides too.
                           ("@@ -7 +7,2 @@\n-SHARED = 1\n+        pass\n+        pass\n",
                            base.replace("class Mid", "        pass\n        pass\nclass Mid"))):
            with self.subTest(hunk=hunk[:13]), tree({"tests/test_folded.py": head}) as at:
                lines = reach_run.touched(header + hunk)
                self.assertEqual(reach_run.select(pathlib.Path(at), ("tests/test_folded.py",), lines), ["tests.test_folded"])

    def test_a_removed_class_header_or_top_level_line_runs_the_module_whole(self):  # issue 2166
        # `SHARED = 1` and Mid's header, lines 7 and 8, become one line in First; Uses reads SHARED.
        head = ("import unittest\n\n\nclass First(unittest.TestCase):\n    def test_f(self):\n        pass\n"
                "        pass\n    def test_m(self):\n        pass\n\n\n"
                "class Uses(unittest.TestCase):\n    def test_u(self):\n        self.assertEqual(SHARED, 1)\n")
        header = "diff --git a/tests/test_swallow.py b/tests/test_swallow.py\n--- a/tests/test_swallow.py\n+++ b/tests/test_swallow.py\n"
        with tree({"tests/test_swallow.py": head}) as at:
            for hunk, run in (("@@ -7,2 +7 @@\n-SHARED = 1\n-class Mid(unittest.TestCase):\n+        pass\n", "tests.test_swallow"),
                              ("@@ -7 +7 @@\n-class Mid(unittest.TestCase):\n+        pass\n", "tests.test_swallow"),
                              # A pure removal, one behind a form feed, or one a lone CR ends inside another line.
                              ("@@ -8,2 +7,0 @@\n-SHARED = 1\n-class Mid(unittest.TestCase):\n", "tests.test_swallow"),
                              ("@@ -7,3 +7 @@\n-        return\n-SHARED = 1\n-class Mid(unittest.TestCase):\n+        pass\n",
                               "tests.test_swallow"),
                              ("@@ -7 +7 @@\n-class Mid(unittest.TestCase):\r\n+        pass\r\n", "tests.test_swallow"),
                              ("@@ -7,2 +7 @@\n- \fSHARED = 1\n-    \fclass Mid(unittest.TestCase):\n+        pass\n",
                               "tests.test_swallow"),
                              ("@@ -7 +7 @@\n-        pass\rSHARED = 1\rclass Mid(unittest.TestCase):\n+        pass\n",
                               "tests.test_swallow"),
                              ("@@ -7 +7 @@\n-        pass\rSHARED = 1\r# note\n+        pass\n", "tests.test_swallow"),
                              ("@@ -7 +7 @@\n-        pass\rclass Mid(unittest.TestCase):\n+        pass\n", "tests.test_swallow"),
                              ("@@ -7 +7 @@\n-    \f    \fclass Mid(unittest.TestCase):\n+        pass\n", "tests.test_swallow"),
                              ("@@ -7 +7 @@\n-        pass\r        pass\rSHARED = 1\rclass Mid(unittest.TestCase):\n+        pass\n",
                               "tests.test_swallow"),
                              # A form feed past the indent sets no column back, nor one before an indent, a comment
                              # or nothing.
                              ("@@ -7 +7 @@\n-SHARED = 1  # \f note\n+        pass\n", "tests.test_swallow"),
                              ("@@ -7 +7 @@\n-SHARED = 1\f\n+        pass\n", "tests.test_swallow"),
                              ("@@ -7 +7 @@\n-        return  # \fnote\n+        pass\n", "tests.test_swallow.First"),
                              ("@@ -7 +7 @@\n-    \f        return\n+        pass\n", "tests.test_swallow.First"),
                              ("@@ -7 +7 @@\n-\f\n+        pass\n", "tests.test_swallow.First"),
                              ("@@ -7 +7 @@\n- \f# note\n+        pass\n", "tests.test_swallow.First"),
                              # A CRLF line's CR ends nothing: an indented line removed with it leaves First alone.
                              ("@@ -7 +7 @@\n-        return\r\n+        pass\r\n", "tests.test_swallow.First"),
                              # A line removed inside First, or a comment, leaves First alone to run.
                              ("@@ -7 +7 @@\n-        return\n+        pass\n", "tests.test_swallow.First"),
                              ("@@ -7 +7 @@\n-# note\n+        pass\n", "tests.test_swallow.First")):
                with self.subTest(hunk=hunk):
                    self.assertEqual(reach_run.select(pathlib.Path(at), ("tests/test_swallow.py",),
                                                      reach_run.touched(header + hunk)), [run])

    def test_a_removal_between_two_adjacent_classes_runs_the_module_whole(self):
        # A removed `SHARED = 1` stood between First and Mid; Uses reads it. The diff touches lines 6 and 7.
        adjacent = ("import unittest\n\n\nclass First(unittest.TestCase):\n    def test_f(self):\n        pass\n"
                    "class Mid(unittest.TestCase):\n    def test_m(self):\n        pass\n\n\n"
                    "class Uses(unittest.TestCase):\n    def test_u(self):\n        self.assertEqual(SHARED, 1)\n")
        with tree({"tests/test_adjacent.py": adjacent}) as at:
            changed = ("tests/test_adjacent.py",)
            self.assertEqual(reach_run.select(pathlib.Path(at), changed, {"tests/test_adjacent.py": {6, 7}}),
                             ["tests.test_adjacent"])
            self.assertEqual(reach_run.select(pathlib.Path(at), changed, {"tests/test_adjacent.py": {5, 6}}),
                             ["tests.test_adjacent.First"])
            # So does such a removal beside another edit, or between two classes of one name.
            self.assertEqual(reach_run.select(pathlib.Path(at), changed, {"tests/test_adjacent.py": {6, 7, 9}}),
                             ["tests.test_adjacent"])
        with tree({"tests/test_adjacent.py": adjacent.replace("class First", "class Mid")}) as at:
            self.assertEqual(reach_run.select(pathlib.Path(at), changed, {"tests/test_adjacent.py": {6, 7}}),
                             ["tests.test_adjacent"])

    def test_a_class_whose_base_is_named_in_two_scopes_is_a_case_if_either_module_holds_one(self):  # issue 2107
        low = "import unittest\n\n\nclass Low(unittest.TestCase):\n    def test_low(self):\n        self.assertTrue(self.PATH)\n"
        # The later binding of `Low`, in a function, is a class that is no TestCase, in a module named before the
        # TestCase's or after it.
        for package in ("pkg", "zpkg"):
            sub = ("from tests.test_low import Low\n\n\nclass Sub(Low):\n    PATH = 'config/sub.json'\n\n\n"
                   "def later():\n    from %s.other import Low\n    return Low\n" % package)
            files = {"tests/test_low.py": low, "tests/test_sub.py": sub, package + "/other.py": "class Low:\n    pass\n"}
            with self.subTest(package=package), tree(files) as at:
                self.assertEqual(reach_run.select(pathlib.Path(at), ("config/sub.json",), {}), ["tests.test_sub.Sub"])
        # A module bound alone to a base's name in another scope is no class: abc.ABC stays the base of a mixin.
        for module in ("abc", "unittest"):
            mixin = ("import unittest\nfrom abc import ABC\n\n\ndef helper():\n    import %s as ABC\n    return ABC\n\n\n"
                     "class Mixin(ABC):\n    def test_it(self):\n        pass\n\n\nclass Concrete(Mixin, unittest.TestCase):\n"
                     "    pass\n" % module)
            with self.subTest(module=module):
                self.assertEqual(reach_run._cases({"tests/test_mixin.py": ast.parse(mixin)})[0],
                                 {("tests/test_mixin.py", "Concrete")})
        # Nor is a module or a package of the tree (issue 2139), with or without its package's __init__.py.
        plain = {"tests/test_low.py": "class Base:\n    pass\n", "tests/helpers.py": "", "tests/pkg/Base.py": "",
                 "tests/use.py": "import tests.pkg.Base\nprint(tests.pkg.Base, '__mro_entries__')\n"}
        for module, init in (("tests.helpers", ""), ("tests.helpers", None), ("tests", ""), ("tests", None),
                             ("tests.pkg.Base", "")):
            mixin = ("import unittest\nfrom tests.test_low import Base\n\n\ndef helper():\n    import %s as Base\n"
                     "    return Base\n\n\nclass Mixin(Base):\n    def test_it(self):\n        pass\n\n\n"
                     "class Concrete(Mixin, unittest.TestCase):\n    pass\n" % module)
            files = dict(plain, **{"tests/test_mixin.py": mixin})
            if init is not None:
                files.update({"tests/__init__.py": "", "tests/pkg/__init__.py": init})
            with self.subTest(module=module, init=init):
                self.assertEqual(reach_run._cases({rel: ast.parse(text) for rel, text in files.items()})[0],
                                 {("tests/test_mixin.py", "Concrete")})
        # But a name its package binds is read before its module: a TestCase there keeps the subclass a case.
        case = "import unittest\n\n\nclass Base(unittest.TestCase):\n    pass\n"
        for init, held in (("", False), ("class Base:\n    pass\n", False), (case, True),
                           ("from unittest import TestCase as Base\n", True), ("import unittest\nBase = unittest.TestCase\n", True),
                           ("def __getattr__(name):\n    import unittest\n    return unittest.TestCase\n", True),
                           ("import unittest\nglobals()['Base'] = unittest.TestCase\n", True),
                           ("from tests.support import *\n", True)):
            files = dict(plain, **{"tests/__init__.py": "", "tests/pkg/__init__.py": init, "tests/support.py": case,
                                   "tests/test_mixin.py": "from tests.pkg import Base\n\n\nclass Mixin(Base):\n"
                                                          "    def test_it(self):\n        pass\n"})
            with self.subTest(init=init):
                self.assertEqual(reach_run._cases({rel: ast.parse(text) for rel, text in files.items()})[0],
                                 {("tests/test_mixin.py", "Mixin")} if held else set())
        # A module with a hook, or a __getattr__ that may give one, may be a TestCase: its own, set from outside,
        # star-imported, or its class's. Two classes read the stores found once.
        getter = "import types\nimport unittest\n__all__ = ['__getattr__']\n\n\ndef __getattr__(name):\n    return lambda bases: (unittest.TestCase,)\n"
        for helpers, hook in (("from unittest import TestCase\n\n\ndef __mro_entries__(bases):\n    return (TestCase,)\n", ""),
                              ("import unittest\nglobals()['__mro_entries__'] = lambda bases: (unittest.TestCase,)\n", ""),
                              ("from tests.getter import *\n", ""),
                              ("", "Base.__mro_entries__ = lambda bases: (unittest.TestCase,)\n"),
                              ("", "Base.__getattr__ = lambda name: lambda bases: (unittest.TestCase,)\n"),
                              ("import sys\nfrom tests.getter import Hooked\n\nsys.modules[__name__].__class__ = Hooked\n", ""),
                              ("", "import tests.setup\n")):
            files = dict(plain, **{"tests/helpers.py": helpers, "tests/getter.py": getter + "\n\nclass Hooked(types.ModuleType):\n"
                                   "    def __mro_entries__(self, bases):\n        return (unittest.TestCase,)\n",
                                   "tests/setup.py": "import tests.helpers as h\nimport unittest\n\n\ndef install():\n"
                                   "    h.__mro_entries__ = lambda bases: (unittest.TestCase,)\n\n\ninstall()\n"
                                   if "setup" in hook else "",
                                   "tests/test_mixin.py": "import unittest\nimport tests.helpers as Base\n"
                                   + hook + "\n\nclass Mixin(Base):\n    def test_it(self):\n        pass\n\n\n"
                                   "class Other(Base):\n    def test_it(self):\n        pass\n"})
            with self.subTest(helpers=helpers):
                self.assertEqual(reach_run._cases({rel: ast.parse(text) for rel, text in files.items()})[0],
                                 {("tests/test_mixin.py", "Mixin"), ("tests/test_mixin.py", "Other")})
        # Nor one a module sets on the package from outside, nor a module whose __getattr__ may give a hook.
        for setter, module in (("import tests.pkg\ntests.pkg.Base = unittest.TestCase\n", ""),
                               ("", "import unittest\n\n\ndef __getattr__(name):\n    return lambda bases: (unittest.TestCase,)\n")):
            files = dict(plain, **{"tests/__init__.py": "", "tests/pkg/__init__.py": "", "tests/pkg/Base.py": module,
                                   "tests/test_mixin.py": "import unittest\n" + setter + "from tests.pkg import Base\n\n\n"
                                   "class Mixin(Base):\n    def test_it(self):\n        pass\n"})
            with self.subTest(setter=setter, module=module):
                self.assertEqual(reach_run._cases({rel: ast.parse(text) for rel, text in files.items()})[0],
                                 {("tests/test_mixin.py", "Mixin")})
        # Nor a module, of the tree or not, whose name the importing module rebinds at its top (issue 2227); two
        # classes read the names found once.
        for module, rebind in (("tests.helpers", "Base = unittest.TestCase\n"), ("abc", "Base: type = unittest.TestCase\n")):
            files = dict(plain, **{"tests/test_mixin.py": "import unittest\nimport %s as Base\n%s\n\nclass Mixin(Base):\n"
                                   "    def test_it(self):\n        pass\n\n\nclass Other(Base):\n    def test_it(self):\n"
                                   "        pass\n" % (module, rebind)})
            with self.subTest(module=module, rebind=rebind):
                self.assertEqual(reach_run._cases({rel: ast.parse(text) for rel, text in files.items()})[0],
                                 {("tests/test_mixin.py", "Mixin"), ("tests/test_mixin.py", "Other")})
        # A class so rebound keeps what it was imported as: Child inherits its test (#2248, Codex).
        for rebind in ("Base: type\n", "Base = Base\n"):
            files = dict(plain, **{"tests/base.py": "import unittest\n\n\nclass Base(unittest.TestCase):\n"
                                   "    def test_it(self):\n        pass\n", "tests/test_child.py":
                                   "from tests.base import Base\n%s\n\nclass Child(Base):\n    PATH = 1\n" % rebind})
            with self.subTest(rebind=rebind):
                self.assertIn(("tests/test_child.py", "Child"),
                              reach_run._cases({rel: ast.parse(text) for rel, text in files.items()})[0])
        # An attribute set on it rebinds no name: the module stays no class.
        files = dict(plain, **{"tests/test_mixin.py": "import tests.helpers as Base\nBase.other = 1\n\n\nclass Mixin(Base):\n"
                               "    def test_it(self):\n        pass\n"})
        self.assertEqual(reach_run._cases({rel: ast.parse(text) for rel, text in files.items()})[0], set())
        # A name read through the module is not the module: it may be a TestCase, bound in a way no tree shows.
        for helpers in ("from unittest import TestCase as Case\n", "import unittest\nexec('Case = unittest.TestCase')\n"):
            files = dict(plain, **{"tests/helpers.py": helpers, "tests/test_mixin.py":
                         "import tests.helpers as Base\n\n\nclass Mixin(Base.Case):\n    def test_it(self):\n        pass\n"})
            with self.subTest(helpers=helpers):
                self.assertEqual(reach_run._cases({rel: ast.parse(text) for rel, text in files.items()})[0],
                                 {("tests/test_mixin.py", "Mixin")})

    def test_a_cycle_two_scopes_make_hides_no_case_whatever_the_order_of_the_files(self):  # issue 2107
        # A's base is test_b's TestCase or, through a function never called, test_c's Base, which derives from A.
        a = ("def later():\n    from tests.test_c import Base\n    return Base\n\n\n"
             "if True:\n    from tests.test_b import Base\n\n\nclass A(Base):\n    def test_a(self):\n        pass\n")
        b = "import unittest\n\n\nclass Base(unittest.TestCase):\n    pass\n"
        c = "from tests.test_a import A\n\n\nclass Base(A):\n    def test_c(self):\n        pass\n"
        # Or the TestCase is A's other base, and test_b's Base a mixin that brings A its test later.
        mixed = (a.replace("class A(Base):\n    def test_a(self):\n        pass\n", "class A(Base, unittest.TestCase):\n"
                           "    pass\n").replace("if True:", "import unittest\n\n\nif True:"),
                 "class Base:\n    def test_b(self):\n        pass\n", c.replace("def test_c", "def helper"))
        for a, b, c in ((a, b, c), mixed):
            files = {"tests/test_a.py": a, "tests/test_b.py": b, "tests/test_c.py": c}
            rels = list(files)
            for order in [rels[n:] + rels[:n] for n in range(3)] + [(rels[n:] + rels[:n])[::-1] for n in range(3)]:
                with self.subTest(a=a, order=order):
                    cases, _ = reach_run._cases({rel: ast.parse(files[rel]) for rel in order})
                    self.assertEqual(cases, {("tests/test_a.py", "A"), ("tests/test_c.py", "Base")})

    def test_a_base_named_in_more_scopes_than_are_read_may_be_a_case(self):  # issue 2107
        for scopes, case in ((reach_run.BINDINGS, False), (reach_run.BINDINGS + 1, True)):
            text = "".join("def f%d():\n    from unittest.m%d import Mixin\n\n\n" % (n, n) for n in range(scopes))
            with self.subTest(scopes=scopes):
                cases, bases = reach_run._cases({"tests/test_many.py": ast.parse(
                    text + "class Many(Mixin):\n    def test_it(self):\n        pass\n")})
                self.assertEqual(cases, {("tests/test_many.py", "Many")} if case else set())
                self.assertEqual(len(bases[("tests/test_many.py", "Many")]), 1 if case else scopes)
        # Past them, a module of the tree named still carries its tests to a class that has none of its own, and the
        # name, still unknown, may be its TestCase.
        low = "class Low:\n    def test_low(self):\n        pass\n"
        # Each name is read alone, its other modules here named before the tree's, and a dotted base through its module.
        text = "".join("def f%d():\n    from aaa.m%d import Low\n    from aaa.k%d import mod\n    from aaa.h%d import Mixin\n"
                       "    from aaa.p%d import pkg\n\n\n" % (n, n, n, n, n) for n in range(reach_run.BINDINGS - 1))
        text += ("def g():\n    from tests.test_aaa import Low\n    from aaa.k import mod\n    from aaa.h import Mixin\n"
                 "    from aaa.p import pkg\n\n\ndef h():\n    from aaa.i import Mixin\n\n\nfrom tests.test_low import Low\n"
                 "from tests import test_low as mod\nimport tests as pkg\n\n\nclass First(Mixin):\n    pass\n\n\n"
                 "class Many(Low):\n    pass\n\n\nclass Dotted(mod.Low):\n    pass\n\n\nclass Deep(pkg.test_low.Low):\n    pass\n")
        # A module read first, the same name past BINDINGS in it naming no module of the tree, keeps nothing from here.
        other = "".join("def f%d():\n    from aaa.m%d import Low\n\n\n" % (n, n) for n in range(reach_run.BINDINGS + 1))
        cases, _ = reach_run._cases({"tests/test_a.py": ast.parse(other + "class Other(Low):\n    pass\n"),
                                     "tests/test_low.py": ast.parse(low), "tests/test_aaa.py": ast.parse(
            "class Low:\n    pass\n"), "tests/test_many.py": ast.parse(text)})
        self.assertEqual(cases, {("tests/test_many.py", name) for name in ("Many", "Dotted", "Deep")})
        # And past them in the tree too, it is unknown and may carry any test, so a crafted module costs no square of its
        # classes.
        for kept in (reach_run.BINDINGS, reach_run.BINDINGS + 1):
            text = "".join("def f%d():\n    from tests.test_low import A%d as Low\n\n\n" % (n, n) for n in range(kept))
            with self.subTest(kept=kept):
                _, bases = reach_run._cases({"tests/test_low.py": ast.parse(low), "tests/test_many.py": ast.parse(
                    text + "def g():\n    from aaa import Low\n\n\nclass Many(Low):\n    def test_it(self):\n        pass\n")})
                self.assertEqual(bases[("tests/test_many.py", "Many")], [(None, "Low")] + (
                    [("tests/test_low.py", "A%d" % n) for n in sorted(range(kept), key=str)] if kept == reach_run.BINDINGS
                    else [reach_run.ANY]))
        # Whose tests and any change a subclass still takes, a dotted base too, as it would from any of them.
        control = "import unittest\n\n\nclass Control(unittest.TestCase):\n    def test_it(self):\n        self.assertTrue('config/other.json')\n"
        with tree({"tests/test_low.py": low, "tests/test_sub.py": text + "class Sub(Low):\n    pass\n\n\n"
                   "class Dotted(Low.Inner):\n    pass\n", "tests/test_control.py": control}) as at:
            for changed, control in (("config/other.json", ["tests.test_control.Control"]), ("config/none.json", [])):
                with self.subTest(changed=changed):
                    self.assertEqual(reach_run.select(pathlib.Path(at), (changed,), {}),
                                     control + ["tests.test_sub.Sub", "tests.test_sub.Dotted"])

    def test_a_name_imported_in_two_scopes_reaches_both_modules(self):
        twice = ("import unittest\n\nfrom pkg.calc import doubled\n\n\nclass Top(unittest.TestCase):\n    def test_top(self):\n"
                 "        self.assertEqual(doubled(1), 2)\n\n\nclass Inner(unittest.TestCase):\n    def test_inner(self):\n"
                 "        from pkg.other import doubled\n        self.assertTrue(doubled)\n")
        # A module between them, binding the name at the top and again in a function, carries both on.
        mid = "from pkg.calc import doubled\n\n\ndef later():\n    from pkg.other import doubled\n    return doubled\n"
        through = ("import unittest\n\nfrom pkg import mid\n\n\nclass Through(unittest.TestCase):\n    def test_it(self):\n"
                   "        self.assertTrue(mid.later())\n")
        files = {"pkg/other.py": "def doubled(x):\n    return x\n", "pkg/mid.py": mid, "tests/test_twice.py": twice,
                 "tests/test_through.py": through}
        with tree(files) as at:
            for changed, run in (("pkg/calc.py", "tests.test_twice.Top"), ("pkg/other.py", "tests.test_twice.Inner")):
                with self.subTest(changed=changed):
                    selected = reach_run.select(pathlib.Path(at), (changed,), {})
                    self.assertIn(run, selected)
                    self.assertIn("tests.test_through.Through", selected)

    def test_a_class_whose_one_import_binds_a_name_twice_reaches_the_first_module(self):
        bound = ("import unittest\n\n\nclass First(unittest.TestCase):\n    def test_first(self):\n"
                 "        from pkg import calc as r, other as r\n        self.assertTrue(True)\n\n\n"
                 "class Dotted(unittest.TestCase):\n    def test_dotted(self):\n"
                 "        import pkg.calc as r, json as r\n        self.assertTrue(True)\n\n\n"
                 "class Apart(unittest.TestCase):\n    def test_apart(self):\n        self.assertTrue(True)\n")
        # Dotted was found before too, through the dotted name `import pkg.calc` binds as well: it guards that binding.
        with tree({"pkg/other.py": "X = 1\n", "tests/test_bound.py": bound}) as at:
            selected = reach_run.select(pathlib.Path(at), ("pkg/calc.py",), {})
            self.assertIn("tests.test_bound.First", selected)
            self.assertIn("tests.test_bound.Dotted", selected)
            self.assertNotIn("tests.test_bound.Apart", selected)

    def test_a_class_whose_relative_import_binds_a_name_it_never_uses_reaches_the_module(self):
        helper = "from pkg.calc import doubled\n"
        relative = ("import unittest\n\n\nclass R(unittest.TestCase):\n    def test_r(self):\n"
                    "        from . import helper as h\n        self.assertTrue(True)\n\n\n"
                    "class Apart(unittest.TestCase):\n    def test_apart(self):\n        self.assertTrue(True)\n")
        with tree({"tests/helper.py": helper, "tests/test_relative.py": relative}) as at:
            selected = reach_run.select(pathlib.Path(at), ("pkg/calc.py",), {})
            self.assertIn("tests.test_relative.R", selected)
            self.assertNotIn("tests.test_relative.Apart", selected)

    def test_a_star_import_of_a_changed_module_runs_each_class_of_the_test_module(self):
        star = ("import unittest\n\nfrom pkg.calc import *\n\n\nclass S(unittest.TestCase):\n    def test_s(self):\n"
                "        self.assertEqual(compute(1), 2)\n")
        other = ("import unittest\n\nfrom pkg.other import *\n\n\nclass O(unittest.TestCase):\n    def test_o(self):\n"
                 "        self.assertTrue(X)\n")
        # A package's star import brings in a submodule its __all__ names, though the package never imports it.
        package = ("import unittest\n\nfrom pkg import *\n\n\nclass P(unittest.TestCase):\n    def test_p(self):\n"
                   "        self.assertEqual(calc.compute(1), 2)\n")
        relative = ("import unittest\n\nfrom .support import *\n\n\nclass R(unittest.TestCase):\n    def test_r(self):\n"
                    "        self.assertTrue(HELP)\n")
        # `from . import *` names the package alone: the changed module under it is reached only as the package's.
        dot = ("import unittest\n\nfrom . import *\n\n\nclass D(unittest.TestCase):\n    def test_d(self):\n"
               "        self.assertTrue(support.HELP)\n")
        files = {"pkg/__init__.py": "__all__ = [\"calc\"]\n", "tests/test_dot.py": dot, "pkg/other.py": "X = 1\n", "tests/support.py": "HELP = 1\n",
                 "tests/test_star.py": star, "tests/test_other.py": other, "tests/test_package.py": package,
                 "tests/test_relative.py": relative}
        with tree(files) as at:
            for changed, run in (("pkg/calc.py", "tests.test_star.S"), ("pkg/calc.py", "tests.test_package.P"),
                                 ("tests/support.py", "tests.test_relative.R"), ("tests/support.py", "tests.test_dot.D")):
                with self.subTest(changed=changed, run=run):
                    self.assertIn(run, reach_run.select(pathlib.Path(at), (changed,), {}))
            self.assertNotIn("tests.test_other.O", reach_run.select(pathlib.Path(at), ("pkg/calc.py",), {}))

    def test_a_star_import_of_a_package_carries_a_change_through_the_module_that_makes_it(self):  # issue 2472
        case = "import unittest\n\nfrom %s import %s\n\n\nclass %s(unittest.TestCase):\n    def test_it(self):\n        self.assertTrue(%s)\n"
        files = {"pkg/__init__.py": "__all__ = [\"calc\", \"deep\"]\n", "pkg/deep/__init__.py": "__all__ = [\"leaf\"]\n",
                 "pkg/deep/leaf.py": "X = 1\n", "pkg/wrap.py": "from pkg import *\n", "other/inner.py": "from pkg.deep import *\n",
                 "tests/test_wrap.py": case % ("pkg", "wrap", "W", "wrap.calc"),
                 "tests/test_inner.py": case % ("other", "inner", "I", "inner.leaf")}
        with tree(files) as at:
            for changed, run, apart in (("pkg/calc.py", ["tests.test_wrap.W"], "tests.test_inner.I"),
                                        ("pkg/deep/leaf.py", ["tests.test_inner.I", "tests.test_wrap.W"], None)):
                with self.subTest(changed=changed):
                    selected = reach_run.select(pathlib.Path(at), (changed,), {})
                    self.assertEqual(sorted(test for test in selected if test in ("tests.test_wrap.W", "tests.test_inner.I")), run)
                    self.assertNotIn(apart, selected)

    def test_a_linked_module_is_not_read(self):
        with tree({}) as at:
            (pathlib.Path(at) / "tests" / "test_link.py").symlink_to("test_show.py")
            self.assertEqual(reach_run.select(pathlib.Path(at), ("pkg/calc.py",), {}), ["tests.test_show.Shown"])
            self.assertEqual(reach_run._where(pathlib.Path(at), "tests.test_link.Shown"), (None, 0))

    def test_the_lines_a_hunk_touches_are_the_heads(self):
        diff = ("diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -3,0 +4,2 @@\n+a\n+++ b\n@@ -9 +11,0 @@\n-c\n@@ -15 +20 @@\n-e\n+f\n"
                # A line "-- c" replaced by "++ d" reads as "--- c" then "+++ d": a hunk's, not a header.
                "@@ -30 +40 @@\n--- c\n+++ d\n@@ -50 +60 @@\n-g\n+h\x0cdiff --git a/y.py b/y.py\n@@ -70 +80 @@\n-i\n+j\n"
                # A hunk that removes a line touches the line on each side of it too, as a removal does.
                "@@ -90,2 +100 @@\n-k\n-l\n+m\n@@ -110 +120,2 @@\n-n\n+o\n+p\n@@ -130,2 +140,2 @@\n-t\n-u\n+v\n+w\n"
                # At a file's first line, the line before it is 0, as a removal's there is.
                "diff --git a/w.py b/w.py\n--- a/w.py\n+++ b/w.py\n@@ -1,2 +1 @@\n-    q\n-    r\n+s\n"
                "diff --git a/gone.py b/gone.py\ndeleted file mode 100644\n--- a/gone.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-d\n"
                # A removed line at the top level touches line 0 too (issue 2166); a blank, indented or comment one not.
                "diff --git a/z.py b/z.py\n--- a/z.py\n+++ b/z.py\n@@ -5,4 +5 @@\n-\n-    y\n-\ty\n-# y\n+y\n"
                "\\ No newline at end of file\n")
        self.assertEqual(reach_run.touched(diff), {"x.py": {0, 4, 5, 11, 12, 19, 20, 21, 39, 40, 41, 59, 60, 61,
                                                                79, 80, 81, 99, 100, 101, 119, 120, 121, 122, 139, 140, 141, 142},
                                                       "w.py": {0, 1, 2}, "z.py": {4, 5, 6}})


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
                   "======\nERROR: test_one (tests.test_show.Within)\n------\n")
            self.assertEqual(reach_run.failures(pathlib.Path(at), "tests.test_show", 1, out),
                             [{"code": "test_red", "path": "tests/test_show.py", "line": 7},
                              {"code": "test_red", "path": "tests/test_show.py", "line": 12}])
            # A run that fails with no test named is red on its own module; one passed or cut is not.
            self.assertEqual(reach_run.failures(pathlib.Path(at), "tests.test_show.Shown", 1, "Killed"),
                             [{"code": "test_red", "path": "tests/test_show.py", "line": 6}])
            self.assertEqual([reach_run.failures(pathlib.Path(at), "tests.test_show", s, "FAIL: a (b)") for s in (0, None)],
                             [[], []])
            # A name outside tests/, or one no file can have, is red on the module that was run.
            for said in ("pkg.calc", "tests." + "a" * 300):
                with self.subTest(said[:9]):
                    self.assertEqual(reach_run.failures(pathlib.Path(at), "tests.test_show", 1, "FAIL: x (%s)" % said),
                                     [{"code": "test_red", "path": "tests/test_show.py", "line": 1}])

    def test_the_heads_tests_are_given_only_the_names_passed_and_a_tmpdir_of_their_own(self):
        probe = ("import os, tempfile, unittest\n\n\nclass Env(unittest.TestCase):\n    def test_env(self):\n"
                 "        self.assertEqual([n for n in ('GITHUB_TOKEN', 'OTHER') if n in os.environ], [])\n"
                 "        self.assertEqual((os.environ.get('MUTATING'), os.listdir(tempfile.gettempdir())), ('1', []))\n")
        with tree({"tests/test_env.py": probe}) as at, mock.patch.dict(os.environ, {"GITHUB_TOKEN": "x", "OTHER": "y"}):
            os.environ.pop("MUTATING", None)    # the shards' own setting, given by the tool, not by its parent
            status, output = reach_run.run_one(pathlib.Path(at), "tests.test_env", 60)
        self.assertEqual(status, 0, output)

    def test_a_process_that_leaves_the_runs_session_does_not_hold_it_open_and_one_left_in_it_is_killed(self):
        probe = ("import subprocess, sys, unittest\n\n\nclass Away(unittest.TestCase):\n    def test_away(self):\n"
                 "        for name, away in (('left', True), ('stayed', False)):\n"
                 "            child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'],"
                 " start_new_session=away)\n"
                 "            open(name, 'w').write(str(child.pid))\n")
        with tree({"tests/test_away.py": probe}) as at:
            try:
                status, output = reach_run.run_one(pathlib.Path(at), "tests.test_away", 60)
                # The one that left still sleeps, so the run did not wait for it; no clock is read (a wall_clock test
                # is skipped when mutating, and this one must kill its mutants).
                left, stayed = (int((pathlib.Path(at) / name).read_text()) for name in ("left", "stayed"))
                self.assertEqual((status, alive(left)), (0, True), output)
                self.assertFalse(next((False for _ in range(200) if not alive(stayed)), True))
            finally:
                for name in ("left", "stayed"):
                    if alive(int((pathlib.Path(at) / name).read_text())):
                        os.kill(int((pathlib.Path(at) / name).read_text()), signal.SIGKILL)

    def test_a_run_past_its_time_is_cut_and_its_session_killed(self):
        probe = ("import os, time, unittest\n\n\nclass Slow(unittest.TestCase):\n    def test_slow(self):\n"
                 "        open('slow', 'w').write(str(os.getpid()))\n        time.sleep(30)\n")
        with tree({"tests/test_slow.py": probe}) as at:
            self.assertEqual(reach_run.run_one(pathlib.Path(at), "tests.test_slow", 2), (None, ""))
            self.assertFalse(alive(int((pathlib.Path(at) / "slow").read_text())))

    def test_a_class_that_is_no_testcase_is_skipped_and_a_type_error_of_an_import_stays_red(self):  # issue 2136
        mixin = ("import functools\n\n\ndef wrapped(test):\n    @functools.wraps(test)\n    def wrapper(*args, **kwargs):\n"
                 "        return test(*args, **kwargs)\n    return wrapper\n\n\ndef only(test):\n    def wrapper(*args):\n"
                 "        return test(*args)\n    return wrapper\n\n\nclass Mixin:\n    def __init__(self):\n"
                 "        open('called', 'w').close()\n        raise ValueError('not alone')\n\n    def test_it(self):\n        pass\n\n"
                 "    @wrapped\n    def test_wrapped(self):\n        pass\n\n    @only\n    def test_args(self):\n        pass\n")
        broken = "    def __init__(self, *args):\n        raise TypeError(args)\n\n    def test_it(self):\n        pass\n"
        case = ("import unittest\n\n\nclass Case(unittest.TestCase):\n" + broken + "\n\nclass Good(unittest.TestCase):\n    def test_ok(self):\n        pass\n\n\nclass Suite(unittest.TestSuite):\n"
                "    def __init__(self):\n        super().__init__([Case('test_it')])\n\n\nclass Plain:\n    @staticmethod\n"
                "    def suite(value):\n        return Suite()\n\n    def bare():\n        return Suite()\n\n    def defaulted(verbose=False):\n"
                "        return unittest.TestSuite([Good('test_ok')])\n\n    def keywords(**options):\n        return Suite()\n")
        inner = "".join("    " + line if line else line for line in broken.splitlines(True))
        held = "import unittest\n\n\nclass Holder:\n    import tests.test_case as group\n\n    class Case(unittest.TestCase):\n" + inner
        # A load_tests hook's name is read in its module, where os is the module's own holder, not the library's.
        rel = ("import sys\nimport unittest\n\n\nclass os:\n    class PathLike(unittest.TestCase):\n        def test_it(self):\n"
               "            pass\n" +
               "\n\ndef load_tests(loader, tests, pattern):\n    sys.argv[-1] = 'os.PathLike'\n"
               "    return loader.loadTestsFromName('os.PathLike', sys.modules[__name__])\n")
        # A module whose first import fails is red, though a second import would pass.
        flaky = ("import os\nimport unittest\n\nfirst = not os.path.exists('flaked')\nwith open('flaked', 'a') as seen:\n"
                 "    seen.write('ran\\n')\nif first:\n    import no_such_dependency_xyz\n\n\n"
                 "class Case(unittest.TestCase):\n    def test_it(self):\n        pass\n")
        prefix = ("import unittest\n\nunittest.defaultTestLoader.testMethodPrefix = 'check_'\n\n\n"
                  "class Case(unittest.TestCase):\n    def check_bad(self):\n        self.fail('bad')\n")
        files = {"tests/__init__.py": "class test_gone:\n    pass\n\n\nclass test_lost:\n    pass\n\n\nclass test_absent:\n    pass\n",
                 "tests/test_absent.py": "from tests import absent\n",
                 "tests/test_gone.py": "len(1)\n", "tests/test_lost.py": "import tests.test_l\n",
                 "tests/test_mix.py": mixin, "tests/test_case.py": case, "tests/test_held.py": held, "tests/test_rel.py": rel,
                 "tests/test_flaky.py": flaky, "tests/test_prefix.py": prefix, "tests/test_pkg/__init__.py": "from . import test_mix\nlen(1)\n",
                 "tests/test_pkg/test_mix.py": mixin, "tests/test_dep/__init__.py": "from . import test_mix\nimport no_such_dependency_xyz\n",
                 "tests/test_dep/test_mix.py": mixin,
                 "tests/test_group.py": "def load_tests(loader, tests, pattern):\n    return loader.loadTestsFromName('tests.test_mix.Mixin')\n"}
        with tree(files) as at:
            for test in ("tests.test_mix.Mixin", "tests.test_mix.Mixin.test_it", "tests.test_mix.Mixin.test_wrapped",
                         "tests.test_mix.Mixin.test_args"):
                status, output = reach_run.run_one(pathlib.Path(at), test, 60)
                self.assertEqual(status, 0, output)
                self.assertIn("OK (skipped=1)", output)
                self.assertFalse((pathlib.Path(at) / "called").exists())
            # A load_tests hook's name is unittest's to read in its module, and a factory needing no argument is called.
            for test in ("tests.test_rel", "tests.test_case.Plain.defaulted"):
                status, output = reach_run.run_one(pathlib.Path(at), test, 60)
                self.assertEqual((status, re.findall(r"Ran \d+ tests?", output), output.split()[-1:]), (0, ["Ran 1 test"], ["OK"]))
            for test in ("tests.test_gone", "tests.test_lost", "tests.test_flaky", "tests.test_pkg.test_mix.Mixin",
                         "tests.test_dep.test_mix.Mixin", "tests.test_held.Holder.Case", "tests.test_held.Holder.Case.test_it",
                         "tests.test_held.Holder.group", "tests.test_case.Suite", "tests.test_case.Plain.suite",
                         "tests.test_case.Plain.bare", "tests.test_case.Plain.keywords", "tests.test_case.NoSuch", "tests.test_absent",
                         "tests.test_group", "tests.test_prefix"):
                with self.subTest(test=test):
                    status, output = reach_run.run_one(pathlib.Path(at), test, 60)
                    self.assertEqual(status, 1, output)  # red: not cut, nor no test run (5 from Python 3.12)
            self.assertEqual((pathlib.Path(at) / "flaked").read_text(), "ran\n")  # a failed import is made once

    def test_a_session_already_gone_still_gives_the_runs_status(self):
        with tree({}) as at, mock.patch.object(reach_run.os, "killpg", side_effect=ProcessLookupError):
            status, output = reach_run.run_one(pathlib.Path(at), "tests.test_show.Within", 60)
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
            # A pull request's own commits are read, not the checkout's; a fetch of one held asks no remote.
            git(root, "remote", "add", "origin", str(root / "offline"))
            base, head = git(root, "rev-parse", "HEAD~1").strip(), git(root, "rev-parse", "HEAD").strip()
            git(root, "checkout", "-q", "--detach", base)
            code, lines, said = ran({"EVENT": "pull_request", "BASE_SHA": base, "HEAD_SHA": head}, root)
            self.assertEqual((lines[-2], said["unread"]), ("::warning file=tests/test_show.py,line=7::test_red", []))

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

    def test_a_pull_request_s_commits_are_whole_ones_and_never_read_as_options(self):
        good = {"EVENT": "pull_request", "BASE_SHA": "a" * 40, "HEAD_SHA": "b" * 64}
        for name in ("BASE_SHA", "HEAD_SHA"):
            for bad in ("-a" + "a" * 38, "a" * 39, "A" * 40, "a" * 41, ""):
                with self.subTest(name=name, bad=bad), mock.patch.object(reach_run.check_decisions, "_git") as called:
                    code, lines, said = ran(dict(good, **{name: bad}), pathlib.Path("."))
                    self.assertEqual((lines[0], said["unread"]), ("not selected", ["not_selected:NotSelected"]))
                    called.assert_not_called()
        with mock.patch.object(reach_run.check_decisions, "_git", side_effect=OSError) as called:
            ran(good, pathlib.Path("."))
        called.assert_called_once_with(pathlib.Path("."), "fetch", "--no-tags", "--end-of-options", "origin", "b" * 64)

    def test_a_run_that_fails_is_said_on_the_last_line(self):
        with mock.patch.multiple(reach_run, changes=mock.Mock(return_value=((), {})), export=mock.Mock(),
                                 select=mock.Mock(return_value=["tests.a"])):
            code, lines, said = ran({}, pathlib.Path("."), one=mock.Mock(side_effect=RuntimeError))
        self.assertEqual((code, said["unread"], said["findings"]), (0, ["not_run:RuntimeError"], []))

    def test_any_event_but_a_pull_request_runs_nothing(self):
        one = mock.Mock()
        code, lines, said = ran({"EVENT": "merge_group"}, pathlib.Path("."), one=one)
        self.assertEqual((code, said), (0, {"unread": ["not_a_pull_request"]}))
        one.assert_not_called()


class Job(unittest.TestCase):
    def test_each_job_runs_the_bases_tool_last_with_no_secret_and_no_job_needs_it(self):
        body = re.sub(r"(?m)^#.*\n", "", (WORKFLOWS / "reach.yml").read_text())
        self.assertTrue(body.startswith("name: reach\non:\n  pull_request:\n  merge_group:\npermissions: {}\njobs:\n"))
        head = "      HEAD_SHA: ${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha }}\n"
        whole = ("    runs-on: ubuntu-24.04\n    timeout-minutes: %d\n    permissions:\n      contents: read\n    env:\n"
                 "%s      EVENT: ${{ github.event_name }}\n    steps:\n"
                 "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1\n"
                 "        with:\n          persist-credentials: false\n          fetch-depth: 0\n          ref: %s\n"
                 "      - run: python3 -m tools.%s\n        timeout-minutes: %d\n")
        # the whole text under `jobs:`, so a job of any name beside `run` fails this
        self.assertEqual(body.split("\njobs:\n")[1],
                         "  run:\n" + whole % (10, "      BASE_SHA: %s\n%s" % (BASE, head), BASE, "reach_run", 8))
        self.assertLessEqual(reach_run.BUDGET + reach_run.RUN_SECONDS, 7 * 60)    # a minute left to report


if __name__ == "__main__":
    unittest.main()
