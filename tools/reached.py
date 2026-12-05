"""Which mutants a merge group's change reaches (issue 1583, part 2a): printed on the merge group, not yet applied.

A mutant is reached by a change to its target or anything its target imports, to a test module it names (the module
alone, not its imports), or to its own file of mutants or anything that file imports. A change that cannot be read,
touches the runner, removes a module, or touches a file that is not Python outside docs/ reaches every mutant. Limits:
an import made by name at run time, and a test module's own imports, are not followed.
"""
from __future__ import annotations

import ast
import json
import pathlib
import re
import subprocess

from tools import walk

# A change to any of these reaches every mutant: the runner, the selection, what both import, how shards are dealt,
# and the merge group.
RUN_ALL = frozenset(("tools/mutants.py", "tools/reached.py", "tools/walk.py", "tools/__init__.py",
                     "tools/mutants_of/__init__.py", "tools/mutants_of/common.py", "tools/mutants_of/weights.json",
                     "tools/verify.py", ".github/workflows/verify.yml", "tools/needs_passed.py", "Makefile"))
# A file that is not Python may be read by any test, so a change to one reaches every mutant, but here.
SKIPPED = ("docs/",)
SHA = re.compile(r"[0-9a-f]{40}")
SECONDS = 60


def _module_file(name: str, files) -> str | None:
    path = name.replace(".", "/")
    for found in (path + ".py", path + "/__init__.py"):
        if found in files:
            return found
    return None


def imports(source: str, path: str, files: frozenset) -> set:
    """The files of `files` that the Python text `source`, at `path`, imports. Raises SyntaxError as walk.parse does."""
    package = path.rsplit("/", 1)[0].split("/") if "/" in path else []
    found = set()
    for node in ast.walk(walk.parse(source, path)):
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
    for test in (mutant[4] if len(mutant) > 4 else ()):
        parts = test.split(".")
        modules = [_module_file(".".join(parts[:at]), graph) for at in range(len(parts), 0, -1)]
        paths |= set([found for found in modules if found][:1])
    return frozenset(paths | _closure(graph, owner, memo))


def chosen(changed: list, groups: list, graph: dict) -> tuple:
    """(the mutants of `groups`, a list of (the file that defines them, mutants), that the paths `changed` reach, or None
    for every mutant; a code for why). `graph` maps each Python file of the tree to the files it imports."""
    for path in sorted(changed):
        if path in RUN_ALL:
            return None, "runner_changed:%r" % path
        if path.startswith("tests/") and path.endswith(".py") and not path.rsplit("/", 1)[-1].startswith("test_"):
            return None, "test_helper_changed:%r" % path
        if path.endswith(".py") and path not in graph:     # gone from the head, so its importers cannot be read
            return None, "module_gone:%r" % path
        if not path.endswith(".py") and not path.startswith(SKIPPED):
            return None, "data_changed:%r" % path
    changed, memo = set(changed), {}
    return [mutant for owner, mutants in groups for mutant in mutants if reach(mutant, owner, graph, memo) & changed], \
        "reached"


def git(root: pathlib.Path, *args: str) -> tuple:
    """(git's exit status, what it printed) for `args` in `root`."""
    done = subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True, timeout=SECONDS)
    return done.returncode, done.stdout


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
    return {path.relative_to(root).as_posix(): imports(path.read_text(encoding="utf-8"), path.relative_to(root).as_posix(),
                                                         files) for path in paths}


def told(environ, root: pathlib.Path, groups: list, shard: list, run=git) -> str:
    """The line a merge group's shard prints: how many mutants the change reaches, of all and of `shard`, or why every
    one."""
    every = sum(len(mutants) for _, mutants in groups)
    paths, why = changed(environ, root, run)
    picked = None
    if paths is not None:
        try:
            picked, why = chosen(paths, groups, graph(root))
        except (SyntaxError, OSError, UnicodeDecodeError) as err:
            why = "tree_unreadable:" + type(err).__name__
    if picked is None:
        return "selection, printed and not applied (issue 1583): every mutant, %d (%s)" % (every, why)
    reached = set(picked)
    return "selection, printed and not applied (issue 1583): %d of %d mutants, %d of this shard's %d" \
        % (len(picked), every, sum(mutant in reached for mutant in shard), len(shard))
