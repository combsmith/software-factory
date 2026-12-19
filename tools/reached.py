"""Which mutants a merge group's change reaches (issue 1583): each shard runs those it holds, and every one on a fault.

A mutant is reached by a change to its target, its target's package or imports, a test module it names (its imports only
for FOLLOWED; by touched classes, record 2243), or its own file of mutants and that file's imports. Every mutant is reached by a
change that cannot be read or touches the runner, by a Python file the head lacks, by a file that is not Python but in
NARROW or one under tools/ a mutant targets, and while a file outside tests/ loads modules by name that BY_NAME does not
name (the Solution Architect, 2026-12-05). Code a list naming sys.executable runs by "-c" is read, a load by name unless
written out (issue 1619). Limits: only FOLLOWED's tests' imports are followed; no child started otherwise is.
"""
from __future__ import annotations

import ast
import json
import pathlib
import re
import subprocess

from tools import hunks, walk

# A change to any of these reaches every mutant: the runner, the selection, what both import, the reader of the files
# of mutants, how shards are dealt, the merge group, the daily full run and the diff's reader.
RUN_ALL = frozenset(("tools/mutants.py", "tools/reached.py", "tools/walk.py", "tools/__init__.py",
                     "tools/check_decisions.py", "tools/check_context.py",
                     "tools/mutants_of/__init__.py", "tools/mutants_of/common.py", "tools/mutants_of/weights.json",
                     "tools/verify.py", ".github/workflows/verify.yml", ".github/workflows/mutants-all.yml",
                     "tools/needs_passed.py", "Makefile", "tools/hunks.py"))
# A file that is not Python may be read by any test, so a change to one reaches every mutant, but in these, which reach
# only the mutants that target them. Only the Solution Architect grows the list.
NARROW = ("docs/", ".claude/skills/")
NARROW_NAMES = ("AGENTS.md", "CLAUDE.md", "README.md")
# The files outside tests/ that load modules by name, each with the folders of what it may load so (tools/mutants.py its
# files of mutants, tools/verify.py its checks, tools/untested.py any, tools/reach_run.py tests). Any
# other reaches every mutant until named here.
BY_NAME = {"tools/mutants.py": ("tools/mutants_of/",), "tools/verify.py": ("tools/",), "tools/untested.py": ("",),
           "tools/reach_run.py": ("tests/",)}
LOADERS = ("importlib", "builtins", "pkgutil", "runpy", "imp", "zipimport", "pydoc")     # tools/check_writes.py's
# What loads by name without an import: text run as code (tools/verify.py's RUNS_TEXT) and the builtins' own table.
BY_NAME_ALONE = frozenset(("exec", "eval", "compile", "__import__", "__builtins__"))
# Their tests' imports reach their mutants, since code outside them calls them (issue 1635).
FOLLOWED = frozenset(("kernel/gate.py", "kernel/brakes.py", "kernel/coverage.py"))
FIXTURES = frozenset(("setUpModule", "tearDownModule", "load_tests", "__getattr__", "__dir__"))   # PEP 562 too
LOADS = "<loads by name>"
READS = ("rev-parse", "merge-base", "diff", "cat-file")
SHA = re.compile(r"[0-9a-f]{40}")
SECONDS = 60


def _module_file(name: str, files) -> str | None:
    path = name.replace(".", "/")
    for found in (path + "/__init__.py", path + ".py"):     # a package before a module, as Python finds them
        if found in files:
            return found
    return None


def _child_code(node, strings: dict, path: str, files: frozenset) -> set:
    """What the "-c" code of command list `node` imports; LOADS for code not written out."""
    items = node.elts
    if not any("executable" in (getattr(item, "attr", None), getattr(item, "id", None)) for item in items):
        return set()
    found = set()
    for at, item in enumerate(items):
        flag = item.value if isinstance(item, ast.Constant) and isinstance(item.value, str) else ""
        if flag.startswith("-") and not flag.startswith("--") and "c" in flag and flag != "-c":
            found.add(LOADS)        # -Ic, -cCODE
        if flag == "-c" and at + 1 < len(items):
            code = items[at + 1]
            text = code.value if isinstance(code, ast.Constant) else strings.get(getattr(code, "id", None))
            try:
                found |= imports(text, path, files) if isinstance(text, str) else {LOADS}
            except (SyntaxError, ValueError):     # ValueError: a lone surrogate
                found.add(LOADS)
    return found


def imports(source: str, path: str, files: frozenset) -> set:
    """The files of `files` that the Python text `source`, at `path`, imports. Raises SyntaxError as walk.parse does."""
    package = path.rsplit("/", 1)[0].split("/") if "/" in path else []
    found = set()
    tree = walk.parse(source, path)
    seen, twice = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) or isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            name = node.arg if isinstance(node, ast.arg) else node.id
            (twice if name in seen else seen).add(name)
    strings = {node.targets[0].id: node.value.value for node in tree.body if isinstance(node, ast.Assign)
               and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id not in twice
               and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)}
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple)):
            found |= _child_code(node, strings, path, files)
        if isinstance(node, ast.Name) and node.id in BY_NAME_ALONE and isinstance(node.ctx, ast.Load) \
                or isinstance(node, ast.Attribute) and node.attr in ("__import__", "__builtins__"):     # not re.compile
            found.add(LOADS)
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level > len(package):     # Python refuses an import past the top package
                continue
            if node.level:
                base = ".".join(package[:len(package) - node.level + 1] + ([base] if base else []))
            names = [base] + [base + "." + alias.name if base else alias.name for alias in node.names]
        else:
            continue
        for name in names:
            parts = name.split(".")
            if parts[0] in LOADERS:
                found.add(LOADS)
            found |= {f for f in (_module_file(".".join(parts[:at]), files) for at in range(1, len(parts) + 1)) if f}
    return found


def _closure(graph: dict, start: str, memo: dict) -> frozenset:
    if start not in memo:
        seen, todo = {start}, [start]
        while todo:
            for next_ in graph.get(todo.pop(), ()):
                if next_ not in seen:
                    seen.add(next_)
                    todo.append(next_)
        memo[start] = frozenset(seen)
    return memo[start]


def reach(mutant: tuple, owner: str, graph: dict, memo: dict) -> frozenset:
    """The paths a change to any of which reaches `mutant`, defined in the file `owner`."""
    target = mutant[1]
    paths = set(_closure(graph, target, memo) if target.endswith(".py") else (target,))
    folders = target.split("/")[:-1]
    for at in range(1, len(folders) + 1):      # Python runs each package's __init__.py before the target
        if "/".join(folders[:at]) + "/__init__.py" in graph:
            paths |= _closure(graph, "/".join(folders[:at]) + "/__init__.py", memo)
    for test in (mutant[4] if len(mutant) > 4 else ()):
        parts = test.split(".")
        modules = [_module_file(".".join(parts[:at]), graph) for at in range(len(parts), 0, -1)]
        paths |= set([found for found in modules if found][:1])
        if target in FOLLOWED:
            paths |= _closure(graph, next((found for found in modules if found), target), memo)
    return frozenset(paths | _closure(graph, owner, memo))


def chosen(changed: list, groups: list, graph: dict, spared: dict = None) -> tuple:
    """(the mutants of `groups`, a list of (the file that defines them, mutants), that the paths `changed` reach, or None
    for every mutant; a code for why). `graph` maps a file to its imports, `spared` a test module to `spares`."""
    # A claim on a target counts only while its file is unchanged, as the base holds it (issue 1623).
    owned = {owner for owner, _ in groups} | {mutant[1] for owner, mutants in groups if owner not in changed
                                              for mutant in mutants}
    rules = (   # in this order over every path, so that the code printed is the first rule's (SA, 2026-12-05)
        ("runner_changed", lambda path: path in RUN_ALL),
        ("test_helper_changed", lambda path: path.startswith("tests/") and path.endswith(".py")
         and not path.rsplit("/", 1)[-1].startswith("test_")),
        ("python_not_graphed", lambda path: path.endswith(".py") and path not in graph),
        ("data_changed", lambda path: not path.endswith(".py") and not path.startswith(NARROW)
         and path.rsplit("/", 1)[-1] not in NARROW_NAMES and not (path.startswith("tools/") and path in owned)))
    for code, applies in rules:
        for path in sorted(changed):
            if applies(path):
                return None, "%s:%r" % (code, path)
    for path in sorted(graph):
        if LOADS in graph[path] and not path.startswith("tests/") and path not in BY_NAME:
            return None, "loads_by_name:%r" % path
    changed, memo = set(changed), {}
    return [mutant for owner, mutants in groups for mutant in mutants
            if _hit(mutant, owner, graph, memo, changed, spared or {})], "reached"


def _test_module(path: str) -> bool:
    return path.startswith("tests/") and path.endswith(".py") and path.rsplit("/", 1)[-1].startswith("test_")


def _hit(mutant: tuple, owner: str, graph: dict, memo: dict, changed: set, spared: dict) -> bool:
    """Whether the paths `changed` reach `mutant`, defined in `owner`: a test module of `spared` through its tests'
    classes alone, unless its target is FOLLOWED or the module reaches the mutant otherwise too."""
    hit = reach(mutant, owner, graph, memo) & changed
    if not hit.issubset(spared) or mutant[1] in FOLLOWED or hit & reach(mutant[:4], owner, graph, memo):
        return bool(hit)
    for test in (mutant[4] if len(mutant) > 4 else ()):
        parts = test.split(".")
        at, module = next(((at, found) for at, found in ((at, _module_file(".".join(parts[:at]), graph))
                                                         for at in range(len(parts), 0, -1)) if found), (0, None))
        if module in hit and ".".join(parts[at:at + 1]) not in spared[module]:
            return True     # a class the change reaches, one not at the top of the module, or the module whole
    return False


def _names(node) -> set:
    """The names `node` reads or binds, and the attributes it reads."""
    return {sub.id if isinstance(sub, ast.Name) else sub.attr for sub in ast.walk(node)
            if isinstance(sub, (ast.Name, ast.Attribute))}


def spares(source: str, path: str, lines: set) -> frozenset:
    """The top-level classes of the test module `source`, at `path`, that a change touching its head's `lines` cannot
    reach (issue 1583, part 4; the Solution Architect, 2026-12-19)."""
    # None where a line is outside every class (0: a removed top-level line), a run of lines crosses two classes, no
    # line is read, the module does not parse, or a lone CR ends a line for Python alone.
    if re.search("\r(?!\n)", source):
        return frozenset()
    try:
        tree = walk.parse(source, path)
    except (SyntaxError, ValueError, RecursionError):     # walk.TooDeep is a SyntaxError
        return frozenset()
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    owner = {at: node for node in classes
             for at in range(min([node.lineno] + [found.lineno for found in node.decorator_list]), node.end_lineno + 1)}
    if not lines or any(at not in owner or at + 1 in lines and owner.get(at + 1) is not owner[at] for at in lines):
        return frozenset()
    names, carried = {owner[at].name for at in lines}, set()
    # A reached class carries the change to each top-level def or class that names it, and on; any other statement
    # naming it reaches the module whole.
    while carried != names:
        carried = set(names)
        for node in tree.body:
            if not _names(node) & carried:
                continue
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                return frozenset()
            names.add(node.name)
    if names & FIXTURES:
        return frozenset()      # unittest runs a module's fixtures for every class in it
    bound = _bound(tree)
    if "*" in bound:
        return frozenset()      # a star import binds names no scan sees
    reached = [node for node in tree.body if getattr(node, "name", None) in names]
    if any(_writes(sub, bound) for node in reached for sub in ast.walk(node)):
        return frozenset()
    if any(_on_import(sub, bound) for node in reached for sub in _eager(node)):
        return frozenset()
    return frozenset(node.name for node in classes) - names


def _bound(tree) -> set:
    """The names the top level of the module `tree` binds: its defs, classes and imports, and each name it stores."""
    bound = set()
    for node in tree.body:
        for sub in [node] if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else ast.walk(node):
            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                bound.add(sub.name)
            elif isinstance(sub, ast.Name) and not isinstance(sub.ctx, ast.Load):
                bound.add(sub.id)
            elif isinstance(sub, ast.alias):
                bound.add((sub.asname or sub.name).split(".")[0])
    bound.update(name for sub in ast.walk(tree) if isinstance(sub, ast.Global) for name in sub.names)
    return bound


def _on_import(node, bound: set) -> bool:
    """Whether `node`, run on import, may change a name in `bound` and so what every class sees: a call or a decorator,
    bare or called, or a class's keyword, rooted at one, or an augmented store to one."""
    if isinstance(node, ast.Call):
        return _root(node.func) in bound
    if isinstance(node, ast.AugAssign):
        return getattr(node.target, "id", None) in bound
    # Only a class keyword's value is read: one with no name at its root reaches the module whole. A base's
    # __init_subclass__ and an inherited metaclass are not read.
    words = [_root(getattr(word.value, "func", word.value)) for word in getattr(node, "keywords", ())]
    if None in words:
        return True
    runs = getattr(node, "decorator_list", [])
    return any(_root(getattr(dec, "func", dec)) in bound for dec in runs) or any(word in bound for word in words)


def _eager(node):
    """`node` and each node in it that runs when its module is imported: all but the bodies of its defs and lambdas."""
    yield node
    if isinstance(node, ast.Lambda):
        parts = [node.args]
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        parts = node.decorator_list + [node.args] + [node.returns] * (node.returns is not None)
    else:
        parts = list(ast.iter_child_nodes(node))
    for part in parts:
        yield from _eager(part)


def _root(node):
    """The name an attribute or item chain `node` starts at, or None; a call in the chain is read as its own."""
    while isinstance(node, (ast.Attribute, ast.Subscript)):
        node = node.value
    return getattr(node, "id", None)


def _writes(node, bound: set) -> bool:
    """Whether `node` binds outside its own scope: a global, a nonlocal, a walrus, a setattr or delattr, or a store,
    deletion or augmented store to an attribute or item of a name in `bound` (no alias: record 0215)."""
    if isinstance(node, (ast.Attribute, ast.Subscript)) and not isinstance(node.ctx, ast.Load):
        while isinstance(node, (ast.Attribute, ast.Subscript)):
            node = node.value
        return getattr(node, "id", None) in bound
    return isinstance(node, (ast.Global, ast.Nonlocal, ast.NamedExpr)) or isinstance(node, ast.Call) and getattr(
        node.func, "id", None) in ("setattr", "delattr")


def git(root: pathlib.Path, *args: str) -> tuple:
    """(git's exit status, what it printed) for `args` in `root`, one of the READS alone."""
    if args[:1] not in [(verb,) for verb in READS]:
        raise ValueError("git %s is not a read this file makes" % (args[:1],))
    done = subprocess.run(["git", *args], cwd=str(root), capture_output=True, timeout=SECONDS)
    return done.returncode, done.stdout.decode("utf-8", "surrogateescape")     # no newline translation of a path


def _shas(environ) -> tuple:
    """(the merge group's base and head, or None; a code for why not), read from the event payload at
    GITHUB_EVENT_PATH."""
    try:
        group = json.loads(pathlib.Path(environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["merge_group"]
        base, head = group["base_sha"], group["head_sha"]
    except (KeyError, TypeError, OSError, ValueError):
        return None, "payload_unreadable"
    if not all(isinstance(sha, str) and SHA.fullmatch(sha) for sha in (base, head)):
        return None, "payload_unreadable"
    return (base, head), "read"


def changed(environ, root: pathlib.Path, run=git) -> tuple:
    """(the paths a merge group changes from its base to its head, or None; a code for why not), read from the event
    payload at GITHUB_EVENT_PATH and the clone in `root`."""
    shas, why = _shas(environ)
    if shas is None:
        return None, why
    base, head = shas
    status, said = run(root, "rev-parse", "--is-shallow-repository")
    if status or said.strip() != "false":
        return None, "shallow_clone"
    status, said = run(root, "rev-parse", "HEAD")
    if status or said.strip() != head:      # the graph is read from the checkout, so it must be the head
        return None, "checkout_not_head"
    if run(root, "merge-base", "--is-ancestor", base, head)[0]:
        return None, "base_not_ancestor"
    status, said = run(root, "diff", "--no-renames", "--name-only", "-z", base, head)
    if status:
        return None, "diff_unreadable"
    return [path for path in said.split("\0") if path], "read"


def lines(environ, root: pathlib.Path, run=git) -> tuple:
    """(({path: the head's lines the merge group's change touches}, {path: the base's lines it removes}), or None; a code
    for why not), read from the same base and head as `changed`, with tools/reach_run.py's flags."""
    shas, why = _shas(environ)
    if shas is None:
        return None, why
    status, said = run(root, "diff", "--no-renames", "--no-ext-diff", "--no-color", "--src-prefix=a/", "--dst-prefix=b/",
                       "-U0", "--no-textconv", "--end-of-options", *shas)
    if status:
        return None, "hunks_unreadable"
    return (hunks.touched(said), hunks.removed(said)), "read"


def _spared(root: pathlib.Path, path: str, read: tuple, base: str, run) -> frozenset:
    """The classes of the test module at `path` a change spares on both its sides: the head's at the lines it touches,
    and the base's at the lines it removes, as git gives the base (issue 2246)."""
    edited, gone = read
    if "\0" in path or not SHA.fullmatch(base):
        return frozenset()      # each failure runs more mutants, never fewer: no read of a path or sha git did not give
    spared = spares((root / path).read_bytes().decode("utf-8"), path, edited.get(path, set()))
    if spared and gone.get(path):
        status, said = run(root, "cat-file", "blob", "%s:%s" % (base, path))
        # A base git cannot give is none; one not UTF-8 holds a surrogate, which spares cannot parse: each is whole.
        spared &= spares(said, path, gone[path]) if not status else frozenset()
    return spared


def graph(root: pathlib.Path) -> dict:
    """Each Python file of the tree at `root` and the files it imports. Raises SyntaxError for one that cannot be read."""
    paths = [path for path in walk.files(root) if path.suffix == ".py"]
    files = frozenset(path.relative_to(root).as_posix() for path in paths)
    found = {rel: imports((root / rel).read_text(encoding="utf-8"), rel, files) for rel in files}
    for rel, folders in BY_NAME.items():
        if rel in found:
            found[rel] |= {other for other in files if other.startswith(folders)}
    return found


def selection(environ, root: pathlib.Path, groups: list, run=git) -> tuple:
    """(the mutants of `groups` the merge group's change reaches, or None for every one; a code for why)."""
    paths, why = changed(environ, root, run)
    if paths is None:
        return None, why
    read, why = lines(environ, root, run)
    if read is None:
        return None, why
    try:
        tree = graph(root)
        return chosen(paths, groups, tree, {path: _spared(root, path, read, _shas(environ)[0][0], run) for path in paths
                                            if _test_module(path) and path in tree})
    except (SyntaxError, OSError, UnicodeDecodeError) as err:
        return None, "tree_unreadable:" + type(err).__name__
