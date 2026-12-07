"""What a change to Python touches, for a review: each function or class it edits, where the head defines it, the files
that call it and the tests that reach it (issue 1677).

`text(files, diff)` reads `files`, {a path at the head: its text}, through ast and never runs them, and `diff`, git's
diff of the change. The text is capped and says what it left out; a file too deep or too large to parse is left out
and named. A caller is found as tools/untested.py finds a module's importers, by the names its imports bind: copied,
not imported, since a file of tools/ this imported would be a review input that lens_inputs does not list. A name is
matched as text, so a call through a name bound any other way is missed. Each path and name shown is held to plain
characters, since the head's author wrote them. Nothing here reads a clock, a file or the network.
"""
from __future__ import annotations

import ast
import io
import keyword
import re
import tokenize

FILES = 5000                # files read at most: this repo's head holds about 400 of Python
FILE_BYTES = 4 * 1024 * 1024    # the most one file read may hold: this repo's largest is under 2 MiB
BYTES = 64 * 1024 * 1024    # the most all files read may hold, as harness/head.py unpacks at most
SYMBOLS = 30                # what the change touches, shown at most
NAMED = 10                  # callers, and tests, named for each at most
CHARS = 12000               # the text's length at most
# The most operators and keywords one logical line may hold, and the most `elif` a text may, as tools/walk.py bounds
# them: Python 3.9's ast.parse has no bound on depth and crashes the process on a text past either (issue 1537).
DEEPEST = 10000
FLAT = (")", "]", "}", ",")
INNER = re.compile(r"[^\w\s'\")\]},]|%s" % "|".join(keyword.kwlist))
BLANKS = 16
# A path or a name the text shows: the head's author wrote it, so it is held to plain characters and a length.
PATH = re.compile(r"(?=.{1,200}$)(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*\.py")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
FILE_START = re.compile(r"(?=^diff --git )", re.M)
NEW_PATH = re.compile(r"^\+\+\+ (?:b/(.*)|/dev/null)$", re.M)
HUNK = re.compile(r"@@ -\d{1,9}(?:,\d{1,9})? \+(\d{1,9})(?:,\d{1,9})? @@")
TESTS = "tests/"
HEAD = ("What this change touches in Python, read from the head by ast and never run; a caller is found by the names its"
        " imports bind, so one may be missed.\n")


class Unparsed(SyntaxError):
    """A text ast.parse is never given, since it could crash the process, or that is no Python."""


def parse(text: str) -> ast.Module:
    """`ast.parse(text)` once the text is within tools/walk.py's bounds. Raises Unparsed."""
    count, elifs, blanks = 0, 0, 0
    lines = io.StringIO(text.replace("\r\n", "\n").replace("\r", "\n")).readline
    try:
        for token in tokenize.generate_tokens(lines):
            blank = token.type == tokenize.ERRORTOKEN and token.string.isspace()
            blanks = blanks + 1 if blank else 0
            if blanks > BLANKS or token.type == tokenize.ERRORTOKEN and not blank \
                    and not ("a" + token.string).isidentifier():
                raise Unparsed("no Python")
            if token.type == tokenize.NEWLINE:
                count = 0
            elif token.type == tokenize.OP and token.string not in FLAT \
                    or token.type == tokenize.NAME and keyword.iskeyword(token.string):
                count += 1
                elifs += token.string == "elif"
            elif token.type == tokenize.STRING and "f" in token.string[:token.string.find(token.string[-1])].lower():
                count += sum(1 for _ in INNER.finditer(token.string))
            if count > DEEPEST or elifs > DEEPEST:
                raise Unparsed("too deep")
        return ast.parse(text)
    except Unparsed:
        raise
    except (SyntaxError, ValueError, RecursionError, MemoryError, tokenize.TokenError) as err:
        raise Unparsed(type(err).__name__) from None


def touched(diff: str) -> tuple:
    """({a path at the head: the lines of it the change touches}, how many files of Python were left out for a path
    that is not plain). A removal touches the head's line before it."""
    found, unsafe = {}, 0
    for part in FILE_START.split(diff):
        new = NEW_PATH.search(part)
        if not new or new.group(1) is None or not new.group(1).endswith(".py"):
            continue
        if not PATH.fullmatch(new.group(1)):
            unsafe += 1
            continue
        lines, at = found.setdefault(new.group(1), set()), None
        for row in part.split("\n"):
            head = HUNK.match(row)
            if head:
                at = int(head.group(1))
            elif at is not None and row.startswith("+"):
                lines.add(at)
                at += 1
            elif at is not None and row.startswith("-"):
                lines.add(max(at - 1, 1))
            elif at is not None and row.startswith(" "):
                at += 1
    return found, unsafe


def module_of(rel: str) -> str:
    """The dotted name `rel`, a path under the tree, is imported by."""
    name = rel[:-3].replace("/", ".")
    return name[:-len(".__init__")] if name.endswith(".__init__") else name


def imports(tree: ast.AST, own: str) -> dict:
    """{the name or dotted chain it binds: the module, or the name in one, it names} of each import in `tree`, a module
    whose dotted name is `own`, as tools/untested.py reads them."""
    bound = {}
    package = own.rsplit(".", 1)[0] if "." in own else ""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".") if package else []
                parts = parts[:len(parts) - node.level + 1] if node.level > 1 else parts
                base = ".".join(parts + ([node.module] if node.module else []))
            for alias in node.names:
                bound[alias.asname or alias.name] = base + "." + alias.name
    return bound


def _chain(node) -> str:
    """The dotted text of a name or an attribute of one, as `harness.task.build`; "" for anything else."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id] + parts[::-1]) if isinstance(node, ast.Name) else ""


def symbols(tree: ast.Module, lines: set) -> list:
    """(name, kind, first line, last line) of each top-level function or class, and each method, holding a line of
    `lines`; a method's name is its class's and its own. A line of a class outside its methods touches the class."""
    found = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        first = min([node.lineno] + [d.lineno for d in node.decorator_list])
        span = set(range(first, node.end_lineno + 1))
        if not span & lines:
            continue
        if isinstance(node, ast.ClassDef):
            methods = [m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
            for m in methods:
                start = min([m.lineno] + [d.lineno for d in m.decorator_list])
                inner = set(range(start, m.end_lineno + 1))
                if inner & lines:
                    found.append((node.name + "." + m.name, "method", start, m.end_lineno))
                span -= inner
            if span & lines:
                found.append((node.name, "class", first, node.end_lineno))
        else:
            found.append((node.name, "function", first, node.end_lineno))
    return found


def index(tree: ast.Module, rel: str) -> dict:
    """What the file `rel` imports, and the lines of each name, dotted chain and attribute it uses, walked once."""
    found = {"imports": imports(tree, module_of(rel)), "name": {}, "chain": {}, "attr": {}}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            found["name"].setdefault(node.id, []).append(node.lineno)
        elif isinstance(node, ast.Attribute):
            found["attr"].setdefault(node.attr, []).append(node.lineno)
            found["chain"].setdefault(_chain(node), []).append(node.lineno)
    return found


def _uses(found: dict, names: set, chains: set, attr: str, own: bool, skip: tuple, window: tuple) -> bool:
    """Whether a file, by its `index`, names a symbol by a name in `names` or a chain in `chains` on a line in `window`
    and outside `skip`; a method, named `attr`, must be used by it too, and alone in the file defining it."""
    def hit(table, keys):
        return any(window[0] <= at <= window[1] and not skip[0] <= at <= skip[1] for key in keys for at in table.get(key, ()))
    named = hit(found["name"], names) or hit(found["chain"], chains)
    return hit(found["attr"], (attr,)) and (named or own) if attr else named


def _bindings(found: dict, module: str, top: str) -> tuple:
    """(names, chains) by which a file, by its `index`, may name `top`, defined in `module`."""
    names, chains = set(), set()
    for bound, named in found["imports"].items():
        if named == module + "." + top:
            names.add(bound)
        elif named == module or module.startswith(named + "."):
            chains.add(bound + module[len(named):] + "." + top)
    return names, chains


def _cases(tree: ast.Module, uses) -> list:
    """The names of the top-level test cases and test functions of `tree` whose lines `uses` holds for."""
    return [node.name for node in tree.body if (
        isinstance(node, ast.ClassDef) and any(isinstance(m, ast.FunctionDef) and m.name.startswith("test")
                                               for m in node.body)
        or isinstance(node, ast.FunctionDef) and node.name.startswith("test")) and uses((node.lineno, node.end_lineno))]


def reach(trees: dict, indexes: dict, rel: str, name: str, span: tuple) -> tuple:
    """([each file but tests that calls `name`, defined in `rel` over the lines `span`], [each test that reaches it, as
    path::case, or a path alone where no one case does]), from `trees` and their `indexes`, by path."""
    top, _, attr = name.partition(".")
    module, callers, tests = module_of(rel), [], []
    for path in sorted(trees):
        own = path == rel
        names, chains = ({top}, set()) if own else _bindings(indexes[path], module, top)
        skip = span if own else (0, -1)

        def uses(window, found=indexes[path], names=names, chains=chains, own=own, skip=skip):
            return _uses(found, names, chains, attr, own, skip, window)
        if not uses((1, float("inf"))):
            continue
        if not path.startswith(TESTS):
            callers.append(path)
            continue
        cases = _cases(trees[path], uses)
        tests.extend([path + "::" + case for case in cases] or [path])
    return callers, tests


def _named(found: list) -> str:
    shown = ", ".join(found[:NAMED]) or "none found"
    return shown + (", and %d more" % (len(found) - NAMED) if len(found) > NAMED else "")


def text(files: dict, diff: str) -> str:
    """The text a review is shown of what `diff` touches in `files`, {a path at the head: its text}; "" where the
    change touches no Python."""
    lines, unsafe = touched(diff)
    left = ["%d changed files of Python whose paths are not plain" % unsafe] if unsafe else []
    order = sorted(lines) + sorted(p for p in files if p not in lines)
    trees, unread, size, past = {}, [], 0, 0
    for path in order:
        body = files.get(path)
        if not isinstance(body, str) or not path.endswith(".py") or not PATH.fullmatch(path):
            continue
        if len(trees) >= FILES or size + len(body) > BYTES:
            past += 1
            continue
        if len(body) > FILE_BYTES:
            unread.append(path)
            continue
        try:
            trees[path] = parse(body)
            size += len(body)
        except Unparsed:
            unread.append(path)
    if past:
        left.append("%d files past the bound of %d files or %d bytes, so not searched" % (past, FILES, BYTES))
    touched_unread = [p for p in unread if p in lines]
    if touched_unread:
        left.append("changed files too deep or too large to parse: " + _named(touched_unread))
    if len(unread) > len(touched_unread):
        left.append("%d other files too deep or too large to parse, so not searched" % (len(unread) - len(touched_unread)))
    found = [(path, sym) for path in sorted(lines) if path in trees for sym in symbols(trees[path], lines[path])]
    named = [(path, sym) for path, sym in found if all(NAME.fullmatch(part) for part in sym[0].split("."))]
    if len(named) < len(found):
        left.append("%d changed functions or classes whose names are not plain" % (len(found) - len(named)))
    if len(named) > SYMBOLS:
        left.append("%d changed functions or classes past the first %d" % (len(named) - SYMBOLS, SYMBOLS))
    indexes = {path: index(tree, path) for path, tree in trees.items()} if named else {}
    entries = []
    for path, (name, kind, first, last) in named[:SYMBOLS]:
        callers, tests = reach(trees, indexes, path, name, (first, last))
        entries.append("%s:%d %s (%s)\n  called from: %s\n  tests: %s\n" % (path, first, name, kind, _named(callers),
                                                                            _named(tests)))
    if not entries and not left:
        return ""
    cut = "%d changed functions or classes past the text's %d characters"
    room, kept = CHARS - len(HEAD) - len(_left(left + [cut % (SYMBOLS, CHARS)])), []
    for entry in entries:
        if sum(map(len, kept)) + len(entry) > room:
            break
        kept.append(entry)
    if len(kept) < len(entries):
        left.append(cut % (len(entries) - len(kept), CHARS))
    return HEAD + "".join(kept) + _left(left)


def _left(left: list) -> str:
    return "Left out: " + "; ".join(left) + ".\n" if left else ""
