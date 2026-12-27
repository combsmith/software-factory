"""The advisory check of issue 589: a changed line of Python that no test notices (tools/untested.py)."""
from __future__ import annotations

import ast
import contextlib
import io
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests import support
from tools import check_workflows, untested, untested_verdict
from tools.jsonschema_lite import validate

WORKFLOWS = pathlib.Path(__file__).resolve().parent.parent / ".github" / "workflows"
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
CALC = '''from __future__ import annotations


def bigger(a: int, b: int) -> int:
    """The bigger of the two."""
    if a > b:
        return a
    return b


def doubled(x):
    return x * 2
'''
CALC_TEST = '''import unittest

from pkg import calc


class Calc(unittest.TestCase):
    def test_the_bigger_is_given(self):
        self.assertEqual(calc.bigger(3, 2), 3)
        self.assertEqual(calc.bigger(2, 3), 3)
'''


def tree(at: pathlib.Path, files: dict) -> None:
    for rel, text in files.items():
        path = at / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            path.unlink()
        elif isinstance(text, bytes):
            path.write_bytes(text)
        else:
            path.write_text(text)


def git(root: pathlib.Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(root), env=ENV, capture_output=True, text=True, check=True).stdout


def change(base: dict, head: dict, message: str = "the change") -> tuple:
    """(a repo, its base commit, its head commit): `base`'s files, then `head`'s written over them, None deleting one."""
    made = tempfile.TemporaryDirectory()
    root = pathlib.Path(made.name)
    git(root, "init", "-q", "-b", "main")
    tree(root, dict({"pkg/__init__.py": "", "tests/__init__.py": ""}, **base))
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    first = git(root, "rev-parse", "HEAD").strip()
    tree(root, head)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)
    return made, root, first, git(root, "rev-parse", "HEAD").strip()


def checked(base: dict, head: dict, message: str = "the change", deadline: float = float("inf")) -> dict:
    """`untested.check` of the change, its deadline never reached unless one is given: no test here reads the clock."""
    made, root, first, last = change(base, head, message)
    with made:
        return untested.check(root, first, last, deadline, workers=2)


def outcomes(found: dict) -> list:
    return [(h["path"], h["new"], h["outcome"], h.get("by")) for h in found["hunks"]]


class Reverts(unittest.TestCase):
    def test_a_revert_no_test_notices_survives_and_one_a_test_notices_is_killed(self):
        for ending in ("\n", "\r\n"):    # a file's line endings, kept as they are
            calc = CALC.replace("\n", ending)
            base = {"pkg/calc.py": calc.replace("if a > b:", "if a < b:"), "tests/test_calc.py": CALC_TEST}
            found = checked(base, {"pkg/calc.py": calc.replace("-> int:", "-> float:").replace("x * 2", "x * 3")})
            self.assertEqual(outcomes(found), [("pkg/calc.py", 6, "killed", "revert"),
                                               ("pkg/calc.py", 12, "SURVIVED", "revert")], repr(ending))
            self.assertEqual(found["skipped"]["same"], 1)      # the annotation

    def test_the_change_is_read_from_the_merge_base_and_not_from_main_as_it_moved_on(self):
        # Muse's read of #634: main changed pkg/calc.py after the branch left it. Read from main as it is, the change
        # would hold main's own hunk, put back; read from the merge base, it holds the branch's alone.
        made, root, first, main = change({"pkg/calc.py": CALC, "tests/test_calc.py": CALC_TEST},
                                         {"pkg/calc.py": CALC.replace("if a > b:", "if b < a:")}, "main moves on")
        with made:
            git(root, "checkout", "-q", "-b", "branch", first)
            tree(root, {"pkg/calc.py": CALC.replace("x * 2", "x * 3")})
            git(root, "commit", "-q", "-am", "the branch")
            found = untested.check(root, main, git(root, "rev-parse", "HEAD").strip(), float("inf"), workers=2)
            self.assertEqual(outcomes(found), [("pkg/calc.py", 12, "SURVIVED", "revert")])

    def test_a_line_is_what_git_numbers_one_and_not_each_break_python_splits_on(self):
        label = 'LABEL = "a b\x0cc"\n\n\ndef f():\n    return %d\n'
        test = "import unittest\n\nfrom pkg import label\n\n\nclass L(unittest.TestCase):\n    def test_f(self):\n" \
               "        self.assertEqual(label.f(), 2)\n"
        found = checked({"pkg/label.py": label % 1, "tests/test_label.py": test}, {"pkg/label.py": label % 2})
        self.assertEqual((outcomes(found), found["skipped"]["same"]), ([("pkg/label.py", 5, "killed", "revert")], 0))
        made = dict(untested.candidates(label % 2, {"new": 5, "new_n": 1}))
        self.assertEqual(made[5].split("\n")[4], "    return 3")
        self.assertEqual(untested_verdict.data_lines('MUTANTS = [\n    "a b",\n\n    2,\n]\n'), {2, 3, 4})

    def test_a_break_other_than_a_newline_in_a_changed_line_starts_no_hunk(self):  # issue 2390
        for mark in ("\r", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"):
            diff = "@@ -2,0 +2,1 @@\n+LABEL = 'a%s@@ -3,0 +9,2 @@'\n" % mark
            self.assertEqual(untested_verdict.hunks(diff, "pkg/a.py"), [{"path": "pkg/a.py", "old": 2, "old_n": 0, "new": 2,
                                                                 "new_n": 1, "removes": False}], repr(mark))
        made, root, first, last = change({"pkg/a.py": "X = 1\n"}, {"pkg/a.py": 'X = 1\nY = """a\r@@ -1,1 +1,1 @@"""\n'})
        with made:      # read through git, whose text mode would make the carriage return a newline
            self.assertEqual([h["new"] for h in untested_verdict.changed(root, first, last)["read"]], [2])

    def test_a_name_or_trailer_that_is_not_utf8_is_read_as_unsafe_and_never_stops_the_run(self):
        made, root, first, last = change({"pkg/a.py": "X = 1\n"}, {"pkg/a.py": "X = 2\n"})
        with made:      # a name the disk may refuse, so made in the index alone
            def run(*args, given=None):
                return subprocess.run(["git", *args], cwd=str(root), env=ENV, input=given, capture_output=True,
                                      check=True).stdout.strip()
            run("update-index", "--add", "--cacheinfo", b"100644," + run("hash-object", "-w", "pkg/a.py") + b",pkg/\xff.py")
            head = run("commit-tree", run("write-tree").decode(), "-p", last, given=b"odd\n\nBehaviour-preserving: \xff\n").decode()
            said = untested_verdict.changed(root, first, head)
            self.assertEqual((len(said["read"]), said["skipped"]["unsafe_path"]), (1, 1))
            said = untested_verdict.trailers(root, head)
            self.assertEqual((len(said), untested_verdict.read_trailers(said, [])[0]), (1, []))

    def test_a_hunk_that_changes_nothing_python_sees_is_never_run(self):
        same = untested_verdict.shape(CALC)
        for text in (CALC.replace("The bigger of the two.", "Which is bigger."), CALC.replace("-> int:", "-> float:"),
                     CALC.replace("(a: int, b: int)", "(a: str, b)"), CALC.replace("    return b\n", "    return b  # b\n")):
            self.assertEqual(untested_verdict.shape(text), same, text)
        self.assertNotEqual(untested_verdict.shape(CALC.replace("x * 2", "x * 3")), same)
        self.assertNotEqual(untested_verdict.shape(CALC.replace('"""The bigger of the two."""', "pass")), same)
        eager = CALC.replace("from __future__ import annotations\n", "")
        self.assertNotEqual(untested_verdict.shape(eager.replace("-> int:", "-> float:")), untested_verdict.shape(eager))

    def test_an_edit_a_crash_alone_notices_falls_back_to_its_files_revert(self):
        base = {"pkg/calc.py": CALC.replace("    if a > b:\n        return a\n    return b\n", "    return a\n"),
                "tests/test_calc.py": CALC_TEST}
        head = {"pkg/calc.py": CALC.replace("    if a > b:\n        return a\n    return b\n", "    return pick(a, b)\n")
                + "\n\ndef pick(a, b):\n    return a if a > b else b\n"}
        found = checked(base, head)
        self.assertEqual(outcomes(found), [("pkg/calc.py", 6, "killed", "revert"), ("pkg/calc.py", 11, "killed", "file")])
        said = untested_verdict.counts(found)
        self.assertEqual((said["killed"], said["killed_by_file"]), (1, 1))
        self.assertEqual(untested.crashed(CRASHED), "NameError")
        self.assertEqual(untested.crashed(CRASHED.replace("ERROR:", "FAIL:")), "")
        self.assertEqual(untested.crashed(CRASHED.replace("NameError", "AttributeError")), "")
        long = CRASHED.replace("tests.test_calc.Calc", "tests.test_calc." + "Calc" * 60)     # past the width of a log's line
        self.assertEqual(untested.crashed(long), "NameError")

    def test_a_small_hunk_no_edit_of_which_runs_is_unchecked_and_a_large_one_gets_mutants(self):
        test = "import unittest\n\nfrom pkg.%s import f\n\n\nclass T(unittest.TestCase):\n    def test_f(self):\n" \
               "        self.assertEqual(f(1), 1)\n"
        large = "def f(x):\n    if x > 0:\n        return x\n    return 0\n" + "".join("\n\ndef g%d(y):\n    return y + %d\n" % (n, n)
                                                                              for n in range(10))
        found = checked({}, {"pkg/small.py": "def f(x):\n    return x\n", "tests/test_small.py": test % "small",
                             "pkg/large.py": large, "tests/test_large.py": test % "large"})
        by_path = {h["path"]: h for h in found["hunks"]}
        self.assertEqual(sorted(by_path), ["pkg/large.py", "pkg/small.py"])      # never tests/
        self.assertEqual((by_path["pkg/small.py"]["outcome"], by_path["pkg/small.py"]["why"].split(":")[0]),
                         ("UNCHECKED", "CRASHED"))
        self.assertEqual((by_path["pkg/large.py"]["by"], by_path["pkg/large.py"]["mutants"]), ("mutants", untested.MOST))
        self.assertEqual(by_path["pkg/large.py"]["outcome"], "SURVIVED")

    def test_a_mutant_is_made_of_an_added_line_and_never_of_a_quiet_one(self):
        text = ("def f(x, log):\n    if x > 1:\n        x = x + 2\n    print(x)\n    log.info(x)\n    'said'\n"
                "    raise ValueError('no')\n    return x <= 3\n")
        made = dict(untested.candidates(text, {"new": 1, "new_n": 8}))
        self.assertEqual(sorted(made), [2, 3, 8])
        self.assertIn("    if not (x > 1):\n", made[2])
        self.assertIn("        x = x + 3\n", made[3])
        self.assertIn("    return x < 3\n", made[8])
        # The comparison's own operator, not one a string holds before it (Muse's read of #634).
        quoted = dict(untested.candidates("def g(x):\n    return 'a < b' + str(x < 3)\n", {"new": 2, "new_n": 1}))
        self.assertIn("    return 'a < b' + str(x <= 3)\n", quoted[2])
        # A comparison it cannot swap is passed over, and one on another line of the statement is never read here.
        passed = dict(untested.candidates("def g(x, y):\n    return x == 1 or y < 2\n", {"new": 2, "new_n": 1}))
        self.assertIn("    return x == 1 or y <= 2\n", passed[2])
        spread = dict(untested.candidates("def h(y):\n    return g(1,\n             y < 2)\n", {"new": 2, "new_n": 2}))
        self.assertIn("    return g(2,\n", spread[2])
        for now, then in (("x > 3", "x >= 3"), ("x >= 3", "x > 3")):
            swapped = dict(untested.candidates("def g(x):\n    return %s\n" % now, {"new": 2, "new_n": 1}))
            self.assertIn("    return %s\n" % then, swapped[2], now)
        self.assertIn("    pass\n", dict(untested.candidates("def f(x):\n    g(x)\n", {"new": 2, "new_n": 1}))[2])
        annotated = "from __future__ import annotations\n\n\ndef f(x: Literal[0]) -> int:\n    return x + 1\n"
        self.assertEqual(sorted(dict(untested.candidates(annotated, {"new": 4, "new_n": 2}))), [5])
        many = "def f(x):\n" + "".join("    x = x + %d\n" % n for n in range(20))
        self.assertEqual(len(untested.candidates(many, {"new": 2, "new_n": 20})), untested.MOST)

    def test_a_hunk_that_only_removes_is_put_back_where_it_was(self):
        self.assertEqual(untested_verdict.revert(["a\n", "c\n"], ["a\n", "b\n", "c\n"], {"old": 2, "old_n": 1, "new": 1, "new_n": 0}),
                         ["a\n", "b\n", "c\n"])
        base = {"pkg/calc.py": CALC.replace('two."""\n', 'two."""\n    noted = 1\n').replace("(x):\n", "(x):\n    x = x + 1\n"),
                "tests/test_calc.py": CALC_TEST + "        self.assertEqual(calc.doubled(2), 4)\n"}
        found = checked(base, {"pkg/calc.py": CALC})
        self.assertEqual([(h["new"], h["removes"], h["outcome"], h["by"]) for h in found["hunks"]],
                         [(5, True, "SURVIVED", "revert"), (11, True, "killed", "revert")])
        log = "\n".join(untested_verdict.report(found)[0])
        self.assertIn("::warning file=pkg/calc.py,line=6,endLine=6::", log)
        self.assertIn("Behaviour-preserving: pkg/calc.py:6-6", log)
        self.assertEqual(untested_verdict.counts(found)["survived_removing"], 1)

    def test_an_edit_that_does_not_parse_or_import_is_never_a_kill(self):
        listed = "def f():\n    return (1,\n            0,\n            2)\n"
        test = "import unittest\n\nfrom pkg import a\n\n\nclass A(unittest.TestCase):\n    def test_f(self):\n" \
               "        self.assertEqual(list(a.f()), [1, 0, 2])\n"
        found = checked({"pkg/a.py": "import json_not_here\n\n\n" + listed, "tests/test_a.py": test},
                        {"pkg/a.py": "\n\n" + listed.replace("(1,", "[1,").replace("2)", "2]")})
        self.assertEqual([(h["new"], h["outcome"], h["why"].split(":")[0]) for h in found["hunks"]],
                         [(0, "UNCHECKED", "UNIMPORTABLE"), (4, "UNCHECKED", "UNPARSABLE"), (6, "UNCHECKED", "UNPARSABLE")])
        said = untested_verdict.counts(found)
        self.assertEqual((said["fallback_file"], said["fallback_mutants"]), (3, 0))     # tried, and no edit of it ran

    def test_an_edit_too_deep_for_ast_parse_is_never_parsed(self):  # issue 1537
        # ast.parse on Python 3.9.6 crashes the process on a text deep enough; each read of a text is bounded first.
        deep = support.DEEP
        with support.unparsed(deep):
            self.assertRaises(SyntaxError, untested_verdict.shape, deep)
            self.assertEqual(untested_verdict.data_lines(deep), set())
            self.assertEqual(untested.candidates(deep, {"new": 1, "new_n": 1}), [])
            self.assertEqual(untested.edit("x", "pkg/a.py", "", deep, ("tests.test_a",), None, None, None, False)[0], "UNPARSABLE")

    def test_a_hunk_of_more_than_forty_added_lines_alone_falls_back_to_mutants(self):
        made = lambda n: "def f(x):\n    return x\n" + "".join("y%d = %d\n" % (k, k) for k in range(n - 2))
        test = "import unittest\n\nfrom pkg import f40, f41\n\n\nclass T(unittest.TestCase):\n    def test_f(self):\n" \
               "        f40.f(1), f41.f(1)\n"

        heads = {"f40.py": made(40), "f41.py": made(41)}

        def run(work, first=(), only=None, **given):
            texts = {name: (work / "pkg" / name).read_text() for name in heads}
            if any(not text.strip() for text in texts.values()):
                return 1, CRASHED
            if self.mode == "spent" and not only:      # bounded() still begins a kill's confirmation past the budget
                raise untested.OverBudget()
            if self.mode == "mixed" and texts != heads:     # a mutant: the dropped statement hangs, the rest are noticed
                return (None, "") if "    pass\n" in texts["f41.py"] else (1, NOTICED)
            if self.mode == "partial" and texts != heads:   # a mutant: the first is noticed, the budget leaves the rest
                if "    pass\n" in texts["f41.py"]:
                    return 1, NOTICED
                if not only:
                    raise untested.OverBudget()
            return 0, "OK\n"
        for mode, f41 in (("survive", ("SURVIVED", "mutants")), ("spent", ("UNCHECKED", "mutants")),
                          ("mixed", ("ERROR", "mutants")), ("partial", ("UNCHECKED", "mutants"))):
            self.mode = mode
            made_at, root, first, last = change({}, {"pkg/f40.py": made(40), "pkg/f41.py": made(41), "tests/test_f.py": test})
            with made_at:
                found = untested.check(root, first, last, float("inf"), run=run, workers=1)
            by_path = {h["path"]: h for h in found["hunks"]}
            self.assertEqual((by_path["pkg/f40.py"]["outcome"], by_path["pkg/f40.py"].get("by")), ("UNCHECKED", "revert"))
            self.assertEqual((by_path["pkg/f41.py"]["outcome"], by_path["pkg/f41.py"]["by"]), f41)
            if mode in ("spent", "partial"):
                self.assertEqual(by_path["pkg/f41.py"]["why"], "over budget")
                self.assertEqual(untested_verdict.counts(found)["over_budget"], 1)

    def test_no_run_lasts_past_one_timeout_after_the_budget(self):
        seen = []
        with mock.patch.object(untested.time, "monotonic", return_value=1000.0), \
                mock.patch.object(untested.mutants, "_unittest", lambda cwd, timeout, args: seen.append(timeout) or (0, "")):
            late = untested.bounded(900.0)      # past the budget, within one TIMEOUT of it
            self.assertEqual(late(pathlib.Path("."), only="tests.test_x"), (0, ""))
            self.assertEqual(seen, [900.0 + untested.mutants.TIMEOUT - 1000.0])
            with self.assertRaises(untested.OverBudget):
                late(pathlib.Path("."), first=("tests.test_x",))
            self.assertEqual(len(seen), 1)      # the named tests did not begin
            with self.assertRaises(untested.OverBudget):
                untested.bounded(1000.0 - untested.mutants.TIMEOUT)(pathlib.Path("."), only="tests.test_x")
            untested.bounded(2000.0)(pathlib.Path("."), only="tests.test_x")
        self.assertEqual(seen[-1], untested.mutants.TIMEOUT)

    def test_a_confirmation_the_budget_cut_short_is_over_budget_and_a_run_past_its_own_limit_is_not(self):  # issue 2481
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        root = pathlib.Path(made.name) / "head"
        tree(root, {"pkg/__init__.py": "", "pkg/a.py": "A = 1\n"})
        clock, given = [1000.0], []

        def unittest_(cwd, timeout, args):     # the named tests fail on the edit at once; the confirmation outlasts its cut
            given.append(timeout)
            clock[0] += 650.0
            return (1, NOTICED) if len(given) == 1 else (None, "")
        with mock.patch.object(untested.time, "monotonic", lambda: clock[0]), \
                mock.patch.object(untested.mutants, "_unittest", unittest_):
            said = untested.edit("an edit", "pkg/a.py", "A = 1\n", "A = 2\n", ("tests.test_a",), root,
                                 untested.bounded(1100.0), untested.mutants.Trees(root, made.name), False, 1100.0)
            self.assertEqual((said, given), (("UNCHECKED", "over budget"), [600.0, 50.0]))
            clock[0], late = 1000.0, untested.bounded(2000.0)    # a run given its whole limit that outlasts it is slow
            self.assertEqual((late(root, only="tests.test_a"), late(root, first=("tests.test_a",))), ((None, ""),) * 2)

    def test_no_import_of_an_edit_is_probed_past_the_budget(self):
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        root = pathlib.Path(made.name) / "head"
        tree(root, {"pkg/__init__.py": "", "pkg/a.py": "A = 1\n"})
        probed = []

        def run(work, **given):
            raise AssertionError("no run of the tests past the budget")
        with mock.patch.object(untested, "importable", lambda work, module: probed.append(module) or True):
            said = untested.edit("an edit", "pkg/a.py", "A = 1\n", "A = 2\n", ("tests.test_a",), root, run,
                                 untested.mutants.Trees(root, made.name), True, float("-inf"))
        self.assertEqual((said, probed), (("UNCHECKED", "over budget"), []))

    def test_the_slow_modules_run_after_the_rest_and_never_begin_past_the_budget(self):  # issue 2277
        ran = []
        first = ("tests.test_simulator", "tests.test_x.T", "tests.test_reasons", "tests.test_y")
        with mock.patch.object(untested.time, "monotonic", side_effect=[998.0, 998.0, 1000.0]), \
                mock.patch.object(untested.mutants, "_unittest", lambda cwd, timeout, args: ran.append(args) or (0, "")):
            with self.assertRaises(untested.OverBudget):
                untested.bounded(999.0)(pathlib.Path("."), first=first)
        self.assertEqual(ran, [["-q", "-f", "tests.test_x.T", "tests.test_y"]])
        # Inside the budget the slow ones run, as a part of their own, once the rest have passed; never after a failure.
        for fails, runs in ((False, [["-q", "-f", "tests.test_x.T", "tests.test_y"],
                                     ["-q", "-f", "tests.test_simulator", "tests.test_reasons"]]),
                            (True, [["-q", "-f", "tests.test_x.T", "tests.test_y"]])):
            del ran[:]
            with mock.patch.object(untested.mutants, "_unittest",
                                   lambda cwd, timeout, args: ran.append(args) or ((1, "FAILED") if fails else (0, ""))):
                self.assertEqual(untested.bounded(float("inf"))(pathlib.Path("."), first=first)[0], 1 if fails else 0)
            self.assertEqual(ran, runs)
        del ran[:]
        with mock.patch.object(untested.mutants, "_unittest", lambda cwd, timeout, args: ran.append(args) or (0, "")):
            self.assertEqual(untested.bounded(float("inf"))(pathlib.Path("."), first=("tests.test_issue_simulator",)),
                             (0, ""))
        self.assertEqual(ran, [["-q", "-f", "tests.test_issue_simulator"]])

    def test_a_pass_of_the_tests_that_reach_an_edit_is_a_survivor_and_the_whole_suite_never_runs(self):  # issue 2277
        def whole(cwd):
            raise AssertionError("the whole suite never runs on an edit")
        with mock.patch.object(untested.mutants, "whole_suite", whole):
            found = checked({"pkg/calc.py": CALC, "tests/test_calc.py": CALC_TEST},
                            {"pkg/calc.py": CALC + "\n\ndef spare():\n    return 1\n"})
        self.assertEqual([(h["outcome"], h["why"]) for h in found["hunks"]], [("SURVIVED", "")])
        with mock.patch.object(untested.mutants, "_unittest", lambda cwd, timeout, args: (0, "")), \
                self.assertRaises(untested.Unreached):
            untested.bounded(float("inf"))(pathlib.Path("."))

    def test_an_edit_no_test_reaches_is_unchecked_and_never_run(self):  # issue 2277
        def run(work, **given):
            raise AssertionError("no run of the tests for an edit no test reaches")
        made_at, root, first, last = change({"pkg/calc.py": CALC, "tests/test_calc.py": CALC_TEST, "pkg/lone.py": "A = 1\n"},
                                            {"pkg/lone.py": "A = 2\n"})
        probed = []
        with made_at, mock.patch.object(untested, "importable", lambda work, module: probed.append(module) or True):
            found = untested.check(root, first, last, float("inf"), run=run, workers=1)
        self.assertEqual([(h["outcome"], h["why"]) for h in found["hunks"]], [("UNCHECKED", "no test reaches it")])
        self.assertEqual(probed, ["pkg.lone"])      # the head's import alone; no edit of it is probed
        self.assertEqual({k: untested_verdict.counts(found)[k] for k in ("unchecked", "over_budget", "unreached")},
                         {"unchecked": 1, "over_budget": 0, "unreached": 1})

    def test_a_large_hunk_no_test_reaches_is_unreached_and_warned_of(self):  # issue 2277
        def run(work, **given):
            raise AssertionError("no run of the tests for an edit no test reaches")
        head = "def f(x):\n    return x\n" + "".join("y%d = %d\n" % (k, k) for k in range(39))
        made_at, root, first, last = change({"pkg/big.py": "z = 0\n"}, {"pkg/big.py": head})
        with made_at:
            found = untested.check(root, first, last, float("inf"), run=run, workers=1)
        self.assertEqual([(h["outcome"], h["why"], h["by"]) for h in found["hunks"]],
                         [("UNCHECKED", "no test reaches it", "revert")])
        self.assertEqual(untested_verdict.counts(found)["unreached"], 1)
        log, _ = untested_verdict.report(found)
        self.assertEqual(len([line for line in log if line.startswith("::warning file=pkg/big.py,line=1,endLine=41::")]), 1)

    def test_an_edit_of_a_hub_file_runs_on_the_tests_that_name_it_and_their_pass_is_unchecked(self):  # issue 2277
        mid = "from pkg import calc\n\n\ndef m(a, b):\n    return calc.bigger(a, b)\n"
        uses = "import unittest\n\nfrom pkg import mid\n\n\nclass %s(unittest.TestCase):\n    def test_m(self):\n" \
               "        self.assertEqual(mid.m(3, 2), 3)\n"
        folder = "tools/mutants_of/"
        area = ('"""Mutants."""\nTARGETS = ("pkg/calc.py",)\nMUTANTS = [\n    ("a", "pkg/calc.py", "a > b", "a >= b", '
                '("tests.test_mid.Mid.test_m",)),\n    ("b", "pkg/other.py", "x", "y", ("tests.test_far",)),\n]\n')
        calc_test = CALC_TEST + "\n    def test_nothing(self):\n        self.assertTrue(True)\n"    # reaches nothing
        calc_test += "\n\nclass Helper:    # no case, so never named\n    def test_x(self):\n        return calc.bigger(1, 2)\n" \
                     "\n\ndef bigger(a, b):\n    return calc.bigger(a, b)\n\n\nclass Via(unittest.TestCase):    # named, by its helper\n" \
                     "    def test_via(self):\n        self.assertEqual(bigger(3, 2), 3)\n"
        base = {"pkg/calc.py": CALC, "pkg/mid.py": mid, "tests/test_calc.py": calc_test, "tests/test_mid.py": uses % "Mid",
                "tests/test_far.py": uses % "Far", "tools/__init__.py": "", folder + "__init__.py": '"""Data."""\n',
                folder + "common.py": '"""Shared."""\n', folder + "area.py": area}
        named = ("tests.test_calc.Calc.test_the_bigger_is_given", "tests.test_calc.Via.test_via", "tests.test_mid.Mid.test_m")
        reach = ("tests.test_calc", "tests.test_far", "tests.test_mid")
        code = "def f():\n    return 1\n"
        hub = ("pkg/calc.py",)
        for hubs, said, files, outcome, tests in (
                (hub, "SURVIVED", {}, ("UNCHECKED", untested_verdict.NARROWED), named),
                (hub, "killed", {}, ("killed", "noticed"), named),     # a kill of the named tests stands
                (("pkg/mid.py",), "SURVIVED", {}, ("SURVIVED", ""), reach),     # a file HUBS does not name
                # None is named where a list or a test may not be read: common.py or a list not data, a test unparsed,
                # a list tools/mutants.py would not run, or code that imports the lists.
                (hub, "SURVIVED", {folder + "common.py": code}, ("SURVIVED", ""), reach),
                (hub, "SURVIVED", {folder + "area.py": area + code}, ("SURVIVED", ""), reach),
                (hub, "SURVIVED", {folder + "area.py": area.split("MUTANTS")[0] + "MUTANTS = None\n"}, ("SURVIVED", ""), reach),
                (hub, "SURVIVED", {folder + "area.py": area.split("MUTANTS")[0] + "MUTANTS = 0\n"}, ("SURVIVED", ""), reach),
                (hub, "SURVIVED", {folder + "area.py": area.split("MUTANTS")[0]}, ("SURVIVED", ""), reach),
                (hub, "SURVIVED", {folder + "area.py": area.replace('("tests.test_far",)', '["tests.test_far"]')}, ("SURVIVED", ""), reach),
                (hub, "SURVIVED", {"pkg/reads.py": "from tools.mutants_of import area\n"}, ("SURVIVED", ""), reach),
                (hub, "SURVIVED", {"tests/test_bad.py": "def (\n"}, ("SURVIVED", ""), reach)):
            given = []

            def attempt(mutant, root, run, trees):
                given.append(tuple(mutant[4]))
                return said, "noticed" if said == "killed" else ""
            with mock.patch.object(untested, "HUBS", hubs), mock.patch.object(untested.mutants, "attempt", attempt):
                found = checked(dict(base, **files), {"pkg/calc.py": CALC.replace("x * 2", "x * 3")})
            self.assertEqual(([(h["outcome"], h["why"]) for h in found["hunks"]], given), ([outcome], [tests]), files)
            self.assertEqual(untested_verdict.counts(found)["narrowed"], int(outcome[1] == untested_verdict.NARROWED))
            log, _ = untested_verdict.report(found)
            self.assertEqual(any(line.startswith("::warning") for line in log), outcome[0] == "SURVIVED")

    def test_a_large_hunk_of_a_hub_file_whose_mutants_pass_the_tests_that_name_it_is_unchecked_as_such(self):  # issue 2277
        test = "import unittest\n\nfrom pkg import big\n\n\nclass Big(unittest.TestCase):\n    def test_f(self):\n" \
               "        self.assertEqual(big.f(1), 1)\n"
        head = "def f(x):\n    return x\n" + "".join("y%d = %d\n" % (k, k) for k in range(39))
        made_at, root, first, last = change({"pkg/big.py": "def (\n", "tests/test_big.py": test, "tools/__init__.py": "",
                                             "tools/mutants_of/common.py": '"""Shared."""\n'}, {"pkg/big.py": head})
        with made_at, mock.patch.object(untested, "HUBS", ("pkg/big.py",)), \
                mock.patch.object(untested.mutants, "attempt", lambda mutant, root, run, trees: ("SURVIVED", "")):
            found = untested.check(root, first, last, float("inf"), run=lambda work, **given: (0, ""), workers=1)
        self.assertEqual([(h["outcome"], h["why"], h["by"]) for h in found["hunks"]],
                         [("UNCHECKED", untested_verdict.NARROWED, "mutants")])

    def test_each_hub_is_a_file(self):  # issue 2277
        self.assertEqual([rel for rel in untested.HUBS if not (untested.ROOT / rel).is_file()], [])

    def test_an_edit_no_test_reaches_is_unreached_before_it_is_parsed(self):  # issue 2277
        def run(work, **given):
            raise AssertionError("no run of the tests for an edit no test reaches")
        made_at, root, first, last = change({"pkg/small.py": "def (\n"}, {"pkg/small.py": "def f(x):\n    return x\n"})
        with made_at:
            found = untested.check(root, first, last, float("inf"), run=run, workers=1)
        self.assertEqual([(h["outcome"], h["why"], h["by"]) for h in found["hunks"]],
                         [("UNCHECKED", "no test reaches it", "revert")])
        self.assertEqual(untested_verdict.counts(found)["unreached"], 1)
        log, _ = untested_verdict.report(found)
        self.assertEqual(len([line for line in log if line.startswith("::warning file=pkg/small.py,line=1,endLine=2::")]), 1)

    def test_a_path_a_pull_request_names_is_read_only_in_plain_characters(self):
        found = checked({}, {"pkg/odd name.py": "x = 1\n", "pkg/plain.py": "x = 1\n"})
        self.assertEqual(found["skipped"]["unsafe_path"], 1)
        self.assertEqual([h["path"] for h in found["hunks"]], ["pkg/plain.py"])

    def test_a_deleted_or_undecodable_file_is_skipped(self):
        found = checked({"pkg/gone.py": "x = 1\n", "pkg/plain.py": "x = 1\n"},
                        {"pkg/gone.py": None, "pkg/latin.py": b"x = '\xe9'\n", "pkg/plain.py": "x = 2\n"})
        self.assertEqual((found["skipped"]["deleted"], found["skipped"]["undecodable"]), (1, 1))
        self.assertEqual([h["path"] for h in found["hunks"]], ["pkg/plain.py"])

    def test_a_file_whose_base_is_undecodable_is_skipped(self):
        found = checked({"pkg/latin.py": b"x = '\xe9'\n", "pkg/plain.py": "x = 1\n"},
                        {"pkg/latin.py": "x = 2\n", "pkg/plain.py": "x = 2\n"})
        self.assertEqual(found["skipped"]["undecodable"], 1)
        self.assertEqual([h["path"] for h in found["hunks"]], ["pkg/plain.py"])

    def test_the_base_is_put_back_with_its_own_line_endings(self):
        made, root, first, last = change({"pkg/a.py": b'S = """a\r\nb"""\r\n'}, {"pkg/a.py": b'S = """a\r\nc"""\r\n'})
        with made:
            self.assertEqual([h["text"] for h in untested_verdict.changed(root, first, last)["every"]], ['S = """a\r\nb"""\r\n'])

    def test_a_file_the_head_makes_a_folder_is_read_as_deleted(self):
        found = checked({"pkg/thing.py": "x = 1\n"}, {"pkg/thing.py": None, "pkg/thing.py/inner.py": "x = 1\n"})
        self.assertEqual(found["skipped"]["deleted"], 1)
        self.assertEqual([h["path"] for h in found["hunks"]], ["pkg/thing.py/inner.py"])

    def test_a_file_the_export_writes_other_than_as_its_blob_is_unchecked_and_never_run(self):
        def run(work, **given):
            raise AssertionError("no run of the tests for a file the export changes")
        for attributes in ("pkg/calc.py export-ignore\n", "pkg/calc.py text eol=crlf\n"):
            made, root, first, last = change({"pkg/calc.py": CALC, "tests/test_calc.py": CALC_TEST},
                                             {"pkg/calc.py": CALC.replace("x * 2", "x * 3"), ".gitattributes": attributes})
            with made, self.subTest(attributes):
                found = untested.check(root, first, last, float("inf"), run=run, workers=1)
                self.assertEqual([(h["outcome"], h["why"]) for h in found["hunks"]],
                                 [("UNCHECKED", untested_verdict.UNEXPORTED)])

    def test_a_file_the_head_makes_a_link_is_read_as_deleted(self):
        made, root, first, _ = change({"pkg/thing.py": "x = 1\n", "pkg/other.py": "y = 1\n"}, {"pkg/thing.py": None})
        with made:
            (root / "pkg" / "thing.py").symlink_to("other.py")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "a link")
            change_read = untested_verdict.changed(root, first, git(root, "rev-parse", "HEAD").strip())
        self.assertEqual(change_read["skipped"]["deleted"], 1)
        self.assertEqual(change_read["read"], [])

    def test_a_blob_git_names_and_cannot_give_is_an_error(self):
        made, root, base, head = change({"pkg/plain.py": "x = 1\n"}, {"pkg/plain.py": "x = 2\n"})
        with made:
            held = git(root, "rev-parse", "%s:pkg/plain.py" % head).strip()
            (root / ".git" / "objects" / held[:2] / held[2:]).unlink()      # named by the head's tree, and gone
            with self.assertRaises(ValueError):
                untested_verdict.blob(root, head, "pkg/plain.py")

    def test_no_run_of_the_tests_begins_past_the_budget(self):
        base = {"pkg/calc.py": CALC, "tests/test_calc.py": CALC_TEST}
        probed = []
        with mock.patch.object(untested, "importable", lambda work, module: probed.append(module) or True):
            found = checked(base, {"pkg/calc.py": CALC.replace("x * 2", "x * 3")}, deadline=float("-inf"))
        self.assertEqual([(h["outcome"], h["why"]) for h in found["hunks"]], [("UNCHECKED", "over budget")])
        self.assertEqual(probed, [])        # no import is probed past the budget, the head's or an edit's

    def test_the_lists_of_mutants_are_data_and_the_runner_below_them_is_read(self):
        text = ("def run():\n    return 4\n\n\nISSUE = [\n    1,\n]\nMUTANTS = [\n    2,\n    # a note\n"
                "    3 if os.environ else 2,\n] + [m for m in (\n    (4, run(5)),\n) if m]\n\n\ndef main():\n"
                "    return run()\n")
        data = untested_verdict.data_lines(text)
        self.assertEqual(data, {6, 9, 10, 13})
        self.assertEqual(untested_verdict.data_lines("MUTANTS = [m for m in (1, 2) if True]\n"), set())
        self.assertEqual(untested_verdict.data_lines("MUTANTS = [\n    (1, 2),\n    (3, 4)] + [\n    (5, 6)]\n"), {2})
        self.assertTrue(untested_verdict.is_data({"new": 9, "new_n": 2, "old": 9, "old_n": 1}, data, data))
        # The lists of a file of tools/mutants_of/ are data as tools/mutants.py's are, and no other file's (issue 1101).
        # Of a file there, MUTANTS alone: an ISSUE there is a table some code may read, and is read as code.
        for rel, names in (("tools/mutants.py", ("ISSUE", "MUTANTS")), ("tools/mutants_of/adapters_pull.py", ("MUTANTS",)),
                           ("tools/mutants_of/common.py", ()), ("tools/mutants_of/__init__.py", ()), ("tools/mutants_of.py", ()),
                           ("tools/untested.py", ()), ("pkg/tools/mutants_of/x.py", ()), ("tools/mutants_of/deep/x.py", ()),
                           ("tools/mutants_of/deep/common.py", ()), ("tools/mutants_of/C.py", ()), ("tools/mutants_of/x.y.py", ()),
                           ("tools/mutants_of/2x.py", ()), ("tools/mutants_of/x2.py", ("MUTANTS",)), ("tools/mutants_of/_2x.py", ("MUTANTS",))):
            self.assertEqual(untested_verdict.holds_data(rel), names, rel)
        self.assertEqual(untested_verdict.data_lines("ISSUE = [\n    1,\n]\nMUTANTS = [\n    2,\n]\n", ("MUTANTS",)), {5})
        # x.py holds code, so it is no file of data (issue 2291), and its lists alone are read so.
        listed = "ISSUE = [\n    ('q', True),\n]\nMUTANTS = [\n    ('a', 'b'),\n]\n\n\ndef f():\n    pass\n"
        found = checked({"tools/__init__.py": "", "tools/mutants_of/__init__.py": "", "tools/mutants_of/x.py": listed},
                        {"tools/mutants_of/x.py": listed.replace("]\n", "    ('c', 'd'),\n]\n")})
        self.assertEqual((len(found["hunks"]), found["skipped"]["data"]), (1, 1))
        self.assertEqual(found["hunks"][0]["new"], 3)
        self.assertTrue(untested_verdict.is_data({"new": 12, "new_n": 0, "old": 13, "old_n": 1}, data, data))
        for hunk in ({"new": 11, "new_n": 1, "old": 11, "old_n": 1}, {"new": 12, "new_n": 1, "old": 12, "old_n": 1},
                     {"new": 14, "new_n": 1, "old": 14, "old_n": 1}, {"new": 18, "new_n": 1, "old": 18, "old_n": 1},
                     {"new": 2, "new_n": 1, "old": 2, "old_n": 1}, {"new": 9, "new_n": 1, "old": 11, "old_n": 1}):
            self.assertFalse(untested_verdict.is_data(hunk, data, data), hunk)

    def test_a_file_of_mutants_that_is_data_is_never_read_and_one_that_is_not_is_read(self):  # issue 2291
        common = '"""Shared."""\nKILLS = ("tests.test_calc.Calc.test_the_bigger_is_given",)\n'
        area = ('"""Mutants."""\nfrom tools.mutants_of.common import KILLS\n\nTARGETS = ("pkg/calc.py",)\nMUTANTS = [\n'
                '    ("a", "pkg/calc.py", "a > b", "a >= b", KILLS),\n]\n')
        alone = area.replace("from tools.mutants_of.common import KILLS\n", "").replace("KILLS)", common[22:-1] + ")")
        folder = "tools/mutants_of/"
        base = {"tools/__init__.py": "", folder + "__init__.py": '"""Data."""\n', folder + "common.py": common,
                folder + "area.py": area, folder + "deep/area.py": area,
                folder + "code.py": area + "\n\ndef f():\n    return 1\n",
                folder + "Limits.py": 'MAX = 5\n', "tests/test_x.py": "from tools.mutants_of.common import KILLS\n",
                "web/mutants_of_x/area.py": alone}   # data, in a folder as long as the folder of mutants, read after it
        head = {rel: base[rel].replace("pkg/calc.py\",)", "pkg/calc.py\", \"pkg/other.py\")")
                for rel in (folder + "deep/area.py", folder + "code.py")}
        # The head's area.py needs a name the head's common.py alone binds.
        head.update({folder + "area.py": area.replace("import KILLS", "import KILLS, MORE").replace("KILLS),", "MORE),"),
                     folder + "common.py": common + 'MORE = ("tests.test_calc",)\n', folder + "Limits.py": 'MAX = 6\n',
                     "web/mutants_of_x/area.py": alone.replace("calc.py\",)", "calc.py\", \"pkg/other.py\")"),
                     folder + "__init__.py": '"""Data of mutants."""\n'})
        code = sorted([folder + "Limits.py", folder + "code.py", folder + "deep/area.py", "web/mutants_of_x/area.py"])
        every = sorted(code + [folder + "area.py", folder + "common.py"])     # __init__.py's docstring changes nothing
        paths = lambda found: sorted({h["path"] for h in found["hunks"]})
        for deadline in (float("inf"), float("-inf")):     # the budget spent or not
            found = checked(base, head, "the change\n\nBehaviour-preserving: tools/mutants_of/area.py:2-2\n", deadline)
            self.assertEqual(paths(found), code, deadline)
            self.assertEqual((found["problems"], found["trailers"]), ([], 1))   # a trailer may name a hunk never read
            self.assertEqual(found["skipped"]["data_file"], 4, deadline)
            self.assertEqual(untested_verdict.counts(found)["data_file"], 4)
        # With common.py at the head no longer data, a file that imports it is read as code; __init__.py needs none.
        unread = head[folder + "common.py"] + "\n\ndef g():\n    return 2\n"
        found = checked(base, dict(head, **{folder + "common.py": unread}))
        self.assertEqual(paths(found), sorted(code + [folder + "area.py", folder + "common.py"]))
        # A package file that binds a name is code, as check_decisions holds it to its docstring.
        found = checked(base, dict(head, **{folder + "__init__.py": '"""Data."""\nX = 1\n'}))
        self.assertEqual(paths(found), sorted(code + [folder + "__init__.py"]))
        # A file of mutants the export writes other than as its blob is code, never data.
        found = checked(base, dict(head, **{".gitattributes": folder + "area.py text eol=crlf\n"}))
        self.assertIn(folder + "area.py", paths(found))
        # Code outside tests/ that imports the folder, in any form, or cannot be read to tell, makes it all code.
        for rel, text in (("pkg/uses.py", "from tools.mutants_of.common import KILLS\n"),
                          ("tools/uses.py", "from . import mutants_of\n"), ("pkg/broken.py", "def (\n"),
                          ("tools/path.py", "import mutants_of.common\n")):     # tools/ on the path
            found = checked(dict(base, **{rel: text}), head)
            self.assertEqual(paths(found), every, rel)
            self.assertEqual(found["skipped"]["data_file"], 0, rel)
        root = pathlib.Path(__file__).resolve().parent.parent
        # This repo's files of mutants are data.
        self.assertTrue(untested_verdict.data_file(root, folder + "tools_untested.py", *untested_verdict.data_files(root)))

    def test_a_call_in_the_mutant_lists_is_data_only_of_the_modules_own_helpers(self):
        # Muse's read of #634: a call of a builtin or of another module's function may read the world, so the entry
        # that holds it decides, and its hunk is run. A helper the module defines, and a text's replace, are data.
        text = ("MUTANTS = [\n    ('a', helper('x')),\n    ('b', os.getenv('X', 'old')),\n    ('c', abs(-1)),\n"
                "    ('d', open('x').read()),\n    ('e', __import__('os').getenv('X')),\n"
                "    ('f', TEXT.replace('a', 'b')),\n    ('g', helper(x=1)),\n    ('h', ROOT.replace('x')),\n"
                "    ('i', os.environ['X']),\n    ('j', sys.platform),\n    ('k', OLD[sys.platform]),\n"
                "    ('l', helper('x').replace('x', 'y')),\n    ('m', 'a b'.replace('a', 'c')),\n]\n")
        head = ("import os\nimport sys\nimport pathlib\nTEXT = 'a'\nROOT = pathlib.Path('.')\n\n\n"
                "def helper(text: str) -> str:\n    return text\n\n\n")
        # A text's replace is data, but ROOT's, a path's, renames a file; what is read of os or sys reads the runner.
        self.assertEqual(untested_verdict.data_lines(head + text), {13, 18, 24, 25})
        # Another module's replace renames a file, as does a path's; a name bound twice may be anything, as here, where
        # the list is read while helper is still os.getenv; a helper defined after the list is no helper of it.
        self.assertEqual(untested_verdict.data_lines("import os\nMUTANTS = [\n    ('a', os.replace('x', 'y')),\n"
                                                     "    ('b', open('x').read().replace('a', 'b')),\n]\n"), set())
        shadowed = ("from os import getenv as helper\nMUTANTS = [\n    ('a', helper('X')),\n]\n\n\n"
                    "def helper(x):\n    return x\n")
        self.assertEqual(untested_verdict.data_lines(shadowed), set())
        later = "MUTANTS = [\n    ('a', later('X')),\n]\n\n\ndef later(x):\n    return x\n"
        self.assertEqual(untested_verdict.data_lines(later), set())
        # A, B = x, y binds each name to its own value, as tools/mutants.py bound the issue Kernel's path and tests.
        paired = "PY, TESTS = 'kernel/issue.py', ('t',)\nMUTANTS = [\n    ('a', PY.replace('k', 'K'), TESTS),\n]\n"
        self.assertEqual(untested_verdict.data_lines(paired), {3})
        # Muse's and the Claude review's further cases. A walrus, a global in a helper, a method that fills a list, and
        # globals() or eval may each change a name past what its assignment says; a helper's __globals__ is the whole
        # module; a decorator may make a helper anything; and only a helper that says it gives a text gives one.
        for case in ("import os\nTEXT = 'a'\nA = (TEXT := os.environ['X'])\nMUTANTS = [\n    ('a', TEXT),\n]\n",
                     "import os\nVAL = [1]\nVAL.append(os.environ['X'])\nMUTANTS = [\n    ('a', VAL),\n]\n",
                     "import os\nTEXT = 'a'\nglobals()['TEXT'] = os.environ['X']\nMUTANTS = [\n    ('a', TEXT),\n]\n",
                     "TEXT = 'a'\nMUTANTS = [\n    (eval('1'), TEXT),\n]\n",
                     "import os\nTEXT = 'a'\nMUTANTS = [\n    (TEXT := os.environ['X'], TEXT),\n]\n",
                     "import os\nTEXT = 'a'\n\n\ndef helper():\n    global TEXT\n    TEXT = os.environ['X']\n"
                     "    return 1\n\n\nMUTANTS = [\n    ('b', TEXT),\n]\n",
                     "import os\nVAL = [1]\n\n\ndef helper(x):\n    VAL.append(x)\n    return x\n\n\n"
                     "MUTANTS = [\n    ('b', VAL),\n]\n",
                     "import os\n\n\ndef helper(x):\n    return x\n\n\nMUTANTS = [\n"
                     "    ('a', helper.__globals__['os'].environ['X']),\n]\n",
                     "import os\n\n\n@lambda f: os.getenv\ndef helper(x):\n    return x\n\n\nMUTANTS = [\n"
                     "    ('a', helper('X')),\n]\n",
                     "import pathlib\nROOT = pathlib.Path('.')\n\n\ndef helper():\n    return ROOT\n\n\nMUTANTS = [\n"
                     "    ('a', helper().replace('x')),\n]\n",
                     "import os\nMUTANTS = [\n    ('a', os.environ['X'].replace('a', 'b').replace('c', 'd')),\n]\n",
                     "import os\n\n\ndef helper(x):\n    return x\n\n\nglobals()['helper'] = os.getenv\nMUTANTS = [\n"
                     "    ('a', helper('X')),\n]\n",
                     "import os\nVAL = [1]\n\n\ndef helper(x):\n    VAL[0] = os.environ['X']\n    return x\n\n\n"
                     "MUTANTS = [\n    ('b', VAL),\n]\n",
                     "def open(x) -> str:\n    return x\n\n\ndel open\nMUTANTS = [\n    ('a', open('README.md')),\n]\n",
                     "import os\n\n\ndef helper(x):\n    VAL.append(os.environ['X'])\n    return x\n\n\nVAL = [1]\n"
                     "MUTANTS = [\n    ('b', VAL),\n]\n",
                     "import os\nEMPTY = ()\nA, B = *EMPTY, *(os.getcwd(), os.getcwd())\nMUTANTS = [\n    ('a', A),\n]\n",
                     "TEXT = 'a'\nMUTANTS = [\n    ('a', TEXT.format(1)),\n]\n"):
            self.assertEqual(untested_verdict.data_lines(case), set(), case)
        # A helper's own name, an annotated text, and a method on a text are no change to what a name is.
        kept = ("TEXT: str = 'a'\nPAIR = ('a', 'b')\n\n\ndef helper(text: str, PAIR=()) -> str:\n    text.upper()\n"
                "    PAIR.index('a')\n    return text\n\n\nMUTANTS = [\n    ('a', TEXT.replace('a', 'b')),\n"
                "    ('b', helper('x').replace('x', 'y')),\n    ('c', PAIR),\n]\n")
        self.assertEqual(untested_verdict.data_lines(kept), {12, 13, 14})
        later = ("def helper(x: str) -> str:\n    return LATER.replace('a', x)\n\n\nLATER = 'a'\nMUTANTS = [\n"
                 "    ('a', LATER.replace('a', 'b')),\n]\n")
        self.assertEqual(untested_verdict.data_lines(later), {7})
        # An import behind an if, a try or a with binds its name as one at the top does; a star import binds names no
        # one can read, so a name nothing bound is code; and so is a name bound to what code gave, or by an unpacking.
        for fenced in ("if True:\n    import os\n", "try:\n    import os\nexcept ImportError:\n    os = None\n",
                       "with x:\n    import os.path\n", "import os.path\n", "from os import *\n",
                       "import os\nENV = os.environ\n", "import os\nA, B = os.environ['X'].split()\n",
                       "import pathlib\nENV = 'a'\nfor ENV in [pathlib.Path('.')]:\n    pass\n",
                       "class ENV:\n    pass\n", "os = 'a'\nif True:\n    import os\n", "os = 'a'\nimport os.path\n",
                       "ENV = 'a'\nENV, B = os.environ['X'].split()\n"):
            for read in ("os.environ['X']", "environ['X']", "ENV['X']", "A", "ENV.replace('x')"):
                text = fenced + "MUTANTS = [\n    ('a', %s),\n]\n" % read
                self.assertEqual(untested_verdict.data_lines(text), set(), text)


CRASHED = ("=" * 70 + "\nERROR: test_x (tests.test_calc.Calc)\n" + "-" * 70 + "\nTraceback (most recent call last):\n"
           "  File \"x.py\", line 1, in test_x\nNameError: name 'pick' is not defined\n\n" + "-" * 70 +
           "\nRan 1 test in 0.001s\n\nFAILED (errors=1)\n")
NOTICED = CRASHED.replace("ERROR:", "FAIL:").replace("NameError: name 'pick' is not defined", "AssertionError: 1 != 2") \
    .replace("errors=1", "failures=1")


class Trailers(unittest.TestCase):
    HUNKS = [{"path": "pkg/a.py", "new": 10, "new_n": 3, "removes": False},
             {"path": "pkg/a.py", "new": 20, "new_n": 0, "removes": True}]

    def test_a_trailer_covers_a_hunk_only_when_it_holds_every_line_the_hunk_changed(self):
        spans, problems = untested_verdict.read_trailers(["pkg/a.py:10-12", "pkg/a.py:21-21"], self.HUNKS)
        self.assertEqual(problems, [])
        self.assertTrue(untested_verdict.covered(self.HUNKS[0], spans))
        self.assertTrue(untested_verdict.covered(self.HUNKS[1], spans))
        narrow, _ = untested_verdict.read_trailers(["pkg/a.py:10-11"], self.HUNKS)
        self.assertFalse(untested_verdict.covered(self.HUNKS[0], narrow))
        late, _ = untested_verdict.read_trailers(["pkg/a.py:11-12"], self.HUNKS)
        self.assertFalse(untested_verdict.covered(self.HUNKS[0], late))

    def test_a_trailer_that_names_no_changed_line_or_cannot_be_read_is_a_problem(self):
        for value, said in (("pkg/a.py:13-19", "names lines no hunk changed"), ("pkg/b.py:1-2", "leaves as it was"),
                            ("pkg/a.py:12-10", "is not <path>"), ("pkg/a.py 10-12", "is not <path>"),
                            ("::warning::pkg/a.py:10-12", "is not <path>")):
            spans, problems = untested_verdict.read_trailers([value], self.HUNKS)
            self.assertEqual(spans, [], value)
            self.assertEqual(len(problems), 1, value)
            self.assertIn(said, problems[0], value)
        self.assertNotIn("::", untested_verdict.read_trailers(["::warning::x"], self.HUNKS)[1][0])

    def test_a_trailers_span_is_never_read_line_by_line(self):
        def short(*args):
            made = range(*args)     # this module's own, which the patch leaves as it is
            if len(made) > 10 ** 6:
                raise AssertionError("a range of %d lines" % len(made))
            return made
        far = 10 ** 12
        with mock.patch.object(untested_verdict, "range", short, create=True):
            said = [untested_verdict.read_trailers([value], self.HUNKS) for value in ("pkg/a.py:12-%d" % far, "pkg/a.py:22-%d" % far)]
        self.assertEqual(said[0], ([("pkg/a.py", 12, far)], []))
        self.assertEqual(said[1][0], [])
        self.assertIn("names lines no hunk changed", said[1][1][0])

    def test_a_trailer_holding_a_break_other_than_a_newline_is_one_trailer(self):
        made, root, first, last = change({"pkg/a.py": "X = 1\n"}, {"pkg/a.py": "X = 2\n"},
                                         "Odd\n\nBehaviour-preserving: junk\u2028pkg/a.py:1-1\n")
        with made:
            self.assertEqual(untested_verdict.trailers(root, last), ["junk\u2028pkg/a.py:1-1"])

    def test_the_head_commits_trailer_covers_its_survivor(self):
        base = {"pkg/calc.py": CALC, "tests/test_calc.py": CALC_TEST}
        message = "Faster doubling\n\nIt keeps behaviour.\n\nBehaviour-preserving: pkg/calc.py:12-12\nCo-Authored-By: x <x@x>\n"
        found = checked(base, {"pkg/calc.py": CALC.replace("x * 2", "x + x")}, message)
        self.assertEqual([(h["outcome"], h["covered"]) for h in found["hunks"]], [("SURVIVED", True)])
        self.assertEqual(found["problems"], [])
        reworded = checked(base, {"pkg/calc.py": CALC.replace("The bigger", "Which is bigger")},
                           "Reworded\n\nBehaviour-preserving: pkg/calc.py:5-5\n")
        self.assertEqual((reworded["hunks"], reworded["problems"]), ([], []))

    def test_a_trailer_is_read_from_the_head_commit_alone(self):
        # Muse's read of #634: lines move each fix round, so a trailer an earlier commit of the change wrote names lines
        # that may no longer be the ones it meant, and is never read.
        made, root, first, earlier = change({"pkg/calc.py": CALC}, {"pkg/calc.py": CALC.replace("x * 2", "x + x")},
                                            "Faster\n\nBehaviour-preserving: pkg/calc.py:12-12\n")
        with made:
            self.assertEqual(untested_verdict.trailers(root, earlier), ["pkg/calc.py:12-12"])
            tree(root, {"pkg/notes.py": "A = 1\n"})
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "A fix round\n\nIt says nothing of the lines.\n")
            self.assertEqual(untested_verdict.trailers(root, git(root, "rev-parse", "HEAD").strip()), [])
            self.assertEqual(untested_verdict.trailers(root, earlier), ["pkg/calc.py:12-12"])     # the commit asked, not HEAD


class FirstTests(unittest.TestCase):
    def setUp(self):
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        self.root = pathlib.Path(made.name)
        tree(self.root, {
            "tools/__init__.py": "", "tools/check_x.py": "def run():\n    return []\n",
            "tools/uses_x.py": "from tools import check_x\n", "kernel/__init__.py": "", "kernel/rule.py": "A = 1\n",
            "kernel/decide.py": "from kernel import rule\n",
            "tests/__init__.py": "",
            "tests/test_tools.py": "import unittest\nfrom tools import check_x, uses_x\n\n\ndef ran():\n    return check_x.run()\n\n\n"
                                   "class Workflows(unittest.TestCase):\n    def test_a(self):\n        ran()\n"
                                   "    def test_b(self):\n        pass\n\n\nclass Other(unittest.TestCase):\n"
                                   "    def test_c(self):\n        uses_x\n\n\nclass Apart(unittest.TestCase):\n"
                                   "    def test_d(self):\n        pass\n",
            "tests/test_decide.py": "import unittest\nfrom kernel import decide\n",
            "tests/test_other.py": "import unittest\nfrom tools import check_x\n\n\nclass Reads(unittest.TestCase):\n"
                                   "    def test_e(self):\n        check_x.run()\n\n\nclass Not(unittest.TestCase):\n"
                                   "    def test_f(self):\n        pass\n",
            "tests/test_simulator.py": "import unittest\nfrom kernel import rule\n"})

    def test_a_hunk_in_tools_names_the_classes_that_reach_it_and_a_slow_class_its_methods(self):
        self.assertEqual(untested.first_tests(self.root, "tools/check_x.py"),
                         ("tests.test_other.Reads", "tests.test_tools.Workflows.test_a", "tests.test_tools.Other"))

    def test_a_class_that_inherits_its_tests_is_named_and_a_mixin_of_tests_alone_is_not(self):  # issue 1896
        case = "\n\nclass %s:\n    %sdef test_it(self):\n        check_x.run()\n"
        tree(self.root, {
            "tests/test_base.py": "import abc\nimport unittest.mock\nfrom unittest import IsolatedAsyncioTestCase, TestCase\n"
                                  "from unittest.case import TestCase as Plain, TestSuite as Collection\n\n"
                                  "from tools import check_x\n"
                                  + case % ("Mixin", "") + "\n\nclass Mixed(Mixin, unittest.TestCase):\n    pass\n"
                                  + case % ("Base(unittest.TestCase)", "") + "\n\nclass Child(Base):\n    pass\n"
                                  "\n\nclass Grandchild(Child):\n    pass\n"
                                  "\n\nclass Bare(unittest.TestCase):\n    PATH = check_x\n" + case % ("Odd(check_x.Thing)", "")
                                  + case % ("Waits(IsolatedAsyncioTestCase)", "async ") + case % ("Deep(Plain)", "")
                                  + case % ("Suite(unittest.TestSuite)", "") + case % ("Gathered(Collection)", "")
                                  + case % ("TestCase(TestCase)", "") + "\n\nAlias = unittest.TestCase\n"
                                  + case % ("Abstract(abc.ABC)", "") + case % ("Boxed(object)", "") + case % ("Bound(Alias)", ""),
            "tests/support.py": "import unittest\n\nfrom tools import check_x\n" + case % ("Held(unittest.TestCase)", ""),
            "tests/test_far.py": "import tests.test_base\nfrom tests import test_base\nfrom tests.support import Held\n\n\n"
                                 "class Far(test_base.Base):\n    pass\n\n\nclass Near(tests.test_base.Base):\n    pass\n"
                                 "\n\nclass Kept(Held):\n    pass\n"})
        self.assertEqual(untested.first_tests(self.root, "tools/check_x.py"),
                         ("tests.test_base.Mixed", "tests.test_base.Base", "tests.test_base.Child", "tests.test_base.Grandchild",
                          "tests.test_base.Odd", "tests.test_base.Waits", "tests.test_base.Deep", "tests.test_base.TestCase",
                          "tests.test_base.Bound", "tests.test_far.Far", "tests.test_far.Near", "tests.test_far.Kept", "tests.test_other.Reads",
                          "tests.test_tools.Workflows.test_a", "tests.test_tools.Other"))

    def test_a_class_read_as_a_case_carries_the_module_to_the_classes_that_call_it(self):  # issue 2217
        # A function binds Parent to a TestCase, so Helper may be a case; it may be a helper only, and Real calls it.
        # value() makes the module take a second round to reach Real.
        tree(self.root, {"tools/parent.py": "class Parent:\n    pass\n", "tests/test_helped.py":
                         "import unittest\n\nfrom tools import check_x\nfrom tools.parent import Parent\n\n\n"
                         "def loaded():\n    from unittest import TestCase as Parent\n    return Parent\n\n\n"
                         "def value():\n    return check_x.run()\n\n\nclass Helper(Parent):\n    def test_value(self):\n"
                         "        return value()\n\n\nclass Real(unittest.TestCase):\n    def test_real(self):\n"
                         "        self.assertEqual(Helper().test_value(), [])\n"})
        self.assertEqual(untested.first_tests(self.root, "tools/check_x.py"),
                         ("tests.test_helped.Helper", "tests.test_helped.Real", "tests.test_other.Reads",
                          "tests.test_tools.Workflows.test_a", "tests.test_tools.Other"))

    def test_a_class_whose_base_is_named_past_the_modules_read_is_named(self):  # issue 2107
        # Its base's name binds more modules of the tree than are read, so it may carry any test and reach any change.
        many = "".join("def f%d():\n    from tests.test_low import A%d as Low\n\n\n" % (n, n) for n in range(9))
        tree(self.root, {"tests/test_low.py": "import unittest\n\n\nclass Low(unittest.TestCase):\n    pass\n",
                         "tests/test_sub.py": many + "class Sub(Low):\n    pass\n\n\nclass Deeper(Sub):\n    pass\n",
                         "tools/check_y.py": "B = 1\n"})
        self.assertIn("tests.test_sub.Sub", untested.first_tests(self.root, "tools/check_x.py"))
        self.assertEqual(untested.first_tests(self.root, "tools/check_y.py"),
                         ("tests.test_sub.Sub", "tests.test_sub.Deeper"))    # none other reaches; Sub carries it on

    def test_a_slow_class_that_reaches_only_through_a_base_is_named_whole(self):  # issue 1896
        # Apps, Trials and Verify call their bases, imported from a module that reaches it, as Workflows calls Base;
        # Verify.test_l reaches it through that module, not the base (#2244).
        tree(self.root, {"tools/uses_x.py": "import unittest\nfrom tools import check_x\n\n\ndef go():\n    check_x.run()\n\n\n"
                                            "class Held(unittest.TestCase):\n"
                                            "    def test_a(self):\n        check_x.run()\n",
                         "tests/test_tools.py": "import unittest\nimport tools.uses_x\nfrom tools import check_x, uses_x\nfrom tools.uses_x import Held\n\n\n"
                                                "class Base(unittest.TestCase):\n"
                                                "    def test_a(self):\n        check_x.run()\n\n\nclass Low(Base):\n    pass\n\n\n"
                                                "class Mid(Low):\n    pass\n\n\nclass Workflows(Mid):\n"
                                                "    def test_b(self):\n        pass\n\n    async def test_c(self):\n"
                                                "        check_x.run()\n\n    def test_d(self):\n        Base.test_a(self)\n\n"
                                                "    def test_e(self):\n        again(self)\n\n    def test_f(self):\n"
                                                "        via()\n\n\nclass Apps(Held):\n    def test_g(self):\n        Held.test_a(self)\n\n\n"
                                                "class Trials(uses_x.Held):\n    def test_h(self):\n        uses_x.Held.test_a(self)\n\n\n"
                                                "class Verify(tools.uses_x.Held):\n    def test_i(self):\n        through(self)\n\n"
                                                "    def test_j(self):\n        tools.uses_x.Held.test_a(self)\n\n    def test_l(self):\n"
                                                "        tools.uses_x.go()\n\n\n"
                                                "def through(self):\n    tools.uses_x.Held.test_a(self)\n\n\n"
                                                "def again(self):\n    Base.test_a(self)\n\n\n"
                                                "def via():\n    Helper().test_v()\n\n\nclass Helper(unittest.TestCase):\n"
                                                "    def test_v(self):\n        check_x.run()\n"})
        self.assertEqual(untested.first_tests(self.root, "tools/check_x.py"),    # through its bases alone, none reaches
                         ("tests.test_other.Reads", "tests.test_tools.Base", "tests.test_tools.Low", "tests.test_tools.Mid",
                          "tests.test_tools.Workflows.test_c", "tests.test_tools.Workflows.test_f", "tests.test_tools.Apps",
                          "tests.test_tools.Trials", "tests.test_tools.Verify.test_l",
                          "tests.test_tools.Helper"))

    def test_a_hunk_elsewhere_names_each_module_that_reaches_it_the_slow_ones_last(self):
        # The slow ones come last, for `bounded` to run once the rest have passed (issue 2277).
        self.assertEqual(untested.first_tests(self.root, "kernel/rule.py"), ("tests.test_decide", "tests.test_simulator"))

    def test_a_relative_import_in_an_init_reaches_the_package_and_its_importers(self):  # issue 1688
        tree(self.root, {"pkg/__init__.py": "", "pkg/sub/__init__.py": "from .mod import f\n",
                         "pkg/sub/mod.py": "def f():\n    pass\n", "user.py": "from pkg.sub import f\n"})
        self.assertEqual(untested.reached(self.root, "pkg/sub/mod.py"), {"pkg.sub.mod", "pkg.sub", "user"})

    def test_a_relative_import_past_the_top_package_binds_nothing(self):  # issue 1724
        for source, package, bound in (("from .. import mod\n", "pkg.sub", {"mod": "pkg.mod", "from pkg": "pkg"}),
                                       ("from ... import mod\n", "pkg.sub", {}),
                                       ("from ...pkg import mod\n", "pkg.sub", {}),
                                       ("from .... import mod\n", "pkg.sub", {}),
                                       ("from . import mod\n", "", {}),
                                       ("from ... import nope\nfrom .. import mod\n", "pkg.sub", {"mod": "pkg.mod", "from pkg": "pkg"})):
            self.assertEqual(untested_verdict.imports(ast.parse(source), package), bound, source)

    def test_an_import_of_the_mutants_folder_counts_though_another_import_binds_its_name(self):  # issue 2321
        self.assertFalse(untested_verdict.data_files(self.root)[1])
        for reused in ("def f():\n    import tools.mutants_of.common as cfg\n\n\ndef g():\n    import json as cfg\n",
                       "import tools.mutants_of.common as cfg, json as cfg\n"):
            tree(self.root, {"pkg/__init__.py": "", "pkg/uses.py": reused})
            self.assertTrue(untested_verdict.data_files(self.root)[1], reused)
            self.assertIn("pkg.uses", untested.reached(self.root, "tools/mutants_of/common.py"), reused)

    def test_code_that_reaches_the_mutants_folder_through_a_test_helper_makes_it_code(self):  # issue 2329
        tree(self.root, {"tests/helper.py": "from tools.mutants_of.common import KILLS\n", "tests/broken.py": "def (\n",
                         "tests/test_y.py": "from tests import helper, broken\n", "pkg/__init__.py": ""})
        self.assertFalse(untested_verdict.data_files(self.root)[1])     # tests/ alone keeps the folder data
        for files in ({"pkg/uses.py": "from tests import helper\n"},
                      {"pkg/uses.py": "import tests.mid\n", "tests/mid.py": "from tests.helper import KILLS\n"},
                      {"pkg/uses.py": "from tests import *\n", "tests/pack/far.py": "from tests import helper\n"},
                      {"pkg/uses.py": "from tests.pack import *\n", "tests/pack/far.py": "from tests import helper\n"},
                      {"pkg/uses.py": "from tests.pack.sub import *\n", "tests/pack/sub/far.py": "from tests import helper\n"},
                      {"pkg/uses.py": "import tests.pack.leaf\n", "tests/pack/leaf.py": "",
                       "tests/pack/__init__.py": "from tools.mutants_of import common\n"},
                      {"pkg/uses.py": "from tests import broken\n"},     # one that cannot be read may reach it
                      {"pkg/uses.py": "from tools import *\n", "tools/__init__.py": "__all__ = ['mutants_of']\n"}):
            tree(self.root, files)
            self.assertTrue(untested_verdict.data_files(self.root)[1], files)
            tree(self.root, dict.fromkeys(files))

    def test_a_link_among_the_heads_python_is_read_as_one_that_cannot_tell(self):
        self.assertFalse(untested_verdict.data_files(self.root)[1])
        with tempfile.TemporaryDirectory() as made:
            (pathlib.Path(made) / "far.py").write_text("x = 1\n")
            tree(self.root, {"pkg/__init__.py": ""})
            (self.root / "pkg" / "near.py").symlink_to(pathlib.Path(made) / "far.py")
            self.assertTrue(untested_verdict.data_files(self.root)[1])

    def test_a_test_module_reaches_an_edit_through_an_import_whose_name_it_binds_twice(self):  # issue 2321
        tree(self.root, {"tests/test_twice.py": "import unittest\n\n\nclass Twice(unittest.TestCase):\n"
                                                "    def test_a(self):\n        import kernel.rule as r, json as r\n"
                                                "        import tools.check_x as u, json as u\n"})
        self.assertIn("tests.test_twice", untested.first_tests(self.root, "kernel/rule.py"))
        self.assertIn("tests.test_twice.Twice", untested.first_tests(self.root, "tools/check_x.py"))   # by its class

    def test_a_name_a_test_module_binds_again_inside_a_helper_still_reaches_the_edit(self):  # issue 2473
        for bound in ("from tools import check_x as u", "import tools.check_x as u"):
            tree(self.root, {"tests/test_b.py": "import unittest\n%s\n\n\ndef helper():\n    import json as u\n"
                                                "    return u\n\n\nclass A(unittest.TestCase):\n    def test_a(self):\n"
                                                "        u.run()\n" % bound,
                             "tools/mutants_of/__init__.py": '"""Data."""\n', "tools/mutants_of/common.py": '"""Shared."""\n'})
            self.assertIn("tests.test_b.A", untested.first_tests(self.root, "tools/check_x.py"), bound)
            self.assertIn("tests.test_b.A.test_a",
                          untested.named_tests(self.root, "tools/check_x.py", *untested_verdict.data_files(self.root)), bound)

    def test_a_relative_import_in_a_test_module_starts_from_the_tests_package(self):
        tree(self.root, {"kernel/helper.py": "def f():\n    pass\n", "tests/helper.py": "def f():\n    pass\n",
                         "tests/test_local.py": "import unittest\nfrom .helper import f\n"})
        self.assertEqual(untested.first_tests(self.root, "kernel/helper.py"), ())

    def test_a_file_too_deep_for_ast_parse_is_left_unread(self):  # issue 1537
        importer, test = "from kernel import rule\n" + support.DEEP, "import unittest\nfrom kernel import rule\n" + support.DEEP
        tree(self.root, {"kernel/deep.py": importer, "tests/test_deep.py": test})
        with support.unparsed(importer, test):
            self.assertEqual(untested.reached(self.root, "kernel/rule.py"), {"kernel.rule", "kernel.decide"})
            self.assertEqual(untested.first_tests(self.root, "kernel/rule.py"), ("tests.test_decide", "tests.test_simulator"))


def counted(found: dict) -> dict:
    return untested_verdict.counts(found)


def handed(folder: pathlib.Path, name: str, document) -> pathlib.Path:
    """`document` written as the head's tests write it, in the artifact folder `name`: JSON, or bytes as they are."""
    place = folder / name
    place.mkdir()
    data = document if isinstance(document, bytes) else (untested.json.dumps(document) + "\n").encode()
    (place / untested.OUTCOMES_FILE).write_bytes(data)
    return place


class Halves(unittest.TestCase):
    """The head's tests run in one half and the verdict is given in the other, from their outcomes alone (issue 2278)."""

    def setUp(self):
        made, self.root, self.base, self.head = change(
            {"pkg/calc.py": CALC.replace("if a > b:", "if a < b:"), "tests/test_calc.py": CALC_TEST},
            {"pkg/calc.py": CALC.replace("-> int:", "-> float:").replace("x * 2", "x * 3")})
        self.addCleanup(made.cleanup)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)

    def given(self, **changed) -> dict:
        """The outcomes the head's tests would hand back for this change, a killed hunk and a survivor, as changed."""
        outcomes = [{"path": "pkg/calc.py", "old": 6, "old_n": 1, "new": 6, "new_n": 1, "outcome": "killed", "why": "none",
                     "by": "revert"},
                    {"path": "pkg/calc.py", "old": 12, "old_n": 1, "new": 12, "new_n": 1, "outcome": "SURVIVED",
                     "why": "none", "by": "revert"}]
        return dict({"schema": "untested-outcomes/1", "base": self.base, "head": self.head, "seconds": 12,
                     "outcomes": outcomes}, **changed)

    def verdict(self) -> dict:
        return untested_verdict.verdict(self.root, self.base, self.head, self.folder)

    def run_tests(self, root, base, head) -> dict:
        """The head's tests run, and their outcomes written as one artifact in the verdict's folder."""
        place = self.folder / "untested-outcomes-pr"
        place.mkdir()
        at = os.open(place, untested.FOLDER)
        self.addCleanup(os.close, at)
        return untested.head_tests(root, base, head, float("inf"), at)

    def test_the_verdict_from_the_heads_outcomes_is_what_one_run_finds(self):
        tested = self.run_tests(self.root, self.base, self.head)
        said = self.verdict()
        self.assertEqual(outcomes(said), outcomes(tested))
        self.assertEqual(outcomes(said), [("pkg/calc.py", 6, "killed", "revert"), ("pkg/calc.py", 12, "SURVIVED", "revert")])
        self.assertEqual(counted(said), counted(tested))
        self.assertEqual(said["unread"], [])
        self.assertEqual(untested_verdict.report(said), untested_verdict.report(tested))

    def test_the_verdicts_library_imports_no_tool_but_walk_check_decisions_and_jsonschema_lite(self):  # issue 2278
        tree = ast.parse(pathlib.Path(untested_verdict.__file__).read_text())
        named = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                named |= {alias.name for alias in node.names if alias.name.split(".")[0] == "tools"}
            elif isinstance(node, ast.ImportFrom) and node.module == "tools":
                named |= {"tools." + alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").startswith("tools.")):
                named.add(node.module if not node.level else "." * node.level + (node.module or ""))
        self.assertEqual(named, {"tools.walk", "tools.check_decisions", "tools.jsonschema_lite"})

    def test_the_verdicts_library_loads_no_tools_mutants_when_imported(self):     # issue 2403
        # check_decisions is a runner, so it may import the loader; the verdict's library must not reach it that way when
        # imported. A loader imported inside a function, run later, is not seen here.
        loaded = subprocess.run([sys.executable, "-B", "-c", "import sys, tools.untested_verdict; print('tools.mutants' in sys.modules)"],
                                cwd=pathlib.Path(untested_verdict.__file__).parents[1], capture_output=True, text=True, timeout=60,
                                env={k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONSAFEPATH")})
        self.assertEqual((loaded.returncode, loaded.stdout), (0, "False\n"), loaded.stderr)

    def test_the_verdict_mode_runs_git_alone_and_tar_on_git_archives_output(self):     # issue 2278
        (self.root / untested.OUTCOMES).mkdir()
        handed(self.root / untested.OUTCOMES, "untested-outcomes-tests", self.given())
        ran, real_run, real_popen = [], subprocess.run, subprocess.Popen

        def run(argv, *args, **kwargs):     # a fetch reaches no remote; any other run starts through popen
            if argv[:2] == ["git", "fetch"]:
                ran.append((argv[:2], None, None))
                return subprocess.CompletedProcess(argv, 0, b"", b"")
            return real_run(argv, *args, **kwargs)

        def popen(argv, *args, **kwargs):   # every process any module starts, written down
            started = real_popen(argv, *args, **kwargs)
            ran.append((argv[:2], kwargs.get("stdin"), started.stdout))
            return started
        environ = {"EVENT": "pull_request", "BASE_SHA": self.base, "HEAD_SHA": self.head}
        with mock.patch.dict(os.environ), mock.patch.object(subprocess, "run", run), \
                mock.patch.object(subprocess, "Popen", popen), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(untested.main(environ, self.root, argv=["verdict"]), 0)
        self.assertIn("SURVIVED", out.getvalue())
        tars = [stdin for words, stdin, _ in ran if words[0] == "tar"]
        self.assertEqual(sorted({words[0] for words, _, _ in ran}), ["git", "tar"])
        self.assertEqual(len(tars), 1)
        self.assertEqual([out for words, _, out in ran if words == ["git", "archive"]], tars)

    def test_a_hunk_unreached_or_unexported_comes_back_to_the_verdict_as_it_left(self):
        made, root, base, head = change({"pkg/lone.py": "x = 1\n", "pkg/calc.py": CALC},
                                        {"pkg/lone.py": "x = 2\n", "pkg/calc.py": CALC.replace("x * 2", "x * 3"),
                                         ".gitattributes": "pkg/calc.py export-ignore\n"})
        self.addCleanup(made.cleanup)
        tested = self.run_tests(root, base, head)
        said = untested_verdict.verdict(root, base, head, self.folder)
        self.assertEqual(sorted((h["path"], h["why"], h["by"]) for h in said["hunks"]),
                         [("pkg/calc.py", untested_verdict.UNEXPORTED, "export"),
                          ("pkg/lone.py", untested_verdict.UNREACHED, "revert")])
        self.assertEqual((said["unread"], counted(said)), ([], counted(tested)))
        self.assertEqual(counted(said)["unreached"], 1)
        self.assertEqual(untested_verdict.report(said), untested_verdict.report(tested))

    def test_a_hunk_the_verdict_decided_itself_is_not_awaited(self):
        made, root, base, head = change({"pkg/calc.py": CALC}, {"pkg/calc.py": CALC.replace("if a > b:", "if a > b")})
        self.addCleanup(made.cleanup)
        tested = self.run_tests(root, base, head)
        said = untested_verdict.verdict(root, base, head, self.folder)
        self.assertEqual((outcomes(said), said["unread"], counted(said)), (outcomes(tested), [], counted(tested)))
        self.assertEqual(counted(said)["not_back"], 0)

    def test_an_unreadable_folder_of_artifacts_leaves_every_hunk_unchecked(self):
        with mock.patch.object(untested.pathlib.Path, "iterdir", side_effect=PermissionError("held")):
            said = self.verdict()
        self.assertEqual([h["outcome"] for h in said["hunks"]], ["UNCHECKED", "UNCHECKED"])
        self.assertEqual(said["unread"][0], "the folder of outcomes could not be read")

    def test_a_file_of_mutants_that_is_data_is_skipped_by_the_verdict_too(self):  # issue 2291
        area = '"""Mutants."""\nTARGETS = ("pkg/calc.py",)\nMUTANTS = []\n'
        made, root, base, head = change({"tools/mutants_of/area.py": area, "tools/mutants_of/common.py": '"""Shared."""\n',
                                         "pkg/calc.py": CALC},
                                        {"tools/mutants_of/area.py": area.replace('.py",)', '.py", "pkg/x.py")'),
                                         "pkg/calc.py": CALC.replace("x * 2", "x * 3")})
        self.addCleanup(made.cleanup)
        tested = self.run_tests(root, base, head)
        said = untested_verdict.verdict(root, base, head, self.folder)
        self.assertEqual([h["path"] for h in said["hunks"]], ["pkg/calc.py"])
        self.assertEqual((said["unread"], counted(said)["data_file"]), ([], 1))
        self.assertEqual(counted(said), counted(tested))

    def test_the_fallbacks_a_hunk_tried_come_back_to_the_verdict(self):
        given = self.given()
        given["outcomes"][0].update(by="file", tried=["file"])
        given["outcomes"][1].update(by="mutants", tried=["file", "mutants"], why="mutants_ran", ran=5, mutants=6)
        handed(self.folder, "untested-outcomes-pr", given)
        said = self.verdict()
        self.assertEqual(said["hunks"][1]["mutants"], 6)
        self.assertEqual([counted(said)[k] for k in ("killed", "killed_by_file", "fallback_file", "fallback_mutants")],
                         [0, 1, 2, 1])
        self.assertEqual(untested.coded(said["hunks"][1])["tried"], ["file", "mutants"])

    def test_the_verdict_runs_none_of_the_heads_code(self):
        """The verdict writes the head's files through `export`, git archive and tar, the tests half's own path, with no
        checkout and no filter driver, which only local git config could name; it reads them with ast, never runs them."""
        handed(self.folder, "untested-outcomes-pr", self.given())

        def refused(*args, **kwargs):
            raise AssertionError("the verdict ran the head")
        # `export` is not refused: it writes the head's bytes and runs none of them (the Factory Builder, 2026-12-20).
        with mock.patch.object(untested, "first_tests", refused), \
                mock.patch.object(untested, "importable", refused), mock.patch.object(untested, "edit", refused), \
                mock.patch.object(untested.mutants, "attempt", refused), mock.patch.object(untested, "bounded", refused):
            said = self.verdict()
        self.assertEqual([h["outcome"] for h in said["hunks"]], ["killed", "SURVIVED"])

    def test_a_hunk_whose_outcome_does_not_come_back_is_unchecked(self):
        handed(self.folder, "untested-outcomes-pr", self.given(outcomes=self.given()["outcomes"][:1]))
        said = self.verdict()
        self.assertEqual([(h["outcome"], h["why"]) for h in said["hunks"]],
                         [("killed", ""), ("UNCHECKED", untested_verdict.NOT_BACK)])
        self.assertEqual(counted(said)["not_back"], 1)
        self.assertEqual(said["unread"], ["the outcomes of 1 hunk did not come back from the head's tests"])
        log, summary = untested_verdict.report(said)
        self.assertIn("UNREAD     the outcomes of 1 hunk did not come back", "\n".join(log))
        self.assertIn("- the outcomes of 1 hunk did not come back", summary)

    def test_with_no_folder_every_hunk_to_run_is_unchecked(self):
        said = untested_verdict.verdict(self.root, self.base, self.head, self.folder / "none")
        self.assertEqual([h["outcome"] for h in said["hunks"]], ["UNCHECKED", "UNCHECKED"])
        self.assertEqual(counted(said)["not_back"], 2)

    def test_an_artifact_is_read_whole_or_left_unread(self):
        given = self.given()
        stranger = self.given()
        stranger["outcomes"][0]["new"] = 7
        twice = self.given()
        twice["outcomes"][1] = dict(twice["outcomes"][0], outcome="SURVIVED")
        worded = self.given()
        worded["outcomes"][0]["why"] = "no test failed"
        cases = {"another head": self.given(head="c" * 40), "another base": self.given(base="c" * 40),
                 "a hunk not read": stranger, "one hunk twice": twice, "a why in words": worded,
                 "a key twice": (untested.json.dumps(given)[:-1] + ', "schema": "untested-outcomes/1"}').encode(),
                 "not JSON": b"{", "too large": untested.json.dumps(given).encode() + b" " * untested_verdict.OUTCOMES_MOST}
        for case, document in cases.items():
            with self.subTest(case):
                place = handed(self.folder, "untested-outcomes-pr", document)
                said = self.verdict()
                self.assertEqual([h["outcome"] for h in said["hunks"]], ["UNCHECKED", "UNCHECKED"])
                self.assertTrue(said["unread"][0].startswith("the outcomes in untested-outcomes-pr were left unread: "))
                (place / untested.OUTCOMES_FILE).unlink()
                place.rmdir()
        counted_not = self.given()
        for given, wrong in (({"mutants": 6}, "it does not hold to"), ({"ran": 5}, "it does not hold to"),
                             ({"ran": 7, "mutants": 6}, "it says more mutants ran than there were")):
            with self.subTest(given):
                counted_not["outcomes"][1] = dict(self.given()["outcomes"][1], why="mutants_ran", **given)
                place = handed(self.folder, "untested-outcomes-pr", counted_not)
                self.assertIn(wrong, self.verdict()["unread"][0])
                (place / untested.OUTCOMES_FILE).unlink()
                place.rmdir()
        counted_not["outcomes"][1].update(ran=6, mutants=6)
        handed(self.folder, "untested-outcomes-pr", counted_not)
        self.assertEqual(self.verdict()["unread"], [])

    def test_an_artifact_without_its_seconds_or_past_their_bound_is_left_unread(self):  # issue 2466
        unsaid = self.given()
        del unsaid["seconds"]
        for case, document in (("no seconds", unsaid), ("past the bound", self.given(seconds=untested_verdict.SECONDS_MOST + 1)),
                               ("not whole", self.given(seconds=1.5)), ("below none", self.given(seconds=-1)),
                               ("a bool", self.given(seconds=True)), ("a whole float", self.given(seconds=72.0))):
            with self.subTest(case):
                place = handed(self.folder, "untested-outcomes-pr", document)
                said = self.verdict()
                self.assertEqual(([h["outcome"] for h in said["hunks"]], "seconds" in said), (["UNCHECKED", "UNCHECKED"], False))
                self.assertIn("it does not hold to untested-outcomes/1", said["unread"][0])
                (place / untested.OUTCOMES_FILE).unlink()
                place.rmdir()
        handed(self.folder, "untested-outcomes-pr", self.given(seconds=untested_verdict.SECONDS_MOST))
        self.assertEqual((self.verdict()["unread"], counted(self.verdict())["seconds"]), ([], untested_verdict.SECONDS_MOST))

    def test_the_lines_seconds_are_the_most_an_artifact_taken_gives(self):  # issue 2466
        given = self.given()
        handed(self.folder, "untested-outcomes-a", self.given(outcomes=given["outcomes"][:1], seconds=700))
        said = self.verdict()
        self.assertEqual(counted(said)["seconds"], 700)
        self.assertIn("in error, in 700 s.", untested_verdict.report(said)[1])
        handed(self.folder, "untested-outcomes-b", self.given(outcomes=given["outcomes"][1:], seconds=900))
        self.assertEqual(counted(self.verdict())["seconds"], 900)     # the most, not the first
        handed(self.folder, "untested-outcomes-c", self.given(outcomes=given["outcomes"][1:], seconds=2000))
        said = self.verdict()       # b and c give one hunk: both are unread, and their seconds add nothing
        self.assertEqual((len(said["unread"]), counted(said)["seconds"]), (3, 700))

    def test_with_no_artifact_taken_the_line_gives_no_seconds(self):  # issue 2466
        handed(self.folder, "untested-outcomes-pr", self.given(head="c" * 40))
        for said in (self.verdict(), untested_verdict.verdict(self.root, self.base, self.head, self.folder / "none")):
            log, summary = untested_verdict.report(said)
            self.assertNotIn("seconds", untested.json.loads(log[-1].split(" ", 1)[1]))
            self.assertIn("0 in error.\n", summary)

    def test_a_value_too_deep_for_the_schemas_checker_leaves_its_artifact_unread(self):
        handed(self.folder, "untested-outcomes-pr", self.given())

        def deep(*args):
            raise RecursionError("maximum recursion depth exceeded")
        with mock.patch.object(untested_verdict, "validate", deep):
            said = self.verdict()
        self.assertEqual([h["outcome"] for h in said["hunks"]], ["UNCHECKED", "UNCHECKED"])
        self.assertIn("it does not hold to untested-outcomes/1", said["unread"][0])

    def test_the_two_modes_in_turn_say_what_one_run_finds(self):
        def git(root, *args):
            return "" if args[0] == "fetch" else real(root, *args)
        real = untested_verdict.git
        # only the fetch is stubbed: untested_verdict's git, which changed calls, runs git itself
        environ = {"EVENT": "pull_request", "BASE_SHA": self.base, "HEAD_SHA": self.head}
        with mock.patch.dict(os.environ), mock.patch.object(untested, "git", git), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(untested.main(environ, self.root, argv=["tests"]), 0)
        place = self.root / untested.OUTCOMES / "untested-outcomes-tests"      # where the verdict's job downloads them
        place.mkdir()
        (self.root / untested.OUTCOMES / untested.OUTCOMES_FILE).rename(place / untested.OUTCOMES_FILE)
        document = untested.json.loads((place / untested.OUTCOMES_FILE).read_text())
        (place / untested.OUTCOMES_FILE).write_text(untested.json.dumps(dict(document, seconds=900)))     # not the verdict's own time
        with mock.patch.dict(os.environ), mock.patch.object(untested, "git", git), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(untested.main(environ, self.root, argv=["verdict"]), 0)
        log, _ = untested_verdict.report(untested.check(self.root, self.base, self.head, float("inf")))

        def plain(lines):
            last = untested.json.loads(lines[-1].split(" ", 1)[1])
            return lines[:-1], dict(last, seconds=0)
        said = out.getvalue().splitlines()
        line = untested.json.loads(said[-1].split(" ", 1)[1])
        self.assertEqual((line["not_back"], line["seconds"]), (0, 900))
        self.assertEqual(plain(said), plain(log))
        self.assertIn("SURVIVED", out.getvalue())

    def test_a_folder_is_read_only_as_one_file_the_pattern_names(self):
        place = handed(self.folder, "untested-outcomes-pr", self.given())
        (place / "tools.py").write_text("raise SystemExit(1)\n")
        self.assertEqual(counted(self.verdict())["not_back"], 2)
        (place / "tools.py").unlink()
        linked = self.folder / "untested-outcomes-link"
        linked.symlink_to(place)
        self.assertIn("the outcomes in untested-outcomes-link were left unread: it is not a folder", self.verdict()["unread"])
        linked.unlink()
        (place / untested.OUTCOMES_FILE).rename(self.folder / "held.json")
        (place / untested.OUTCOMES_FILE).symlink_to(self.folder / "held.json")
        self.assertIn("its outcomes.json is not a file", self.verdict()["unread"][0])
        (place / untested.OUTCOMES_FILE).unlink()
        (self.folder / "held.json").rename(place / untested.OUTCOMES_FILE)
        handed(self.folder, "untested-outcomes-pr.json", {"schema": "none"})      # no name the pattern holds: never read
        handed(self.folder, "outcomes", b"{")
        said = self.verdict()
        self.assertEqual((said["unread"], counted(said)["not_back"]), ([], 0))
        linked = pathlib.Path(tempfile.mkdtemp()) / "outcomes"
        self.addCleanup(shutil.rmtree, linked.parent)
        linked.symlink_to(self.folder)       # the folder itself through a link: nothing in it is read
        self.assertEqual(counted(untested_verdict.verdict(self.root, self.base, self.head, linked))["not_back"], 2)

    def test_two_artifacts_that_give_one_hunk_are_both_left_unread(self):
        given = self.given()
        handed(self.folder, "untested-outcomes-a", self.given(outcomes=given["outcomes"][:1]))
        handed(self.folder, "untested-outcomes-b", self.given(outcomes=given["outcomes"][1:]))
        self.assertEqual([h["outcome"] for h in self.verdict()["hunks"]], ["killed", "SURVIVED"])     # one half each
        handed(self.folder, "untested-outcomes-c", self.given(outcomes=given["outcomes"][1:]))
        said = self.verdict()
        self.assertEqual([h["outcome"] for h in said["hunks"]], ["killed", "UNCHECKED"])
        self.assertEqual(len(said["unread"]), 3)

    def test_each_why_comes_back_as_a_code_and_is_said_from_it(self):
        for outcome, why, code, again in (
                ("killed", "", "none", ""), ("UNCHECKED", "over budget", "over_budget", "over budget"),
                ("UNCHECKED", "UNPARSABLE: the edit does not parse: SyntaxError", "unparsable",
                 "UNPARSABLE: the edit does not parse"),
                ("UNCHECKED", "UNIMPORTABLE: the edited module does not import", "unimportable",
                 "UNIMPORTABLE: the edited module does not import"),
                ("UNCHECKED", "CRASHED: a test module would not import", "crashed",
                 "CRASHED: a test noticed it only by a crash"),
                ("ERROR", "the run took longer than 600 s; run it again", "timed_out", "a run took longer than its limit"),
                ("ERROR", "the run failed with OSError", "run_failed", "the run of its edit failed and no one test was shown to fail"),
                ("ERROR", "the code it mutates has changed", "stale", "the code it mutates has changed"),
                ("FLAKY", "tests.test_x passed when run again on the mutant", "flaky",
                 "a test failed on it and the failure was not confirmed"),
                ("SURVIVED", "5 of 6 mutants of its added lines ran", "mutants_ran", "5 of 6 mutants of its added lines ran"),
                ("UNCHECKED", "no test reaches it", "no_test_reaches", "no test reaches it"),
                ("UNCHECKED", "git archive writes it other than as its blob", "unexported",
                 "git archive writes it other than as its blob")):
            with self.subTest(why):
                hunk = {"path": "pkg/a.py", "old": 1, "old_n": 1, "new": 1, "new_n": 1, "outcome": outcome, "why": why,
                        "by": "revert"}
                self.assertEqual(untested_verdict.said(untested.coded(hunk)), again)


class Outcomes(unittest.TestCase):
    """The head's tests write each outcome as codes, for a verdict that runs none of the head's code (issue 2278)."""

    def setUp(self):
        made, self.root, self.base, self.head = change(
            {"pkg/calc.py": CALC.replace("if a > b:", "if a < b:"), "tests/test_calc.py": CALC_TEST},
            {"pkg/calc.py": CALC.replace("-> int:", "-> float:").replace("x * 2", "x * 3")})
        self.addCleanup(made.cleanup)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.at = untested.outcomes_folder(self.folder)
        self.addCleanup(os.close, self.at)
        self.schema = untested.json.loads((untested.ROOT / "schemas" / "untested-outcomes.schema.json").read_text())

    def written(self, root, base, head) -> dict:
        tested = untested.head_tests(root, base, head, float("inf"), self.at)
        document = untested.json.loads((self.folder / untested.OUTCOMES / untested.OUTCOMES_FILE).read_text())
        self.assertEqual(validate(document, self.schema), [])
        self.assertEqual((document["schema"], document["base"], document["head"]), ("untested-outcomes/1", base, head))
        self.assertEqual(len(document["outcomes"]), len([h for h in tested["hunks"] if "by" in h]))
        return document

    def test_each_outcome_the_heads_tests_give_is_written_as_the_schema_holds_it(self):
        document = self.written(self.root, self.base, self.head)
        self.assertEqual([(o["path"], o["new"], o["outcome"], o["why"], o["by"]) for o in document["outcomes"]],
                         [("pkg/calc.py", 6, "killed", "none", "revert"), ("pkg/calc.py", 12, "SURVIVED", "none", "revert")])

    def test_the_tests_half_writes_its_seconds_cut_to_their_bound(self):  # issue 2466
        for took, written in ((10.6, 11), (2159.4, 2159), (untested_verdict.SECONDS_MOST * 2, untested_verdict.SECONDS_MOST)):
            with self.subTest(took), mock.patch.object(untested, "check", lambda *args: {"hunks": []}), \
                    mock.patch.object(untested.time, "monotonic", mock.Mock(side_effect=[100.0, 100.0 + took])):
                self.assertEqual(self.written(self.root, self.base, self.head)["seconds"], written)

    def test_the_bound_on_seconds_is_the_tests_jobs_limit(self):  # issue 2466
        job = re.search(r"(?m)^  head-tests:\n(?:    .*\n)*?    timeout-minutes: ([0-9]+)$", (WORKFLOWS / "untested.yml").read_text())
        self.assertEqual((untested_verdict.SECONDS_MOST, self.schema["properties"]["seconds"]["maximum"]),
                         (int(job.group(1)) * 60,) * 2)

    def test_a_hunk_unreached_or_unexported_is_written_with_its_code(self):
        made, root, base, head = change({"pkg/lone.py": "x = 1\nz = 1\n", "pkg/calc.py": CALC, "pkg/bad.py": "x = 1\n"},
                                        {"pkg/lone.py": "w = 0\nx = 1\nz = 2\n", "pkg/calc.py": CALC.replace("x * 2", "x * 3"),
                                         ".gitattributes": "pkg/calc.py export-ignore\n", "pkg/bad.py": "x = (\n"})
        self.addCleanup(made.cleanup)
        document = self.written(root, base, head)     # pkg/bad.py's head does not parse: no test ran, and none is written
        self.assertEqual(sorted(tuple(o[name] for name in untested.KEY + ("why", "by")) for o in document["outcomes"]),
                         [("pkg/calc.py", 12, 1, 12, 1, "unexported", "export"),
                          ("pkg/lone.py", 0, 0, 1, 1, "no_test_reaches", "revert"),
                          ("pkg/lone.py", 2, 1, 3, 1, "no_test_reaches", "revert")])

    def test_outcomes_that_fail_as_they_are_written_leave_no_file_behind(self):
        hunk = {"path": "pkg/a.py", "old": 1, "old_n": 1, "new": 1, "new_n": 1, "outcome": "killed", "why": "", "by": "revert",
                "tried": [object()]}     # no JSON holds it: the write fails once the file is open
        (self.folder / untested.OUTCOMES / untested.OUTCOMES_FILE).write_text("{}\n")     # as the head's tests may
        self.assertRaises(TypeError, untested.written, {"hunks": [hunk], "seconds": 0}, self.base, self.head, self.at)
        self.assertEqual(os.listdir(self.folder / untested.OUTCOMES), [])
        (self.folder / untested.OUTCOMES / untested.OUTCOMES_FILE).write_text("{}\n")
        (self.folder / untested.OUTCOMES / untested.PART).mkdir()     # nor where the part cannot be cleared
        self.assertRaises(OSError, untested.written, {"hunks": [], "seconds": 0}, self.base, self.head, self.at)
        self.assertEqual(os.listdir(self.folder / untested.OUTCOMES), [untested.PART])

    def test_a_hunk_past_the_line_numbers_the_outcomes_hold_is_skipped_as_unsafe(self):
        made, root, base, head = change({"pkg/a.py": "a = 1\nb = 1\nc = 1\n", "pkg/b.py": "a = 1\nb = 1\nc = 1\n"},
                                        {"pkg/a.py": "a = 2\nb = 1\nc = 2\n", "pkg/b.py": "a = 2\nb = 2\nc = 2\n"})
        self.addCleanup(made.cleanup)       # pkg/b.py's one hunk starts at line 1 and runs past line 2
        for most, kept in ((3, [("pkg/a.py", 1), ("pkg/a.py", 3), ("pkg/b.py", 1)]), (2, [("pkg/a.py", 1)])):
            with self.subTest(most), mock.patch.object(untested_verdict, "LINES_MOST", most):
                said = untested_verdict.changed(root, base, head)
                self.assertEqual((sorted((h["path"], h["new"]) for h in said["every"]), said["skipped"]["unsafe_path"]),
                                 (kept, 2 * (3 - most)))

    def test_each_why_the_schema_holds_is_a_code_of_why(self):
        held = self.schema["properties"]["outcomes"]["items"]["properties"]["why"]["enum"]
        self.assertEqual(set(held), set(untested_verdict.WHY))

    def test_a_path_the_outcomes_cannot_hold_is_skipped_as_unsafe(self):
        deep = "pkg/" + "dd/" * 97      # 295 characters of folders: a path of 300 is held, one of 301 is not
        made, root, base, head = change({}, {deep + "ab.py": "x = 1\n", deep + "abc.py": "x = 1\n"})
        self.addCleanup(made.cleanup)
        said = untested_verdict.changed(root, base, head)
        self.assertEqual([h["path"] for h in said["every"]], [deep + "ab.py"])
        self.assertEqual(said["skipped"]["unsafe_path"], 1)
        for path in ("pkg/a.py\n", "pkg/\u00e9.py", "pkg/\u0661.py"):
            self.assertIsNone(untested_verdict.SAFE.fullmatch(path), path)

    def test_each_why_is_written_as_a_code_with_the_fallbacks_it_tried(self):
        for outcome, why, code in (
                ("killed", "", "none"), ("UNCHECKED", "over budget", "over_budget"),
                ("UNCHECKED", "UNPARSABLE: the edit does not parse: SyntaxError", "unparsable"),
                ("UNCHECKED", "UNIMPORTABLE: the edited module does not import", "unimportable"),
                ("UNCHECKED", "CRASHED: a test module would not import", "crashed"),
                ("ERROR", "the run took longer than 600 s; run it again", "timed_out"),
                ("ERROR", "the run failed with OSError", "run_failed"),
                ("ERROR", "the code it mutates has changed", "stale"),
                ("FLAKY", "tests.test_x passed when run again on the mutant", "flaky"),
                ("SURVIVED", "5 of 6 mutants of its added lines ran", "mutants_ran"),
                ("UNCHECKED", "no test reaches it", "no_test_reaches"),
                ("UNCHECKED", "git archive writes it other than as its blob", "unexported"),
                ("UNCHECKED", "the tests that name it pass, not all that reach it", "narrowed")):
            with self.subTest(why):
                hunk = {"path": "pkg/a.py", "old": 1, "old_n": 1, "new": 1, "new_n": 1, "outcome": outcome, "why": why,
                        "by": "revert"}
                self.assertEqual(untested.coded(hunk)["why"], code)
        entry = untested.coded({"path": "pkg/a.py", "old": 1, "old_n": 1, "new": 1, "new_n": 1, "outcome": "SURVIVED",
                                "why": "5 of 6 mutants of its added lines ran", "by": "mutants", "tried": ["file", "mutants"]})
        self.assertEqual((entry["tried"], entry["ran"], entry["mutants"]), (["file", "mutants"], 5, 6))


class Job(unittest.TestCase):
    def test_on_a_merge_group_it_does_not_run_and_it_is_green_whatever_fails(self):
        for environ, said in (({"EVENT": "merge_group", "BASE_SHA": "a", "HEAD_SHA": "b"}, "does not run"),
                              ({"EVENT": "pull_request"}, "could not run")):
            out = io.StringIO()
            with mock.patch.dict(os.environ), contextlib.redirect_stdout(out):
                self.assertEqual(untested.main(environ, argv=["verdict"]), 0)
            self.assertIn(said, out.getvalue())

    def test_a_base_or_head_other_than_a_full_commit_id_is_refused_before_any_fetch(self):
        def git(*args):
            raise AssertionError("fetched")
        for base, head in (("a" * 40, "--upload-pack=x"), ("A" * 40, "b" * 40), ("a" * 39, "b" * 40), ("a" * 40, "b" * 41)):
            for mode in untested.MODES:
                with mock.patch.dict(os.environ), mock.patch.object(untested, "git", git), \
                        contextlib.redirect_stdout(io.StringIO()) as said:
                    self.assertEqual(untested.main({"EVENT": "pull_request", "BASE_SHA": base, "HEAD_SHA": head}, argv=[mode]), 0)
                self.assertIn("ValueError: BASE_SHA and HEAD_SHA must be full commit ids", said.getvalue())

    def test_the_heads_tests_are_given_no_file_the_runner_reads_back(self):
        given = {name: "/nowhere/" + name for name in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_PATH",
                                                       "GITHUB_STATE")}
        seen = {}

        def check(*args, **kwargs):
            seen.update(os.environ)
            return {"hunks": [], "problems": [], "skipped": {}, "trailers": 0}
        with mock.patch.dict(os.environ, given), mock.patch.object(untested, "check", check), \
                mock.patch.object(untested, "git", lambda *args: ""), contextlib.redirect_stdout(io.StringIO()), \
                tempfile.TemporaryDirectory() as made:
            self.assertEqual(untested.main(dict(given, EVENT="pull_request", BASE_SHA="a" * 40, HEAD_SHA="b" * 40),
                                           pathlib.Path(made), argv=["tests"]), 0)
        self.assertTrue(seen)
        self.assertEqual(set(given) & set(seen), set())

    def test_each_half_reads_its_arguments_then_the_event_and_only_the_verdict_writes_a_summary(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(untested.main({"EVENT": "merge_group"}, argv=["tests"]), 0)
            self.assertEqual(untested.main({"EVENT": "merge_group"}, argv=["verdict"]), 0)
            self.assertEqual(untested.main({"EVENT": "pull_request"}, argv=["tests", "/nowhere"]), 2)
            self.assertEqual(untested.main({"EVENT": "pull_request"}, argv=["verdict", "/nowhere"]), 2)
            self.assertEqual(untested.main({"EVENT": "pull_request"}, argv=["judge"]), 2)
            self.assertEqual(untested.main({"EVENT": "merge_group"}), 2)       # bare, it is refused before the event
        self.assertEqual(out.getvalue().count("does not run"), 2)
        with tempfile.TemporaryDirectory() as made:
            root, summary = pathlib.Path(made) / "base", pathlib.Path(made) / "summary.md"
            root.mkdir()
            given = {"EVENT": "pull_request", "BASE_SHA": "a" * 40, "HEAD_SHA": "b" * 40, "GITHUB_STEP_SUMMARY": str(summary)}
            found, read = {"hunks": [], "problems": [], "skipped": {}, "trailers": 0}, []
            with mock.patch.dict(os.environ), mock.patch.object(untested, "git", lambda *args: ""), \
                    mock.patch.object(untested, "verdict", lambda *args: read.append(args[3]) or dict(found, unread=[])), \
                    contextlib.redirect_stdout(io.StringIO()) as said:
                for _ in range(2):      # the second run writes into the folder the first one made
                    with mock.patch.object(untested, "check", lambda *args: found):
                        self.assertEqual(untested.main(given, root, argv=["tests"]), 0)
                self.assertEqual(said.getvalue().count("the outcomes of 0 hunks are written"), 2)
                self.assertFalse(summary.exists())
                self.assertTrue((root / untested.OUTCOMES / untested.OUTCOMES_FILE).is_file())
                self.assertNotIn("untested/1", said.getvalue())
                with mock.patch.object(untested, "check", None):
                    self.assertEqual(untested.main(given, root, argv=["tests"]), 0)     # fails: the first run's go
                self.assertEqual(os.listdir(root / untested.OUTCOMES), [])
                self.assertIn("could not run", said.getvalue())
                self.assertNotIn("untested/1", said.getvalue())     # the verdict's job alone gives the last line
                with mock.patch.object(untested, "check", lambda *args: found):
                    self.assertEqual(untested.main(given, root, argv=["tests"]), 0)
                self.assertTrue((root / untested.OUTCOMES / untested.OUTCOMES_FILE).is_file())

                def fetch(*args):
                    raise subprocess.CalledProcessError(128, "git")
                with mock.patch.object(untested, "git", fetch):
                    self.assertEqual(untested.main(given, root, argv=["tests"]), 0)     # a failed fetch leaves none
                self.assertEqual(os.listdir(root / untested.OUTCOMES), [])
                with mock.patch.object(untested, "check", None):     # the verdict runs none of the head's tests
                    self.assertEqual(untested.main(given, root, argv=["verdict"]), 0)
                self.assertTrue(summary.exists())
                self.assertIn("## untested (advisory)", summary.read_text())
                self.assertEqual(read, [root / untested.OUTCOMES])

    def test_the_tests_mode_writes_through_no_link_and_refuses_a_linked_folder_before_any_test_runs(self):
        with tempfile.TemporaryDirectory() as made:
            root, elsewhere = pathlib.Path(made) / "base", pathlib.Path(made) / "elsewhere"
            (root / untested.OUTCOMES).mkdir(parents=True)
            elsewhere.mkdir()
            (elsewhere / "kept").write_text("kept\n")
            given = {"EVENT": "pull_request", "BASE_SHA": "a" * 40, "HEAD_SHA": "b" * 40}

            def check(*args):       # the head's tests leave a link where the outcomes go, and where they are written first
                for name in (untested.OUTCOMES_FILE, untested.PART):
                    (root / untested.OUTCOMES / name).symlink_to(elsewhere / "kept")
                return {"hunks": [], "problems": [], "skipped": {}, "trailers": 0}
            with mock.patch.dict(os.environ), mock.patch.object(untested, "git", lambda *args: ""), \
                    contextlib.redirect_stdout(io.StringIO()) as said:
                with mock.patch.object(untested, "check", check):
                    self.assertEqual(untested.main(given, root, argv=["tests"]), 0)
                written = root / untested.OUTCOMES / untested.OUTCOMES_FILE
                self.assertFalse(written.is_symlink())
                self.assertEqual(untested.json.loads(written.read_text())["outcomes"], [])
                self.assertEqual((elsewhere / "kept").read_text(), "kept\n")
                written.unlink()
                (root / untested.OUTCOMES).rmdir()
                (root / untested.OUTCOMES).symlink_to(elsewhere)
                with mock.patch.object(untested, "check", None):
                    self.assertEqual(untested.main(given, root, argv=["tests"]), 0)     # check is None: no test runs
                self.assertRegex(said.getvalue(), r"untested could not run: (OSError|NotADirectoryError): .*'untested-outcomes'")
                self.assertEqual(os.listdir(elsewhere), ["kept"])

    def test_the_outcomes_are_written_into_no_file_made_between_their_clearing_and_their_open(self):
        with tempfile.TemporaryDirectory() as made:
            kept = pathlib.Path(made) / "kept"
            kept.write_text("kept\n")
            at = untested.outcomes_folder(pathlib.Path(made))
            self.addCleanup(os.close, at)
            unlink = os.unlink

            def raced(name, dir_fd=None):       # the head's tests link a file there as soon as it is cleared
                with contextlib.suppress(FileNotFoundError):
                    unlink(name, dir_fd=dir_fd)
                os.link(kept, name, dst_dir_fd=dir_fd)
            with mock.patch.object(untested.os, "unlink", raced), self.assertRaises(FileExistsError):
                untested.written({"hunks": [], "seconds": 0}, "a" * 40, "b" * 40, at)
            self.assertEqual(kept.read_text(), "kept\n")

    def test_the_outcomes_folder_is_closed_when_it_cannot_be_cleared(self):
        opened, closed, open_, close = [], [], os.open, os.close

        def unlink(*args, **named):
            raise PermissionError("held")
        with tempfile.TemporaryDirectory() as made, mock.patch.object(untested.os, "unlink", unlink), \
                mock.patch.object(untested.os, "open", lambda *args, **named: opened.append(open_(*args, **named)) or opened[-1]), \
                mock.patch.object(untested.os, "close", lambda fd: closed.append(fd) or close(fd)):
            self.assertRaises(PermissionError, untested.outcomes_folder, pathlib.Path(made))
        self.assertEqual((len(opened), sorted(closed)), (2, sorted(opened)))

    def test_a_survivor_is_warned_of_on_its_lines_and_told_its_trailer(self):
        found = {"hunks": [{"path": "pkg/a.py", "new": 4, "new_n": 2, "removes": False, "outcome": "SURVIVED", "why": "",
                            "by": "revert", "covered": False},
                           {"path": "pkg/a.py", "new": 9, "new_n": 1, "removes": False, "outcome": "killed", "why": "",
                            "by": "revert", "covered": False}],
                 "problems": [], "skipped": {}, "trailers": 0}
        log, summary = untested_verdict.report(found)
        self.assertIn("::warning file=pkg/a.py,line=4,endLine=5::", "\n".join(log))
        self.assertIn("Behaviour-preserving: pkg/a.py:4-5", "\n".join(log))
        self.assertTrue(log[-1].startswith("untested/1 {"))
        self.assertIn('"survived": 1', log[-1])
        self.assertIn("| SURVIVED | `pkg/a.py:4-5` |", summary)
        self.assertNotIn("9-9", summary)

    def test_the_job_runs_the_bases_tool_on_both_events_and_no_job_needs_it(self):
        text = (WORKFLOWS / "untested.yml").read_text()
        base = "          ref: ${{ github.event.pull_request.base.sha || github.event.merge_group.base_sha }}\n"
        self.assertIn(base + "      - run: python3 -m tools.untested tests\n", text)     # each job checks out the base
        self.assertIn(base + "      - uses: actions/download-artifact", text)
        self.assertEqual(re.findall(r"(?m)^ *needs:.*$", re.sub(r"(?m)^#.*\n", "", text)), ["    needs: head-tests"])
        self.assertNotIn("untested", (WORKFLOWS / "verify.yml").read_text())

    def test_it_reads_no_pull_request_and_runs_on_the_merge_group_alone(self):  # issue 2277: runners for the sprint
        text = (WORKFLOWS / "untested.yml").read_text()
        self.assertIn("on:\n  merge_group:\npermissions:", text)
        self.assertNotIn("pull_request:", re.sub(r"(?m)^#.*\n", "", text))
        self.assertTrue(check_workflows.untested_problems(text.replace("on:\n", "on:\n  pull_request:\n")))

    def test_the_verdicts_job_runs_none_of_the_heads_code(self):  # issue 2278: record 2392's Limits waited on this
        self.assertEqual(check_workflows.untested_problems((WORKFLOWS / "untested.yml").read_text()), [])
        self.assertTrue(untested_verdict.ARTIFACT.fullmatch("untested-outcomes-tests"))
        self.assertFalse(untested.OUTCOMES.isidentifier())      # no import reads the downloaded folder from sys.path
        self.assertIn("path: %s/untested-outcomes-tests\n" % untested.OUTCOMES, check_workflows.UNTESTED_FILE)
        self.assertIn("path: %s/%s\n" % (untested.OUTCOMES, untested.OUTCOMES_FILE), check_workflows.UNTESTED_FILE)


if __name__ == "__main__":
    unittest.main()
