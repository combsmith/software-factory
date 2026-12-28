"""Can the tests fail? Break the Kernel on purpose, one rule at a time, and see.

Each mutant removes or inverts one rule. A mutant that the tests do not catch
is a rule nothing is checking. Run with `python3 -m tools.mutants`. The mutants
of every file, the Kernel's among them (issue 1388), are in tools/mutants_of/,
one file to a target. CI runs it as `python3 -I -S tools/mutants.py` (issue 1612).
"""
from __future__ import annotations

import ast
import builtins
import concurrent.futures
import contextlib
import importlib
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import symtable
import sys
import tempfile
import typing
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))      # after the standard library: CI runs `python3 -I -S tools/mutants.py` (issue 1612)

from tools import check_decisions, reached, walk     # noqa: E402
from tools.verify import SLOW               # noqa: E402


def moved_after(rel: str, block: str, anchor: str) -> tuple:
    """(old, new) for a mutant that moves `block` down to just after the `anchor` that follows it in `rel`.

    The text between them is read from the file, so it is not written out twice here. If either is not
    found, `old` is text that is not in the file, and the mutant reports itself STALE.
    """
    text = (ROOT / rel).read_text()
    start = text.find(block)
    end = text.find(anchor, start + len(block)) if start >= 0 else -1
    if end < 0:
        return block + anchor, anchor + block
    middle = text[start + len(block):end + len(anchor)]
    return block + middle, middle + block


# The runner's own lists, empty since the Kernel's mutants moved to tools/mutants_of/ (issue 1388).
ISSUE = [
]

# The files of tools/mutants_of/, each the mutants of one or more targets, found by the walk in the order of their
# names, so that a change adding one edits no list here or there (issue 1101). Each is read through ast by
# check_decisions.data and never imported, so no code a push can change runs to make the list (issue 1388). OUTSIDE is
# their mutants, in that order.
AREA_NAME = re.compile(r"[a-z_][a-z0-9_]*")


class Area(typing.NamedTuple):
    """A file of mutants as the runner reads it: its name, the paths its mutants break, and its mutants."""
    name: str
    TARGETS: tuple
    MUTANTS: list


def area_named(target: str) -> str:
    """The name of the file of tools/mutants_of/ that holds the mutants of `target`: the path in lower case, its .py
    dropped, and every run of other marks an underscore, `adapters/pull.py` as `adapters_pull`; led by one where it
    starts with a digit."""
    name = re.sub(r"[^0-9a-z]+", "_", re.sub(r"\.py$", "", target.lower())).strip("_")
    return "_" + name if name[:1].isdigit() else name


# The names no target may be given: common, which the loader passes over, and none. `area_named` never gives `__init__`,
# whose underscores it strips.
RESERVED = ("common", "")


def misfiled(files: dict) -> list:
    """Why the files of mutants `files`, each name to its (TARGETS, MUTANTS), cannot each be found from its targets, or
    [] where all can (issue 1113): a file is named for one of its targets, and they are exactly the paths its mutants
    break; no target is given a name RESERVED holds; and no two targets, in one file or two, share a name."""
    problems, names = [], {}
    for name, (targets, mutants) in sorted(files.items()):
        if name not in [area_named(target) for target in targets]:
            problems.append("%s: is named for none of its targets" % name)
        broken = {mutant[1] for mutant in mutants}
        for target in sorted(set(targets) - broken):
            problems.append("%s: names %s, which none of its mutants breaks" % (name, target))
        for target in sorted(broken - set(targets)):
            problems.append("%s: breaks %s, which its TARGETS do not name" % (name, target))
        for target in targets:
            called = area_named(target)
            if called in RESERVED:
                problems.append("%s: %s is named %r, which no file of mutants may be" % (name, target, called))
            if called in names:
                problems.append("%s: %s is named %s, as %s of %s is" % ((name, target, called) + names[called]))
            names[called] = (target, name)
    return problems


def area_names(root: pathlib.Path) -> list:
    """The name of each file of mutants in `root`'s tools/mutants_of/: its Python files but __init__.py and common.py,
    directly in it, as the walk gives them."""
    folder = root / "tools" / "mutants_of"
    return [path.stem for path in walk.files(root, "tools/mutants_of")
            if path.parent == folder and path.suffix == ".py" and path.stem not in ("__init__", "common")]


def areas(root: pathlib.Path) -> tuple:
    """(each file of mutants in `root` whose name is a module name, by AREA_NAME, as an Area, in the order of the names,
    read as data with what common.py binds; why any file cannot be read so). One that cannot is left out, and `main`
    runs nothing while any is: raised here, it would leave every test module that imports the runner unimportable."""
    folder = root / "tools" / "mutants_of"
    common, unread = _read(folder, ["common"])
    read, more = _read(folder, area_names(root), common.get("common", {}))
    return tuple(Area(name, names["TARGETS"], names["MUTANTS"]) for name, names in read.items()), unread + more


def _read(folder: pathlib.Path, names: list, common: dict = None) -> tuple:
    """({name: what it binds}, why any cannot be read) of each file of `folder` that `names` names and AREA_NAME
    allows, read as data; common.py, which imports nothing, where `common` is None, and {} for it where the folder holds
    none."""
    read, unread = {}, []
    for name in [name for name in names if AREA_NAME.fullmatch(name)]:
        path = folder / (name + ".py")
        if common is None and not path.is_file():
            read[name] = {}
            continue
        try:
            bound = check_decisions.data(check_decisions._bytes(path), common)
        except check_decisions.NotData as err:
            unread.append("tools/mutants_of/%s.py: is not data: %s" % (name, err))
            continue
        if common is None or check_decisions._a_file_of_mutants(bound):
            read[name] = bound
        else:
            unread.append("tools/mutants_of/%s.py: holds no TARGETS and MUTANTS" % name)
    return read, unread


AREAS, UNREAD = areas(ROOT)
OUTSIDE = [mutant for area in AREAS for mutant in area.MUTANTS]

MUTANTS = ISSUE + OUTSIDE + [
]
# (the file that defines them, mutants), for the selection of tools/reached.py.
GROUPS = [("tools/mutants.py", ISSUE)] + [("tools/mutants_of/%s.py" % area.name, area.MUTANTS) for area in AREAS]


# The classes a mutant may not name whole, nor the module that holds one: each takes long enough, whole and beside the
# other workers, to run past TIMEOUT and fail a shard for its length alone, which ejected a pull request from the queue
# at random, and more often as they grow. A mutant names the method that kills it. A class that grows slow joins them.
WHOLE_TOO_LONG = ("tests.test_tools.Trials", "tests.test_tools.Workflows", "tests.test_tools.Apps",
                  "tests.test_tools.AppThreads", "tests.test_tools.Verify", "tests.test_simulator.Simulation",
                  "tests.test_transitions.Transitions")
WORKERS = 4        # runs at once, at most, unless told: each is a whole run of the suite, in a copy of its own
TIMEOUT = 600      # seconds for one run of the suite. A run that takes longer is an ERROR, never a kill
# The baseline, the run of the unbroken tests before anything is broken, runs the tests the run's own mutants name,
# method by method, shared among its workers, each part one run held to TIMEOUT, never the whole suite, which outgrew
# TIMEOUT on a CI runner (issue 396). A shard runs a disjoint share of what every shard's mutants name, so that its
# baseline shrinks as shards are added (issue 398).
# The whole suite, which an edit tools/untested.py tries runs once the tests it names pass, runs in parts of at most PART_MOST tests dealt in
# turn, one after another, each one run held to TIMEOUT, so that no run grows with the suite (issue 398). On a loaded
# desk, where the suite took 940 s, its 1,311 tests made 14 parts of 9 to 124 s.
# A run filtered by path, `python3 -m tools.mutants PATH...`, is the one local run allowed (the Maintainer, 2026-10-19,
# issue 217): it breaks at most FILTER_MOST mutants, FILTER_WORKERS at a time, and never a shard.
PART_MOST = 100    # test methods in one run of the whole suite, at most
FILTER_MOST = 40
FILTER_WORKERS = 2
# What unittest prints last when a test failed or raised. Without it, the run broke some other way.
FAILED = re.compile(r"^FAILED \((?:failures|errors)=", re.M)
# unittest's stand-in for a test module that would not import: the copy is broken, not the rule.
UNIMPORTABLE = "unittest.loader._FailedTest"
# How every ERROR's reason ends. An ERROR says nothing of the rule, so the run is mended and made again.
AGAIN = "; fix the copy or run named here, then run python3 -m tools.mutants again"
# The line unittest prints under its rule of = for the test that failed or raised: its method, then its class in 3.10
# and earlier or its whole id from 3.11, then any subtest. A failure in setUpClass names the class. The rule above
# tells it from a line of the same form in a test's own message.
FAILURE_LINE = re.compile(r"^={70}\n(?:FAIL|ERROR): (\w+) \(([\w.]+)\)(?: .*)?$", re.M)
NAMED_MOST = 20     # the tests a failing baseline names, so that its log stays readable
NAMED_WIDTH = 200   # the characters of each
NAMED_SCAN = 200    # the lines after a failure's head its error is looked for in
# Said of a failure not shown to be the mutant's: one more run of the suite on the mutant decides.
UNCONFIRMED = "unconfirmed"
# Why a mutant the tests it names pass on is an ERROR: the whole suite does not run to find the test that kills it.
NOT_KILLED = "named_test_does_not_kill: %s passed on it; name the test that fails on it" + AGAIN
# How a FLAKY's reason ends. FLAKY fails the run as an ERROR does: nobody has shown that a test notices the mutant.
MEND = "; mark or mend that test, then run python3 -m tools.mutants again"


def suite(cwd: pathlib.Path, timeout: float = TIMEOUT, first: tuple = (), only=None) -> tuple:
    """Run the tests in `cwd` to the first failure: (exit status, output), the status None if it timed out.

    The tests named in `first` run on their own before the rest: when they pass, or none is named, the whole suite
    runs, so a mutant they miss is still read by every test. The one test, or class, named in `only` runs alone, or
    each of a tuple of them and no other.
    """
    if only:
        return _unittest(cwd, timeout, ["-q", "-f", *((only,) if isinstance(only, str) else only)])
    if first:
        status, output = _unittest(cwd, timeout, ["-q", "-f", *first])
        if status != 0:
            return status, output
    # Every module, named from the top so that a test's id is its dotted path, as `first` and `only` name it, the slow
    # ones last (issue 217), in parts, the next run only when the last passed (issue 398).
    status, output = 0, ""
    for part in whole_suite(cwd):
        status, output = _unittest(cwd, timeout, ["-q", "-f", *part])
        if status != 0:
            break
    return status, output


def whole_suite(cwd: pathlib.Path) -> list:
    """The whole suite in `cwd` as the runs it is made in: its test methods, as `cases` reads them there, dealt in turn
    into as few parts as hold at most PART_MOST each, each in the order `modules` gives, so that no run of the whole
    suite grows with it and its slow tests, which stand together, are spread among the parts. A module that cannot be
    read method by method is a part of its own, after them (issue 398)."""
    names = tuple(modules(cwd))
    tests = cases(names, cwd)
    methods = tuple(test for test in tests if test not in names)
    count = -(-len(methods) // PART_MOST)
    return [methods[at::count] for at in range(count)] + [(name,) for name in tests if name in names]


def modules(cwd: pathlib.Path) -> list:
    """Every test module under `cwd`'s tests/, `test*.py` as discovery finds them, a package nested in it included, as
    the dotted names unittest runs them by, in the order the suite runs: the modules tools/verify.py names in SLOW, and test_hooks, after all the others, so
    that a mutant the tests it names miss is still read by every test, the quick ones first. The modules are read from
    the tree by tools/walk.py, never listed here, so a new one is never left out (issue 217)."""
    names = sorted(".".join(path.relative_to(cwd).with_suffix("").parts) for path in walk.files(cwd)
                   if path.relative_to(cwd).parts[0] == "tests" and path.name.startswith("test") and path.suffix == ".py")
    slow = set("tests." + name for name in SLOW) | {"tests.test_hooks"}
    return [name for name in names if name not in slow] + [name for name in names if name in slow]


def unnamed(mutants: list, root: pathlib.Path = ROOT) -> list:
    """Why each mutant in `mutants` cannot be run: it names no test, or a test it names does not exist. Every mutant
    names the tests that kill it, as its fifth part, each the dotted name of a test module, class or method that
    exists, so that a kill is confirmed in seconds and a misspelt name is never an ERROR in CI (issue 217), and none of
    them a class in WHOLE_TOO_LONG or the module that holds it."""
    problems = []
    missing_of = _missing_apart([test for mutant in mutants for test in (mutant[4] if len(mutant) > 4 else ())], root)
    for mutant in mutants:
        name, tests = mutant[0], mutant[4] if len(mutant) > 4 else ()
        if not tests:
            problems.append("%r names no test; name the tests that kill it" % name)
        for test in tests:
            if any(whole == test or whole.startswith(test + ".") for whole in WHOLE_TOO_LONG):
                problems.append("%r names %s, which holds a class too slow to name whole beside the other workers; name "
                                "the method that kills it" % (name, test))
            missing = missing_of[test]
            if missing:
                problems.append("%r names %s, %s" % (name, test, missing))
    return problems


# The names every module may read unbound: those a module is given before its first line runs, and the builtins but
# those site adds, which CI's `python3 -S` lacks, so that a desk's run refuses what CI's does.
MODULE_NAMES = frozenset(("__file__", "__builtins__", "__cached__"))
SITE_NAMES = frozenset(("exit", "quit", "help", "copyright", "credits", "license"))
GIVEN = MODULE_NAMES | frozenset(dir(builtins)) - SITE_NAMES


def _scopes(table: symtable.SymbolTable):
    yield table
    for child in table.get_children():
        yield from _scopes(child)


def _names(text: str, rel: str) -> tuple:
    """(the names Python `text` binds at its top or by a global statement; those it reads there or as a global from a
    function or class). Raises SyntaxError where it does not parse or its scopes cannot be read."""
    ast.parse(text, rel)
    tables = list(_scopes(symtable.symtable(text, rel, "exec")))
    top = tables[0]
    bound = {symbol.get_name() for table in tables for symbol in table.get_symbols()
             if (table is top or symbol.is_declared_global())
             and (symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace())}
    read = {symbol.get_name() for table in tables for symbol in table.get_symbols()
            if symbol.is_referenced() and symbol.is_global()}      # each name at the top is global
    return frozenset(bound), frozenset(read)


def _pieces(text: str, rel: str) -> list:
    """The first and last line of each statement at the top of the Python `text`, its decorators with it."""
    return [(min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])]), node.end_lineno)
            for node in ast.parse(text, rel).body]


def _unbound(pieces: list) -> frozenset:
    """The names read and bound nowhere, of the (bound, read) of each piece of one module."""
    bound = frozenset().union(*[b for b, _ in pieces])
    return frozenset().union(*[r for _, r in pieces]) - bound - GIVEN


def misnaming(mutants: list, texts: dict) -> list:
    """Why each mutant of a Python target in `mutants`, read in `texts`, fails to parse or reads a name its target
    binds nowhere: it would die by NameError, a kill (issue 2404). Only the top statements it touches are read."""
    problems, read = [], {}
    for mutant in mutants:
        name, rel, old, new = mutant[:4]
        text = texts.get(rel)
        start = text.find(old) if rel.endswith(".py") and text is not None and old else -1
        if start < 0:
            continue
        if rel not in read:
            try:
                spans = _pieces(text, rel)
                # On "\n" alone, as ast counts lines and splitlines does not; no target holds a lone "\r".
                lines = [line + "\n" for line in text.split("\n")]
                read[rel] = (spans, lines, [_names("".join(lines[a - 1:b]), rel) for a, b in spans])
            except (SyntaxError, ValueError, RecursionError, MemoryError) as err:
                read[rel] = None
                problems.append("%s: does not parse: %s" % (rel, getattr(err, "msg", err)))
        if read[rel] is None:
            continue
        spans, lines, names = read[rel]
        first, last = text.count("\n", 0, start) + 1, text.count("\n", 0, start + len(old) - 1) + 1
        low = next((i for i, (_, b) in enumerate(spans) if b >= first), len(spans))
        high = max([i for i, (a, _) in enumerate(spans) if a <= last], default=-1)
        top = spans[low - 1][1] if low > 0 else 0
        bottom = spans[high + 1][0] - 1 if high + 1 < len(spans) else len(lines)
        chunk = "".join(lines[top:bottom])
        at = start - len("".join(lines[:top]))
        try:
            mutated = _names(chunk[:at] + new + chunk[at + len(old):], rel)
        except (SyntaxError, ValueError, RecursionError, MemoryError) as err:
            problems.append("%s: %s: does not compile: %s" % (rel, name, getattr(err, "msg", err)))
            continue
        unbound = _unbound(names[:low] + [mutated] + names[high + 1:])
        added = unbound - _unbound(names) | unbound & mutated[1]
        if added:
            problems.append("%s: %s: reads %s, which the target binds nowhere" % (rel, name, ", ".join(sorted(added))))
    return problems


def _python(code: str) -> list:
    """A child Python that runs `code` isolated, its working directory on the path after the standard library: a file
    at a tree's top named for a standard module is never imported in its place (issue 1612)."""
    # It writes no bytecode: a pycache_prefix, as Apple's Python sets, kept every temporary copy's .pyc files after the
    # copy went (issue 2057). Isolated, it reads no PYTHONDONTWRITEBYTECODE; its callers set it for what a test starts.
    return [sys.executable, "-I", "-S", "-B", "-c", "import os, sys\nsys.path.append(os.getcwd())\n" + code]


NAMING = """import json, sys
from tools.mutants import _missing
print(json.dumps({name: _missing(name) for name in json.loads(sys.stdin.read())}))
"""


def _missing_apart(tests: list, root: pathlib.Path = ROOT) -> dict:
    """`_missing` of each dotted name in `tests`, read in a process of its own in `root`: a test module's import runs
    there and never in the runner's, where a module that patched the runner could say a mutant it survived was killed
    (issue 511). A name the other process does not answer for is one that cannot be read."""
    names = sorted({test for test in tests if isinstance(test, str)})
    found = {}
    if names:
        try:
            said = subprocess.run(_python(NAMING), cwd=str(root), input=json.dumps(names),
                                  capture_output=True, text=True, timeout=TIMEOUT,
                                  env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            found = json.loads(said.stdout.strip().splitlines()[-1]) if said.stdout.strip() else {}
        except (OSError, ValueError, subprocess.TimeoutExpired):
            found = {}
    return {test: found[test] if isinstance(found.get(test), str) else "which could not be read" for test in names}


def _case(found) -> bool:
    """Whether `found` is a TestCase defined in a module under tests/."""
    return isinstance(found, type) and issubclass(found, unittest.TestCase) and found.__module__.startswith("tests.")


def _missing(test: str) -> str:
    """Why the dotted name `test` is not a test module under tests/, a TestCase in one, or a test method of one: ""
    where it is one of those."""
    parts = test.split(".")
    if parts[0] != "tests" or len(parts) < 2 or not all(parts):
        return "which is not a test module under tests/"
    for split in range(len(parts), 1, -1):
        try:
            found = importlib.import_module(".".join(parts[:split]))
        except (ImportError, ValueError, TypeError):
            continue
        break
    else:
        return "whose module does not exist"
    if not parts[split - 1].startswith("test"):      # the module found, below any package: test*.py, as modules() lists
        return "which is not a test module under tests/"
    rest, holder = parts[split:], None
    for part in rest:
        if not hasattr(found, part):
            return "which does not exist"
        found, holder = getattr(found, part), found
    if not rest:
        return ""
    if isinstance(found, type):
        return "" if _case(found) else "which is not a TestCase of a test module"
    if not _case(holder):
        return "which is not a method of a TestCase"
    return "" if callable(found) and rest[-1].startswith("test") else "which is not a test method"


UNITTEST = "import unittest\nunittest.main(module=None)\n"      # what `python3 -m unittest` runs
# What a child that runs or lists the tests is given beyond the runner's own environment.
CHILD_ENV = {"SIM_SEEDS": "40", "MUTATING": "1", "PYTHONDONTWRITEBYTECODE": "1"}


def _unittest(cwd: pathlib.Path, timeout: float, args: list) -> tuple:
    """(exit status, output) of one run of unittest in `cwd`, the status None if it timed out."""
    env = dict(os.environ, **CHILD_ENV)
    with subprocess.Popen(_python(UNITTEST) + args, cwd=str(cwd),
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          start_new_session=True) as run:
        try:
            out, _ = run.communicate(timeout=timeout)
            return run.returncode, out.decode(errors="replace")
        except subprocess.TimeoutExpired:
            # Its children go too, so that none is left holding the output open.
            os.killpg(run.pid, signal.SIGKILL)
            out, _ = run.communicate()
            return None, out.decode(errors="replace")


def verdict(status, output: str) -> tuple:
    """What a run of the suite says of its mutant: ("killed", "SURVIVED" or "ERROR", and why)."""
    if status is None:
        return "ERROR", "the run took longer than %d s%s" % (TIMEOUT, AGAIN)
    if status == 0:
        return "SURVIVED", ""
    if status == 1 and FAILED.search(output) and UNIMPORTABLE not in output:
        return "killed", ""
    last = next((line.strip() for line in reversed(output.splitlines()) if line.strip()), "no output")
    return "ERROR", "exit status %d and no test failed, ending %r%s" % (status, last, AGAIN)


def _test_id(method: str, where: str) -> str:
    """A failed test's id as unittest takes it, from the two forms the Python versions print."""
    return where if method == "setUpClass" or where.endswith("." + method) else where + "." + method


def failed_test(output: str):
    """The id of the one test that failed in `output`, as unittest takes it to run that test alone; else None."""
    found = {_test_id(method, where) for method, where in FAILURE_LINE.findall(output)}
    return found.pop() if len(found) == 1 else None


def failures(outputs: list) -> list:
    """Each test that failed in `outputs`, once, with the first line of its error, for a person to read in a log: at
    most NAMED_MOST of them, each cut to NAMED_WIDTH characters, and a last line saying how many more (issue 438)."""
    named = {}
    for output in outputs:
        for found in FAILURE_LINE.finditer(output):
            lines = output[found.end():].split("\n", NAMED_SCAN)[:NAMED_SCAN]
            error = ""
            # Past the rule, which a test's docstring may stand before, and the traceback, whose lines stand in, the first
            # line that stands out.
            for line in lines[lines.index("-" * 70) + 1:] if "-" * 70 in lines else []:
                if line.startswith("=" * 70):
                    break
                if line and line[0] != " " and not line.startswith("Traceback"):
                    error = line
                    break
            named.setdefault(_test_id(*found.groups()), error)
    said = ["%s: %s" % (test, error) if error else test for test, error in named.items()]
    return [line[:NAMED_WIDTH] for line in said[:NAMED_MOST]] + \
        (["and %d more" % (len(said) - NAMED_MOST)] if len(said) > NAMED_MOST else [])


def confirm(output: str, work: pathlib.Path, run, broken, unbroken) -> tuple:
    """Is the failure in `output` the mutant's? ("killed", ""), (UNCONFIRMED, why) or ("ERROR", why).

    The test that failed runs alone twice more in `work`: on the mutant, where it must fail again, and, once `unbroken`
    has put the file back, on the unbroken code, where it must pass; `broken` then breaks it again. Only both tell a
    failure the mutant causes from one already broken and from one caused by load, and both are in the same copy, so
    a test that fails in any copy, with no .git or under the system's temporary directory, fails on both.
    """
    test = failed_test(output)
    if test is None:
        return "ERROR", "the one test that failed cannot be read from the output%s" % AGAIN
    again = verdict(*run(work, only=test))
    unbroken()
    if again[0] == "ERROR":
        return again
    before = verdict(*run(work, only=test))
    broken()
    if before[0] == "ERROR":
        return before
    if again[0] == "killed" and before[0] == "SURVIVED":
        return "killed", ""
    if before[0] != "SURVIVED":
        return UNCONFIRMED, "%s failed on the unbroken code too%s" % (test, MEND)
    return UNCONFIRMED, "%s passed when run again on the mutant%s" % (test, MEND)


class Broken(RuntimeError):
    """A worker's copy no longer holds what the tree does: it is never lent again."""


# Issue 2636: a clone shares its blocks until written, so a run's copies write next to nothing.
def cloner(platform: str = sys.platform, library=None):
    """How a copy of the tree copies a file: by libc's clonefile on macOS, else, or on any failure, by shutil.copy2.
    `library` stands in for libc. Only this file imports ctypes."""
    if platform != "darwin":
        return shutil.copy2
    try:
        import ctypes
        clonefile = (library or ctypes.CDLL(None, use_errno=True)).clonefile
        clonefile.argtypes, clonefile.restype = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32), ctypes.c_int
    except (OSError, AttributeError, ValueError):
        return shutil.copy2

    def cloned(src, dst, *, follow_symlinks=True):
        try:
            if clonefile(os.fsencode(src), os.fsencode(dst), 0) == 0:
                return dst
        except (OSError, AttributeError, ValueError):
            pass
        return shutil.copy2(src, dst, follow_symlinks=follow_symlinks)
    return cloned


CLONE = cloner()


class Trees:
    """The copies of `root` the workers run in: one made for each worker, and lent to one mutant at a time.

    A copy is made once, not for every mutant: hundreds of copies wrote hundreds of gigabytes in an afternoon.
    """

    def __init__(self, root: pathlib.Path, where: str):
        self.root, self.where, self.free = root, where, []

    @contextlib.contextmanager
    def lent(self):
        try:
            work = self.free.pop()      # one step, so no two workers are lent one copy
        except IndexError:
            work = pathlib.Path(tempfile.mkdtemp(dir=self.where)) / "repo"
            walk.copy(self.root, work, CLONE)
        kept = True
        try:
            yield work
        except Broken:
            kept = False
            raise
        finally:
            if kept:
                self.free.append(work)


# Each mutant's text is given its own time, past the file's own, so that Python never takes the bytecode it compiled
# from one mutant, or from the unbroken file, for another of the same size.
STAMPS = iter(range(1, 2 ** 31))     # next() on it is one step, whichever worker asks


def attempt(mutant: tuple, root: pathlib.Path, run, trees: Trees = None, alone: bool = False) -> tuple:
    """Break one rule in a worker's copy of `root` and run the tests there: (outcome, why).

    A failure kills the mutant only once `confirm` shows it is the mutant's. One that is not runs its tests again: a
    pass is SURVIVED, and a second failure not the mutant's is FLAKY. The file's bytes are written back and read
    again before the copy is lent on. `alone`, the mutant run's, holds a mutant to the tests it names: a pass of them
    is an ERROR, NOT_KILLED, and the whole suite never runs after them; a mutant naming none runs it.
    tools/untested.py's edits never run it: a pass of an edit's tests is SURVIVED, and an edit with none is not run
    (decision 2298).
    """
    if trees is None:
        with tempfile.TemporaryDirectory() as where:
            return attempt(mutant, root, run, Trees(root, where), alone)
    name, rel, old, new, *first = mutant
    with trees.lent() as work:
        target = work / rel
        try:
            original = target.read_bytes()
        except OSError as err:
            raise Broken("%s could not be read in this copy: %s" % (rel, err)) from None
        if original != (root / rel).read_bytes():
            raise Broken("%s in this copy is not the tree's: a mutant before this one left it changed" % rel)
        text = original.decode()
        if text.count(old) != 1:
            return "STALE", "the code it mutates has changed"
        mutated, stamp = text.replace(old, new).encode(), os.stat(str(target)).st_mtime_ns

        def put(data: bytes, at: int) -> None:
            try:
                target.write_bytes(data)
                os.utime(str(target), ns=(at, at))
                same = target.read_bytes() == data
            except OSError as err:
                raise Broken("%s could not be written in this copy: %s" % (rel, err)) from None
            if not same:
                raise Broken("%s in this copy does not read back as written" % rel)

        def broken() -> None:
            put(mutated, stamp + next(STAMPS) * 10 ** 9)

        def unbroken() -> None:
            put(original, stamp)
        broken()
        try:
            # A mutant a decision's Boundary row names is held to the tests it lists, alone: one any other test kills
            # would let the row's test look like the one that notices the break (issue 590).
            named = ({"only": first[0]} if name in _held_by_rows(root) else {"first": first[0]}) if first else {}
            # A mutant the tests it names miss ran the whole suite after them, 10 to 21 minutes of a 27-minute leg, and
            # hid the wrong name (2026-11-09): run alone, it is told as an ERROR instead.
            if alone and first:
                named = {"only": first[0]}
            for again in range(2):
                status, output = run(work, **named)
                outcome, why = verdict(status, output)
                # A pass after a failure not shown to be the mutant's is a flaky test, not a wrong name.
                if outcome == "SURVIVED" and alone and first and not again:
                    return "ERROR", NOT_KILLED % ", ".join(first[0])
                if outcome != "killed":
                    return outcome, why
                outcome, why = confirm(output, work, run, broken, unbroken)
                if outcome != UNCONFIRMED:
                    return outcome, why
            return "FLAKY", why
        finally:
            unbroken()


def _held_by_rows(root: pathlib.Path) -> set:
    """The mutants the decision records in `root` name, read once for each root."""
    key = str(root)
    if key not in _ROWS:
        from tools import check_decisions
        _ROWS[key] = check_decisions.held_by_rows(root)
    return _ROWS[key]


_ROWS = {}


def guarded(mutant: tuple, root: pathlib.Path, run, trees: Trees = None) -> tuple:
    """`attempt`, with anything it raises made an ERROR for this mutant, so that the others still report."""
    try:
        return attempt(mutant, root, run, trees, alone=True)
    except Exception as err:    # a failed copy, read or run; never a kill
        return "ERROR", "the run failed with %s: %s%s" % (type(err).__name__, err, AGAIN)


# What a mutant costs a shard, so that the shards are dealt by time and not by count (issue 1314; the Solution
# Architect's item d of 2026-12-02): a run's own start, RUN_WEIGHT, and each test it names, the tenths of a second
# WEIGHTS gives it, measured once and kept as data, or WEIGHT_FLOOR for one it does not list. No clock is read to deal.
WEIGHTS = json.loads((ROOT / "tools" / "mutants_of" / "weights.json").read_text(encoding="utf-8"))
RUN_WEIGHT = 5
WEIGHT_FLOOR = 2


def weight(mutant: tuple, weights: dict = None) -> int:
    """What `mutant` costs a shard, in tenths of a second: RUN_WEIGHT and the weight of each test it names."""
    weights = WEIGHTS if weights is None else weights
    return RUN_WEIGHT + sum(weights.get(test, WEIGHT_FLOOR) for test in (mutant[4] if len(mutant) > 4 else ()))


def deal(mutants: list, count: int, weights: dict = None) -> list:
    """`count` shards of `mutants`, each a list in their order in `mutants`, which hold each once: dealt heaviest first,
    the first of equal weight first, each to the lightest shard so far, the first of equals, so that the heaviest shard
    outweighs the lightest by no more than the heaviest mutant."""
    loads, held = [0] * count, [[] for _ in range(count)]
    weighed = [weight(mutant, weights) for mutant in mutants]
    for place in sorted(range(len(mutants)), key=lambda at: (-weighed[at], at)):
        lightest = min(range(count), key=lambda at: (loads[at], at))
        loads[lightest] += weighed[place]
        held[lightest].append(place)
    return [[mutants[place] for place in sorted(places)] for places in held]


def shard(mutants: list, index: int, count: int) -> list:
    """The mutants `deal` puts in shard `index` of `count`: one of `count` shards, which hold each once."""
    return deal(mutants, count)[index]


def selected(environ, paths: list = (), mutants: list = None) -> tuple:
    """(the mutants this run breaks, the words its summary ends with, how many run at once or None for the default,
    and a shard's share of the baseline for `shared`, or None for a run with no shard), read from MUTANTS_SHARD and
    MUTANTS_SHARDS, or from `paths`, the targets a filtered run is given.

    CI sets both from the matrix, the shard counted from 0. Neither set and no path: every mutant, as a run at a desk.
    With paths, the mutants whose target is one of them, at most FILTER_MOST of them, FILTER_WORKERS at a time, and no
    shard (issue 217). Raises ValueError for one of the pair without the other, a value that is not a whole number, a
    shard outside the count, a shard that holds no mutant, which cannot be told from a list that is broken, a path
    no mutant targets, more than FILTER_MOST mutants, a shard beside a filter, or a mutant that names no test or a
    test that does not exist.
    """
    mutants = MUTANTS if mutants is None else mutants
    problems = unnamed(mutants)
    if problems:
        raise ValueError("\n".join(problems + ["%d mutant(s) name no test, or one that does not exist" % len(problems)]))
    index, count = environ.get("MUTANTS_SHARD"), environ.get("MUTANTS_SHARDS")
    if paths:
        if index is not None or count is not None:
            raise ValueError("MUTANTS_SHARD and a path filter do not mix; unset the shard, or give no path")
        wanted = {re.sub(r"^(\./)+", "", str(pathlib.PurePosixPath(path))) for path in paths}
        untargeted = sorted(wanted - {mutant[1] for mutant in mutants})
        if untargeted:      # a path no mutant targets: a misspelt one, or one with no rule to break
            raise ValueError("no mutant targets %s" % ", ".join(untargeted))
        chosen = [mutant for mutant in mutants if mutant[1] in wanted]
        if len(chosen) > FILTER_MOST:
            raise ValueError("%d mutants target %s; a filtered run breaks at most %d: give fewer paths"
                             % (len(chosen), ", ".join(sorted(wanted)), FILTER_MOST))
        return chosen, ", of %s" % ", ".join(sorted(wanted)), FILTER_WORKERS, None
    if index is None and count is None:
        return mutants, "", None, None
    if not all(isinstance(said, str) and re.fullmatch(r"[0-9]+", said) for said in (index, count)):
        raise ValueError("MUTANTS_SHARD is %r and MUTANTS_SHARDS is %r; set both, to whole numbers, or neither"
                         % (index, count))
    index, count = int(index), int(count)
    if not 0 <= index < count:
        raise ValueError("MUTANTS_SHARD is %d and MUTANTS_SHARDS is %d; the shard is counted from 0, below the count"
                         % (index, count))
    chosen = shard(mutants, index, count)
    if not chosen:
        raise ValueError("shard %d of %d holds no mutant" % (index, count))
    return chosen, ", in shard %d of %d counted from 0" % (index, count), None, (mutants, index, count)


def named(mutants: list) -> tuple:
    """The tests `mutants` name, each once, sorted: what the baseline runs (issue 396)."""
    return tuple(sorted({test for mutant in mutants for test in (mutant[4] if len(mutant) > 4 else ())}))


# Read in a child, in the tree the baseline runs in, by unittest's own loader: the ids of the test methods each name
# holds, an empty list for one that holds none, and null for one it cannot read, or one that holds a test that is not
# a method of a TestCase by its own id, as a doctest a load_tests adds is: such a name runs only whole (issue 398).
LISTING = """import json, sys, unittest
def flat(s):
    return [c for i in s for c in flat(i)] if isinstance(s, unittest.TestSuite) else [s]
def method(c):
    kind = type(c)
    return isinstance(c, unittest.TestCase) and c.id() == "%s.%s.%s" % (kind.__module__, kind.__qualname__,
                                                                      getattr(c, "_testMethodName", ""))
said = []
for name in json.loads(sys.stdin.read()):
    try:
        found = flat(unittest.defaultTestLoader.loadTestsFromName(name))
        said.append([c.id() for c in found] if all(method(c) for c in found) else None)
    except Exception:
        said.append(None)
print(json.dumps(said))
"""


def cases(tests: tuple, root: pathlib.Path) -> tuple:
    """Each test method the dotted names in `tests` hold, as unittest's loader reads them in `root`, in their order,
    each once, so that a class or module named whole is shared among the baseline's parts and does not hold one of
    them. A name read as no test, or as any id that is not a test under tests/, is kept whole, for its own run to
    find; and every name is, where the tree cannot be read at all (issue 396)."""
    return read_cases(tests, root)[0]


def read_cases(tests: tuple, root: pathlib.Path) -> tuple:
    """(`cases`, and whether every name was read method by method: False where any is kept whole)."""
    try:
        listed = subprocess.run(_python(LISTING), cwd=str(root), input=json.dumps(list(tests)),
                                capture_output=True, text=True, timeout=TIMEOUT,
                                env=dict(os.environ, **CHILD_ENV))
        said = json.loads(listed.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        said = None
    if not isinstance(said, list) or len(said) != len(tests):
        return tuple(dict.fromkeys(tests)), False
    found, read = [], True
    for name, ids in zip(tests, said):
        # A module that holds no test, as one of shared helpers, is read as none: nothing of it runs, alone or whole.
        whole = isinstance(ids, list) and all(isinstance(i, str) and i.startswith("tests.") for i in ids)
        found.extend(ids if whole else [name])
        read = read and whole
    return tuple(dict.fromkeys(found)), read


def baseline(mutants: list, root: pathlib.Path, run, workers: int, share: tuple = None) -> list:
    """(exit status, output) of each run of the unbroken tests before anything is broken: the tests `mutants` name,
    method by method, in `workers` parts run at once, so that the baseline is shared among the run's workers and is
    never one run of the whole suite (issue 396). A list that names no test runs the whole suite, once. A shard runs
    its `share` of what every mutant names, which may hold no test, instead (issue 398)."""
    tests = shared(share, root)
    if tests is None:
        tests = cases(named(mutants), root)
        if not tests:
            return [run(root)]
    parts = [tests[at::workers] for at in range(min(workers, len(tests)))]
    if not parts:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(parts)) as pool:
        return list(pool.map(lambda part: run(root, only=part), parts))


def shared(share: tuple, root: pathlib.Path):
    """A shard's share of the baseline, given `share`, (every mutant of the run, the shard, the count of shards): of
    the tests every mutant names, method by method as `cases` reads them in `root`, each `count`-th from the shard's
    place, so that across the shards each runs once, whichever shard's mutants name it, and a shard's share shrinks as
    shards are added (issue 398). Where any name cannot be read method by method, one shard's list cannot be told to
    be another's, so the shard runs all of them, each read as far as it can be, and no named test is left in no
    share. None with no share, and for mutants that name no test."""
    if share is None:
        return None
    every, index, count = share
    tests, read = read_cases(named(every), root)
    if not tests:
        return None
    return tests[index::count] if read else tests


def main(mutants: list = None, root: pathlib.Path = ROOT, run=suite, workers: int = None, where: str = "",
         share: tuple = None) -> int:
    if UNREAD:
        print("\n".join(UNREAD + ["no mutant runs while a file of mutants cannot be read as data (issue 1388)"]))
        return 1
    mutants = MUTANTS if mutants is None else mutants
    workers = workers or min(os.cpu_count() or 1, WORKERS)
    runs = baseline(mutants, root, run, workers, share)
    # A test that fails is told first, since it is a fault whatever else is slow, a part that ran out of time after
    # one failed among them; a part that only ran out of time failed no test that ran, and says so, so that a slow
    # baseline is never read as a red one.
    for status, output in runs:
        outcome, why = verdict(status, output)
        if (status is not None and outcome != "SURVIVED") or (status is None and FAILURE_LINE.search(output)):
            print("the tests fail before anything is broken; a mutant cannot be told from that%s"
                  % (" (%s)" % why if why else ""))
            # Each part stops at its first failure, so there may be more than these.
            for line in failures([said for _, said in runs]):
                print("    " + line)
            return 1
    if any(status is None for status, _ in runs):
        print("the tests the mutants name took longer than %d s before anything was broken, and none that ran failed; no "
              "mutant can be run in that time: name narrower tests in the mutants, or run more workers, then run "
              "python3 -m tools.mutants again" % TIMEOUT)
        return 1
    killed = 0
    # One run to a CPU, and no more than WORKERS: each holds a copy of the tree and runs the suite in it. map() hands
    # the results back in the order of `mutants`, however the runs finish.
    with tempfile.TemporaryDirectory() as made, \
            concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        trees = Trees(root, made)
        results = pool.map(lambda mutant: guarded(mutant, root, run, trees), mutants)
        for mutant, (outcome, why) in zip(mutants, results):
            print("%-9s %s%s" % (outcome, mutant[0], " (%s)" % why if why else ""), flush=True)
            killed += outcome == "killed"
    print("%d of %d mutants killed%s" % (killed, len(mutants), where))
    return 0 if killed == len(mutants) else 1


# On a pull request the shards decline and pass: on 2026-11-09 they were 77% of the runner minutes, about three quarters
# of them on pull requests, and in 94 pull-request runs they caught what the tests did not in 3, and 49 ran on a baseline
# already red. The merge group runs what its change reaches, and a builder still owes the desk run. The event is the runner's
# own GITHUB_EVENT_NAME: the shard job's env is held to MUTANTS_SHARD and MUTANTS_SHARDS alone (tools/check_workflows.py).
DECLINED = "pull_request"


def front(environ, paths: list, run=suite, root: pathlib.Path = ROOT, mutants: list = None, groups: list = None,
          git=reached.git) -> int:
    """`python3 -m tools.mutants [PATH...]`: the run `selected` reads from `environ` and `paths`, as `main` runs it; on a
    pull request, nothing, and it passes. On a merge group, only the mutants tools/reached.py selects."""
    if environ.get("GITHUB_EVENT_NAME") == DECLINED:
        print("the mutants decline on a pull request and pass: the merge group runs every shard, and the desk run is "
              "the builder's")
        return 0
    try:
        chosen, where, at_once, share = selected(environ, paths, mutants)
    except ValueError as err:
        print(err)
        return 1
    if environ.get("GITHUB_EVENT_NAME") == "merge_group":
        if groups is None:
            groups = GROUPS if mutants is None else [("tools/mutants.py", mutants)]
        picked, why, every = _reached(environ, root, groups, git)
        if picked is None:
            print("selection (issue 1583): every mutant (%s)" % why)
        else:
            # Each shard deals every mutant and keeps those picked, so one whose selection failed runs more, never less.
            print("selection (issue 1583): %d of %d mutants, %d of this shard's %d" % (
                len(picked), every, sum(mutant in picked for mutant in chosen), len(chosen)))
            chosen = [mutant for mutant in chosen if mutant in picked]
            share = None    # each shard's baseline is its own mutants' tests: an empty shard leaves none unrun
            if not chosen:      # an empty shard passes (issue 1583)
                print("this shard holds none of them, and passes")
                return 0
    return main(chosen, root, run, workers=at_once, where=where, share=share)


def _reached(environ, root: pathlib.Path, groups: list, git) -> tuple:
    """(the set of mutants picked or None for every one, a code for why, how many there are in all)."""
    try:
        picked, why = reached.selection(environ, root, groups, git)
        return None if picked is None else set(picked), why, sum(len(each) for _, each in groups)
    except Exception as err:    # NOSONAR: any fault in the selection runs every mutant (issue 1583)
        return None, "selection_failed:" + type(err).__name__, None


if __name__ == "__main__":
    sys.exit(front(os.environ, sys.argv[1:]))
