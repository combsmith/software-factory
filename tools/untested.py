"""A changed line of Python that no test notices: the advisory check of issue 589.

"A changed line of Python that no test notices fails verify, unless the change says it keeps behaviour" (issue 589). The
`untested` job runs this from a checkout of the base, never the head, as `commits` runs the base's tool: a change cannot
set the rules it is read by (decision 0023). It fetches the head, exports it, and reads each hunk of
`git diff -U0 <merge base> <head>` in a `*.py` outside LEFT_OUT, but the mutants' data: DATA, and a file of
tools/mutants_of/ that is data. A hunk whose module reads the same to Python with the hunk reverted, its docstrings and
its annotations aside, changes nothing and is never run.

Every other hunk is reverted, alone, and the head's tests run on that edit through tools/mutants.py's `attempt`,
which confirms a kill by two runs of the test that failed (ruling 1 of 2026-11-07). An edit
that does not parse is UNPARSABLE, one whose module will not import is UNIMPORTABLE, and one killed only by an
exception in CRASH is CRASHED: none is a kill. Each falls back to the revert of its file's every hunk together, and
then, for a hunk of more than LARGE added lines alone, to at most MOST mutants of those lines; a hunk no edit of which
runs is UNCHECKED, and says why. The tests run are those that import the changed module, or a
module that imports it; for a hunk in tools/, the classes that reach it (ruling 2), the slow ones last. Their pass is a
survivor (#2277); on a HUBS file's named tests, UNCHECKED.

A survivor, or a hunk UNCHECKED, is covered by a trailer of the head commit, `Behaviour-preserving: <path>:<start>-<end>`
in the head's lines, holding each line the hunk added, or for a hunk that only removes, the line after. A trailer that
names no changed line, or a path the change does not touch, or that cannot be read, is a problem of its own.

For its first month it is advisory (ruling 2): it reads a pull request and no merge group, it says what it found in the
job's log, its summary and a warning on each survivor's lines, and it exits 0 whatever it finds or misses. Its
last line, `untested/1` and its counts, makes the weekly list in issue 589. Given BASE_SHA, HEAD_SHA and EVENT, it
runs whole or as MODES' halves.
"""
from __future__ import annotations

import ast
import concurrent.futures
import contextlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

from tools import check_decisions, mutants, walk
from tools.jsonschema_lite import validate
from tools.reach_run import ANY, _cases
from tools.verify import SLOW

ROOT = pathlib.Path(__file__).resolve().parent.parent
SECONDS = 120          # for each git command
BUDGET = 20 * 60       # seconds from the start before no new run of the tests begins; one begun runs to its end
IMPORT_SECONDS = 60    # for the import of an edited module
LARGE = 40             # the lines a hunk adds, above which an edit of it that cannot run falls back to mutants of them
MOST = 6               # mutants of one hunk's added lines, at most, spread among them
# The exceptions that say an edit broke the code's shape, not its behaviour: a test that raises one of them has noticed
# that a name is gone, not that a rule is. AttributeError is not one, since tests assert on attributes.
CRASH = ("SyntaxError", "IndentationError", "ImportError", "ModuleNotFoundError", "NameError")
# Where a changed line is not read: the tests themselves (the issue's own rule), and the trees that hold no Python.
LEFT_OUT = ("tests/", "trials/", "examples/", "schemas/")
# The lists in tools/mutants.py that are its data, the mutants themselves; the runner below them is read.
# A file of tools/mutants_of/ holds the mutants of its targets, and its MUTANTS alone is data as well.
DATA = ("tools/mutants.py", ("ISSUE", "MUTANTS"))
DATA_FOLDER = ("tools/mutants_of/", ("MUTANTS",))
TRAILER = "Behaviour-preserving"
# A path this prints: a path a pull request named, so held to plain characters before it reaches a log or a summary.
SAFE = re.compile(r"[\w./-]{1,297}\.py", re.ASCII)     # held whole, and as long as the outcomes' schema lets a path be
SPAN = re.compile(r"^([\w./-]+\.py):([1-9][0-9]*)-([1-9][0-9]*)$")
HUNK = re.compile(r"^@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@")
# The kind of the failure unittest prints under its rule: an assertion that failed, or an exception the test raised.
KIND = re.compile(r"^={70}\n(FAIL|ERROR): ", re.M)
# The outcomes of an edit that no test was shown to notice, and that do not finish its hunk.
UNRUN = ("UNPARSABLE", "UNIMPORTABLE", "CRASHED")
UNREACHED = "no test reaches it"
UNEXPORTED = "git archive writes it other than as its blob"
# Files whose reach outlasts the budget (records 2341 and 2353).
HUBS = ("tools/check_context.py", "tools/check_purity.py", "tools/check_trials.py", "tools/check_writes.py", "tools/mutants.py",
        "tools/untested.py", "tools/verify.py", "tools/walk.py")
NARROWED = "the tests that name it pass, not all that reach it"
NAME = "untested: %s:%d-%d%s"
SUMMARY = "untested/1"
# What the half that runs the head's tests hands the verdict: one file of codes, in a folder of its own in the base's
# checkout, both named here and opened through no link (issue 2278).
OUTCOMES = "untested-outcomes"
OUTCOMES_FILE = "outcomes.json"
PART = OUTCOMES_FILE + ".part"     # written first, then moved over OUTCOMES_FILE once closed
FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
ARTIFACT = re.compile(r"untested-outcomes-[a-z0-9-]{1,40}")
OUTCOMES_MOST = 2 * 1024 * 1024
KEY = ("path", "old", "old_n", "new", "new_n")
LINES_MOST = 10_000_000     # as the outcomes' schema
# Each code an outcome's `why` comes back as, and what the verdict prints for it; no text of the head's reaches it.
WHY = {"none": "", "over_budget": "over budget", "unparsable": "the edit does not parse",
       "unimportable": "the edited module does not import", "crashed": "a test noticed it only by a crash",
       "timed_out": "a run took longer than its limit", "run_failed": "the run of its edit failed and no one test was shown to fail",
       "flaky": "a test failed on it and the failure was not confirmed", "stale": "the code it mutates has changed",
       "mutants_ran": "%d of %d mutants of its added lines ran", "no_test_reaches": UNREACHED,
       "unexported": UNEXPORTED, "narrowed": NARROWED}
# The start of each `why` the run gives, as its code; an UNCHECKED one says first which edit could not run.
STARTS = (("unparsable", ("UNPARSABLE:", "the edit does not parse")),
          ("unimportable", ("UNIMPORTABLE:", "the edited module does not import")),
          ("crashed", ("CRASHED:", "the one test that noticed it raised", "a test module would not import")),
          ("timed_out", ("the run took longer than",)), ("stale", ("the code it mutates has changed",)),
          ("narrowed", (NARROWED,)),
          ("no_test_reaches", (UNREACHED,)), ("unexported", (UNEXPORTED,)))
RAN = re.compile(r"([0-9]+) of ([0-9]+) mutants of its added lines ran")
NOT_BACK = "its outcome did not come back"


class OverBudget(Exception):
    """The budget ran out before this run of the tests began."""


class Unreached(Exception):
    """No test reaches the edit."""


class Unimportable(Exception):
    """The edited module will not import."""


def git(root: pathlib.Path, *args: str) -> str:
    """What git prints for `args` in `root`; raises ValueError where it fails or takes too long."""
    try:
        done = subprocess.run(["git", *args], cwd=str(root), capture_output=True, timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ValueError("git %s could not run: %s" % (args[0], err)) from None
    if done.returncode:
        raise ValueError("git %s failed: %s" % (args[0], done.stderr.decode(errors="replace").strip()[:200]))
    return done.stdout.decode(errors="surrogateescape")     # a carriage return stays; a bad byte fails SAFE or SPAN


def export(root: pathlib.Path, head: str, to: pathlib.Path) -> None:
    """Write the tree of `head` to `to`, a directory that exists, as git archive gives it, with no .git."""
    try:
        archive = subprocess.Popen(["git", "archive", "--format=tar", head], cwd=str(root), stdout=subprocess.PIPE)
        untar = subprocess.run(["tar", "-x", "-C", str(to)], stdin=archive.stdout, capture_output=True, timeout=SECONDS)
        archive.stdout.close()
        status = archive.wait(timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ValueError("the head could not be exported: %s" % err) from None
    if status or untar.returncode:
        raise ValueError("the head could not be exported: git archive %s, tar %s" % (status, untar.returncode))


def exported(path: pathlib.Path, text: str) -> bool:
    """Whether git archive wrote `path` as the blob `text` was read from: a plain file, not a link, of its bytes."""
    return not path.is_symlink() and path.is_file() and path.read_bytes() == text.encode()


def blob(root: pathlib.Path, head: str, rel: str):
    """The bytes git holds for `rel` at `head`, read with no file of the head written; None where it holds no file.
    A blob git names and cannot give is an error, never a file the change deletes."""
    meta, _, path = git(root, "--literal-pathspecs", "ls-tree", "-z", head, "--", rel).split("\0")[0].partition("\t")
    fields = meta.split()       # <mode> <type> <sha>, of `rel` alone; a folder, a submodule or a link holds no file
    if path != rel or len(fields) != 3 or fields[0] not in ("100644", "100755"):
        return None
    try:
        done = subprocess.run(["git", "cat-file", "blob", fields[2]], cwd=str(root), capture_output=True,
                              timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ValueError("git cat-file could not run: %s" % err) from None
    if done.returncode != 0:
        raise ValueError("git cat-file could not read %s: %d" % (rel, done.returncode))
    return done.stdout


def module_of(rel: str) -> str:
    """The dotted name `rel`, a path under the tree, is imported by."""
    name = rel[:-3].replace("/", ".")
    return name[:-len(".__init__")] if name.endswith(".__init__") else name


def package_of(rel: str) -> str:
    """The dotted package a relative import in `rel` starts from: its folder, which for an __init__.py is its own."""
    return rel.rsplit("/", 1)[0].replace("/", ".") if "/" in rel else ""


def hunks(diff: str, rel: str) -> list:
    """Each hunk of `diff`, `git diff -U0` of the one file `rel`, as a dict: its path, the start and count of its lines
    on each side, the base's first, and whether it only removes."""
    found = []
    for line in diff.split("\n"):
        head = HUNK.match(line)
        if head:
            old, old_n, new, new_n = (int(head.group(i)) if head.group(i) is not None else 1 for i in range(1, 5))
            found.append({"path": rel, "old": old, "old_n": old_n, "new": new, "new_n": new_n, "removes": new_n == 0})
    return found


def source_lines(text: str) -> list:
    """The lines of `text` as git and Python number them, each with its ending: ended by a newline alone, never by
    the other breaks str.splitlines knows, as a form feed or U+2028 in a string."""
    return [line for line in re.split(r"(?<=\n)", text) if line]


def revert(head_lines: list, base_lines: list, hunk: dict) -> list:
    """The head's lines with `hunk` put back as the base had it. A hunk that adds no line stands after its line."""
    old = base_lines[hunk["old"] - 1:hunk["old"] - 1 + hunk["old_n"]] if hunk["old_n"] else []
    at = hunk["new"] - 1 if hunk["new_n"] else hunk["new"]
    return head_lines[:at] + old + head_lines[at + hunk["new_n"]:]


def shape(text: str) -> str:
    """What Python sees of `text`: its tree, without docstrings, and without annotations where the module puts off
    their evaluation, as every module here does. Raises SyntaxError where it does not parse."""
    tree = walk.parse(text)
    later = any(isinstance(node, ast.ImportFrom) and node.module == "__future__"
                and any(alias.name == "annotations" for alias in node.names) for node in tree.body)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
        if later and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            node.returns = None
        if later and isinstance(node, ast.arg):
            node.annotation = None
        if later and isinstance(node, ast.AnnAssign):
            node.annotation = ast.Constant(value=None)
    try:
        return ast.dump(tree)
    except RecursionError:      # ast.dump spends frames of its own on each level (issue 1537)
        raise walk.TooDeep("its tree nests too deep for ast.dump to write") from None


def holds_data(rel: str) -> tuple:
    """The names of the lists that are data in `rel`: DATA's in tools/mutants.py, DATA_FOLDER's in a file of
    tools/mutants_of/ that holds a target's mutants, and none in any other file, its common.py and __init__.py too, or
    one in a folder below it or not named as a module, which tools/mutants.py never loads."""
    plain = rel[len(DATA_FOLDER[0]):] not in ("common.py", "__init__.py") and re.fullmatch(
        r"[a-z_][a-z0-9_]*\.py", rel[len(DATA_FOLDER[0]):]) is not None
    return DATA[1] if rel == DATA[0] else DATA_FOLDER[1] if rel.startswith(DATA_FOLDER[0]) and plain else ()


def data_files(tree: pathlib.Path) -> tuple:
    """(what the head's common.py binds, None where it is not data; whether a file outside tests/ imports the folder,
    or cannot be read to tell), of `tree`, the head, read once a check."""
    try:
        common = check_decisions.data(check_decisions._bytes(tree / DATA_FOLDER[0] / "common.py"))
    except check_decisions.NotData:
        common = None
    for path in walk.files(tree):
        name = path.relative_to(tree).as_posix()
        if path.suffix != ".py" or name.startswith(("tests/", DATA_FOLDER[0])):
            continue
        if path.is_symlink():       # read through no link, as check_decisions reads one
            return common, True
        try:
            found = imported(walk.parse(path.read_text()), package_of(name))
        except (SyntaxError, ValueError, OSError):
            return common, True
        if any("mutants_of" in named.split(".") for named in found):
            return common, True
    return common, False


def data_file(tree: pathlib.Path, rel: str, common, imported: bool) -> bool:
    """Whether `rel` is a file of tools/mutants_of/ that the base's check_decisions reads, and as data, in `tree`, the
    head; never while `imported`, since code then reads the folder."""
    if imported or not rel.startswith(DATA_FOLDER[0]) or not check_decisions.AREA.fullmatch(rel[len(DATA_FOLDER[0]):]):
        return False
    if rel == DATA_FOLDER[0] + "common.py":
        return common is not None
    try:
        if rel == DATA_FOLDER[0] + "__init__.py":
            return not check_decisions.data(check_decisions._bytes(tree / rel))
        if common is None:
            return False
        check_decisions.data(check_decisions._bytes(tree / rel), common)
    except check_decisions.NotData:
        return False
    return True


def named_tests(tree: pathlib.Path, rel: str, common, imported: bool) -> tuple:
    """The tests that name `rel` in `tree`, the head: those its mutant lists give, and each test method of a case
    in a module that imports its module and reaches it; none where a list or a test cannot be read."""
    if imported or common is None:
        return ()
    found, module = set(), module_of(rel)
    for path in walk.files(tree, DATA_FOLDER[0].rstrip("/")):
        name = path.relative_to(tree).as_posix()
        if not holds_data(name):
            continue
        try:
            bound = check_decisions.data(check_decisions._bytes(path), common)
        except check_decisions.NotData:
            return ()
        found.update(test for mutant in bound.get("MUTANTS", ()) if isinstance(mutant, tuple) and len(mutant) > 4
                     and mutant[1] == rel and isinstance(mutant[4], tuple) for test in mutant[4] if isinstance(test, str))
    parsed = {}
    for path in walk.files(tree, "tests"):
        if path.suffix == ".py" and path.name.startswith("test"):
            try:
                parsed[path.relative_to(tree).as_posix()] = walk.parse(path.read_text())
            except (SyntaxError, ValueError, OSError):
                return ()
    cases = _cases(parsed)[0]
    for name, test in parsed.items():
        names = {bound for bound, named in imports(test, package_of(name)).items()
                 if not bound.startswith("from ") and module in _prefixes(named)}
        helpers, grown = set(), bool(names)    # as first_tests: a helper that reaches the module carries it
        while grown:
            more = {node.name for node in test.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))
                    and node.name not in helpers and _reaches(node, names | helpers, {module})}
            grown, helpers = bool(more), helpers | more
        found.update("%s.%s.%s" % (module_of(name), node.name, method.name) for node in test.body
                     if names and (name, getattr(node, "name", None)) in cases for method in node.body
                     if isinstance(method, (ast.AsyncFunctionDef, ast.FunctionDef)) and method.name.startswith("test")
                     and _reaches(method, names | helpers, {module}))
    return tuple(sorted(found))


def data_lines(text: str, names: tuple = DATA[1]) -> set:
    """The lines of a mutants' file's `text` that are its data: each line of an entry of a list or a tuple within an
    assignment to a name DATA names, where the entry is a literal, as `_literal` reads one, and each blank or comment
    line of the assignment; but no line on which any other part of it starts or ends, so that code there, a
    comprehension's clause or a condition, beside an entry or not, is never data."""
    try:
        tree = walk.parse(text)
    except SyntaxError:
        return set()
    lines, found, code = source_lines(text), set(), set()
    bound = {}
    for node in tree.body:
        listed = isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in names
                                                      for target in node.targets)
        _unsettle(bound, node)
        if not listed:
            _bind(bound, node)
            continue
        found.update(at for at in range(node.lineno, node.end_lineno + 1)
                     if not lines[at - 1].strip() or lines[at - 1].strip().startswith("#"))
        todo = [node.value]
        while todo:
            inner = todo.pop()
            if hasattr(inner, "lineno"):
                code.update((inner.lineno, inner.end_lineno))
            for child in ast.iter_child_nodes(inner):
                if isinstance(inner, (ast.List, ast.Tuple)) and child in inner.elts and _literal(child, bound):
                    found.update(range(child.lineno, child.end_lineno + 1))
                else:
                    todo.append(child)
        _bind(bound, node)
    return found - code


def _bind(bound: dict, node) -> None:
    """Read into `bound` what the statement `node`, at the module's top, binds each name to, as the module runs in
    order: "helper" for a function it defines, "text" for a text it gives, "value" for a value `_literal` takes, and
    "code" for anything else any statement binds, an import's name wherever it stands among them, and for a name bound a
    second time, which may then be anything. A name no statement binds before the list is in none, and is code."""
    named = []
    if isinstance(node, ast.FunctionDef):
        # A decorator may make the name anything; a helper that says it gives a text is taken at its word.
        gives = isinstance(node.returns, ast.Name) and node.returns.id == "str"
        named = [(node.name, "code" if node.decorator_list else "text helper" if gives else "helper")]
    elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            # A, B = x, y binds each name to its own value; any other unpacking may bind anything.
            pairs = [(target, node.value)] if isinstance(target, ast.Name) else (
                list(zip(target.elts, node.value.elts)) if isinstance(target, ast.Tuple)
                and isinstance(node.value, ast.Tuple) and len(target.elts) == len(node.value.elts)
                and not any(isinstance(e, ast.Starred) for e in target.elts + node.value.elts) else [])
            for name, value in pairs:
                if not isinstance(name, ast.Name):
                    named += [(inner.id, "code") for inner in ast.walk(name) if isinstance(inner, ast.Name)]
                elif isinstance(value, ast.Constant) and isinstance(value.value, str):
                    named.append((name.id, "text"))
                else:
                    named.append((name.id, "value" if _literal(value, bound) else "code"))
            if not pairs:
                named += [(inner.id, "code") for inner in ast.walk(target) if isinstance(inner, ast.Name)]
    else:
        for inner in ast.walk(node):
            if isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Store):
                named.append((inner.id, "code"))
            elif isinstance(inner, (ast.Import, ast.ImportFrom)):
                named += [(alias.asname or alias.name.split(".")[0], "code") for alias in inner.names]
            elif isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                named.append((inner.name, "code"))
    for name, kind in named:
        bound[name] = "code" if name in bound else kind


REFLECTS = ("globals", "locals", "vars", "exec", "eval", "setattr", "delattr")
TEXT_METHODS = ("replace", "format", "join", "split", "strip", "startswith", "endswith", "upper", "lower", "index",
                "count", "find", "splitlines", "partition")


def _unsettle(bound: dict, node) -> None:
    """Make code in `bound` each name the statement `node` may bind or change other than as an assignment's target: by
    a walrus anywhere in it, a `global` or `nonlocal` in a function it defines, or a method called on it, at the top or
    in a function where it is not the function's own; a text alone, which no method changes, is left as it is. A call
    of `globals`, `exec` or the like may bind any name, so after one every name is code."""
    for inner in ast.walk(node):
        if isinstance(inner, ast.NamedExpr):
            bound[inner.target.id] = "code"
        elif isinstance(inner, (ast.Global, ast.Nonlocal)):
            bound.update((name, "code") for name in inner.names)
        elif isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id in REFLECTS:
            bound["*"] = "code"
    own = set()
    for inner in ast.walk(node):
        if isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            own.update(arg.arg for arg in ast.walk(inner.args) if isinstance(arg, ast.arg))
            own.update(name.id for name in ast.walk(inner) if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store))
    for inner in ast.walk(node):
        changed = None
        if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute) and isinstance(inner.func.value, ast.Name):
            # A method on a text changes nothing; on a name not bound yet, only one no text has may change what it
            # will be, as a helper defined before its list fills it when called.
            name = inner.func.value.id
            if bound.get(name) != "text" and not (name not in bound and inner.func.attr in TEXT_METHODS):
                changed = name
        elif (isinstance(inner, (ast.Subscript, ast.Attribute)) and isinstance(inner.ctx, (ast.Store, ast.Del))
              and isinstance(inner.value, ast.Name)):
            changed = inner.value.id        # X[0] = ..., del X[0], X.y = ..., in a function or at the top
        elif isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Del):
            changed = inner.id              # del X: it may then be a builtin
        if changed is not None and changed not in own:
            bound[changed] = "code"


def _literal(node, bound: dict) -> bool:
    """Whether `node` is made of constants, names, attributes and items alone, in tuples, lists, sums, products, and
    calls given no keyword of a helper the module defines, or of `replace` on a text, each maybe unpacked: a mutant's
    entry, as its helpers build one, and nothing that decides. A builtin's call or another module's, and anything read
    from a name an import binds, as `os.environ` or `sys.platform`, may read the world, so it is code (decision
    0166). `bound` is what `_bind` has read of the module before the list."""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.Name):
        return bound.get("*") != "code" and bound.get(node.id) in ("text", "value", "helper", "text helper")
    if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
        return False        # a function's __globals__, a class's __dict__: the module's every name, read
    if isinstance(node, (ast.Attribute, ast.Starred)):
        return _literal(node.value, bound)
    if isinstance(node, ast.Subscript):
        return _literal(node.value, bound) and _literal(node.slice, bound)
    if isinstance(node, (ast.Tuple, ast.List)):
        return all(_literal(item, bound) for item in node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mult)):
        return _literal(node.left, bound) and _literal(node.right, bound)
    if isinstance(node, ast.Call):
        func = node.func
        named = (isinstance(func, ast.Name) and bound.get("*") != "code"
                 and bound.get(func.id) in ("helper", "text helper")) or (
            isinstance(func, ast.Attribute) and func.attr == "replace" and _text(func.value, bound))
        return named and not node.keywords and all(_literal(arg, bound) for arg in node.args)
    return False


def _text(node, bound: dict) -> bool:
    """Whether `node` is a text: a constant one, a name the module gives one, or what a helper that says it gives a text,
    or a text's `replace`, gives; any other helper may give a path, whose `replace` renames a file."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.Name):
        return bound.get("*") != "code" and bound.get(node.id) == "text"
    if not (isinstance(node, ast.Call) and _literal(node, bound)):
        return False
    return (isinstance(node.func, ast.Name) and bound.get(node.func.id) == "text helper") or (
        isinstance(node.func, ast.Attribute) and node.func.attr == "replace")


def is_data(hunk: dict, head_lines: set, base_lines: set) -> bool:
    """Whether every line `hunk` adds is data at the head, and every line it removes was data at the base."""
    new = set(range(hunk["new"], hunk["new"] + hunk["new_n"]))
    old = set(range(hunk["old"], hunk["old"] + hunk["old_n"]))
    return bool(new | old) and new <= head_lines and old <= base_lines


def imports(tree: ast.AST, package: str) -> dict:
    """{the name or dotted chain it binds: the module it names} of each import in `tree`, a file of the dotted
    `package`. A name brought from a module may be a module itself, so both are given."""
    bound = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".") if package else []
                # Python refuses an import past the top package; sliced, it would bind a name in a package above.
                if node.level > len(parts):
                    continue
                parts = parts[:len(parts) - node.level + 1] if node.level > 1 else parts
                base = ".".join(parts + ([node.module] if node.module else []))
            for alias in node.names:
                bound[alias.asname or alias.name] = base + "." + alias.name
                bound.setdefault("from " + base, base)
    return bound


def imported(tree: ast.AST, package: str) -> set:
    """Every module an import in `tree` names, read one name of one import at a time: in `imports()`'s map, two imports
    that bind one name keep only the last (issue 2321)."""
    found = set()
    for node in ast.walk(tree):
        for alias in node.names if isinstance(node, (ast.Import, ast.ImportFrom)) else ():
            one = ast.Import([alias]) if isinstance(node, ast.Import) else ast.ImportFrom(node.module, [alias], node.level)
            found.update(imports(one, package).values())
    return found


def reached(root: pathlib.Path, rel: str) -> set:
    """The dotted names of `rel`'s module and of every module outside tests/ that imports it, at any remove."""
    importers = {}
    for path in walk.files(root):
        name = path.relative_to(root).as_posix()
        if path.suffix != ".py" or name.startswith(LEFT_OUT):
            continue
        try:
            tree = walk.parse(path.read_text())
        except (SyntaxError, ValueError, OSError):
            continue
        for named in imported(tree, package_of(name)):
            for prefix in _prefixes(named):
                importers.setdefault(prefix, set()).add(module_of(name))
    found, todo = set(), [module_of(rel)]
    while todo:
        name = todo.pop()
        if name not in found:
            found.add(name)
            todo.extend(importers.get(name, ()))
    return found


def _prefixes(dotted: str) -> list:
    parts = dotted.split(".")
    return [".".join(parts[:end]) for end in range(len(parts), 0, -1)]


def _chain(node) -> str:
    """The dotted text of a name or an attribute of one, as `tools.untested.main`; "" for anything else."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id] + parts[::-1]) if isinstance(node, ast.Name) else ""


def _reaches(node: ast.AST, names: set, modules: set, apart: set = frozenset()) -> bool:
    """Whether `node` uses a name in `names`, a dotted chain into `modules`, or a string naming one of `modules`,
    outside a name or chain that `apart` holds or one of its attributes."""
    todo = [node]
    while todo:
        inner = todo.pop()
        if apart and any((_chain(inner) + ".").startswith(cut + ".") for cut in apart if _chain(inner)):
            continue
        todo.extend(ast.iter_child_nodes(inner))
        if isinstance(inner, ast.Name) and inner.id in names:
            return True
        chain = _chain(inner) if isinstance(inner, ast.Attribute) else ""
        if chain and any(chain == m or chain.startswith(m + ".") for m in modules):
            return True
        if isinstance(inner, ast.Constant) and isinstance(inner.value, str) and inner.value in modules:
            return True
        if isinstance(inner, (ast.Import, ast.ImportFrom)) and any(
                any(p in modules for p in _prefixes(m)) for m in imported(inner, "")):
            return True
    return False


def first_tests(root: pathlib.Path, rel: str) -> tuple:
    """The tests to run first on an edit of `rel`: each test module that imports its module or one that imports it, or,
    for a file in tools/ or a module holding a class WHOLE_TOO_LONG names, each class of it that reaches one, and each
    method of such a class that does. The slow modules that reach it come last, whole."""
    modules = reached(root, rel)
    parsed = {}
    for path in walk.files(root, "tests"):
        if path.suffix == ".py":
            try:
                parsed[path.relative_to(root).as_posix()] = walk.parse(path.read_text())
            except (SyntaxError, ValueError, OSError):
                continue
    cases, bases = _cases(parsed)
    reaching, known, imported_names = set(), {}, {}
    for name, tree in parsed.items():
        names = {bound for bound, named in imports(tree, package_of(name)).items()
                 if not bound.startswith("from ") and any(p in modules for p in _prefixes(named))}
        if not names and not _reaches(tree, set(), modules):
            continue
        # A helper at the top that reaches the module carries it to whatever calls the helper or derives from it. So
        # does a class read as a case: it may be a helper only (issue 2217).
        helpers, grown = set(), True
        while grown:
            more = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))
                    and node.name not in helpers and _reaches(node, names | helpers, modules)}
            grown, helpers = bool(more), helpers | more
        known[name] = names | helpers
        imported_names[name] = names
        reaching |= {(name, node.name) for node in tree.body if isinstance(node, ast.ClassDef)
                     and _reaches(node, known[name], modules)}
    subclasses, todo = {}, list(reaching) + [ANY]    # a base that reaches the module carries it to its subclasses
    for key, found in bases.items():
        for base in found:
            subclasses.setdefault(base, []).append(key)
    while todo:
        for key in subclasses.get(todo.pop(), ()):
            if key not in reaching:
                reaching.add(key)
                todo.append(key)
    chosen, late = [], []
    for name, tree in parsed.items():
        dotted = module_of(name)
        if not pathlib.PurePosixPath(name).name.startswith("test"):
            continue
        classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
        held = [node for node in classes if (name, node.name) in cases and (name, node.name) in reaching]
        if name not in known and not held:
            continue
        if _slow(dotted):
            late.append(dotted)
            continue
        slow = {dotted + "." + node.name for node in classes} & set(mutants.WHOLE_TOO_LONG)
        if not rel.startswith("tools/") and not slow:
            chosen.append(dotted)
            continue
        for node in held:
            whole = dotted + "." + node.name
            if whole not in slow:
                chosen.append(whole)
                continue
            # A slow class that reaches the module only through a base runs whole: its own methods may not reach it. A
            # method reaches it through a helper at the top, a case too, not through the class or its bases.
            own, climb = {node.name}, [(name, node.name)]
            while climb:
                for base in bases.get(climb.pop(), ()):
                    if isinstance(base, tuple) and base[0] == name and base[1] not in own:
                        own.add(base[1])
                        climb.append(base)
            # Nor through an imported base, read by its name or through its module (#2244).
            apart = {_chain(base) for top in tree.body if isinstance(top, ast.ClassDef) and top.name in own
                     for base in top.bases} - {""}
            near, grown = set(imported_names.get(name, ())), True
            while grown:
                more = {top.name for top in tree.body if isinstance(top, (ast.FunctionDef, ast.ClassDef))
                        and top.name not in near | own and _reaches(top, near, modules, apart)}
                grown, near = bool(more), near | more
            chosen.extend([whole + "." + method.name for method in node.body
                           if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
                           and method.name.startswith("test") and _reaches(method, near, modules, apart)]
                          or [whole])
    return tuple(chosen + late)


def _slow(test: str) -> bool:
    """Whether `test` is a module SLOW names."""
    return test.rsplit(".", 1)[-1] in SLOW


def crashed(output: str) -> str:
    """The exception in CRASH the one failure in `output` is, where it is an ERROR of one; else "". Read from the whole
    of unittest's output, not from tools/mutants.py's `failures`, which cuts a long test's name before its exception."""
    kind = KIND.search(output)
    if kind is None or kind.group(1) != "ERROR":
        return ""
    lines = output[kind.end():].split("\n")
    past = lines.index("-" * 70) + 1 if "-" * 70 in lines else len(lines)
    error = next((line for line in lines[past:] if line and line[0] != " " and not line.startswith("Traceback")), "")
    name = error.split(":", 1)[0].strip().rsplit(".", 1)[-1]
    return name if name in CRASH else ""


def bounded(deadline: float):
    """A run of the tests as tools/mutants.py's `suite` makes it, which begins no run of the suite past `deadline`, a
    time.monotonic(), but the run of one test alone that confirms a kill; and no run of any kind lasts past one
    TIMEOUT after it, each cut to what is left, so that the job ends inside its step's limit with its counts written."""
    end = deadline + mutants.TIMEOUT

    def left(limit: float) -> float:
        rest = end - time.monotonic()
        if rest <= 0:
            raise OverBudget()
        return min(limit, rest)

    def run(cwd: pathlib.Path, timeout: float = mutants.TIMEOUT, first: tuple = (), only=None) -> tuple:
        def one(args: list) -> tuple:
            if time.monotonic() > deadline:
                raise OverBudget()
            return mutants._unittest(cwd, left(timeout), args)
        if only:
            return mutants._unittest(cwd, left(timeout), ["-q", "-f", *((only,) if isinstance(only, str) else only)])
        if not first:
            raise Unreached()
        # The slow modules last; a pass of both parts is a survivor (#2277).
        status, output = 0, ""
        for part in ([test for test in first if not _slow(test)], [test for test in first if _slow(test)]):
            if part:
                status, output = one(["-q", "-f", *part])
                if status != 0:
                    break
        return status, output
    return run


def importable(work: pathlib.Path, module: str) -> bool:
    """Whether `module` imports in `work`, in a Python of its own that writes no bytecode and reads no file where it
    stands but `work`."""
    try:
        done = subprocess.run([sys.executable, "-I", "-B", "-c",
                               "import importlib, sys; sys.path.insert(0, sys.argv[1]); importlib.import_module(sys.argv[2])",
                               str(work), module], cwd=str(work), capture_output=True, timeout=IMPORT_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def edit(name: str, rel: str, head_text: str, new_text: str, tests: tuple, root: pathlib.Path, run, trees,
         guard_import: bool, deadline: float = float("inf"), named: bool = False) -> tuple:
    """(outcome, why) of one edit of `rel`, `head_text` made `new_text`, through tools/mutants.py's `attempt`; with `named`,
    a pass is unchecked."""
    if not tests:
        return "UNCHECKED", UNREACHED
    try:
        walk.parse(new_text, rel)
    except (SyntaxError, ValueError) as err:
        return "UNPARSABLE", "the edit does not parse: %s" % type(err).__name__
    seen, checked = [], []

    def recording(work: pathlib.Path, **given) -> tuple:
        if guard_import and not checked:
            if time.monotonic() > deadline:     # an import that hangs takes IMPORT_SECONDS: none begins past the budget
                raise OverBudget()
            checked.append(True)
            if not importable(work, module_of(rel)):
                raise Unimportable()
        said = run(work, **given)
        seen.append((given, said))
        return said
    mutant = (name, rel, head_text, new_text, tests)
    try:
        outcome, why = mutants.attempt(mutant, root, recording, trees)
    except OverBudget:
        return "UNCHECKED", "over budget"
    except Unreached:
        return "UNCHECKED", UNREACHED
    except Unimportable:
        return "UNIMPORTABLE", "the edited module does not import"
    except Exception as err:    # a failed copy, read or run; never a kill
        return "ERROR", "the run failed with %s" % type(err).__name__
    if outcome == "killed":
        again = [said for given, said in seen if given.get("only") and said[0] == 1]
        crash = crashed(again[-1][1]) if again else ""
        if crash:
            return "CRASHED", "the one test that noticed it raised %s" % crash
    # A test module that no longer imports is an edit that took a name away, which the mutant run calls an ERROR.
    if outcome == "ERROR" and seen and mutants.UNIMPORTABLE in seen[-1][1][1]:
        return "CRASHED", "a test module would not import"
    if named and outcome == "SURVIVED":
        return "UNCHECKED", NARROWED
    return outcome, why


def candidates(text: str, hunk: dict) -> list:
    """Mutants of the lines `hunk` adds to `text`, the head's, each the whole text with one line changed: a condition
    negated, a comparison off by one, a statement dropped, a constant changed. A line that is only a string, a call
    that prints or logs, or a raise, is not mutated: its mutants are the commonest equivalent ones; nor is one Python
    would read as the head, as an annotation never evaluated. At most MOST, spread among the lines."""
    try:
        tree, head = walk.parse(text), shape(text)
    except SyntaxError:
        return []
    lines = source_lines(text)
    first, last = hunk["new"], hunk["new"] + hunk["new_n"] - 1
    starts = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.stmt) and first <= node.lineno <= last:
            starts.setdefault(node.lineno, node)
    found = []
    for at in sorted(starts):
        node, line = starts[at], lines[at - 1]
        if _quiet(node):
            continue
        made = _mutated(node, line)
        if made is not None and made != line:
            changed = lines[:at - 1] + [made] + lines[at:]
            try:
                same = shape("".join(changed)) == head
            except (SyntaxError, ValueError):
                continue
            if not same:    # a mutant Python reads as the head, of an annotation never evaluated, is no edit
                found.append((at, changed))
    if len(found) > MOST:
        found = [found[round(i * (len(found) - 1) / (MOST - 1))] for i in range(MOST)]
    return [(at, "".join(changed)) for at, changed in found]


def _quiet(node) -> bool:
    """Whether a mutant of the statement `node` would most often be an equivalent one."""
    if isinstance(node, (ast.Raise, ast.Pass, ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal)):
        return True
    if isinstance(node, ast.Expr):
        value = node.value
        if isinstance(value, ast.Constant):
            return True
        called = _chain(value.func) if isinstance(value, ast.Call) else ""
        return bool(called) and (called == "print" or "log" in called.lower() or "warn" in called.lower())
    return False


SWAP = {ast.Lt: ("<", "<="), ast.LtE: ("<=", "<"), ast.Gt: (">", ">="), ast.GtE: (">=", ">")}


def _mutated(node, line: str):
    """One mutant of `line`, where the statement `node` starts, or None where none of the four fits."""
    one_line = getattr(node, "end_lineno", None) == node.lineno
    test = getattr(node, "test", None)
    if isinstance(node, (ast.If, ast.While)) and test is not None and test.lineno == test.end_lineno == node.lineno:
        raw = line.encode()     # the offsets are of UTF-8 bytes
        return (raw[:test.col_offset] + b"not (" + raw[test.col_offset:test.end_col_offset] + b")"
                + raw[test.end_col_offset:]).decode()
    for inner in ast.walk(node):
        # The operator is found between the comparison's two sides, never where the line first shows one: in a string
        # it would be no comparison, and a test that reads the text would kill a mutant of nothing (Muse, #634).
        if (isinstance(inner, ast.Compare) and inner.lineno == inner.end_lineno == node.lineno
                and type(inner.ops[0]) in SWAP):
            raw = line.encode()
            start, end = inner.left.end_col_offset, inner.comparators[0].col_offset
            now, new = SWAP[type(inner.ops[0])]
            gap = raw[start:end].decode()
            return raw[:start].decode() + gap.replace(now, new, 1) + raw[end:].decode()
    for inner in ast.walk(node):
        if isinstance(inner, ast.Constant) and inner.lineno == node.lineno and inner.end_lineno == node.lineno:
            if isinstance(inner.value, bool) or (isinstance(inner.value, int) and not isinstance(inner.value, bool)):
                raw = line.encode()
                now = raw[inner.col_offset:inner.end_col_offset].decode()
                new = str(not inner.value) if isinstance(inner.value, bool) else str(inner.value + 1)
                if now == repr(inner.value):
                    return (raw[:inner.col_offset].decode() + new + raw[inner.end_col_offset:].decode())
    if one_line and isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Expr, ast.Return, ast.Assert,
                                      ast.Delete, ast.Continue, ast.Break)):
        return line[:len(line) - len(line.lstrip())] + "pass\n"
    return None


def trailers(root: pathlib.Path, head: str) -> list:
    """Each `Behaviour-preserving` trailer of the commit `head`, as git's own parser reads the message's last block."""
    said = git(root, "log", "-1", "--format=%(trailers:key=" + TRAILER + ",valueonly,unfold)", head)
    return [line.strip() for line in said.splitlines() if line.strip()]


def changed_lines(hunk: dict) -> set:
    """The head's lines `hunk` adds; for a hunk that only removes, the line after where it removed."""
    return set(range(hunk["new"], hunk["new"] + hunk["new_n"])) if hunk["new_n"] else {hunk["new"] + 1}


def read_trailers(said: list, every: list) -> tuple:
    """([(path, start, end)] of the trailers in `said` that can stand, [what is wrong with each that cannot]), against
    `every` hunk of the change."""
    spans, problems = [], []
    paths = {hunk["path"] for hunk in every}
    for value in said:
        found = SPAN.match(value)
        if found is None or int(found.group(2)) > int(found.group(3)):
            problems.append("a %s trailer is not <path>:<start>-<end>, its lines the head's" % TRAILER)
            continue
        path, start, end = found.group(1), int(found.group(2)), int(found.group(3))
        if path not in paths:
            problems.append("the %s trailer %s names a file this change leaves as it was" % (TRAILER, value))
            continue
        touched = set().union(*(changed_lines(hunk) for hunk in every if hunk["path"] == path))
        if not any(start <= line <= end for line in touched):      # never every line of a span a trailer names
            problems.append("the %s trailer %s names lines no hunk changed" % (TRAILER, value))
            continue
        spans.append((path, start, end))
    return spans, problems


def covered(hunk: dict, spans: list) -> bool:
    """Whether one of `spans` holds every line `hunk` changed."""
    lines = changed_lines(hunk)
    return any(path == hunk["path"] and start <= min(lines) and max(lines) <= end for path, start, end in spans)


def judge(tree: pathlib.Path, shared: list):
    """`changed`'s data_file_of over `tree`, an export of the head: a file of mutants the export writes otherwise is code.
    `shared` keeps `data_files(tree)` once read."""

    def data_file_of(rel: str, text: str) -> bool:
        if rel.startswith(DATA_FOLDER[0]) and not shared:
            shared.append(data_files(tree))
        return data_file(tree, rel, *(shared[0] if shared else (None, True))) and exported(tree / rel, text)
    return data_file_of


def changed(root: pathlib.Path, base: str, head: str, data_file_of=None) -> dict:
    """The change from the merge base of `base` and `head` to `head`, read by git and ast alone: {"every": each hunk
    to run, "read": each hunk, "skipped": counts, "texts": {path: (head, base)}}; a file
    `data_file_of` calls data is skipped."""
    since = git(root, "merge-base", base, head).strip()
    every, read, skipped = [], [], {"unsafe_path": 0, "deleted": 0, "same": 0, "data": 0, "data_file": 0,
                                    "unparsed_head": 0, "undecodable": 0}
    texts = {}
    for rel in git(root, "diff", "--name-only", "-z", "--no-renames", since, head, "--", "*.py").split("\0"):
        if not rel or rel.startswith(LEFT_OUT):
            continue
        if not SAFE.fullmatch(rel):
            skipped["unsafe_path"] += 1
            continue
        held = blob(root, head, rel)
        if held is None:
            skipped["deleted"] += 1
            continue
        try:
            head_text = held.decode()    # its line endings as git holds them, as `attempt` reads them
        except UnicodeDecodeError:
            skipped["undecodable"] += 1
            continue
        try:
            base_text = git(root, "show", "%s:%s" % (since, rel))
        except ValueError:
            base_text = ""     # a file the change adds
        diff = git(root, "diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames", since, head, "--", rel)
        if data_file_of is not None and data_file_of(rel, head_text):
            listed = hunks(diff, rel)
            read += listed
            skipped["data_file"] += len(listed)
            continue
        names = holds_data(rel)
        data = (data_lines(head_text, names), data_lines(base_text, names)) if names else (set(), set())
        texts[rel] = (head_text, base_text)
        try:
            head_shape = shape(head_text)
        except (SyntaxError, ValueError):
            head_shape = None
        for hunk in hunks(diff, rel):
            read.append(hunk)
            if max(hunk[name] for name in KEY[1:]) > LINES_MOST:
                skipped["unsafe_path"] += 1
                continue
            if is_data(hunk, *data):
                skipped["data"] += 1
                continue
            hunk["text"] = "".join(revert(source_lines(head_text), source_lines(base_text), hunk))
            if head_shape is None:
                skipped["unparsed_head"] += 1
                hunk.update(outcome="UNCHECKED", why="the head's file does not parse")
                every.append(hunk)
                continue
            try:
                if shape(hunk["text"]) == head_shape:
                    skipped["same"] += 1
                    continue
            except (SyntaxError, ValueError):
                pass
            every.append(hunk)
    return {"every": every, "read": read, "skipped": skipped, "texts": texts}


def finish(root: pathlib.Path, head: str, change: dict) -> dict:
    """What `change` holds that no test notices, once each hunk has its outcome, with the head commit's trailers read."""
    # A trailer is held to every hunk of the change, those never run among them, so that one on a docstring is no problem.
    spans, problems = read_trailers(trailers(root, head), change["read"])
    for hunk in change["every"]:
        hunk["covered"] = hunk["outcome"] in ("SURVIVED", "UNCHECKED") and covered(hunk, spans)
        hunk.pop("text", None)
    return {"hunks": change["every"], "problems": problems, "skipped": change["skipped"],
            "trailers": len(spans) + len(problems)}


def check(root: pathlib.Path, base: str, head: str, deadline: float, run=None, workers: int = None) -> dict:
    """What the change from the merge base of `base` and `head` to `head` holds that no test notices, read in `root`, a
    clone that holds both: {"hunks": each hunk, with its outcome, "problems": the trailers' problems, "counts": ...}."""
    run = run or bounded(deadline)
    workers = workers or min(os.cpu_count() or 1, mutants.WORKERS)
    with tempfile.TemporaryDirectory() as made:
        tree = pathlib.Path(made) / "head"
        tree.mkdir()
        export(root, head, tree)
        shared = []
        change = changed(root, base, head, judge(tree, shared))
        every, texts = change["every"], change["texts"]
        # A file the export writes other than as its blob (.gitattributes' export-ignore, export-subst, ident or eol) is
        # never run: an edit of it would be an edit of bytes the tests never read.
        apart = {rel for rel in texts if not exported(tree / rel, texts[rel][0])}
        for hunk in every:
            if hunk["path"] in apart and "outcome" not in hunk:
                hunk.update(outcome="UNCHECKED", why=UNEXPORTED, by="export")
        tests = {rel: first_tests(tree, rel) for rel in texts if rel not in apart}
        hubs = set()
        for rel in tests:
            if rel in HUBS:
                if not shared:
                    shared.append(data_files(tree))
                named = named_tests(tree, rel, *shared[0])
                tests[rel] = named or tests[rel]
                hubs |= {rel} if named else set()
        guard = {rel: time.monotonic() <= deadline and importable(tree, module_of(rel)) for rel in tests}
        trees = mutants.Trees(tree, made)

        def run_edit(item: tuple) -> tuple:
            name, rel, new_text = item
            return edit(name, rel, texts[rel][0], new_text, tests[rel], tree, run, trees, guard[rel], deadline, rel in hubs)

        def many(items: list) -> list:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                return list(pool.map(run_edit, items))
        # Smallest file first, so that what the budget leaves unread is the fewest hunks.
        todo = sorted((hunk for hunk in every if "outcome" not in hunk), key=lambda h: (len(texts[h["path"]][0]), h["path"], h["new"]))
        for hunk, (outcome, why) in zip(todo, many([(NAME % (h["path"], h["new"], h["new"] + max(h["new_n"], 1) - 1, ""),
                                                      h["path"], h["text"]) for h in todo])):
            hunk.update(outcome=outcome, why=why, by="revert")
        # The first fallback: every hunk of the file reverted together, once for each file, which mends a hunk that
        # defines what its neighbour uses.
        whole = sorted({h["path"] for h in todo if h["outcome"] in UNRUN and texts[h["path"]][1] != h["text"]})
        files = dict(zip(whole, many([(NAME % (rel, 1, 1, " (its file)"), rel, texts[rel][1]) for rel in whole])))
        for hunk in todo:
            if hunk["outcome"] in UNRUN and hunk["path"] in files:
                hunk.setdefault("tried", []).append("file")
            if hunk["outcome"] in UNRUN and files.get(hunk["path"], ("UNPARSABLE",))[0] not in UNRUN:
                hunk.update(outcome=files[hunk["path"]][0], why=files[hunk["path"]][1], by="file")
        # The second: mutants of the lines a large hunk adds. Then whatever no edit ran is UNCHECKED, and says why.
        large = [h for h in todo if h["outcome"] in UNRUN and h["new_n"] > LARGE]
        made_of = [(h, at, text) for h in large for at, text in candidates(texts[h["path"]][0], h)]
        results = many([(NAME % (h["path"], at, at, " (a mutant)"), h["path"], text) for h, at, text in made_of])
        for hunk in large:
            said = [r for (h, _, _), r in zip(made_of, results) if h is hunk]
            kinds = [outcome for outcome, _ in said]
            ran = [kind for kind in kinds if kind in ("killed", "SURVIVED", "FLAKY", "ERROR")]
            # A mutant that hung or failed to run is an ERROR, and one the budget left is UNCHECKED: never a kill, whatever
            # its neighbours did.
            outcome = next((kind for kind in ("SURVIVED", "FLAKY", "ERROR", "UNCHECKED", "killed") if kind in kinds),
                           hunk["outcome"])
            hunk.setdefault("tried", []).append("mutants")
            hunk.update(by="mutants", mutants=len(said), outcome=outcome,
                        why=next(w for o, w in said if o == outcome) if outcome == "UNCHECKED" else
                        "%d of %d mutants of its added lines ran" % (len(ran), len(said)) if ran else hunk["why"])
        for hunk in todo:
            if hunk["outcome"] in UNRUN:
                hunk.update(outcome="UNCHECKED", why="%s: %s" % (hunk["outcome"], hunk["why"]))
    return finish(root, head, change)


def counts(found: dict, seconds: float) -> dict:
    """The numbers the weekly list in issue 589 is made from."""
    every = found["hunks"]
    by = lambda outcome: [h for h in every if h["outcome"] == outcome]
    # A kill of the file's revert may be a neighbour's: it is never counted as the hunk's own.
    return {"hunks": len(every), "killed": len([h for h in by("killed") if h.get("by") != "file"]),
            "killed_by_file": len([h for h in by("killed") if h.get("by") == "file"]), "survived": len(by("SURVIVED")),
            "survived_removing": len([h for h in by("SURVIVED") if h["removes"]]),
            "unchecked": len(by("UNCHECKED")), "over_budget": len([h for h in by("UNCHECKED") if h["why"] == "over budget"]),
            "unreached": len([h for h in by("UNCHECKED") if h["why"] == UNREACHED]),
            "narrowed": len([h for h in by("UNCHECKED") if h["why"] == NARROWED]),
            "not_back": len([h for h in every if h.get("not_back")]),
            "flaky": len(by("FLAKY")), "error": len(by("ERROR")),
            # Each fallback tried, whatever edit gave the outcome: the month counts how often they run.
            "fallback_file": len([h for h in every if "file" in h.get("tried", ())]),
            "fallback_mutants": len([h for h in every if "mutants" in h.get("tried", ())]),
            "covered": len([h for h in every if h["covered"]]), "trailers": found["trailers"],
            "trailer_problems": len(found["problems"]), "seconds": round(seconds), **found["skipped"]}


def coded(hunk: dict) -> dict:
    """The outcome of a hunk the head's tests ran, as the verdict is handed it: its key, and codes for the rest."""
    why = hunk["why"]
    entry = {name: hunk[name] for name in KEY}
    entry.update(outcome=hunk["outcome"], by=hunk["by"])
    entry.update({name: hunk[name] for name in ("tried", "mutants") if name in hunk})
    ran = RAN.fullmatch(why)
    if ran:
        entry.update(why="mutants_ran", ran=int(ran.group(1)), mutants=int(ran.group(2)))
    elif why == WHY["over_budget"]:
        entry["why"] = "over_budget"
    elif hunk["outcome"] == "FLAKY":
        entry["why"] = "flaky"
    else:
        entry["why"] = next((code for code, starts in STARTS if why.startswith(starts)), "run_failed" if why else "none")
    return entry


def said(entry: dict) -> str:
    """What the verdict prints for an outcome's `why`, from its code alone."""
    code = entry["why"]
    if code == "mutants_ran":
        return WHY[code] % (entry.get("ran", 0), entry.get("mutants", 0))
    if entry["outcome"] == "UNCHECKED" and code in ("unparsable", "unimportable", "crashed"):
        return "%s: %s" % (code.upper(), WHY[code])
    return WHY[code]


def outcomes_folder(root: pathlib.Path) -> int:
    """The folder OUTCOMES in `root`, made if it is not there, held open through no link, and with no outcomes an
    earlier run left: a run that fails writes none."""
    at = os.open(root, FOLDER)
    try:
        with contextlib.suppress(FileExistsError):
            os.mkdir(OUTCOMES, 0o700, dir_fd=at)
        folder = os.open(OUTCOMES, FOLDER, dir_fd=at)
    finally:
        os.close(at)
    try:
        for name in (OUTCOMES_FILE, PART):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(name, dir_fd=folder)
    except OSError:
        os.close(folder)
        raise
    return folder


def written(found: dict, base: str, head: str, at: int) -> None:
    """Write each outcome of the head's tests in `found` to PART in the folder `at`, as a new file, then move it over
    OUTCOMES_FILE: a link left there is replaced, never written through."""
    document = {"schema": OUTCOMES + "/1", "base": base, "head": head,
                "outcomes": [coded(hunk) for hunk in found["hunks"] if "by" in hunk]}
    try:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(PART, dir_fd=at)
        fd = os.open(PART, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=at)
        with os.fdopen(fd, "w") as out:
            out.write(json.dumps(document, sort_keys=True) + "\n")
    except BaseException:
        for name in (OUTCOMES_FILE, PART):     # a failed write leaves no file, nor one the head's tests left
            with contextlib.suppress(OSError):
                os.unlink(name, dir_fd=at)
        raise
    os.replace(PART, OUTCOMES_FILE, src_dir_fd=at, dst_dir_fd=at)     # whole or not at all; a link there is replaced


def head_tests(root: pathlib.Path, base: str, head: str, deadline: float, at: int) -> dict:
    """Run the head's tests on the change as `check` does, and write each outcome they gave in the folder `at`."""
    found = check(root, base, head, deadline)
    written(found, base, head, at)
    return found


def _artifact(place: pathlib.Path, base: str, head: str, keys: set, schema: dict) -> tuple:
    """(what is wrong with the artifact at `place`, or "", {key: outcome} it gives for `keys`)."""
    if place.is_symlink() or not place.is_dir():
        return "it is not a folder", {}
    if sorted(item.name for item in place.iterdir()) != [OUTCOMES_FILE]:
        return "it holds a file besides %s" % OUTCOMES_FILE, {}
    path = place / OUTCOMES_FILE
    if path.is_symlink() or not path.is_file():
        return "its %s is not a file" % OUTCOMES_FILE, {}
    with open(str(path), "rb") as held:
        data = held.read(OUTCOMES_MOST + 1)
    if len(data) > OUTCOMES_MOST:
        return "it is larger than %d bytes" % OUTCOMES_MOST, {}
    try:
        value = json.loads(data.decode(), object_pairs_hook=_once)
    except (ValueError, RecursionError):
        return "it is not JSON, or names a key twice", {}
    try:
        wrong = validate(value, schema)
    except (ValueError, RecursionError):    # a value nested deeper than the checker's frames
        wrong = ["too deep"]
    if wrong:
        return "it does not hold to %s/1" % OUTCOMES, {}
    if (value["base"], value["head"]) != (base, head):
        return "it is of another base or head", {}
    found = {}
    for entry in value["outcomes"]:
        key = tuple(entry[name] for name in KEY)
        if key not in keys:
            return "it gives an outcome of a hunk the verdict did not read to run", {}
        if key in found:
            return "it gives one hunk two outcomes", {}
        if entry["why"] == "mutants_ran" and entry["ran"] > entry["mutants"]:     # the schema holds that both are given
            return "it says more mutants ran than there were", {}
        found[key] = entry
    return "", found


def _once(pairs: list) -> dict:
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("a key is written twice")
    return dict(pairs)


def outcome_schema() -> dict:
    """The schema of what the head's tests hand back, read from this checkout before any of the head's code runs."""
    return json.loads((ROOT / "schemas" / (OUTCOMES + ".schema.json")).read_text())


def returned(folder: pathlib.Path, base: str, head: str, keys: set, schema: dict = None) -> tuple:
    """({key: outcome} the head's tests handed back for `keys` in `folder`'s artifacts, [why each one left unread was]).
    Only a folder ARTIFACT names is read; one that gives a hunk another also gives is unread, both of them."""
    if folder.is_symlink() or not folder.is_dir():
        return {}, []
    schema = outcome_schema() if schema is None else schema
    given, unread = {}, []
    try:
        places = sorted(folder.iterdir())
    except OSError:     # the folder itself unreadable: every hunk is left unchecked
        return {}, ["the folder of outcomes could not be read"]
    for place in places:
        if not ARTIFACT.fullmatch(place.name):
            continue
        try:
            problem, found = _artifact(place, base, head, keys, schema)
        except OSError:
            problem, found = "it could not be read", {}
        if problem:
            unread.append("the outcomes in %s were left unread: %s" % (place.name, problem))
        else:
            given[place.name] = found
    twice = {key for name, found in given.items() for key in found
             if any(key in other for other_name, other in given.items() if other_name != name)}
    back = {}
    for name, found in sorted(given.items()):
        if twice & set(found):
            unread.append("the outcomes in %s were left unread: another artifact gives a hunk it gives" % name)
        else:
            back.update(found)
    return back, unread


def verdict(root: pathlib.Path, base: str, head: str, folder: pathlib.Path, schema: dict = None) -> dict:
    """What the change holds that no test notices, read by git and ast alone, with the outcome of each hunk to run taken
    from the head's tests' artifacts in `folder`: a hunk none of them gives is UNCHECKED, NOT_BACK."""
    with tempfile.TemporaryDirectory() as made:     # the head's files, written by git alone, and none of them run
        export(root, head, pathlib.Path(made))
        change = changed(root, base, head, judge(pathlib.Path(made), []))
    waiting = {tuple(hunk[name] for name in KEY): hunk for hunk in change["every"] if "outcome" not in hunk}
    back, unread = returned(folder, base, head, set(waiting), schema)
    missing = 0
    for key, hunk in waiting.items():
        entry = back.get(key)
        if entry is None:
            missing += 1
            hunk.update(outcome="UNCHECKED", why=NOT_BACK, not_back=True)
            continue
        hunk.update(outcome=entry["outcome"], why=said(entry), by=entry["by"])
        hunk.update({name: entry[name] for name in ("tried", "mutants") if name in entry})
    found = finish(root, head, change)
    if missing:
        unread.append("the outcomes of %d hunk%s did not come back from the head's tests"
                      % (missing, "" if missing == 1 else "s"))
    found["unread"] = unread
    return found


def _flat(text: str) -> str:
    """`text` on one line, so that nothing of it can stand at the start of a line of the log."""
    return " ".join(str(text).split())


def report(found: dict, seconds: float) -> tuple:
    """(the lines for the job's log, the job's summary in Markdown)."""
    log, rows = [], []
    for hunk in found["hunks"]:
        span = "%s:%d-%d" % (hunk["path"], hunk["new"], hunk["new"] + max(hunk["new_n"], 1) - 1)
        notes = [note for note, on in (("by its file's revert", hunk.get("by") == "file"),
                                       ("by mutants of its lines", hunk.get("by") == "mutants"),
                                       ("only removes", hunk["removes"]), ("covered by its trailer", hunk["covered"])) if on]
        log.append("%-10s %s%s%s" % (hunk["outcome"], span, " (%s)" % _flat(hunk["why"]) if hunk["why"] else "",
                                       "; " + ", ".join(notes) if notes else ""))
        if hunk["outcome"] != "killed" or hunk.get("by") == "file":
            rows.append("| %s | `%s` | %s |" % (hunk["outcome"], span, ", ".join(notes)))
        if (hunk["outcome"] == "SURVIVED" or hunk["why"] == UNREACHED) and not hunk["covered"]:
            first = hunk["new"] if hunk["new_n"] else hunk["new"] + 1
            log.append("::warning file=%s,line=%d,endLine=%d::no test notices this hunk reverted; if it keeps behaviour, "
                       "say so in the head commit: %s: %s" % (hunk["path"], first, first + max(hunk["new_n"], 1) - 1,
                                                               TRAILER, span if hunk["new_n"] else "%s:%d-%d" % (hunk["path"], first, first)))
    log += ["PROBLEM    %s" % _flat(problem) for problem in found["problems"]]
    log += ["UNREAD     %s" % _flat(line) for line in found.get("unread", ())]
    total = counts(found, seconds)
    log.append("%s %s" % (SUMMARY, json.dumps(total, sort_keys=True)))
    summary = ["## untested (advisory)", "",
               "%(hunks)d hunks read: %(killed)d noticed by a test, %(killed_by_file)d only with their file's every hunk, "
               "%(survived)d survived, %(unchecked)d unchecked, "
               "%(flaky)d flaky, %(error)d in error, in %(seconds)d s." % total, ""]
    if rows:
        summary += ["| Outcome | Lines | Notes |", "|---|---|---|"] + rows + [""]
    summary += ["- %s" % _flat(problem) for problem in found["problems"] + list(found.get("unread", ()))]
    return log, "\n".join(summary) + "\n"


# `tests` runs the head's tests and writes their outcomes, as codes, to OUTCOMES; `verdict` runs no code of the head's
# and reads each artifact ARTIFACT names in OUTCOMES, whole or not at all. Bare, it runs both.
MODES = ("tests", "verdict")


def main(environ=os.environ, root: pathlib.Path = ROOT, argv: tuple = ()) -> int:
    started = time.monotonic()
    mode = argv[0] if argv else ""
    if argv and (mode not in MODES or len(argv) != 1):
        print("usage: python3 -m tools.untested [tests | verdict]")
        return 2
    event, base, head = (environ.get(name) for name in ("EVENT", "BASE_SHA", "HEAD_SHA"))
    if event != "pull_request":
        print("untested is advisory in its first month and reads a pull request alone; on %s it does not run"
              % _flat(event or "no event"))
        return 0
    # The head's tests run under this process: they are given no file the runner reads back.
    summary_path = environ.get("GITHUB_STEP_SUMMARY")
    for name in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_PATH", "GITHUB_STATE"):
        os.environ.pop(name, None)
    try:
        if not all(re.fullmatch("[0-9a-f]{40}", sha or "") for sha in (base, head)):
            raise ValueError("BASE_SHA and HEAD_SHA must be full commit ids from the event")
        schema = outcome_schema()
        if mode == "tests":
            at = outcomes_folder(root)      # before the fetch and any test: a run that fails leaves no outcomes
            try:
                git(root, "fetch", "--no-tags", "origin", head)
                found = head_tests(root, base, head, started + BUDGET, at)
            finally:
                os.close(at)
            print("untested: the outcomes of %d hunks are written" % len([h for h in found["hunks"] if "by" in h]))
            return 0
        git(root, "fetch", "--no-tags", "origin", head)
        if mode == "verdict":
            found = verdict(root, base, head, root / OUTCOMES, schema)
        else:
            tested = check(root, base, head, started + BUDGET)
            with tempfile.TemporaryDirectory() as made:     # made after the head's tests ran; the bare mode is no boundary (record 2392's Limits)
                place = pathlib.Path(made) / (OUTCOMES + "-bare")
                place.mkdir()
                at = os.open(place, FOLDER)
                try:
                    written(tested, base, head, at)
                finally:
                    os.close(at)
                found = verdict(root, base, head, pathlib.Path(made), schema)
    except Exception as err:    # advisory: whatever fails is said, and the job stays green
        print("untested could not run: %s: %s" % (type(err).__name__, _flat(err)[:300]))
        print("%s %s" % (SUMMARY, json.dumps({"error": type(err).__name__}, sort_keys=True)))
        return 0
    log, summary = report(found, time.monotonic() - started)
    for line in log:
        print(line)
    if summary_path:
        try:
            with open(summary_path, "a") as out:
                out.write(summary)
        except OSError:
            print("the job's summary could not be written")
    return 0


if __name__ == "__main__":
    sys.exit(main(argv=sys.argv[1:]))
