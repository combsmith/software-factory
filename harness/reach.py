"""What of the head a change reaches, for a reader to read beside the diff (issue 2310; issue 2295, part 1).

`select(head, diff, room, bodies, at)` names, in a fixed order, the test classes tools/reach_run.py runs first or
reaches, by its rule copied, not imported, those edited first; then the mutant entries of each changed target, read
by tools/check_decisions.py's `data`; then each check's statements naming a changed path. An entry is a pointer:
path, line span, kind and what matched; with `bodies`, its lines too, numbered. It is kept whole while it fits
`room`, as the Task carries it; the files of those dropped are counted by kind within it, then named, at most
GROUPS of a kind, as room is left. Each file is read by its name, through no link, within harness/structure.py's
bounds, and parsed, never imported or run (decision 0138).
"""
from __future__ import annotations

import ast
import os
import re

from harness import structure, task
from harness.head import MEMBERS, PARTS
from tools import check_decisions

# The kinds of entry, in the order they are named.
KINDS = ("test", "mutant", "check")
# A file of the head, opened by its one name through no link, and never waited on, as harness/head.py opens a folder.
FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
FOLDER = FILE | os.O_DIRECTORY
GROUPS = 20     # files named of each kind whose entries are dropped; the rest are counted
# harness/structure.py's codes for a text that is no Python; any other refusal is reach's own bound, told (issue 2350).
INVALID = ("no Python", "SyntaxError", "IndentationError", "TabError", "ValueError", "TokenError")
NONE = {"none": "reached"}      # the notice where nothing reaches the paths changed; with none, no room (issue 2350)
# The steps matching strings to changed paths may take; past them none is named, and that is told (issue 2318). A
# step: an end looked up, one per 64 characters hashed, or a path set beside its folders.
MATCHES = 200000
SLOW = ("test_simulator", "test_issue_simulator", "test_reasons")     # tools/verify.py's, which reach_run runs not
# A name the head chose is read only when plain, so that none can forge a line a reader is given.
PLAIN = re.compile(r"[\w.-]+", re.A)
FOLDER_OF_MUTANTS = "tools/mutants_of"
NOT_DATA = (check_decisions.NotData, SyntaxError, ValueError, RecursionError, MemoryError)
GONE = (FileNotFoundError, NotADirectoryError)     # a name gone since listed, or no folder: a link raced in, unfollowed


def _open(head: dict, parts: list, flags: int, at: int = None):
    """An open descriptor of the name `parts` under the head's folder `at`, else its root, each part one name through
    no link, or None; where it fails but as GONE, that is told, as a walk stopped (issue 2349)."""
    if not parts or any(part in ("", ".", "..") for part in parts):
        return None
    at, opened = head["root"] if at is None else at, []
    try:
        for part in parts[:-1]:
            at = os.open(part, FOLDER, dir_fd=at)
            opened.append(at)
        return os.open(parts[-1], flags, dir_fd=at)
    except GONE + (ValueError,):
        return None
    except OSError:
        head["walked"] = False     # out of descriptors, say: a file is not lost untold
        return None
    finally:
        for fd in opened:
            os.close(fd)


def _read(head: dict, path: str, most: int):
    """The bytes of the regular file `path` of the head, or None past `most` or the bytes left, charged to the head."""
    parts = path.split("/")
    at = _at(head, parts[:-1])
    fd = None if at is None else _open(head, parts[-1:], FILE, at)
    if fd is None:
        return None
    try:
        if not os.path.isfile(fd):
            return None
        chunks, size, most = [], 0, min(most, head["bytes"])
        while size <= most:
            chunk = os.read(fd, min(1 << 16, most + 1 - size))
            if not chunk:
                head["bytes"] -= size
                return b"".join(chunks)
            chunks.append(chunk)
            size += len(chunk)
        head["bytes"] -= size     # a file refused is charged what was read of it, one byte past its bound (issue 2327)
        head["cut"] = True
        return None
    except OSError:
        head["walked"] = False     # unread, told
        return None
    finally:
        os.close(fd)


def _at(head: dict, folder: list):
    """The head's folder `folder` opened, or None: the stack of the last one read is kept to the parts both share,
    the rest opened one name at a time, so sorted reads open each folder once (issue 2349)."""
    stack, shared = head.setdefault("stack", []), 0
    while shared < min(len(stack), len(folder)) and stack[shared][0] == folder[shared]:
        shared += 1
    while len(stack) > shared:
        os.close(stack.pop()[1])
    for part in folder[shared:]:
        fd = _open(head, [part], FOLDER, stack[-1][1] if stack else None)
        if fd is None:
            return None
        stack.append((part, fd))
    return stack[-1][1] if stack else head["root"]


def _shut(head: dict) -> None:
    """Close the folders the reads hold, the deepest first, each though one before it fails; the first failure is raised."""
    stack, failed = head.get("stack", []), []
    while stack:
        try:
            os.close(stack.pop()[1])
        except OSError as error:
            failed.append(error)
    if failed:
        raise failed[0]


def _a_file(entry) -> bool:
    """Whether `entry` is a file or a link to one, as pathlib, and tools/walk.py, read it: not where its stat fails."""
    try:
        return entry.is_file()
    except OSError:     # a link to itself, say; where pathlib would raise (EACCES), the rest is read, the safer side
        return False


def _listed(head: dict, parts: list) -> list:
    """[(name, whether a link)] of the regular files, and links to one, with plain names in the head's folder `parts`,
    reached through no link, as tools/walk.py lists them (a stat, no open); [] for none."""
    fd = _open(head, parts, FOLDER)
    if fd is None:
        return []
    try:
        with os.scandir(fd) as entries:
            return sorted((e.name, e.is_symlink()) for e in entries if PLAIN.fullmatch(e.name) and _a_file(e))
    except OSError:
        return []
    finally:
        os.close(fd)


def _files(head: dict) -> list:
    """The head's Python files, sorted: the first structure.FILES. Each folder is opened once, from its parent, through
    no link; each name listed is charged to head.py's MEMBERS. Past them, PARTS deep or FILES, the walk stops, told."""
    found, head["members"] = [], MEMBERS
    _walk(head, head["root"], ".", [], found)
    return found


def _walk(head: dict, at: int, name: str, folder: list, found: list) -> None:
    """Add to `found` the Python files in and below `name` of the folder `at`, the head's `folder`, in the order their
    paths sort, until the walk stops; a folder that fails to open but as GONE stops it."""
    try:
        fd = os.open(name, FOLDER, dir_fd=at)
        try:
            listed = []
            with os.scandir(fd) as entries:
                for entry in entries:
                    head["members"] -= 1
                    if head["members"] < 0 or len(folder) >= PARTS:     # more than a head holds, or a name it refuses
                        head["walked"] = False
                        return
                    inner = entry.is_dir(follow_symlinks=False)
                    if PLAIN.fullmatch(entry.name) and (inner or entry.is_file(follow_symlinks=False)):
                        listed.append((entry.name + "/" * inner, entry.name, inner))     # "a-b" sorts before "a/"
            for _, part, inner in sorted(listed):
                if "walked" in head:
                    break
                if inner:
                    _walk(head, fd, part, folder + [part], found)
                elif part.endswith(".py") and len(found) >= structure.FILES:
                    head["walked"] = False     # FILES found, and one more
                elif part.endswith(".py"):
                    found.append("/".join(folder + [part]))
        finally:
            os.close(fd)
    except GONE:
        pass
    except OSError:     # out of descriptors, say: a subtree is not lost untold
        head["walked"] = False


def _lines(text: str) -> list:
    """`text`'s lines, each with its newline, as ast counts them once a carriage return is one: a form feed or a
    separator ends none. A last line is given one, so nothing shown after runs onto it (issue 2327)."""
    parts = text.split("\n")
    return [part + "\n" for part in parts[:-1]] + [parts[-1] + "\n"] * bool(parts[-1])


def _parsed(head: dict, raw) -> tuple:
    """(the bytes `raw` of a file of the head parsed, its lines), or (None, []), or (None, None) where reach's own bound
    refused it; within the tokens left, charged to the head."""
    try:
        source = raw.decode("utf-8-sig")     # a mark of UTF-8 first, which Python and the runner read past
        tree, tokens = structure._parse(source, min(structure.FILE_TOKENS, head["tokens"]))
    except AttributeError:    # no file read
        return None, []
    except UnicodeDecodeError:     # as a head declaring its own encoding may be: unread, told
        head["cut"] = True
        return None, []
    except structure.Unparsed as err:
        head["tokens"] -= err.tokens
        parsed = None, [] if err.msg in INVALID else None
        head["cut"] = head.get("cut") or parsed[1] is None
        return parsed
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
                found[path] |= {0} if any(_top(part) for part in row[1:].rstrip("\n").split("\r")) else set()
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
            # A change with no hunk, as of a mode, a binary file or an empty one, is named by its header (issue 2327).
            same = row[len("diff --git a/"):].rstrip("\n")
            same = same[:(len(same) - 3) // 2]
            found.setdefault(same if row.rstrip("\n") == "diff --git a/%s b/%s" % (same, same) and same.isprintable()
                             else None, set())
        elif row.startswith("--- a/") and name.isprintable():
            base = name
        elif row.startswith("+++ b/") and name.isprintable():
            path = name
        elif row.startswith("+++ /dev/null") and base is not None:
            path = base
        elif row.startswith(("rename from ", "rename to ", "copy from ", "copy to ")):     # a move or copy with no hunk
            moved = row.split(" ", 2)[2].rstrip("\n")
            found.setdefault(moved if moved.isprintable() and moved[:1] != '"' else None, set())
        found.setdefault(path, set())
    del found[None]
    found.pop("", None)     # an empty name, as of `+++ b/`, names no path (issue 2327)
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


class _Paths:
    """The changed paths strings name, indexed once (issue 2318): whole, by an end after a slash, or a Python file by
    its last part beside its folders. Past MATCHES steps, none is named and `stopped` is set."""

    def __init__(self, paths: tuple):
        self.order, self.lengths = {rel: at for at, rel in enumerate(paths)}, {len(rel) for rel in paths}
        self.depth, self.lasts, self.inside = max([rel.count("/") for rel in paths] or [0]), {}, {}
        self.ends, self.left, self.stopped = {rel.rpartition("/")[2] for rel in paths}, MATCHES, False
        for rel in paths:
            folders, _, last = rel.rpartition("/")
            if not rel.endswith(".py"):
                self.lasts.setdefault(last, rel)     # the first, as order ranks them
            elif folders:
                self.inside.setdefault(last, []).append((rel, folders.split("/")))

    def _step(self, cost: int) -> bool:
        self.left -= cost
        self.stopped = self.stopped or self.left < 0
        return not self.stopped

    def first(self, strings: set, files: bool = False):
        """The first changed path `strings` name, of those not Python files alone where `files`; or None."""
        found, pieces = set(), {piece for text in strings for piece in text.split("/")}
        for text in strings if not self.stopped else ():
            found.update([self.lasts[text]] if text in self.lasts else ())
            ends, at = [text] * (len(text) in self.lengths), len(text)
            for _ in range(self.depth + 1 if text.rpartition("/")[2] in self.ends else 0):    # each end after a slash
                at = text.rfind("/", 0, at)
                if at < 0 or not self._step(1):
                    break
                if len(text) - at - 1 in self.lengths:     # cut only where a path is as long
                    ends.append(text[at + 1:])
            for end in ends:
                if not self._step(len(end) // 64):
                    return None
                found.update([end] if end in self.order and not (files and end.endswith(".py")) else ())
        for piece in pieces if not files else ():
            for rel, folders in self.inside.get(piece, ()):
                if not self._step(1 + len(folders)):
                    return None
                found.update([rel] if all(part in pieces for part in folders) else ())
        return min(found, key=self.order.get) if found and not self.stopped else None


def reached(trees: dict, changed: tuple, paths: _Paths) -> set:
    """The modules of `changed`, or importing one at any remove, or naming a changed file of data, among `trees`;
    a test module carries reach by its imports alone."""
    importers, found = {}, set()
    todo = [module_of(rel) for rel in changed if rel.endswith(".py")]
    files = any(not rel.endswith(".py") for rel in changed)
    for rel, tree in trees.items():
        for named in set().union(*imports(tree, rel).values()):
            for prefix in _prefixes(named):
                importers.setdefault(prefix, set()).add(module_of(rel))
        if not _test(rel) and files and paths.first(_strings(tree), files=True):
            todo.append(module_of(rel))
    packages = set()
    while todo:
        name = todo.pop()
        if name not in found:
            found.add(name)
            todo.extend(importers.get(name, ()))
            # A star import of a package above may bind it, as its __all__ can name it (issue 2472). Each package is
            # read once, to CHAIN - 1 parts: _prefixes keys a star import of a deeper package without its .*.
            parts = name.split(".", structure.CHAIN)[:structure.CHAIN]
            for end in range(len(parts) - 1, 0, -1):
                package = ".".join(parts[:end])
                if package in packages:
                    break
                packages.add(package)
                todo.extend(importers.get(package + ".*", ()))
    return found


def _chain(node) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join(([node.id] + parts[::-1])[:structure.CHAIN]) if isinstance(node, ast.Name) else ""


def _reaches(node, names: set, modules: set, paths: _Paths, rel: str):
    """What `node`, in the file `rel`, uses of `names`, a chain into `modules`, a string or an import naming one, or a
    changed file."""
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
            # Every module each name binds, relative to `rel` (issue 2330), in one order (issue 2327).
            for module in (p for m in imports(inner, rel).values() for each in sorted(m) for p in _prefixes(each)):
                if module in modules:
                    return module
    return paths.first(_strings(node))


def _defines(node) -> set:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {node.name}
    targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
    return {inner.id for target in targets for inner in ast.walk(target) if isinstance(inner, ast.Name)}


def _test(rel: str) -> bool:
    return rel.startswith("tests/") and rel.rpartition("/")[2].startswith("test")


def _start(node) -> int:
    """The first line of `node`, its decorators' among them."""
    return min([node.lineno] + [above.lineno for above in getattr(node, "decorator_list", ())])


def _entry(path: str, node, kind: str, matched: str, edited: bool = False) -> dict:
    """A pointer, its lines copied once kept, so many sharing one span cost only their count (issue 2318). `edited`
    is the selector's own, never `matched`, which may name what the head chose (issue 2295)."""
    return {"path": path, "start": _start(node), "end": node.end_lineno, "kind": kind, "matched": matched,
            "edited": edited}


def _tests(parsed: dict, changed: dict, paths: _Paths) -> list:
    """The classes of each test module that tools/reach_run.py runs first, as edited, or as reaching a change."""
    trees = {rel: tree for rel, (tree, _) in parsed.items() if tree is not None}
    modules, entries = reached(trees, tuple(sorted(changed)), paths), []
    # Built once, not for each star import; a package is matched to CHAIN parts, as every chain is.
    packages = {p for r in modules for p in _prefixes(r.rpartition(".")[0]) if p}
    for rel in sorted(rel for rel in trees if _test(rel) and module_of(rel).rpartition(".")[2] not in SLOW):
        tree = parsed[rel][0]
        classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
        spans = {node: set(range(_start(node), node.end_lineno + 1)) for node in classes}
        edited, owner = changed.get(rel, frozenset()), {at: node for node, span in spans.items() for at in span}
        # A line outside every class, or a run crossing from one class to the next, edits the module whole.
        whole = rel in changed and (not edited or any(at not in owner or at + 1 in edited and owner.get(at + 1) is not
                                                      owner[at] for at in edited))
        edits = {node.name for node in classes if rel in changed and (whole or spans[node] & edited)}
        bound = imports(tree, rel)
        names = {name for name, named in bound.items() if any(p in modules for m in named for p in _prefixes(m))}
        # A star import of a reached module, or of a package with a reached submodule its __all__ may name, may bind
        # any name a class uses: each class is reached (issue 2336).
        star = "*" in names or any(m.endswith(".*") and m[:-2] in packages for m in bound.get("*", ()))
        helpers, todo, users, carried = set(), list(edits), {}, set()
        for node in tree.body:
            for name in {inner.id for inner in ast.walk(node) if isinstance(inner, ast.Name)} if _defines(node) else ():
                users.setdefault(name, []).append(node)
            todo += _defines(node) if _defines(node) and _reaches(node, names, modules, paths, rel) else ()
        while todo:     # a helper reaching a change, or an edited class, carries it to whatever names it, each once
            name = todo.pop()
            if name not in helpers:
                helpers.add(name)
                fresh = [node for node in users.get(name, ()) if id(node) not in carried]
                carried.update(id(node) for node in fresh)
                todo += [each for node in fresh for each in _defines(node)]
        reaching = names | helpers
        for node in classes:
            matched = "edited" if node.name in edits else "*" if star else _reaches(node, reaching, modules, paths, rel)
            if matched:
                entries.append(_entry(rel, node, "test", matched, node.name in edits))
    return entries


def _data(rel: str) -> bool:
    """Whether the head's file `rel` is one tools/mutants.py reads as data: common.py, or a file of mutants."""
    folder, _, name = rel.rpartition("/")
    return folder == FOLDER_OF_MUTANTS and check_decisions.AREA.fullmatch(name) is not None and name != "__init__.py"


def _size(head: dict, rel: str) -> int:
    """The size on disk of the head's file `rel`, or 0 where it opens no file."""
    fd = _open(head, rel.split("/"), FILE)
    if fd is None:
        return 0
    try:
        return os.fstat(fd).st_size
    finally:
        os.close(fd)


def _bound(head: dict, raw, common: dict = None) -> dict:
    """What the bytes `raw` of a file of mutants, within DATA_BYTES as they lie on disk and the bytes left, bind, read
    as tools/mutants.py reads them and charged to the head again; else None."""
    head["bytes"] -= len(raw)
    try:
        return check_decisions.data(raw, common)
    except NOT_DATA:
        return None


def _mutants(parsed: dict, data: dict, paths: frozenset, head: dict) -> list:
    """Each mutant entry of a changed target, as the runner reads its file, from the bytes already read; spanning its
    own lines where its description is written out, else its list's. None while any file of mutants is refused."""
    common, bound = FOLDER_OF_MUTANTS + "/common.py", {}
    listed = {FOLDER_OF_MUTANTS + "/" + name: link for name, link in _listed(head, FOLDER_OF_MUTANTS.split("/"))}
    if any(link for rel, link in listed.items() if _data(rel)):
        return []     # a link to a file: the runner runs none
    files = sorted((rel for rel in listed if _data(rel)), key=lambda rel: (rel != common, rel))     # common first
    if any((_size(head, rel) if data.get(rel) is None else len(data[rel])) > check_decisions.DATA_BYTES for rel in files):
        return []     # the runner refuses it, whatever reach read, and runs none
    names = {}
    for rel in files:
        raw = data.get(rel)
        if raw is None or parsed[rel][1] is None or len(raw) > head["bytes"]:
            head["unnamed"] = True     # reach's own bound: past FILES, the tokens or bytes left, too deep or long
            names = None if rel == common else names
            continue
        readable = parsed[rel][0] is not None or rel == common
        if readable and names is None:
            continue     # common.py unbound: the rest is read only for what the runner refuses without it
        bound[rel] = _bound(head, raw, None if rel == common else names) if readable else None
        if bound[rel] is None or rel != common and not check_decisions._a_file_of_mutants(bound[rel]):
            head["unnamed"] = False
            return []     # as the runner, which runs none while any file of mutants is unread (tools/mutants.py)
        names = bound[rel] if rel == common else names
    if head.get("unnamed"):
        return []
    entries = []
    for rel in sorted(bound):
        mutants, tree = bound[rel].get("MUTANTS", ()), parsed[rel][0]     # each a tuple of five, as it holds
        if rel == common or not any(mutant[1] in paths for mutant in mutants):
            continue
        wanted, written = {mutant[0] for mutant in mutants if mutant[1] in paths}, {}
        for node in ast.walk(tree):     # each tuple of five led by a description wanted, keyed by what of it is written
            if isinstance(node, ast.Tuple) and len(node.elts) == 5 and isinstance(node.elts[0], ast.Constant) and \
                    node.elts[0].value in wanted:
                _keep(written, node, [_literal(inner) for inner in node.elts])
        whole = next((node for node in tree.body if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "MUTANTS" for target in node.targets)), tree.body[-1])
        masks = {mask for mask, _ in written}
        named = dict.fromkeys((_written(written, masks, mutant, whole), mutant[1]) for mutant in mutants
                              if mutant[1] in paths)
        entries += [_entry(rel, node, "mutant", matched) for node, matched in named]     # each span and path once
    return entries


def _literal(node):
    """The value `node` writes out, or _literal where it names or computes one."""
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, RecursionError, MemoryError):
        return _literal


def _keep(written: dict, node, values: list):
    """Keep in `written` the first `node` under the parts it names and those it writes out, each mask of the first
    looked up once for a mutant: the cost of a match is not the count of tuples (issue 2327)."""
    if not all(value is _literal or isinstance(value, str) or isinstance(value, tuple) and all(
            isinstance(each, str) for each in value) for value in values):
        return     # no part of a mutant is else, and only a str's hash is randomised: an int's may be made to collide
    mask = tuple(value is _literal for value in values)
    key = mask, tuple(value for value in values if value is not _literal)
    first = written.setdefault(key, node)
    written[key] = min(first, node, key=lambda each: (each.lineno, each.col_offset))


def _written(written: dict, masks: set, mutant: tuple, whole):
    """The first tuple written out for `mutant`, each part written as it holds; else `whole`, its list: no other
    tuple led by its description gives its span (issue 2327)."""
    own = [written.get((mask, tuple(held for held, named in zip(mutant, mask) if not named))) for mask in masks]
    return min((node for node in own if node is not None), key=lambda node: (node.lineno, node.col_offset), default=whole)


def _checks(parsed: dict, paths: _Paths) -> list:
    entries = []
    for rel in sorted(parsed):
        tree = parsed[rel][0]
        if tree is not None and rel.startswith("tools/check_") and "/" not in rel[len("tools/"):]:
            for node in tree.body:
                matched = paths.first(_strings(node))
                if matched:
                    entries.append(_entry(rel, node, "check", matched))
    return entries


def pointer(entry: dict) -> str:
    return "%s:%d-%d %s %s\n" % (entry["path"], entry["start"], entry["end"], entry["kind"], entry["matched"])


def shown(entry: dict) -> str:
    """The entry as a reader is given it: its pointer, then each of its lines numbered, where it carries them."""
    return pointer(entry) + "".join("%d%s%s" % (entry["start"] + at, task.SEPARATOR, line)
                                    for at, line in enumerate(_lines(entry.get("body", ""))))


def _sums(lines: list) -> list:
    """[how many characters the Task carries of `lines`' first n, each numbered as `shown` numbers it] for each n."""
    sums = [0]
    for at, line in enumerate(lines, 1):
        sums.append(sums[-1] + task.carried("%d%s%s" % (at, task.SEPARATOR, line)))
    return sums


def select(head: str, diff: str, room: int, bodies: bool = False, at: int = None) -> tuple:
    """(the entries kept, in the fixed order, the most that fit `room`; the files of those dropped, each with kind,
    span and count, named as fit, the rest counted, within the room too). `head` is the head's folder, in `at`."""
    # Or NONE alone, where nothing is reached and no search was cut; nothing at all only where no notice fits.
    changed = touched(diff)
    if not changed:
        return _none(room)
    paths, parsed, data = tuple(sorted(changed)), {}, {}
    index = _Paths(paths)
    read = {"root": os.open(head, FOLDER, dir_fd=at), "bytes": structure.BYTES, "tokens": structure.TOKENS}    # NOSONAR confined by run.job's realpath check or a held folder; opened O_NOFOLLOW
    cut = False
    try:
        try:
            for rel in _files(read):
                raw = _read(read, rel, structure.FILE_BYTES)
                parsed[rel] = _parsed(read, raw)
                data.update({rel: raw} if _data(rel) else {})
                # past reach's bounds, told; a file of mutants by _mutants (issue 2350)
                cut = read.pop("cut", False) and not _data(rel) or cut
        finally:
            _shut(read)     # before the files of mutants are opened, so one path of folders at most is open
        found = _tests(parsed, changed, index) + _mutants(parsed, data, frozenset(paths), read) + _checks(parsed, index)
    finally:
        os.close(read["root"])
    kept, groups, sums, left = [], {}, {}, room
    # The edited test classes lead, as the reader is most likely to need them (issue 2295).
    found.sort(key=lambda e: (KINDS.index(e["kind"]), not e["edited"], e["path"], e["start"]))
    for place, entry in enumerate(found):
        lines = parsed[entry["path"]][1]
        entry["cost"], entry["at"] = task.carried(pointer(entry)), place
        if bodies:     # the cost of its numbered lines, from each file's sums, so that no body is made to be measured
            counted = sums[entry["path"]] = sums.get(entry["path"]) or _sums(lines)
            entry["cost"] += counted[entry["end"]] - counted[entry["start"] - 1]
        if entry["cost"] <= left:
            entry.update({"body": "".join(lines[entry["start"] - 1:entry["end"]])} if bodies else {})
            kept.append(entry)
            left -= entry["cost"]
            continue
        _group(groups, entry)
    stopped = [{"stopped": MATCHES}] * index.stopped + [{"unnamed": "files"}] * (read.get("walked") is False or cut) + \
        [{"unnamed": "mutants"}] * bool(read.get("unnamed"))
    if not found and not stopped:     # a search stopped or a head unnamed is not told as nothing reached
        return _none(room)
    while True:     # a kept entry is given up, the last first, only where the counts of those dropped do not fit
        told = sum(task.carried(named(group)) for group in _dropped(groups, 0) + stopped)
        if told <= left or not kept:
            break
        while kept and left < told:
            left += kept[-1]["cost"]
            _group(groups, kept.pop())
    if told > left:     # none told
        return [], []
    costs = {(group["kind"], group["path"]): task.carried(named(group)) for group in _dropped(groups, len(groups))}
    for most in range(GROUPS, -1, -1):     # then as many files of each kind named as fit, else each kind counted
        dropped = _dropped(groups, most) + stopped
        told = sum(costs.get((group.get("kind"), group.get("path"))) or task.carried(named(group)) for group in dropped)
        if told <= left:
            return [{key: value for key, value in entry.items() if key not in ("cost", "at")} for entry in kept], dropped


def _none(room: int) -> tuple:
    return ([], [dict(NONE)]) if task.carried(named(NONE)) <= room else ([], [])


def _group(groups: dict, entry: dict) -> None:
    group = groups.setdefault((entry["kind"], entry["path"]), dict(entry, count=0))
    # the least start: the edited classes lead, out of line order; a kept entry given up comes back to its place
    group["start"], group["end"] = min(group["start"], entry["start"]), max(group["end"], entry["end"])
    group["at"] = min(group["at"], entry["at"])
    group["count"] += 1


def _dropped(groups: dict, most: int) -> list:
    """The files of the entries dropped, `most` of a kind in the fixed order, then the rest of that kind counted."""
    dropped = []
    for kind in KINDS:
        files = [{key: group[key] for key in ("kind", "path", "start", "end", "count")}
                 for (of, _), group in sorted(groups.items(), key=lambda item: item[1]["at"]) if of == kind]
        dropped += files[:most] + [{"kind": kind, "more": sum(g["count"] for g in files[most:]),
                                    "files": len(files) - most}] * (len(files) > most)
    return dropped


def named(group: dict) -> str:
    if "none" in group:
        return "none was reached\n"
    if "unnamed" in group:
        return "%s not named: head bounds\n" % group["unnamed"]
    if "stopped" in group:
        return "stopped naming changed paths by strings after %d steps\n" % group["stopped"]
    if "more" in group:
        return "dropped %d more %s entries in %d files\n" % (group["more"], group["kind"], group["files"])
    return "dropped %d %s %s:%d-%d\n" % (group["count"], group["kind"], group["path"], group["start"], group["end"])


def text(kept: list, dropped: list, content_id: str, source: str) -> dict:
    """The Task's text of what the change reaches: `outside`, whoever wrote the head, as the diff is; the files of
    the entries dropped named after those kept."""
    body = "".join(shown(entry) for entry in kept) + "".join(named(group) for group in dropped)
    return {"id": "reach:" + content_id.partition(":")[2], "trust": "outside", "source": source, "body": body}
