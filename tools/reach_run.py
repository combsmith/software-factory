"""`python3 -m tools.reach_run`: run first the tests a pull request's change reaches (issue 1883).

It exports the head and runs, in parallel, each test class that imports a changed module at any remove or names a
changed file, and the classes of a changed test module whose lines it touches (the module whole where a touched line
is outside them). No run begins after BUDGET, and what was not run is said. A failing test is `test_red`, on its line.
Where the selection fails it says "not selected" and runs nothing.

Advisory, it always exits 0: a `::warning` on each failed test, the job's summary, and a last line `reach/1 {...}`.
It reads EVENT, BASE_SHA and HEAD_SHA as `tools/untested.py` does; at a desk, HEAD against origin's main.
"""
from __future__ import annotations

import ast
import concurrent.futures
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from tools import check_decisions, walk     # noqa: E402
from tools.verify import SLOW, AS_THE_SHARDS     # noqa: E402

SUMMARY = "reach/1"
# The modules of the standard library, whose classes are never a TestCase but unittest's; 3.9 names none.
STDLIB = sys.stdlib_module_names if sys.version_info >= (3, 10) else ("abc", "collections", "contextlib", "enum", "typing")
BUDGET = 4 * 60         # seconds from the start after which no new run of the tests begins
RUN_SECONDS = 3 * 60    # one run's own limit: a run cut there is said as cut, never as red
WORKERS = 4             # runs at once, a hosted runner's cores
SECONDS = 300           # for the export
BINDINGS = 8            # the modules a base's name is read through
ANY = (None, None)      # a base past the modules of the tree read: any test, any change
# A child Python runs unittest isolated, the export after the standard library on its path, as tools/mutants.py does.
# A selected class that is no TestCase is skipped, not red (issue 2136).
UNITTEST = """import inspect, os, sys, types
sys.path.append(os.getcwd())
import unittest

GIVEN = sys.argv[-1]  # the name reach gave, read before any test's code runs


def no_case(name):
    # Read as unittest reads it, before it loads, so nothing named is called and no failed import is made twice.
    parts = name.split(".")
    for end in range(len(parts), 0, -1):
        try:
            held = __import__(".".join(parts[:end]))
            break
        except ModuleNotFoundError as missing:
            if not (".".join(parts[:end]) + ".").startswith(str(missing.name) + ".") or end == 1:
                raise  # a module the name holds failed, not the name itself
    parent = None
    try:
        for part in parts[1:]:
            held, parent = getattr(held, part), held
    except Exception:
        return False
    found = inspect.getattr_static(parent, parts[-1], None) if isinstance(parent, type) else None
    code = found.__code__ if isinstance(found, types.FunctionType) else None
    # One that needs an instance: a positional argument with no default, or *args, as a decorator's wrapper takes.
    method = code is not None and (code.co_argcount > len(found.__defaults__ or ()) or code.co_flags & inspect.CO_VARARGS)
    judged = held if isinstance(held, type) else parent if method else None
    return judged is not None and not issubclass(judged, (unittest.TestCase, unittest.TestSuite))


loader = unittest.defaultTestLoader  # the one a test's module may set, as on main
load = loader.loadTestsFromName


def judged(name, module=None):
    if name == GIVEN and no_case(name):  # the name reach gave, not one a hook asks, in its module or not
        def skipped():
            raise unittest.SkipTest("not a TestCase")
        return loader.suiteClass([unittest.FunctionTestCase(skipped, description=name)])
    return load(name, module)


loader.loadTestsFromName = judged
unittest.main(module=None)
"""
# The only names of the environment the head's tests are given, beside AS_THE_SHARDS and a TMPDIR of their own.
PASSED = ("PATH", "HOME", "LANG", "LC_ALL")
OUTPUT_BYTES = 1 << 20  # what is read of a run's output
HEX = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
SAFE = re.compile(r"(?!\.\.?(/|$))[A-Za-z0-9._-]+(/(?!\.\.?(/|$))[A-Za-z0-9._-]+)*")
DOTTED = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*")
HUNK = re.compile(r"^@@ -[0-9]+(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@", re.M)
# unittest's line for a failed test: its name, then its id, which before Python 3.11 ends at the class.
FAILED = re.compile(r"^(?:FAIL|ERROR): (\S+) \(([^)\s]+)\)", re.M)
SILENCE = ("Silence is not clean: this job runs only the tests it finds that import a changed module or name a "
           "changed file, within its budget. The required checks still run every test.")


class NotSelected(Exception):
    """The tests the change reaches cannot be told."""


def module_of(rel: str) -> str:
    name = rel[:-3].replace("/", ".")
    return name[:-len(".__init__")] if name.endswith(".__init__") else name


def imports(tree: ast.AST, rel: str, every: bool = False) -> dict:
    """{the name an import in `tree` binds: the dotted module it names}, relative imports read from `rel`'s package.
    With `every`, {name: each module any scope binds it to}, since one name may be two modules in two scopes."""
    package = module_of(rel) if rel.endswith("/__init__.py") else rel.rpartition("/")[0].replace("/", ".")
    bound, each = {}, {}

    def bind(name: str, module: str, weak: bool = False) -> None:
        if not (weak and name in bound):
            bound[name] = module
        each.setdefault(name, set()).add(module)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bind(alias.asname or alias.name.split(".")[0], alias.name if alias.asname else alias.name.split(".")[0])
                bind(alias.name, alias.name, weak=True)    # `import a.b` reaches a.b, not a alone
        elif isinstance(node, ast.ImportFrom):
            parts = package.split(".") if package else []
            if node.level > len(parts):
                continue
            stem = parts[:len(parts) - node.level + 1] if node.level else []
            base = ".".join(stem + ([node.module] if node.module else []))
            for alias in node.names:
                bind(alias.asname or alias.name, base + "." + alias.name)
    return each if every else bound


def _prefixes(dotted: str) -> list:
    parts = dotted.split(".")
    return [".".join(parts[:end]) for end in range(len(parts), 0, -1)]


def _strings(tree: ast.AST) -> set:
    return {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}


def _names_a_file(strings: set, paths: tuple) -> bool:
    """Whether `strings` name one of `paths`: whole, by its end, or by its last part. A Python file's last part counts
    only beside each of its folders, as `ROOT / "tools" / "x.py"`, since a name like `main.py` is common."""
    pieces = {piece for text in strings for piece in text.split("/")}
    for rel in paths:
        folders, _, last = rel.rpartition("/")
        if any(text == rel or text.endswith("/" + rel) for text in strings):
            return True
        if not rel.endswith(".py") and last in strings:
            return True
        if rel.endswith(".py") and folders and last in pieces and all(part in pieces for part in folders.split("/")):
            return True
    return False


def reached(trees: dict, changed: tuple, tests: dict = None) -> set:
    """The dotted names of each module of `changed`, or importing one at any remove, or naming a changed file of data, among
    `trees` and `tests` ({path: its tree}). A test module carries reach by its imports alone."""
    importers, found = {}, set()
    todo = [module_of(rel) for rel in changed if rel.endswith(".py")]
    files = tuple(rel for rel in changed if not rel.endswith(".py"))    # a script is named from a test class alone
    for rel, tree in list(trees.items()) + list((tests or {}).items()):
        for named in set().union(*imports(tree, rel, every=True).values()):
            for prefix in _prefixes(named):
                importers.setdefault(prefix, set()).add(module_of(rel))
        if rel in trees and files and _names_a_file(_strings(tree), files):
            todo.append(module_of(rel))
    while todo:
        name = todo.pop()
        if name not in found:
            found.add(name)
            todo.extend(importers.get(name, ()))
    return found


def _chain(node) -> str:
    """The dotted text of a name or an attribute of one, as `tools.reach_run.main`; "" for anything else."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id] + parts[::-1]) if isinstance(node, ast.Name) else ""


def _reaches(node: ast.AST, names: set, modules: set, data: tuple) -> bool:
    """Whether `node` uses a name of `names`, a dotted chain into `modules`, or a string naming a module or a file."""
    for inner in ast.walk(node):
        if isinstance(inner, ast.Name) and inner.id in names:
            return True
        chain = _chain(inner) if isinstance(inner, ast.Attribute) else ""
        if chain and any(p in modules for p in _prefixes(chain)):
            return True
        if isinstance(inner, ast.Constant) and inner.value in modules:
            return True
        if isinstance(inner, (ast.Import, ast.ImportFrom)) and any(
                p in modules for m in imports(inner, "").values() for p in _prefixes(m)):
            return True
    return bool(data) and _names_a_file(_strings(node), data)


def _defines(node) -> set:
    """The names a statement at the top of a module binds as a def, a class or an assignment."""
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        return {node.name}
    targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
    return {inner.id for target in targets for inner in ast.walk(target) if isinstance(inner, ast.Name)}


def _names(tree, names: tuple) -> bool:
    """Whether the module `tree` holds any of `names` anywhere, as an identifier, an attribute, an import or a
    string: as a package may bind a name over its module's."""
    return tree is not None and any(value in names for node in ast.walk(tree) for _, value in ast.iter_fields(node))


def _rebinds(tree) -> set:
    """The names a statement at the top of `tree` binds as a def, a class or an assignment's own target, not an
    attribute or an item: an import rebound so may be a TestCase (issue 2227)."""
    return {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))} | {
        inner.id for node in tree.body if isinstance(node, (ast.Assign, ast.AnnAssign))
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        for inner in ast.walk(target) if isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Store)}


def _stored(parsed: dict) -> set:
    """The names any module of `parsed` sets as an attribute: one may make a module of the tree something else where
    a class takes it as a base."""
    return {node.attr for tree in parsed.values() for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)}


def _cases(parsed: dict) -> tuple:
    """The (path, name) of each top class of `parsed` ({path: its tree}) unittest runs, and {(path, name): its bases
    found}, ANY among them. A name defined twice is its last class. tools/untested.py shares it."""
    classes = {(rel, node.name): node for rel, tree in parsed.items() for node in tree.body
               if isinstance(node, ast.ClassDef)}
    paths = {module_of(rel): rel for rel in parsed}
    known, read, found, held, tops = {}, {}, {}, {}, {}
    late = {}    # what _stored() finds, read at the first base that needs it
    under = {p for module in paths for p in _prefixes(module)}    # the tree's modules and their packages

    def stored() -> set:
        return late["set"] if "set" in late else late.setdefault("set", _stored(parsed))

    def bases(key) -> list:
        if key in found:
            return found[key]
        rel, node = key[0], classes[key]
        bound = read[rel] if rel in read else read.setdefault(rel, imports(parsed[rel], rel, every=True))
        found[key] = []
        for base in node.bases:
            chain = _chain(base)
            if "." not in chain and (rel, chain) in classes and classes[(rel, chain)].lineno < node.lineno:
                found[key].append((rel, chain))
                continue
            first, _, rest = chain.partition(".")
            if first not in bound:    # a name bound some other way, or a call, may be a TestCase; object is not
                found[key].append("" if chain == "object" else (None, chain))
                continue
            if first in (tops[rel] if rel in tops else tops.setdefault(rel, _rebinds(parsed[rel]))):
                found[key].append((None, chain))    # and what it was imported as too: a rebinding may keep it
            # A name bound in two scopes may be either module: each is a base, so the class is a case if one is. Past
            # BINDINGS, it is unknown but for at most BINDINGS modules of the tree, or ANY.
            each = sorted(bound[first]) if len(bound[first]) <= BINDINGS else held.get((rel, first))
            if each is None:
                each = [n for n in sorted(bound[first]) if n in under or any(p in paths for p in _prefixes(n))]
                held[(rel, first)] = each = each if len(each) <= BINDINGS else [ANY]
            if len(bound[first]) > BINDINGS:
                found[key].append((None, chain))
            for named in each:
                if named == ANY:
                    found[key].append(ANY)
                    continue
                module, _, name = (named + ("." + rest if rest else "")).rpartition(".")
                if named.split(".")[0] == "unittest":    # a module bound alone too, as `import abc as ABC`
                    found[key].append("unittest" if name.endswith("TestCase") else "")
                elif named.split(".")[0] in STDLIB:    # as abc.ABC: unittest would run a mixin of tests on it alone
                    found[key].append("")
                elif not rest and named in under and not (
                        _names(parsed.get(paths.get(module)), (name, "__getattr__", "*"))
                        or _names(parsed.get(paths.get(named)), ("__getattr__", "__mro_entries__", "*"))
                        or {name, "__class__", "__getattr__", "__mro_entries__"} & stored()):
                    found[key].append("")    # a module of the tree bound alone is no class either (issue 2139)
                else:
                    found[key].append((paths.get(module), name))
        return found[key]

    # (whether a class derives from a TestCase, whether it has a test method). An imported base not found may be a
    # TestCase; a unittest non-TestCase is not. Carried to subclasses until fixed, so no cycle hides one (issue 2107).
    subclasses, waiting = {}, list(classes)
    for key in classes:
        for base in bases(key):
            subclasses.setdefault(base, []).append(key)
        known[key] = (any(base != "" and base not in classes for base in bases(key)), ANY in bases(key) or any(
            isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test")
            for item in classes[key].body))
    while waiting:
        base = waiting.pop()
        for key in subclasses.get(base, ()):
            carried = (known[key][0] or known[base][0], known[key][1] or known[base][1])
            if carried != known[key]:
                known[key] = carried
                waiting.append(key)
    return {key for key in classes if all(known[key])}, found


def _top(text: str) -> bool:
    """Whether the line `text` holds code at column 0: a form feed in its indent, and only there, sets the column
    back to 0."""
    code = text.lstrip(" \t\f")
    return code[:1] not in ("", "#") and not text[:len(text) - len(code)].rsplit("\f", 1)[-1]


def touched(diff: str) -> dict:
    """{path: the head's lines each hunk of `diff`, a `-U0` diff, adds, and those on each side of one that removes a
    line, and 0 where one removes a top-level line} for each file in it."""
    found, rel, header = {}, None, False
    for line in diff.split("\n"):     # a diff's lines end at a newline alone, never at a form feed in one
        if line.startswith("diff --git "):      # a file's header begins; no line of a hunk begins so
            rel, header = None, True
            continue
        if header and line.startswith("+++ "):      # the header's, never an added "++" line of a hunk
            rel, header = (line[6:] if line.startswith("+++ b/") else None), False
            continue
        head = HUNK.match(line)
        if head and rel is not None:
            old, start, count = (int(n) if n is not None else 1 for n in head.groups())
            # A hunk that removes a line touches the line on each side of it too, as a pure removal does, whose start
            # is the line before it (issue 2108).
            sides = 1 if old else 0
            found.setdefault(rel, set()).update(range(start - sides, start + count + sides) if count else (start, start + 1))
        elif rel in found and line[:1] == "-" and any(_top(part) for part in line[1:].split("\r")):
            # It may bind a name a class reads: line 0, outside every class (issue 2166). Python ends a line at a
            # lone CR too.
            found[rel].add(0)
    return found


def select(tree: pathlib.Path, changed: tuple, lines: dict) -> list:
    """The test ids to run, edited ones first: the touched classes of each changed test module, or the module whole
    where a touched line is outside them or it does not parse; then each class reaching a change, SLOW aside."""
    trees, tests = {}, {}
    for path in walk.files(tree):
        rel = path.relative_to(tree).as_posix()
        if path.suffix != ".py" or path.is_symlink():
            continue
        test = rel.startswith("tests/") and path.name.startswith("test")
        try:
            parsed = walk.parse(path.read_text())
        except (SyntaxError, ValueError, OSError, RecursionError, walk.TooDeep):
            parsed = None
        if test:
            tests[rel] = parsed
        elif parsed is not None:
            trees[rel] = parsed
    modules = reached(trees, changed, {rel: parsed for rel, parsed in tests.items() if parsed is not None})
    cases, bases = _cases(dict(trees, **{rel: parsed for rel, parsed in tests.items() if parsed is not None}))
    data = changed
    first, whole, reaching = [], set(), set()
    for rel in sorted(tests):
        dotted, parsed = module_of(rel), tests[rel]
        slow = dotted.rpartition(".")[2] in SLOW
        classes = [node for node in (parsed.body if parsed else ()) if isinstance(node, ast.ClassDef)
                   and (rel, node.name) in cases]
        edits = set()
        if rel in changed and not slow:
            spans = [(node, set(range(node.lineno - len(node.decorator_list), node.end_lineno + 1))) for node in classes]
            edited = lines.get(rel, set())
            owner = {at: node for node, span in spans for at in span}    # two classes may share a name
            # A module that does not parse, a line outside every class (as past the end), or a run of touched lines
            # that crosses from one class to the next runs the module whole: lines it removed may reach any class.
            if not edited or any(at not in owner or at + 1 in edited and owner.get(at + 1) is not owner[at]
                                 for at in edited):
                first.append(dotted)
                whole.add(rel)    # a subclass elsewhere names this module, so reaches it already
                continue
            edits = {node.name for node, span in spans if span & edited}
            first += [dotted + "." + node.name for node, span in spans if span & edited]
        if parsed is None:
            continue
        bound = imports(parsed, rel, every=True)
        names = {name for name, named in bound.items() if any(p in modules for m in named for p in _prefixes(m))}
        # A helper at the top that reaches a change, or an edited class, carries it to whatever names it. So does a class
        # read as a case: it may be a helper only, or hold constants another reads (issue 2176).
        helpers, grown = set(edits), True
        while grown:
            more = {name for node in parsed.body if _defines(node) - helpers
                    and _reaches(node, names | helpers, modules, data) for name in _defines(node)} - helpers
            grown, helpers = bool(more), helpers | more
        reaching |= {(rel, node.name) for node in parsed.body if isinstance(node, ast.ClassDef)
                     and _reaches(node, names | helpers, modules, data)}
    subclasses, todo = {}, list(reaching) + [ANY]    # a base that reaches a change carries it to its subclasses
    for key, found in bases.items():
        for base in found:
            subclasses.setdefault(base, []).append(key)
    while todo:
        for key in subclasses.get(todo.pop(), ()):
            if key not in reaching:
                reaching.add(key)
                todo.append(key)
    then = []
    for rel in sorted(tests):
        dotted = module_of(rel)
        if rel in whole or tests[rel] is None or dotted.rpartition(".")[2] in SLOW:
            continue
        then += [dotted + "." + node.name for node in tests[rel].body if isinstance(node, ast.ClassDef)
                 and (rel, node.name) in cases and (rel, node.name) in reaching and dotted + "." + node.name not in first]
    return first + then


def changes(root: pathlib.Path, base: str, head: str) -> tuple:
    """(each path the change touches, either side's, {path: the head's lines touched}) between the merge base of
    `base` and `head`, and `head`."""
    since = check_decisions._git(root, "merge-base", "--end-of-options", base, head).strip()
    named = check_decisions._git(root, "diff", "--no-renames", "--name-only", "-z", "--end-of-options", since,
                                 head).split("\0")
    diff = check_decisions._git(root, "diff", "--no-renames", "--no-ext-diff", "--no-color", "--src-prefix=a/",
                                "--dst-prefix=b/", "-U0", "--end-of-options", since, head)
    return tuple(sorted(rel for rel in named if rel)), touched(diff)


def export(root: pathlib.Path, head: str, to: pathlib.Path) -> None:
    """Write the tree of `head` to `to`, as an archive of it gives it, through the records' check's own reads."""
    archive = to.parent / "head.tar"
    to.mkdir()
    check_decisions._git(root, "archive", "--format=tar", "-o", str(archive), "--end-of-options", head)
    try:
        untar = subprocess.run(["tar", "-x", "--no-same-owner", "--no-same-permissions", "-C", str(to), "-f",
                                str(archive)], capture_output=True, timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ValueError("export: %s" % type(err).__name__) from None
    finally:
        archive.unlink()
    if untar.returncode:
        raise ValueError("export: tar %s" % untar.returncode)


def run_one(tree: pathlib.Path, test: str, seconds: float) -> tuple:
    """(exit status, output) of unittest on `test` in `tree`, the status None where it was cut at `seconds`. Output goes
    to a file, so a process that leaves the session cannot hold the run open; the session is killed after."""
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="run-", dir=str(tree.parent)))
    try:
        (scratch / "tmp").mkdir()
        env = {k: os.environ[k] for k in PASSED if k in os.environ}
        env.update(AS_THE_SHARDS, TMPDIR=str(scratch / "tmp"))
        with open(str(scratch / "out"), "wb") as out:
            child = subprocess.Popen([sys.executable, "-I", "-S", "-B", "-c", UNITTEST, "-q", test], cwd=str(tree),
                                     env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                     start_new_session=True)
        try:
            status = child.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            status = None
        try:
            os.killpg(child.pid, signal.SIGKILL)    # whatever it left running in its session
        except OSError:
            pass
        child.wait()
        with open(str(scratch / "out"), "rb") as out:
            said = out.read(OUTPUT_BYTES).decode("utf-8", "replace")
        return status, "" if status is None else said
    finally:
        shutil.rmtree(str(scratch), ignore_errors=True)


def _where(tree: pathlib.Path, test: str) -> tuple:
    """(the path, the line) that defines `test`, a dotted id of a module, class or method under tests/; the module's
    first line where the class or method is not found."""
    parts = test.split(".")
    for end in range(len(parts), 0, -1):
        rel = "/".join(parts[:end]) + ".py"
        try:
            if rel.startswith("tests/") and (tree / rel).is_file() and not (tree / rel).is_symlink():
                break
        except OSError:     # a name the head's output gave that no file can have
            continue
    else:
        return None, 0
    try:
        body = walk.parse((tree / rel).read_text()).body
    except (SyntaxError, ValueError, OSError, RecursionError, walk.TooDeep):
        return rel, 1
    line = 1
    for name in parts[end:]:
        node = next((n for n in body if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name == name), None)
        if node is None:
            break
        line, body = node.lineno, node.body
    return rel, line


def failures(tree: pathlib.Path, test: str, status, output: str) -> list:
    """A `test_red` finding for each test the run of `test` failed, or one for `test` itself where it failed with none
    named; none where it passed or was cut."""
    if status in (0, None):
        return []
    found, seen, places = [], set(), {}
    for name, said in FAILED.findall(output):
        whole = said if said.endswith("." + name) or not DOTTED.fullmatch(name) else said + "." + name
        if whole not in places:     # a failing subtest repeats its name; each module is parsed once a name
            places[whole] = _where(tree, whole) if DOTTED.fullmatch(whole) else (None, 0)
        rel, line = places[whole]
        rel, line = (rel, line) if rel else _where(tree, test)
        if rel and SAFE.fullmatch(rel) and (rel, line) not in seen:
            seen.add((rel, line))
            found.append({"code": "test_red", "path": rel, "line": line})
    if not found:
        rel, line = _where(tree, test)
        found = [{"code": "test_red", "path": rel, "line": line}] if rel and SAFE.fullmatch(rel) else []
    return found


def run(tree: pathlib.Path, tests: list, deadline: float, clock=time.monotonic, one=run_one) -> dict:
    """Run each of `tests` in `tree`, WORKERS at once, none begun past `deadline`: {"findings", "ran", "cut",
    "not_run"}, the last two lists of ids."""
    done = {"findings": [], "ran": [], "cut": [], "not_run": []}

    def attempt(test: str):
        if clock() > deadline:
            return test, "not_run", []
        status, output = one(tree, test, RUN_SECONDS)
        return test, "cut" if status is None else "ran", failures(tree, test, status, output)

    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        for test, outcome, found in pool.map(attempt, tests):
            done[outcome].append(test)
            done["findings"] += [f for f in found if f not in done["findings"]]
    return done


def report(found: dict, seconds: float) -> tuple:
    """(the log's lines, the job's summary) for `found`: a warning on each failed test's line, and SUMMARY last."""
    findings = found["findings"]
    named = lambda ids: ", ".join("`%s`" % t for t in ids if DOTTED.fullmatch(t)) or "none"
    log = ["::warning file=%s,line=%d::%s" % (f["path"], f["line"], f["code"]) for f in findings]
    summary = ["## reach: tests (advisory)", "", SILENCE, ""]
    if found.get("unread"):
        summary += ["Unread: %s" % ", ".join(found["unread"])]
    else:
        summary += ["Ran %d of %d selected in %d s." % (len(found["ran"]), found["selected"], seconds), ""]
        summary += ["| Code | Path | Line |", "|---|---|---|"] + [
            "| %s | `%s` | %d |" % (f["code"], f["path"], f["line"]) for f in findings] if findings else ["None failed."]
        summary += ["", "Cut at %d s: %s" % (RUN_SECONDS, named(found["cut"])),
                    "Not run, past the budget of %d s: %s" % (BUDGET, named(found["not_run"]))]
    log.append("%s %s" % (SUMMARY, json.dumps({
        "counts": {"test_red": len(findings)}, "findings": findings, "selected": found.get("selected", 0),
        "ran": len(found.get("ran", ())), "cut": [t for t in found.get("cut", ()) if DOTTED.fullmatch(t)],
        "not_run": [t for t in found.get("not_run", ()) if DOTTED.fullmatch(t)], "unread": found.get("unread", []),
        "seconds": round(seconds, 1)}, sort_keys=True)))
    return log, "\n".join(summary) + "\n"


def main(environ=os.environ, root: pathlib.Path = ROOT, clock=time.monotonic, one=run_one) -> int:
    """Run the tests the change reaches, a pull request's or the desk's, and say what failed. Always 0."""
    started = clock()
    event, base, head = (environ.get(name) for name in ("EVENT", "BASE_SHA", "HEAD_SHA"))
    if event and event != "pull_request":
        print("%s %s" % (SUMMARY, json.dumps({"unread": ["not_a_pull_request"]})))
        return 0
    work, found = None, None
    try:
        if event and not all(HEX.fullmatch(sha or "") for sha in (base, head)):
            raise NotSelected("BASE_SHA or HEAD_SHA")     # a pull request's own commits, or nothing
        if event:
            check_decisions._git(root, "fetch", "--no-tags", "--end-of-options", "origin", head)
        base, head = (base, head) if event else ("origin/main", "HEAD")
        work = pathlib.Path(tempfile.mkdtemp(prefix="reach-run-"))
        changed, lines = changes(root, base, head)
        export(root, head, work / "tree")
        tests = select(work / "tree", changed, lines)
    except Exception as err:    # a selection that fails runs nothing: the required checks run every test
        print("not selected")
        found = {"findings": [], "unread": ["not_selected:%s" % type(err).__name__]}
    try:
        if found is None:
            found = dict(run(work / "tree", tests, started + BUDGET, clock, one), selected=len(tests))
    except Exception as err:    # advisory: the last line is said whatever the runs did
        found = {"findings": [], "unread": ["not_run:%s" % type(err).__name__]}
    finally:
        if work:
            shutil.rmtree(str(work), ignore_errors=True)
    log, summary = report(found, clock() - started)
    if environ.get("GITHUB_STEP_SUMMARY"):
        try:
            with open(environ["GITHUB_STEP_SUMMARY"], "a") as out:
                out.write(summary)
        except OSError:
            print("::warning::summary_unwritable")
    else:
        print(summary)      # at a desk, ahead of the last line
    for line in log:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
