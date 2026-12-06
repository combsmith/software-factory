"""Which mutants a merge group's change reaches (issue 1583): each shard runs those it holds, and every one on a fault.

A mutant is reached by a change to its target, its target's package or imports, a test module it names (the module
alone, not its imports), or its own file of mutants or that file's imports. Every mutant is reached by a change that
cannot be read or touches the runner, by a Python file the head does not hold, by a file that is not Python but in
NARROW or one under tools/ a mutant targets, and while a file outside tests/ loads modules by name that BY_NAME does not
name (the Solution Architect, 2026-12-05). Code a list naming sys.executable runs by "-c" is read, a load by name unless
written out (issue 1619). Limits: a test module's own imports are not followed, nor a child started otherwise.
"""
from __future__ import annotations

import ast
import json
import pathlib
import re
import subprocess

from tools import walk

# A change to any of these reaches every mutant: the runner, the selection, what both import, the reader of the files
# of mutants, how shards are dealt, the merge group and the daily full run.
RUN_ALL = frozenset(("tools/mutants.py", "tools/reached.py", "tools/walk.py", "tools/__init__.py",
                     "tools/check_decisions.py", "tools/check_context.py",
                     "tools/mutants_of/__init__.py", "tools/mutants_of/common.py", "tools/mutants_of/weights.json",
                     "tools/verify.py", ".github/workflows/verify.yml", ".github/workflows/mutants-all.yml",
                     "tools/needs_passed.py", "Makefile"))
# A file that is not Python may be read by any test, so a change to one reaches every mutant, but in these, which reach
# only the mutants that target them. Only the Solution Architect grows the list.
NARROW = ("docs/", ".claude/skills/")
NARROW_NAMES = ("AGENTS.md", "CLAUDE.md", "README.md")
# The files outside tests/ that load modules by name, each with the folders of what it may load so (tools/mutants.py its
# files of mutants, tools/verify.py its checks, tools/untested.py any). Any other reaches every mutant until it is named
# here.
BY_NAME = {"tools/mutants.py": ("tools/mutants_of/",), "tools/verify.py": ("tools/",), "tools/untested.py": ("",)}
LOADERS = ("importlib", "builtins", "pkgutil", "runpy", "imp", "zipimport", "pydoc")     # tools/check_writes.py's
# What loads by name without an import: text run as code (tools/verify.py's RUNS_TEXT) and the builtins' own table.
BY_NAME_ALONE = frozenset(("exec", "eval", "compile", "__import__", "__builtins__"))
# Protected Kernel targets that pushable code calls (issue 1635): any file importing one reaches their mutants.
BY_CALLERS = frozenset(("kernel/gate.py", "kernel/brakes.py", "kernel/coverage.py"))
LOADS = "<loads by name>"
READS = ("rev-parse", "merge-base", "diff")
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


def _callers(graph: dict, target: str, memo: dict) -> frozenset:
    if ("callers", target) not in memo:
        memo[("callers", target)] = frozenset(path for path in graph if target in _closure(graph, path, memo))
    return memo[("callers", target)]


def reach(mutant: tuple, owner: str, graph: dict, memo: dict) -> frozenset:
    """The paths a change to any of which reaches `mutant`, defined in the file `owner`."""
    target = mutant[1]
    paths = set(_closure(graph, target, memo) if target.endswith(".py") else (target,))
    if target in BY_CALLERS:
        paths |= _callers(graph, target, memo)
    folders = target.split("/")[:-1]
    for at in range(1, len(folders) + 1):      # Python runs each package's __init__.py before the target
        if "/".join(folders[:at]) + "/__init__.py" in graph:
            paths |= _closure(graph, "/".join(folders[:at]) + "/__init__.py", memo)
    for test in (mutant[4] if len(mutant) > 4 else ()):
        parts = test.split(".")
        modules = [_module_file(".".join(parts[:at]), graph) for at in range(len(parts), 0, -1)]
        paths |= set([found for found in modules if found][:1])
    return frozenset(paths | _closure(graph, owner, memo))


def chosen(changed: list, groups: list, graph: dict) -> tuple:
    """(the mutants of `groups`, a list of (the file that defines them, mutants), that the paths `changed` reach, or None
    for every mutant; a code for why). `graph` maps each Python file of the tree to the files it imports."""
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
    return [mutant for owner, mutants in groups for mutant in mutants if reach(mutant, owner, graph, memo) & changed], \
        "reached"


def git(root: pathlib.Path, *args: str) -> tuple:
    """(git's exit status, what it printed) for `args` in `root`, one of the READS alone."""
    if args[:1] not in [(verb,) for verb in READS]:
        raise ValueError("git %s is not a read this file makes" % (args[:1],))
    done = subprocess.run(["git", *args], cwd=str(root), capture_output=True, timeout=SECONDS)
    return done.returncode, done.stdout.decode("utf-8", "surrogateescape")     # no newline translation of a path


def changed(environ, root: pathlib.Path, run=git) -> tuple:
    """(the paths a merge group changes from its base to its head, or None; a code for why not), read from the event
    payload at GITHUB_EVENT_PATH and the clone in `root`."""
    try:
        group = json.loads(pathlib.Path(environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["merge_group"]
        base, head = group["base_sha"], group["head_sha"]
    except (KeyError, TypeError, OSError, ValueError):
        return None, "payload_unreadable"
    if not all(isinstance(sha, str) and SHA.fullmatch(sha) for sha in (base, head)):
        return None, "payload_unreadable"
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
    try:
        return chosen(paths, groups, graph(root))
    except (SyntaxError, OSError, UnicodeDecodeError) as err:
        return None, "tree_unreadable:" + type(err).__name__
