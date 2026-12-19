"""What of the head a change reaches, for a reader to read beside the diff (issue 2310; issue 2295, part 1).

`select(head, diff, room, bodies)` names, in a fixed order, the test classes, mutant entries and checks of the head
unpacked at `head` that name a path the diff changes or a name it touches: test classes first, those a touched
target's mutants name among them, then the mutant entries, then the checks. An entry is a pointer: path, line span,
kind and what matched; with `bodies`, its lines too, numbered. It is kept whole while it fits `room`, as the Task
carries it, or dropped whole and named. Each file is read by its name, through no link, under `head`, and parsed,
never imported or run (decision 0138). `text` makes the Task's text `reach:<content id>`, `outside` like the diff.
"""
from __future__ import annotations

import ast
import os
import re

from harness import task

# The kinds of entry, in the order they are named.
KINDS = ("test", "mutant", "check")
# A file of the head, opened by its one name through no link, and never waited on, as harness/head.py opens a folder.
FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
FOLDER = FILE | os.O_DIRECTORY
DEFINES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
SOURCE = 8 * 1024 * 1024   # bytes a file read may hold: this repo's largest is under 2 MiB
BUILT = 1 << 22            # items and characters the names a file of mutants binds may build, all told
COMMON = "tools.mutants_of.common"
# The names of the files read in each folder: plain ones alone, so that no name the head chose can forge a line.
TESTS, MUTANTS, CHECKS = (re.compile(r"test_\w+\.py", re.A), re.compile(r"\w+\.py", re.A),
                          re.compile(r"check_\w+\.py", re.A))


def _open(at: int, parts: list, flags: int):
    """An open descriptor of the name `parts` under the folder `at`, each part one name through no link, or None."""
    if not parts or any(part in ("", ".", "..") for part in parts):
        return None
    opened = []
    try:
        for part in parts[:-1]:
            at = os.open(part, FOLDER, dir_fd=at)
            opened.append(at)
        return os.open(parts[-1], flags, dir_fd=at)
    except OSError:
        return None
    finally:
        for fd in opened:
            os.close(fd)


def _read(root: int, path: str):
    """The text of the file `path` of the head, or None where it cannot be read whole, or is not UTF-8. The head as
    harness/head.py unpacks it holds regular files and folders alone; a folder cannot be read."""
    fd = _open(root, path.split("/"), FILE)
    if fd is None:
        return None
    try:
        chunks, size = [], 0
        while size <= SOURCE:
            chunk = os.read(fd, 1 << 16)
            if not chunk:
                return b"".join(chunks).decode("utf-8")
            chunks.append(chunk)
            size += len(chunk)
        return None
    except (OSError, UnicodeDecodeError):
        return None
    finally:
        os.close(fd)


def _names(root: int, folder: str, plain) -> list:
    """The names in the head's folder `folder` that `plain` matches whole, sorted; none where it is no folder."""
    fd = _open(root, folder.split("/"), FOLDER)
    if fd is None:
        return []
    try:
        return sorted(name for name in os.listdir(fd) if plain.fullmatch(name))
    except OSError:
        return []
    finally:
        os.close(fd)


def _parsed(root: int, path: str) -> tuple:
    """(the head's file `path` parsed, its lines), or (None, []) where it cannot be read or parsed."""
    source = _read(root, path)
    try:
        return ast.parse(source), source.splitlines(True)
    except (SyntaxError, ValueError, RecursionError, MemoryError, TypeError):     # TypeError: no file
        return None, []


def touched(diff: str) -> dict:
    """{each path the diff changes: the head's lines it touches}, counted as harness/task.py numbers a diff. A removed
    line touches the head's line it falls before. A path git quotes, or with a control character, is left out."""
    found, path, base, old, new, line = {}, None, None, 0, 0, 0
    for row in task.ROW.findall(diff):
        mark = row[:1]
        if mark == "\\":
            continue
        if mark == "-" and old > 0:
            old -= 1
            found[path].add(line)
            continue
        context = mark in (" ", "\r", "\n")
        if (mark == "+" and new > 0) or (context and old > 0 and new > 0):
            if mark == "+":
                found[path].add(line)
            line, new, old = line + 1, new - 1, old - context
            continue
        header = task.HUNK.match(row) if path is not None else None
        old, new = (int(header.group(1) or 1), int(header.group(3) or 1)) if header else (0, 0)
        line = int(header.group(2)) if header else 0
        name = row[6:].rstrip("\n")
        if header:
            continue
        if row.startswith("diff --git "):
            path = base = None
        elif row.startswith("--- a/") and name.isprintable():
            base = name
        elif row.startswith("+++ b/") and name.isprintable():
            path = name
        elif row.startswith("+++ /dev/null") and base is not None:
            path = base
        if path is not None:
            found.setdefault(path, set())
    return {path: frozenset(lines) for path, lines in found.items()}


def _defined(tree, lines: frozenset) -> set:
    """The names of what `tree` defines or assigns at its top level across any of `lines`, its classes' and functions'
    own at any depth."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, DEFINES) or isinstance(node, ast.Assign) and node in tree.body:
            if any(node.lineno <= at <= node.end_lineno for at in lines):
                names |= {node.name} if isinstance(node, DEFINES) else \
                    {target.id for target in node.targets if isinstance(target, ast.Name)}
    return names


def _module(path: str) -> str:
    return path[:-3].replace("/", ".") if path.endswith(".py") else ""


def _imports(tree) -> set:
    found = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found |= {node.module} | {node.module + "." + alias.name for alias in node.names}
    return found


def _said(node) -> tuple:
    """(the names `node` reads, the strings it holds)."""
    names, strings = set(), []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            names.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            names.add(sub.attr)
        elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            strings.append(sub.value)
    return names, strings


def _matched(node, paths: list, names: dict, imported: set):
    """The first changed path a string of `node` holds, else the first changed name it reads of a module `imported`."""
    read, strings = _said(node)
    for path in paths:
        if any(path in string for string in strings):
            return path
    for name in sorted(names):
        if name in read and names[name] & imported:
            return name
    return None


def _entry(path: str, node, kind: str, matched: str, lines: list) -> dict:
    return {"path": path, "start": node.lineno, "end": node.end_lineno, "kind": kind, "matched": matched,
            "body": "".join(lines[node.lineno - 1:node.end_lineno])}


def _value(node, bound: dict, built: list):
    """What `node` is, read as data: a text, a tuple of them, a name `bound` binds, or two of these added; None for
    anything else, or once all a file builds passes BUILT."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.Name):
        return bound.get(node.id)
    if isinstance(node, (ast.Tuple, ast.List)):
        items = tuple(_value(item, bound, built) for item in node.elts)
        return None if None in items else items
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _value(node.left, bound, built), _value(node.right, bound, built)
        if type(left) is not type(right) or left is None:
            return None
        built[0] += len(left) + len(right)
        return left + right if built[0] <= BUILT else None
    return None


def _bound(tree, common: dict, built: list) -> dict:
    """The names a file of mutants binds at its top level, and those it imports from common.py, as data."""
    bound = {}
    for node in tree.body if tree else ():
        if isinstance(node, ast.ImportFrom) and node.module == COMMON and not node.level:
            bound.update({alias.name: common.get(alias.name) for alias in node.names if alias.asname is None})
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            bound[node.targets[0].id] = _value(node.value, bound, built)
    return bound


def _mutants(root: int, paths: list) -> tuple:
    """(each mutant entry of a changed target, the test classes its tests name {(module, class): target})."""
    entries, named = [], {}
    common = _bound(_parsed(root, "tools/mutants_of/common.py")[0], {}, [0])
    files = ["tools/mutants_of/" + name for name in _names(root, "tools/mutants_of", MUTANTS) if name != "common.py"]
    for path in ["tools/mutants.py"] + files:
        tree, lines = _parsed(root, path)
        bound, built = _bound(tree, common, [0]), [0]     # what the names build, and then what the entries do
        for node in ast.walk(tree) if tree else ():
            if not isinstance(node, ast.Tuple) or len(node.elts) < 4:
                continue
            target = _value(node.elts[1], bound, built)
            if target not in paths:
                continue
            entries.append(_entry(path, node, "mutant", target, lines))
            tests = _value(node.elts[4], bound, built) if len(node.elts) > 4 else None
            for test in tests if isinstance(tests, tuple) else ():
                parts = test.split(".")
                if len(parts) > 2 and parts[0] == "tests":
                    named.setdefault(("tests/%s.py" % parts[1], parts[2]), target)
    return entries, named


def _tests(root: int, paths: list, names: dict, named: dict) -> list:
    entries = []
    for name in _names(root, "tests", TESTS):
        path = "tests/" + name
        tree, lines = _parsed(root, path)
        imported = _imports(tree) if tree else set()
        for node in tree.body if tree else ():
            if isinstance(node, ast.ClassDef):
                matched = named.get((path, node.name)) or _matched(node, paths, names, imported)
                if matched:
                    entries.append(_entry(path, node, "test", matched, lines))
    return entries


def _checks(root: int, paths: list) -> list:
    entries = []
    for name in _names(root, "tools", CHECKS):
        path = "tools/" + name
        tree, lines = _parsed(root, path)
        for node in tree.body if tree else ():
            matched = _matched(node, paths, {}, set())
            if matched:
                entries.append(_entry(path, node, "check", matched, lines))
    return entries


def pointer(entry: dict) -> str:
    return "%s:%d-%d %s %s\n" % (entry["path"], entry["start"], entry["end"], entry["kind"], entry["matched"])


def shown(entry: dict) -> str:
    """The entry as a reader is given it: its pointer, then each of its lines numbered, where it carries them."""
    lines = entry.get("body", "").splitlines(True)
    return pointer(entry) + "".join("%d%s%s" % (entry["start"] + at, task.SEPARATOR, line)
                                    for at, line in enumerate(lines))


def select(head: str, diff: str, room: int, bodies: bool = False) -> tuple:
    """(the entries kept, in the fixed order, the most that fit `room`; the entries dropped, named by their pointers).
    `head` is the folder the head is unpacked to; `diff` the change as git writes it."""
    changed = touched(diff)
    if not changed:
        return [], []
    paths = sorted(changed)
    root = os.open(head, os.O_RDONLY | os.O_DIRECTORY)
    try:
        names = {}
        for path in paths:
            tree = _parsed(root, path)[0] if path.endswith(".py") else None
            for name in _defined(tree, changed[path]) if tree else ():
                names.setdefault(name, set()).add(_module(path))
        mutants, named = _mutants(root, paths)
        found = _tests(root, paths, names, named) + mutants + _checks(root, paths)
    finally:
        os.close(root)
    kept, dropped = [], []
    for entry in sorted(found, key=lambda e: (KINDS.index(e["kind"]), e["path"], e["start"])):
        if not bodies:
            del entry["body"]
        if task.carried(shown(entry)) <= room:
            kept.append(entry)
            room -= task.carried(shown(entry))
        else:
            dropped.append({key: entry[key] for key in ("path", "start", "end", "kind", "matched")})
    return kept, dropped


def text(kept: list, dropped: list, content_id: str, source: str) -> dict:
    """The Task's text of what the change reaches: `outside`, whoever wrote the head, as the diff is; each dropped
    entry named after those kept."""
    body = "".join(shown(entry) for entry in kept) + "".join("dropped " + pointer(entry) for entry in dropped)
    return {"id": "reach:" + content_id.split(":", 1)[1], "trust": "outside", "source": source, "body": body}
