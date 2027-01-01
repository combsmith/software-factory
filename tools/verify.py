"""One command: everything the required check will run. `make verify`.

`make fast` runs the same checks and every test but the seeded simulation. `make checks` runs the checks alone, half a
minute, and is what a session's hooks run after an edit and before a stop (`tools/hooks/after_edit.py`,
`tools/hooks/before_stop.py`), and what the desk owes with the mutants of the files a change touches; the tests are CI's.
After the checks it prints one note that fails nothing, `tools/desk.py`'s size (`desk_note`), at a desk alone.
`make tests` runs the tests alone, and prints first what verify says of the records and of the fake GitHub. Then it runs
the simulators' tests it held a second time, in a process of their own, at the seeds the merge group's mutant shards run
them on (`seeded`), so that a case whose only witness lies past those seeds fails at the pull request (issue 1503).

CI runs `make checks-first`, the checks that run no Role code, in a step of its own, then `make checks`, then `make
tests`, in legs, each told CHECKS_SHARD and CHECKS_SHARDS by its matrix, so that across the legs every test runs once
and no leg nears the step's limit. A failed check ends the job before any test runs. Neither set: every test, as at a
desk.

The Makefile runs this file in Python's isolated mode, without site, so the repo's top is put on the path here, after
the standard library: a file at the top named as one of its modules is never imported in its place. `make verify` runs
the checks here and the tests in a process of their own (`tested`), and no test module is imported in this one, so a
test module that ends its process at import ends only the tests' process, and the checks' verdict is still the answer
(issue 1050).
"""
from __future__ import annotations

import ast
import importlib
import importlib.machinery
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))      # after the standard library: a file at the top never stands in for one of its modules

# Each check, by its name, its module of tools/ and its function. Each runs in a process of its own (`answers`), and
# this one imports none of them: a check whose code ends its process, or forges its answer, can blind only itself
# (issue 1377).
CHECKS = [
    ("schemas and examples", "check_examples", "run"),
    ("lifecycle", "check_lifecycle", "run"),
    ("authority", "check_authority", "run"),
    ("apps", "check_apps", "run"),
    ("rulesets", "check_rulesets", "run"),
    ("kernel purity", "check_purity", "run"),
    ("guards purity", "check_purity", "guards"),
    ("trials", "check_trials", "run"),
    ("release", "check_release", "run"),
    ("repo", "check_repo", "run"),
    ("workflows", "check_workflows", "run"),
    ("writes", "check_writes", "run"),
    ("context", "check_context", "run"),
    ("decision records", "check_decisions", "run"),
    ("mutant texts", "check_decisions", "stale"),
    ("prose", "check_prose", "run"),
    ("gate sets", "check_gate_sets", "run"),
]
# What imports a module by a name worked out as it runs: a check that holds one is never read as closed.
DYNAMIC = frozenset(("__import__", "import_module", "importlib", "imp", "pkgutil", "runpy", "zipimport"))
# The mutation runner, whose import closure over tools/ is held once it is protected, so that no file a push can change
# decides which mutants it runs (issue 1388). It loads the tests by name and runs them, so only the list is asked of it.
RUNNER, RUNNER_FILE = "tools.mutants", "tools/mutants.py"
# What runs text as code, and the builtins every module holds them in: called by its own name, imported under another
# or reached as an attribute of builtins, it is never read as closed (issue 2429).
RUNS_TEXT = frozenset(("exec", "eval", "compile", "__builtins__"))
# What starts a process, which a protected check may do only to run git (`_started`): a module imported, a function of
# os, and every name of subprocess but these, which start nothing. The modules include the standard library's that
# start one inside a function they offer (Carbon on #1434); one missed is for review.
STARTS = ("multiprocessing", "runpy", "concurrent.futures", "pty", "asyncio", "_posixsubprocess", "ctypes", "webbrowser",
          "pydoc", "pipes", "mailcap", "platform", "imaplib", "uuid", "socketserver", "http.server", "venv",
          "_osx_support", "_aix_support", "_bootsubprocess")
OS_STARTS = ("system", "popen", "putenv", "unsetenv", "startfile", "exec", "spawn", "posix_spawn", "fork")
# What changes a mapping it is called on, as os.environ is changed.
CHANGES = ("update", "setdefault", "pop", "popitem", "clear", "__setitem__", "__delitem__", "__ior__")
# What holds names of its own, read inside it: a name bound there is not its holder's.
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
STARTS_NOTHING = frozenset(("CalledProcessError", "CompletedProcess", "DEVNULL", "PIPE", "STDOUT", "SubprocessError",
                            "TimeoutExpired"))
# The words subprocess.run may be given beside git's list; `env` only with a path shutil.which found, since a literal
# "git" is looked up on the PATH that `env` sets.
GIT_WORDS = frozenset(("capture_output", "check", "cwd", "encoding", "errors", "input", "stderr", "stdin", "stdout",
                       "text", "timeout", "universal_newlines"))
# Where a check's process finds the standard library, ahead of the tree it appends: a module found here is never a
# file of the tree, whatever file of that name the tree holds (Claude's security read).
STANDARD = [os.path.dirname(os.__file__), os.path.join(os.path.dirname(os.__file__), "lib-dynload")]
DRAIN_SECONDS = 5       # for a stopped check's pipes to close, which a process it started may hold open
EARLY = 2               # what `failed` says when a check that runs no Role code failed: nothing else was started
CHECK_SECONDS = 180     # for every check of a phase to answer, within the step's four minutes
# How a check's process gives its answer: its last line of output, this, then {"check": its name, "problems": [...]}.
ANSWER = "verify: the check answers "
# The test modules `make fast` leaves out, each of which runs the seeded simulation. `make verify` runs them all.
SLOW = ("test_simulator", "test_issue_simulator", "test_reasons")
# How the merge group's mutant shards run every test (tools/mutants.py, `_unittest`): on the first 40 seeds, marked as
# the mutation check. A case of the seeded simulation first met past seed 40 is met there by no seed, and fails every
# merge group though it passed the pull request's 300 (issue 1503), so `make tests` runs the tests of SLOW again so.
AS_THE_SHARDS = {"SIM_SEEDS": "40", "MUTATING": "1"}
# What a test costs a leg, so the legs are dealt by time, not place (issue 2649): its tenths of a second in
# WEIGHTS_FILE, else LEG_FLOOR. A test of SLOW runs 300 seeds, then 40, so weighs 8.5 rows: SEEDED_HALVES halves.
WEIGHTS_FILE = ROOT / "tools" / "mutants_of" / "weights.json"
LEG_FLOOR = 2
SEEDED_HALVES = 17
# What a leg prints after its tests for `tools/weigh.py` (issue 2651): each test's milliseconds from the end of the
# one before, so setup counts, from TIMED_MS. SEEDED_TOOK is the second run's. No deal reads them.
TOOK = "verify: the tests took "
SEEDED_TOOK = "verify: on the shards' seeds the tests took "
TIMED_MS = 1000


class Timed(unittest.TextTestResult):
    """A TextTestResult that keeps, in `took`, each test's milliseconds from the end of the one before."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.took, self._since = {}, time.monotonic()

    def stopTest(self, test):
        super().stopTest(test)
        now = time.monotonic()
        self.took[test.id()] = round((now - self._since) * 1000)
        self._since = now


def took(said: str, result) -> None:
    """Print `said` and the times of `result`'s tests of TIMED_MS or more, as one line of JSON, flushed."""
    timed = vars(result).get("took", {})        # a result a test fakes keeps none
    print(said + json.dumps({test: ms for test, ms in sorted(timed.items()) if ms >= TIMED_MS}), flush=True)


def check(entry: tuple):
    """The function an entry of CHECKS names, imported: in the check's own process, or in a test."""
    _, module, function = entry
    return getattr(importlib.import_module("tools." + module), function)


def answered(name: str) -> int:
    """Run the check `name` in this process, and print its answer as the last line: `verify --check NAME`."""
    entry = next(e for e in CHECKS if e[0] == name)
    problems = check(entry)()
    sys.stdout.flush()      # a line the check left open is closed first, so the answer stands on a line of its own
    print("\n" + ANSWER + json.dumps({"check": name, "problems": problems}), flush=True)
    return 0


def answers(checks: list) -> dict:
    """{name: (exit, output, errors)} of each check, run together, each in a process of its own, isolated as this one
    is and told nothing but its name. Its bytecode is written to and read from a folder outside the tree, never a
    __pycache__ a push could hold, and one that has not answered by CHECK_SECONDS is stopped."""
    cache = tempfile.mkdtemp(prefix="verify-bytecode-")
    if pathlib.Path(cache).resolve() == ROOT or ROOT in pathlib.Path(cache).resolve().parents:   # TMPDIR in the tree
        shutil.rmtree(cache, ignore_errors=True)
        return {name: (None, "", "its bytecode folder would be %s, inside the tree" % cache) for name, _, _ in checks}
    started = {}
    try:
        for name, _, _ in checks:
            started[name] = subprocess.Popen([sys.executable, "-I", "-S", "-X", "pycache_prefix=" + cache,
                                              str(ROOT / "tools" / "verify.py"), "--check", name],
                                             cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE)
        out, until = {}, time.monotonic() + CHECK_SECONDS
        for name, process in started.items():
            try:
                said, errors = process.communicate(timeout=max(1.0, until - time.monotonic()))
                code = process.returncode
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    said, errors = process.communicate(timeout=DRAIN_SECONDS)
                except subprocess.TimeoutExpired:
                    said, errors = b"", b""
                code, errors = "on a timeout", errors + b"\nit gave no answer within %d seconds" % CHECK_SECONDS
            out[name] = (code, said.decode("utf-8", "replace"), errors.decode("utf-8", "replace"))
        return out
    finally:
        for process in started.values():
            if process.returncode is None:      # one started before another could not be: never left running
                process.kill()
        shutil.rmtree(cache, ignore_errors=True)


def phase_one(checks: list, root: pathlib.Path = ROOT) -> list:
    """The entries of `checks` that run no Role code: each whose whole import closure, read through ast and never run,
    is on the protected list of config/hooks.json. They answer, and pass, before any other check starts (issue 1377).
    The list decides, not a check's name: a check whose closure leaves it, or cannot be read, runs later. Raises
    ValueError when the list cannot be read, since then no check can be told to run no Role code."""
    held = _held(root)
    return [entry for entry in checks if _leaves("tools." + entry[1], held, root) is None]


def unclosed(checks: list, root: pathlib.Path = ROOT) -> list:
    """Why a protected check could run a file a push can change: for each check whose own file is protected, the file
    of tools/ its import closure reaches that is not, an import of tools/ it cannot follow, or a file of it that starts
    a process but git (`_started`); and, once the runner is protected, the file of tools/ its closure reaches that is
    not, or its import from outside tools/. Verify fails on any before the first phase, so a protected check never
    moves later in silence (issue 1377). Raises ValueError when the list cannot be read."""
    held, why = _held(root), []
    for _, module, _ in checks:
        leaves = _leaves("tools." + module, held, root, "tools/") if held("tools/%s.py" % module) else None
        if leaves and leaves not in why:
            why.append(leaves)
    leaves = _leaves(RUNNER, held, root, "tools/", checked=False) if held(RUNNER_FILE) else None
    if leaves and leaves not in why:
        why.append(leaves)
    return why


def _held(root: pathlib.Path):
    """Whether a path of the repo is on the protected list of config/hooks.json, as a function of the path. Raises
    ValueError when the list cannot be read."""
    from tools.hooks import protected      # protected itself; it imports none of the checks
    try:
        listed = protected.entries(protected.load(root / "config" / "hooks.json")["protected"])
    except Exception as err:       # noqa: BLE001 -- a list that cannot be read fails, never sorts every check later
        raise ValueError("the protected list of config/hooks.json cannot be read (%s)" % type(err).__name__)
    return lambda rel: any(whole.match(rel.casefold()) for _, _, _, whole in listed)


def _leaves(start: str, held, root: pathlib.Path, within: str = "", checked: bool = True):
    """None when every file of the repo that importing the module `start` runs is held; else why not, naming the file.
    Given `within`, only the files under it are followed. An import relative to its package, or of `*`, leaves. Unless
    `checked` is False, as for the runner, so does a file that imports by a name worked out as it runs, runs text as
    code, or starts a process but git. When it is False, so does an import from outside `within` with no
    function on its way (issue 1623)."""
    from tools import walk      # after ROOT joins the path; it bounds what ast.parse is given (issue 1537)
    found = _found(start, root)
    if len(found) != start.count(".") + 1:
        return "%s cannot be found" % start
    seen, todo = {}, [(rel, "", True) for rel in found]
    while todo:
        rel, by, top = todo.pop()
        if rel in seen and (seen[rel] or not top) or not rel.startswith(within):
            continue
        seen[rel] = top
        if not held(rel):
            return "%s imports %s, which is not on the protected list" % (by, rel) if by else \
                "%s is not on the protected list" % rel
        try:
            tree = walk.parse((root / rel).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError, SyntaxError):
            return "%s cannot be read" % rel
        started = _started(tree) if checked else None
        if started:
            return "%s starts a process by %s; a protected check starts only git, as subprocess.run([\"git\", ...])" \
                % (rel, started)
        upper = {id(node) for node in _top(tree)} if top else set()
        for node in ast.walk(tree):
            at_top = id(node) in upper
            if isinstance(node, ast.ImportFrom) and (node.level or "*" in [a.name for a in node.names]) \
                    or checked and isinstance(node, ast.Attribute) and node.attr in DYNAMIC \
                    or checked and isinstance(node, ast.Name) and (node.id in DYNAMIC or node.id in RUNS_TEXT):
                return "%s imports by a name worked out as it runs, relative to its package or of *, or runs text " \
                       "as code, so its imports cannot be followed" % rel
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] + [node.module + "." + a.name for a in node.names] if isinstance(node, ast.ImportFrom) \
                else []
            for at, name in enumerate(names):
                parts = name.split(".")
                if checked and (any(part in DYNAMIC for part in parts) or parts[0] == "builtins"):
                    return "%s imports %s, so its imports cannot be followed" % (rel, name)
                # A module the tree does not hold is found only on a path the check changed (issue 2430); a name
                # imported from a module may be an attribute of it, so only the module is asked.
                if checked and (at == 0 or isinstance(node, ast.Import)) and not _standard(parts[0]) \
                        and not _placed(name, root):
                    return "%s imports %s, which no file of the tree holds, so its imports cannot be followed" \
                        % (rel, name)
                if not checked and at_top and not _standard(parts[0]) and parts[0] != within.rstrip("/"):
                    return "%s imports %s, which is outside %s" % (rel, name, within)
                if not _standard(parts[0]):
                    todo += [(found, rel, at_top) for found in _found(name, root)]
    return None


def _top(tree):
    """The nodes of `tree` outside every function."""
    todo = [tree]
    while todo:
        node = todo.pop()
        yield node
        todo += [child for child in ast.iter_child_nodes(node)
                 if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))]


def _started(tree):
    """What in `tree` starts a process, as its source names it, or None. A process is started only to run git, by
    subprocess.run given a list whose first item is "git", or a name bound once in its function, or in the file, to
    shutil.which("git"), given nothing else by position and no word but GIT_WORDS. sys.executable, an import of a
    module of STARTS, a function of os or posix that starts one or sets the environment, a write to os.environ or
    os.environb, and
    any other name of subprocess, called or not, are each a start. Read in good faith: a call by another name, made
    where it runs, is not seen (record 0215)."""
    allowed = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call) and _runs_git(node, tree)}
    written = _writes(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            name = "%s.%s" % (node.value.id, node.attr)
            if name == "sys.executable" or node.value.id in ("os", "posix") and _os_start(node.attr) \
                    or node.value.id == "subprocess" and node.attr not in STARTS_NOTHING and id(node) not in allowed:
                return name
            if node.value.id in ("os", "posix") and node.attr in ("environ", "environb") and id(node) in written:
                return "a write to %s" % name
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if any(alias.name == m or alias.name.startswith(m + ".") for m in STARTS):
                    return "import %s" % alias.name
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            for alias in node.names:
                whole = node.module + "." + alias.name
                if any(n == m or n.startswith(m + ".") for m in STARTS for n in (node.module, whole)) \
                        or whole == "sys.executable" or node.module in ("os", "posix") and _os_start(alias.name) \
                        or node.module in ("os", "posix", "sys") and alias.name == "*" \
                        or node.module in ("os", "posix") and alias.name in ("environ", "environb") \
                        or node.module == "subprocess" and alias.name not in STARTS_NOTHING:
                    return "from %s import %s" % (node.module, alias.name)
    return None


def _os_start(name: str) -> bool:
    """Whether os.`name` starts a process."""
    return name in OS_STARTS[:5] or name.startswith(OS_STARTS[5:])


def _writes(tree) -> set:
    """The ids of the nodes of `tree` written through: one rebound, deleted or set by an operator, one whose item is
    set or deleted, and one a method that changes it is called on. Read once for the file, not for each node."""
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load):
            out.add(id(node))
        if isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load) \
                or isinstance(node, ast.Attribute) and node.attr in CHANGES:
            out.add(id(node.value))
    return out


def _runs_git(call, tree) -> bool:
    """Whether `call` is subprocess.run given, first, a list that starts with "git" or with a name bound once, in the
    function that holds the call or else in the file, to shutil.which("git"), and nothing that changes the program:
    nothing more by position, and no word but GIT_WORDS, or `env` beside a path shutil.which found."""
    func = call.func
    if not (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "subprocess"
            and func.attr == "run" and len(call.args) == 1 and isinstance(call.args[0], ast.List) and call.args[0].elts):
        return False        # a second argument by position is bufsize, then executable, and later shell
    first = call.args[0].elts[0]
    if any(word.arg not in GIT_WORDS and not (word.arg == "env" and isinstance(first, ast.Name))
           for word in call.keywords):
        return False
    if isinstance(first, ast.Constant):
        return first.value == "git"
    if not isinstance(first, ast.Name):
        return False
    if any(isinstance(node, (ast.Global, ast.Nonlocal)) and first.id in node.names for node in ast.walk(tree)):
        return False        # a scope that names it so binds it in another
    scope = tree
    for node in ast.walk(tree):
        if isinstance(node, SCOPES) and _binds(node, first.id) and _holds(node, call):
            scope = node        # the innermost such function, since ast.walk reads an outer one first
    if isinstance(scope, ast.ClassDef):
        return False        # a class's names reach its own body, never its methods': not followed
    bound = _binds(scope, first.id)
    try:
        return len(bound) == 1 and isinstance(bound[0], ast.Assign) and len(bound[0].targets) == 1 \
            and ast.dump(bound[0].value) == ast.dump(ast.parse('shutil.which("git")', mode="eval").body)
    except RecursionError:      # a value too deep for ast.dump is no `shutil.which("git")` (issue 1537)
        return False


# A match statement's captures, which bind a name by a plain string (Python 3.10 and later).
MATCHED = tuple(getattr(ast, kind) for kind in ("MatchAs", "MatchStar", "MatchMapping") if hasattr(ast, kind))


def _holds(scope, call) -> bool:
    """Whether `call` is read inside `scope`: in its body, never its defaults, decorators, bases or annotations."""
    return any(inner is call for part in _inside(scope) if not isinstance(part, ast.arg) for inner in ast.walk(part))


def _inside(scope) -> list:
    """What `scope` reads in its own names: a function's arguments and body; a class's or a file's body."""
    if not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        return list(scope.body)
    args = scope.args
    named = [arg for arg in args.posonlyargs + args.args + args.kwonlyargs + [args.vararg, args.kwarg] if arg]
    return named + (scope.body if isinstance(scope.body, list) else [scope.body])


def _outside(node) -> list:
    """What a function, lambda or class reads in the names of the scope that holds it: its decorators, bases,
    defaults and annotations."""
    out = list(getattr(node, "decorator_list", [])) + list(getattr(node, "bases", [])) \
        + [word.value for word in getattr(node, "keywords", [])]
    if not isinstance(node, ast.ClassDef):
        args = node.args
        out += args.defaults + [default for default in args.kw_defaults if default is not None]
        out += [arg.annotation for arg in args.posonlyargs + args.args + args.kwonlyargs + [args.vararg, args.kwarg]
                if arg and arg.annotation]
        out += [node.returns] if getattr(node, "returns", None) else []
    return out


def _own(scope) -> list:
    """The nodes `scope` reads in its own names: under it, but not inside a function, lambda or class it holds, whose
    own name and outside are its holder's."""
    nodes = _inside(scope)
    for node in nodes:      # read as it grows, so the nodes come in the order of the source, outer first
        if not isinstance(node, ast.arg):       # an argument's annotation is its holder's (`_outside`)
            nodes += _outside(node) if isinstance(node, SCOPES) else list(ast.iter_child_nodes(node))
    return nodes


def _binds(scope, name: str) -> list:
    """Each node of `scope`'s own names (`_own`) that binds `name`: an assignment, a target of any kind, an argument,
    an import, a def or class, an error's name or a match capture. A global or nonlocal statement, which binds it in
    another scope, fails `_runs_git` before this is asked."""
    out = []
    for node in _own(scope):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            out.append(node)
        elif isinstance(node, ast.Name) and node.id == name and not isinstance(node.ctx, ast.Load) \
                or isinstance(node, ast.arg) and node.arg == name \
                or isinstance(node, ast.alias) and (node.asname or node.name.split(".")[0]) == name \
                or isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name \
                or isinstance(node, ast.ExceptHandler) and node.name == name \
                or isinstance(node, MATCHED) and name in (getattr(node, "name", None), getattr(node, "rest", None)):
            out.append(node)
    return [node for node in out if not (isinstance(node, ast.Name) and _assigned(node, out))]


def _assigned(name, nodes: list) -> bool:
    """Whether the target `name` is one of an assignment among `nodes`, counted as that assignment."""
    return any(isinstance(n, ast.Assign) and any(t is name for t in n.targets) for n in nodes)


def _found(name: str, root: pathlib.Path) -> list:
    """The files of the repo that importing `name` runs, each package's `__init__.py` before what it holds. A package
    comes before a module of its name, as Python finds them: a file beside it, which is never imported, is not one."""
    parts, files = name.split("."), []
    for at in range(1, len(parts) + 1):
        base = root.joinpath(*parts[:at])
        found = base / "__init__.py" if (base / "__init__.py").is_file() else base.with_suffix(".py")
        if not found.is_file():
            continue
        files.append(found.relative_to(root).as_posix())
        if found.name != "__init__.py":     # a module holds no module: what follows its name is an attribute
            break
    return files


def _placed(name: str, root: pathlib.Path) -> bool:
    """Whether the tree holds the module `name`: a file for it or for a module above it, or a folder, which Python
    imports as a package of no file."""
    found = _found(name, root)
    return root.joinpath(*name.split(".")).is_dir() or bool(found) and (
        len(found) == name.count(".") + 1 or not found[-1].endswith("/__init__.py"))


def _standard(name: str) -> bool:
    """Whether a check's process finds the top-level module `name` in the standard library, ahead of the tree."""
    return name in sys.builtin_module_names or importlib.machinery.PathFinder.find_spec(name, STANDARD) is not None


def problems_of(name: str, answer) -> list:
    """The problems a check's process answered: those its last line gives, when it ended 0 and that line is its answer
    to this check, a list of sentences. Anything else, no answer among it, is its problem."""
    if answer is None:
        return ["the check gave no answer"]
    code, said, errors = answer
    lines = said.splitlines()
    last = lines[-1] if lines else ""
    try:
        given = json.loads(last[len(ANSWER):]) if last.startswith(ANSWER) else None
    except (ValueError, RecursionError):
        given = None
    whole = isinstance(given, dict) and set(given) == {"check", "problems"} and given["check"] == name \
        and isinstance(given["problems"], list) and all(isinstance(p, str) for p in given["problems"])
    if code != 0 or not whole:
        tail = [line for line in (lines + errors.splitlines()) if line.strip()][-5:]
        return ["the check's process ended %s without its answer" % code] + tail
    return given["problems"]


def failed(checks: list, ran=answers, first=phase_one) -> int:
    """Run each check, print what it found, and say whether any found a problem: 0 if none did, else 1, or EARLY if
    one that runs no Role code did, which run first, or none of them can be told. A check that gives no answer has
    found one. After EARLY nothing that runs Role code has started, and `main` starts nothing more."""
    early = led(checks, ran, first)
    if early is None:
        print("%-22s %s" % ("role code", "not run, since a check that runs none failed"))
        return EARLY
    return 1 if told([entry for entry in checks if entry not in early], ran) else 0


def led(checks: list, ran=answers, first=phase_one):
    """Run the entries of `checks` that run no Role code, alone, and print what each found: those entries if all
    passed, else None. That none of them can be told, or that none runs no Role code, fails too; and before any runs,
    that a protected check's import closure over tools/ leaves the protected list or starts a process but git
    (`unclosed`), its first answer."""
    try:
        leaving = unclosed(checks)
    except ValueError as err:
        leaving = [str(err)]
    print("%-22s %s" % ("closure", "FAILED" if leaving else "ok"), flush=True)
    for why in leaving:
        print("    " + why)
    if leaving:
        return None
    try:
        early = first(checks)
    except ValueError as err:
        print("%-22s %s\n    %s" % ("phases", "FAILED", err))
        return None
    if not early:
        print("%-22s %s\n    %s" % ("phases", "FAILED", "no check runs first: none has its whole import closure on "
                                                         "the protected list"))
        return None
    return None if told(early, ran) else early


def told(checks: list, ran=answers) -> bool:
    """Run `checks` at once, print what each found, and say whether any found a problem."""
    said, any_failed = ran(checks) if checks else {}, False
    for name, _, _ in checks:
        problems = problems_of(name, said.get(name))
        print("%-22s %s" % (name, "ok" if not problems else "FAILED"), flush=True)
        for p in problems:
            print("    " + p)
        any_failed = any_failed or bool(problems)
    return any_failed


def unverified(rules: list) -> None:
    """Print each rule of the fake GitHub that no trial has grounded. It fails nothing (design, section 4.5)."""
    print("%-22s %d unverified" % ("fake GitHub", len(rules)))
    for rule in rules:
        print("    unverified: " + rule)


def _modules(tests) -> set:
    found = set()
    for item in tests:
        found |= _modules(item) if isinstance(item, unittest.TestSuite) else {type(item).__module__}
    return found


def _tests(tests) -> list:
    return [test for item in tests for test in _tests(item)] if isinstance(tests, unittest.TestSuite) else [tests]


def weights() -> dict:
    """The weights of WEIGHTS_FILE; none when it is no object, which deals each leg by place."""
    try:
        read = json.loads(WEIGHTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):      # a push may write anything there
        return {}
    return read if isinstance(read, dict) else {}


def leg_weight(test, weights: dict) -> int:
    """What `test` costs a leg, in halves of a tenth of a second. A class's or a module's row weighs none of its
    tests."""
    row = weights.get(test.id())
    if type(row) is not int or row < 1:     # a bool or a negative too
        return 2 * LEG_FLOOR
    return row * (SEEDED_HALVES if type(test).__module__ in {"tests." + name for name in SLOW} else 2)


def dealt(tests: list, count: int, weights: dict) -> list:
    """`count` legs of `tests`, in their order, which hold each once: heaviest first, each to the lightest leg so far,
    ties to the first, as `tools/mutants.py`'s `deal`. With no weights, each `count`-th test from a leg's place."""
    loads, held = [0] * count, [[] for _ in range(count)]
    weighed = [leg_weight(test, weights) for test in tests]
    for place in sorted(range(len(tests)), key=lambda at: (-weighed[at], at)):
        lightest = min(range(count), key=lambda at: (loads[at], at))
        loads[lightest] += weighed[place]
        held[lightest].append(place)
    return [[tests[place] for place in sorted(places)] for places in held]


def suite(fast: bool, share: tuple = None, given: dict = None) -> unittest.TestSuite:
    """Every test module under tests/, at any depth; when fast, all but those in SLOW. Given `share`, (a leg, the count
    of legs), the leg's tests as `dealt` deals them by `given`, or by `weights` when none is given."""
    whole = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    if share is not None:
        index, count = share
        return unittest.TestSuite(dealt(_tests(whole), count, weights() if given is None else given)[index])
    if not fast:
        return whole
    slow = {"tests." + name for name in SLOW}
    return unittest.TestSuite(item for item in whole if not _modules(item) & slow)


def leg(environ) -> tuple:
    """(this leg, the count of legs) from CHECKS_SHARD and CHECKS_SHARDS, which CI's matrix sets, counted from 0; None
    when neither is set. Raises ValueError for one without the other, a value that is not a whole number, or a leg
    outside the count, which could leave tests in no leg."""
    index, count = environ.get("CHECKS_SHARD"), environ.get("CHECKS_SHARDS")
    if index is None and count is None:
        return None
    if not all(isinstance(said, str) and re.fullmatch(r"[0-9]+", said) for said in (index, count)):
        raise ValueError("CHECKS_SHARD is %r and CHECKS_SHARDS is %r; set both, to whole numbers, or neither"
                         % (index, count))
    if not 0 <= int(index) < int(count):
        raise ValueError("CHECKS_SHARD is %s and CHECKS_SHARDS is %s; the leg is counted from 0, below the count"
                         % (index, count))
    return int(index), int(count)


def notes() -> list:
    """What `verify` says of the records before the tests: what they were compared with, and how many Boundary rows
    name no mutant yet (issue 590)."""
    from tools import check_decisions       # the tests' process alone imports a check here
    return ["%-22s %s" % ("decision base", check_decisions.described()),
            "%-22s %s" % ("boundary mutants", check_decisions.unnamed())]


def desk_note() -> str:
    """`tools/desk.py`'s note on about the size the Factory will count the branch at, which `make checks` prints after
    the checks have answered (issue 1109). It is imported here alone, late, and whatever it raises, an exit among
    them, is the note's: it never changes what make checks answers. Each git it runs has a timeout."""
    try:
        from tools import desk      # late: a fault in it is the note's, never the checks'
        return desk.size()
    except BaseException as err:    # NOSONAR: an exit too; the note never decides make checks' answer
        return "no note: it raised %s" % type(err).__name__


def quiet(stream) -> None:
    """Once the note failed to write to `stream`, writes out what the checks left held in it; only where that fails too
    (a closed pipe) points the stream's file at the null device, so the flush at exit, which tries again what is still
    held, finds nothing closed and cannot change make checks' answer."""
    try:
        stream.flush()      # a failure that is no closed pipe, an encoding say, leaves the checks' output to go out
        return
    except BaseException:       # NOSONAR: a closed pipe; the note never decides make checks' answer
        pass
    try:
        fd = stream.fileno()
        null = os.open(os.devnull, os.O_WRONLY)
        if null != fd:      # the null device took the stream's own number, closed already: it is left as it is
            os.dup2(null, fd)
            os.close(null)
    except BaseException:       # NOSONAR: a stream with no file too; the note never decides make checks' answer
        pass


def _alone(args: list, env: dict) -> int:
    """The exit of this file run with `args` in a process of its own, isolated as this one is, with `env`."""
    sys.stdout.flush()      # what this process printed goes out before what that one prints, on a pipe too
    return subprocess.run([sys.executable, "-I", "-S", str(ROOT / "tools" / "verify.py")] + args,
                          cwd=str(ROOT), env=env, check=False).returncode


def tested(fast: bool, share: tuple = None) -> int:
    """The exit of the tests, run in a process of their own, isolated as this one is, told the leg this one read, or
    none: a test module that ends that process can end only the tests' verdict."""
    env = {k: v for k, v in os.environ.items() if k not in ("CHECKS_SHARD", "CHECKS_SHARDS")}
    if share is not None:
        env.update(CHECKS_SHARD=str(share[0]), CHECKS_SHARDS=str(share[1]))
    return _alone(["--tests"] + (["--fast"] if fast else []), env)


def simulated(tests) -> list:
    """The ids of the tests of the modules in SLOW among `tests`, in their order: a leg's own, or none when fast."""
    held = {"tests." + name for name in SLOW}
    return [test.id() for test in _tests(tests) if type(test).__module__ in held]


def seeded(names: list) -> int:
    """The exit of the tests `names` run again in a process of their own, as the merge group's mutant shards run them,
    with AS_THE_SHARDS set; 0, and no process, when there are none."""
    if not names:
        return 0
    return _alone(["--as-the-shards"] + names, dict(os.environ, **AS_THE_SHARDS))


def main(argv: list, environ=None) -> int:
    if argv[:1] == ["--check"] and len(argv) == 2:      # one check's own process, which `answers` starts
        return answered(argv[1])
    if argv[:1] == ["--as-the-shards"]:     # the simulators' second run, which `seeded` starts: these tests alone
        print("%-22s %d tests again on %s seeds, as the mutant shards run them" % ("simulators", len(argv) - 1,
                                                                               os.environ.get("SIM_SEEDS")), flush=True)
        again = unittest.TextTestRunner(verbosity=1, resultclass=Timed).run(
            unittest.defaultTestLoader.loadTestsFromNames(argv[1:]))
        took(SEEDED_TOOK, again)
        return int(not again.wasSuccessful())
    try:
        share = None if {"--checks", "--checks-first", "--fast"} & set(argv) else leg(environ or {})
    except ValueError as err:
        print(err)
        return 1
    if "--tests" in argv:       # `make tests`, or the tests' process that `tested` starts: it runs no check
        for line in notes():
            print(line)
        from tools import check_trials
        unverified(check_trials.unverified())
        if share is not None:
            print("%-22s leg %d of %d counted from 0" % ("tests", share[0], share[1]))
        tests = suite("--fast" in argv, share)
        names = simulated(tests)        # before the run, which empties the suite as it goes
        result = unittest.TextTestRunner(verbosity=1, resultclass=Timed).run(tests)
        took(TOOK, result)
        second = seeded(names)
        return 0 if result.wasSuccessful() and second == 0 else 1
    if "--checks-first" in argv:    # the checks that run no Role code, alone: CI's own step, by part 3 of issue 1377
        return 1 if led(CHECKS, answers, phase_one) is None else 0
    checks_failed = failed(CHECKS, answers, phase_one)
    if checks_failed == EARLY:      # nothing that runs Role code starts: no other check, no note, no test
        return 1
    if "--checks" in argv:
        answer = 1 if checks_failed else 0      # the checks' answer, told before the note runs
        if any(name in (environ or {}) for name in ("CHECKS_SHARD", "CHECKS_SHARDS", "CI")):
            return answer       # CI: the note's code, which a push can change, is never imported there
        try:
            print("%-22s %s" % ("diff size", desk_note()), flush=True)
        except BaseException:       # NOSONAR: a closed pipe too; the note never decides make checks' answer
            quiet(sys.stdout)
        return answer
    sys.stdout.flush()      # what the checks printed goes out before what the tests' process prints
    tests = tested("--fast" in argv, share)
    print("%-22s %s" % ("tests", "their process ended %d" % tests))
    return 1 if checks_failed or tests != 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
