"""What of the head a change reaches, for a reader to read beside the diff (issue 2310; issue 2295, part 1).

`select(head, diff, room, bodies)` names, in a fixed order, the test classes tools/reach_run.py runs first or
reaches, by its rule copied, not imported, those edited first; then the mutant entries of each changed target, read
by tools/check_decisions.py's `data`; then each check's statements naming a changed path. An entry is a pointer:
path, line span, kind and what matched; with `bodies`, its lines too, numbered. It is kept whole while it fits
`room`, as the Task carries it; the files of those dropped are named, GROUPS of a kind, then counted. Each file is
read by its name, through no link, within harness/structure.py's bounds, and parsed, never imported or run (decision
0138).
"""
from __future__ import annotations

import ast
import os
import re

from harness import structure, task
from tools import check_decisions

# The kinds of entry, in the order they are named.
KINDS = ("test", "mutant", "check")
# A file of the head, opened by its one name through no link, and never waited on, as harness/head.py opens a folder.
FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
FOLDER = FILE | os.O_DIRECTORY
GROUPS = 20     # files named of each kind whose entries are dropped; the rest are counted
SLOW = ("test_simulator", "test_issue_simulator", "test_reasons")     # tools/verify.py's, which reach_run runs not
# A name the head chose is read only when plain, so that none can forge a line a reader is given.
PLAIN, MUTANTS = re.compile(r"[\w.-]+", re.A), re.compile(r"[a-z_][a-z0-9_]*\.py")
NOT_DATA = (check_decisions.NotData, SyntaxError, ValueError, RecursionError, MemoryError)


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
    except (OSError, ValueError):
        return None
    finally:
        for fd in opened:
            os.close(fd)


def _read(head: dict, path: str, most: int):
    """The bytes of the regular file `path` of the head, or None past `most` or the bytes left, charged to the head."""
    fd = _open(head["root"], path.split("/"), FILE)
    if fd is None:
        return None
    try:
        if not os.path.isfile(fd):
            return None
        chunks, size = [], 0
        while size <= min(most, head["bytes"]):
            chunk = os.read(fd, 1 << 16)
            if not chunk:
                head["bytes"] -= size
                return b"".join(chunks)
            chunks.append(chunk)
            size += len(chunk)
        return None
    except OSError:
        return None
    finally:
        os.close(fd)


def _listed(head: dict, parts: list) -> list:
    """[(name, whether a folder)] of the plain names in the head's folder `parts`, through no link; [] for none."""
    fd = _open(head["root"], parts, FOLDER) if parts else os.dup(head["root"])
    if fd is None:
        return []
    try:
        with os.scandir(fd) as entries:
            return sorted((e.name, e.is_dir(follow_symlinks=False)) for e in entries if PLAIN.fullmatch(e.name)
                          and (e.is_dir(follow_symlinks=False) or e.is_file(follow_symlinks=False)))
    except OSError:
        return []
    finally:
        os.close(fd)


def _files(head: dict) -> list:
    """The head's Python files, sorted: at most harness/structure.py's FILES."""
    found, todo = [], [[]]
    while todo and len(found) <= structure.FILES:
        folder = todo.pop()
        for name, inner in _listed(head, folder):
            if inner:
                todo.append(folder + [name])
            elif name.endswith(".py"):
                found.append("/".join(folder + [name]))
    return sorted(found)[:structure.FILES]


def _lines(text: str) -> list:
    """`text`'s lines, each with its newline, as ast counts them once a carriage return is one: a form feed or a
    separator ends none."""
    parts = text.split("\n")
    return [part + "\n" for part in parts[:-1]] + [parts[-1]] * bool(parts[-1])


def _parsed(head: dict, path: str) -> tuple:
    """(the head's file `path` parsed, its lines), or (None, []); within the tokens left, charged to the head."""
    raw = _read(head, path, structure.FILE_BYTES)
    try:
        source = raw.decode("utf-8")
        tree, tokens = structure._parse(source, min(structure.FILE_TOKENS, head["tokens"]))
    except (AttributeError, UnicodeDecodeError):    # AttributeError: no file
        return None, []
    except structure.Unparsed as err:
        head["tokens"] -= err.tokens
        return None, []
    head["tokens"] -= tokens
    return tree, _lines(source.replace("\r\n", "\n").replace("\r", "\n"))


def _top(text: str) -> bool:
    """Whether the line `text` holds code at column 0, as tools/hunks.py reads one."""
    code = text.lstrip(" \t\f")
    return code[:1] not in ("", "#") and not text[:len(text) - len(code)].rsplit("\f", 1)[-1]


def touched(diff: str) -> dict:
    """{each path the diff changes: the head's lines it touches}, read as harness/task.py numbers a diff, the lines
    tools/hunks.py finds in the same change as `-U0`. A path git quotes, or with a control character, is left out."""
    found, path, base, old, new, line, run = {None: set()}, None, None, 0, 0, 0, None
    for row in task.ROW.findall(diff) + [""]:
        mark = row[:1]
        if mark == "\\":
            continue
        if mark in ("-", "+") and (old if mark == "-" else new) > 0:
            run = run or [line, 0, 0]      # where a run of changes starts in the head; the lines it removes, adds
            run[2 if mark == "+" else 1] += 1
            if mark == "-":
                old -= 1
                found[path] |= {0} if any(_top(part) for part in row[1:].split("\r")) else set()
            else:
                line, new = line + 1, new - 1
            continue
        if run:
            start, removed, added = run
            found[path] |= set(range(start - 1, start + added + 1) if removed and added else
                               range(start, start + added) if added else (start - 1, start))
            run = None
        if mark in (" ", "\r", "\n") and old > 0 and new > 0:
            line, old, new = line + 1, old - 1, new - 1
            continue
        header = task.HUNK.match(row)
        old, new = (int(header.group(1) or 1), int(header.group(3) or 1)) if header else (0, 0)
        line = int(header.group(2)) + (new == 0) if header else 0     # a hunk adding nothing starts before its line
        name = row[6:].rstrip("\n")
        name = name[:-1] if name.endswith("\t") else name     # git ends a name holding a space with a tab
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
        elif row.startswith(("rename from ", "rename to ")):     # a move with no hunk changes both paths
            moved = row.split(" ", 2)[2].rstrip("\n")
            found.setdefault(moved if moved.isprintable() and moved[:1] != '"' else None, set())
        found.setdefault(path, set())
    del found[None]
    return {path: frozenset(lines) for path, lines in found.items()}


# From here to _defines, tools/reach_run.py's rule, copied and not imported, as harness/structure.py's is (record 1756).
def module_of(rel: str) -> str:
    name = rel[:-3].replace("/", ".")
    return name[:-len(".__init__")] if name.endswith(".__init__") else name


def imports(tree, rel: str) -> dict:
    """{the name an import in `tree` binds: each module any scope binds it to}, relative ones read from `rel`."""
    package = module_of(rel) if rel.endswith("/__init__.py") else rel.rpartition("/")[0].replace("/", ".")
    each = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                each.setdefault(alias.asname or alias.name.split(".")[0], set()).add(
                    alias.name if alias.asname else alias.name.split(".")[0])
                each.setdefault(alias.name, set()).add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            parts = package.split(".") if package else []
            if node.level > len(parts):
                continue
            stem = parts[:len(parts) - node.level + 1] if node.level else []
            base = ".".join(stem + ([node.module] if node.module else []))
            for alias in node.names:
                each.setdefault(alias.asname or alias.name, set()).add(base + "." + alias.name)
    return each


def _prefixes(dotted: str) -> list:
    parts = dotted.split(".", structure.CHAIN)[:structure.CHAIN]     # a long chain costs no more than a short one
    return [".".join(parts[:end]) for end in range(len(parts), 0, -1)]


def _strings(tree) -> set:
    return {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}


def _names_a_file(strings: set, paths: tuple):
    """The first of `paths` `strings` name: whole, by its end, or by its last part, a Python file's beside each of
    its folders; or None."""
    pieces, lasts = {piece for text in strings for piece in text.split("/")}, {}
    for rel in paths:
        lasts.setdefault(rel.rpartition("/")[2], set()).add("/" + rel)
    ends = {rel[1:] for text in strings for rel in lasts.get(text.rpartition("/")[2], ())
            if text.endswith(rel) or text == rel[1:]}     # only those sharing its last part are compared
    for rel in paths:
        folders, _, last = rel.rpartition("/")
        if rel in ends \
                or not rel.endswith(".py") and last in strings \
                or rel.endswith(".py") and folders and last in pieces and all(p in pieces for p in folders.split("/")):
            return rel
    return None


def reached(trees: dict, changed: tuple) -> set:
    """The modules of `changed`, or importing one at any remove, or naming a changed file of data, among `trees`;
    a test module carries reach by its imports alone."""
    importers, found = {}, set()
    todo = [module_of(rel) for rel in changed if rel.endswith(".py")]
    files = tuple(rel for rel in changed if not rel.endswith(".py"))
    for rel, tree in trees.items():
        for named in set().union(*imports(tree, rel).values()):
            for prefix in _prefixes(named):
                importers.setdefault(prefix, set()).add(module_of(rel))
        if not _test(rel) and files and _names_a_file(_strings(tree), files):
            todo.append(module_of(rel))
    while todo:
        name = todo.pop()
        if name not in found:
            found.add(name)
            todo.extend(importers.get(name, ()))
    return found


def _chain(node) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join(([node.id] + parts[::-1])[:structure.CHAIN]) if isinstance(node, ast.Name) else ""


def _reaches(node, names: set, modules: set, data: tuple):
    """What `node` uses of `names`, a chain into `modules`, a string or an import naming one, or a changed file."""
    held = {id(inner.value) for inner in ast.walk(node) if isinstance(inner, ast.Attribute)}
    for inner in ast.walk(node):
        if isinstance(inner, ast.Name) and inner.id in names:
            return inner.id
        chain = _chain(inner) if isinstance(inner, ast.Attribute) and id(inner) not in held else ""    # outermost only
        if chain and any(p in modules for p in _prefixes(chain)):
            return chain
        if isinstance(inner, ast.Constant) and inner.value in modules:
            return inner.value
        if isinstance(inner, (ast.Import, ast.ImportFrom)):
            for module in (p for m in imports(inner, "").values() for each in m for p in _prefixes(each)):
                if module in modules:
                    return module
    return _names_a_file(_strings(node), data) if data else None


def _defines(node) -> set:
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        return {node.name}
    targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
    return {inner.id for target in targets for inner in ast.walk(target) if isinstance(inner, ast.Name)}


def _test(rel: str) -> bool:
    return rel.startswith("tests/") and rel.rpartition("/")[2].startswith("test")


def _start(node) -> int:
    """The first line of `node`, its decorators' among them."""
    return min([node.lineno] + [above.lineno for above in getattr(node, "decorator_list", ())])


def _entry(path: str, node, kind: str, matched: str, lines: list, edited: bool = False) -> dict:
    """`edited` is the selector's own, never `matched`, which may name what the head chose (issue 2295)."""
    return {"path": path, "start": _start(node), "end": node.end_lineno, "kind": kind, "matched": matched,
            "edited": edited, "body": "".join(lines[_start(node) - 1:node.end_lineno])}


def _tests(parsed: dict, changed: dict) -> list:
    """The classes of each test module that tools/reach_run.py runs first, as edited, or as reaching a change."""
    trees = {rel: tree for rel, (tree, _) in parsed.items() if tree is not None}
    modules, data, entries = reached(trees, tuple(sorted(changed))), tuple(sorted(changed)), []
    for rel in sorted(rel for rel in trees if _test(rel) and module_of(rel).rpartition(".")[2] not in SLOW):
        tree, lines = parsed[rel]
        classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
        spans = {node: set(range(node.lineno - len(node.decorator_list), node.end_lineno + 1)) for node in classes}
        edited, owner = changed.get(rel, frozenset()), {at: node for node, span in spans.items() for at in span}
        # A line outside every class, or a run crossing from one class to the next, edits the module whole.
        whole = rel in changed and (not edited or any(at not in owner or at + 1 in edited and owner.get(at + 1) is not
                                                      owner[at] for at in edited))
        edits = {node.name for node in classes if rel in changed and (whole or spans[node] & edited)}
        names = {name for name, named in imports(tree, rel).items()
                 if any(p in modules for m in named for p in _prefixes(m))}
        helpers, todo, users = set(), list(edits), {}
        for node in tree.body:
            for name in {inner.id for inner in ast.walk(node) if isinstance(inner, ast.Name)} if _defines(node) else ():
                users.setdefault(name, []).append(node)
            todo += _defines(node) if _defines(node) and _reaches(node, names, modules, data) else ()
        while todo:     # a helper reaching a change, or an edited class, carries it to whatever names it
            name = todo.pop()
            if name not in helpers:
                helpers.add(name)
                todo += [each for node in users.get(name, ()) for each in _defines(node)]
        for node in classes:
            matched = "edited" if node.name in edits else _reaches(node, names | helpers, modules, data)
            if matched:
                entries.append(_entry(rel, node, "test", matched, lines, node.name in edits))
    return entries


def _target(mutant):
    described = isinstance(mutant, tuple) and len(mutant) > 1 and isinstance(mutant[0], str)
    return mutant[1] if described and isinstance(mutant[1], str) else None


def _mutants(parsed: dict, paths: tuple) -> list:
    """Each mutant entry of a changed target, as the runner reads its file, from the parse already made; spanning its
    own lines where its description is written out, else its list's."""
    entries, folder = [], "tools/mutants_of/"
    try:
        common = check_decisions.data("".join(parsed.get(folder + "common.py", (None, []))[1]).encode())
    except NOT_DATA:
        common = {}
    for rel in sorted(parsed):
        name = rel[len(folder):]
        if not rel.startswith(folder) or not MUTANTS.fullmatch(name) or name in ("common.py", "__init__.py"):
            continue
        tree, lines = parsed[rel]
        raw = "".join(lines).encode()
        if len(raw) > check_decisions.DATA_BYTES:     # as the runner refuses it
            continue
        try:
            mutants = check_decisions.data(raw, common).get("MUTANTS") if tree is not None else None
        except NOT_DATA:
            mutants = None
        if not isinstance(mutants, list) or not any(_target(mutant) in paths for mutant in mutants):
            continue
        written = {node.elts[0].value: node for node in ast.walk(tree) if isinstance(node, ast.Tuple) and node.elts
                   and isinstance(node.elts[0], ast.Constant) and isinstance(node.elts[0].value, str)}
        whole = next((node for node in tree.body if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "MUTANTS" for target in node.targets)), tree.body[-1])
        for mutant in mutants:
            if _target(mutant) in paths:
                entries.append(_entry(rel, written.get(mutant[0], whole), "mutant", mutant[1], lines))
    return entries


def _checks(parsed: dict, paths: tuple) -> list:
    entries = []
    for rel in sorted(parsed):
        tree, lines = parsed[rel]
        if tree is not None and rel.startswith("tools/check_") and "/" not in rel[len("tools/"):]:
            for node in tree.body:
                matched = _names_a_file(_strings(node), paths)
                if matched:
                    entries.append(_entry(rel, node, "check", matched, lines))
    return entries


def pointer(entry: dict) -> str:
    return "%s:%d-%d %s %s\n" % (entry["path"], entry["start"], entry["end"], entry["kind"], entry["matched"])


def shown(entry: dict) -> str:
    """The entry as a reader is given it: its pointer, then each of its lines numbered, where it carries them."""
    return pointer(entry) + "".join("%d%s%s" % (entry["start"] + at, task.SEPARATOR, line)
                                    for at, line in enumerate(_lines(entry.get("body", ""))))


def select(head: str, diff: str, room: int, bodies: bool = False) -> tuple:
    """(the entries kept, in the fixed order, the most that fit `room`; the files of those dropped, each with kind,
    span and count, GROUPS of a kind, then the rest counted). `head` is the unpacked head's folder."""
    changed = touched(diff)
    if not changed:
        return [], []
    paths = tuple(sorted(changed))
    read = {"root": os.open(head, os.O_RDONLY | os.O_DIRECTORY), "bytes": structure.BYTES, "tokens": structure.TOKENS}
    try:
        parsed = {rel: _parsed(read, rel) for rel in _files(read)}
        found = _tests(parsed, changed) + _mutants(parsed, paths) + _checks(parsed, paths)
    finally:
        os.close(read["root"])
    kept, groups = [], {}
    # The edited test classes lead, as the reader is most likely to need them (issue 2295).
    for entry in sorted(found, key=lambda e: (KINDS.index(e["kind"]), not e["edited"], e["path"], e["start"])):
        if not bodies:
            del entry["body"]
        if task.carried(shown(entry)) <= room:
            kept.append(entry)
            room -= task.carried(shown(entry))
            continue
        group = groups.setdefault((entry["kind"], entry["path"]), dict(entry, count=0))
        group["end"], group["count"] = max(group["end"], entry["end"]), group["count"] + 1
        group["start"] = min(group["start"], entry["start"])     # the edited classes lead, out of line order
    dropped = []
    for kind in KINDS:
        files = [{key: group[key] for key in ("kind", "path", "start", "end", "count")}
                 for (of, _), group in groups.items() if of == kind]
        dropped += files[:GROUPS] + [{"kind": kind, "more": sum(g["count"] for g in files[GROUPS:]),
                                      "files": len(files) - GROUPS}] * (len(files) > GROUPS)
    return kept, dropped


def named(group: dict) -> str:
    if "more" in group:
        return "dropped %d more %s entries in %d files\n" % (group["more"], group["kind"], group["files"])
    return "dropped %d %s %s:%d-%d\n" % (group["count"], group["kind"], group["path"], group["start"], group["end"])


def text(kept: list, dropped: list, content_id: str, source: str) -> dict:
    """The Task's text of what the change reaches: `outside`, whoever wrote the head, as the diff is; the files of
    the entries dropped named after those kept."""
    body = "".join(shown(entry) for entry in kept) + "".join(named(group) for group in dropped)
    return {"id": "reach:" + content_id.partition(":")[2], "trust": "outside", "source": source, "body": body}
