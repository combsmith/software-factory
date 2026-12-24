"""What a change to Python touches, for a review: each function or class it edits, where the head defines it, the files
that call it and the tests that reach it (issue 1677).

`text(files, diff)` reads `files`, {a path at the head: its text}, through ast and never runs them, and `diff`, git's
diff of the change. The text is capped and says what it left out, a file too deep or large to parse among it. A caller
is found by the names its imports bind, as tools/untested.py finds importers; a call through a name bound otherwise
is missed. Each tools/ file the Harness imports is protected today; a hand change to one a model Lens reads waits on
a person (0052). Each path and name shown is held to plain characters, since the head's author wrote them. Nothing
here reads a clock, a file or the network.
"""
from __future__ import annotations

import ast
import io
import keyword
import re
import tokenize
import unicodedata

FILES = 5000                # files read at most: this repo's head holds about 400 of Python
FILE_BYTES = 4 * 1024 * 1024    # the most characters one file read may hold: this repo's largest is under 2 MiB
BYTES = 64 * 1024 * 1024    # the most characters all files tried may hold, as harness/head.py unpacks at most
# The most tokens one file, and all trees kept, may hold (issue 1725). Lines of `lambda:a` peaked near 1.6 GB on Python
# 3.12, the worst found, `a.b` at 1.1 GB. This repo's head holds 2.3 million.
FILE_TOKENS = 500000
# A token took 2 to 3 microseconds to parse on Python 3.9, 1 on the Harness's 3.12. Ordinary code at this many,
# parsed then searched, took up to 13 s on 3.9, 7 s on 3.12 (issue 1868).
TOKENS = 3000000
SYMBOLS = 30                # what the change touches, shown at most
NAMED = 10                  # callers, and tests, named for each at most
CHARS = 12000               # the text's length at most
# The most operators and keywords one logical line may hold, and the most `elif` a text may, as tools/walk.py bounds
# them: Python 3.9's ast.parse has no bound on depth and crashes the process on a text past either (issue 1537).
DEEPEST = 10000
FLAT = (")", "]", "}", ",")
INNER = re.compile(r"[^\w\s'\")\]},]|%s" % "|".join(keyword.kwlist))
BLANKS = 16
# Python 3.9's ast.parse seeks each f-string field from the string's start: an f-string is charged its length times
# each `{` over this too (issue 1840). A unit of that charge took 0.2 microseconds on 3.9; a token, 2.
FIELD_SCAN = 1000
# The most characters a number, or an f-string's run of digits, may hold. Python 3.9 before 3.9.14 reads a decimal
# integer in time quadratic in its digits; 3.9.14 on refuses one past 4,300, as this does any number (issue 1745).
DIGITS = 4300
RUN = re.compile("[0-9][0-9_]*")     # each run matched once: linear
# Python 3.9 tries a number's digits against several patterns in turn: a number is charged a token for each this many
# characters too (issue 1842). A digit took 0.1 microseconds there, and a token about 2.
FIGURES = 4
# Python 3.9 reads a line's indentation a character at a time, at 0.09 microseconds each: a line is charged a token for
# each this many characters of leading space, tab or form feed too, however deep.
INDENT = 16
ENDS = (tokenize.NEWLINE, tokenize.NL)
# Python 3.9 scans a line inside a string for its end, up to 0.06 microseconds a character, making no token: each
# line is charged a token for each this many characters too (issue 1861).
LINE = 32
# Python 3.9 seeks a token at each blank before a character it cannot read, 0.4 microseconds a blank, rescanning the
# line's rest at 0.03 a character: an ERRORTOKEN is charged its run, and one per this many of the rest.
BLANK = re.compile("[ \t\f]*")
RESCAN = 8
# CI's Python 3.12.3 decodes each token's line anew (CPython gh-119118): a token is charged its line, over this many
# characters, each non-ASCII one as WIDE, since it took up to 25 times as long (issue 1843).
SCAN = 2000
WIDE = 32
# Python 3.12's ast.parse reads the rest of the text at each top-level mark that starts with a brace, colon or `!` in an
# f-string's field, `!=` too: each is charged its own line and the lines after, in bytes, over this many.
REST = 8000
# Python 3.9's NFKC sorts a run of combining marks in a name in quadratic time; an f-string reaches ast.parse whole,
# so one holding a longer run, even in plain text, is refused (issue 1841). Names are held by WIDE.
MARKS = 32
FSTRING = (getattr(tokenize, "FSTRING_START", -1), getattr(tokenize, "FSTRING_END", -2))     # Python 3.12 on
# A path or a name the text shows: the head's author wrote it, so it is held to plain characters and a length.
PATH = re.compile(r"(?=.{1,200}$)(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*\.py")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
FILE_START = re.compile(r"(?=^diff --git )", re.M)
NEW_PATH = re.compile(r'^\+\+\+ (?:"?b/(.*?)"?\t?|/dev/null)$', re.M)     # git quotes a path, or ends it with a tab
HUNK = re.compile(r"@@ -\d{1,9}(?:,\d{1,9})? \+(\d{1,9})(?:,(\d{1,9}))? @@")
CHAIN = 10      # parts of a dotted chain kept, at most, so that a long chain costs no more than a short one
# A module named by a path PATH holds is shorter than this: an import from a longer one binds nothing searched for, so
# it is skipped before its name is joined to each name imported (issue 1877).
MODULE = 200
# Python holds each prefix of an imported dotted name (issue 2317): each part costs a token per this many bytes of the
# name so far, a byte as WIDE_JOIN once a part is not ASCII.
JOIN = 256
WIDE_JOIN = 8
IMPORTS = ("import", "from")
TESTS = "tests/"
HEAD = ("What this change touches in Python, read from the head by ast and never run; a caller is found by the names its"
        " imports bind, so one may be missed or named in error.\n")


class Unparsed(SyntaxError):
    """A text ast.parse is never given, since it could crash the process, or that is no Python."""
    tokens = 0      # counted before the token pass or ast.parse refused it, so the trees' room pays for it


def parse(text: str) -> ast.Module:
    """`ast.parse(text)` once the text is within tools/walk.py's bounds and FILE_TOKENS. Raises Unparsed."""
    return _parse(text, FILE_TOKENS)[0]


def _bytes(text: str) -> int:
    return len(text.encode("utf-8", "surrogatepass"))


def _parse(text: str, most: int) -> tuple:
    """(the tree, its tokens) of a text of at most `most` tokens. Raises Unparsed."""
    count, elifs, blanks, tokens, depth, line, own, width = 0, 0, 0, 0, 0, None, 0, 0
    importing, dot, joined, wide, charging, after = False, False, 0, False, False, None
    flat = text.replace("\r\n", "\n").replace("\r", "\n")
    source, rest = io.StringIO(flat), [_bytes(flat)]

    def readline() -> str:
        nonlocal tokens
        read = source.readline()
        rest[0] -= _bytes(read)
        # Each line read is charged as a token, and its NEWLINE or NL token is not: Python 3.9 takes as long to
        # read a line inside a string, or one a backslash continues, though neither makes a token (issue 1842).
        tokens += (read != "") + (len(read) - len(read.lstrip(" \t\f"))) // INDENT + len(read) // LINE
        if tokens > most:   # here, since a string or a statement left open reads to the end before any token
            raise Unparsed("too many tokens")
        return read
    try:
        for token in tokenize.generate_tokens(readline):
            if (token.start[0], len(token.line)) != line:      # each line measured once
                line, own = (token.start[0], len(token.line)), _bytes(token.line)
                width = len(token.line) * (1 if token.line.isascii() else WIDE)
            tokens += (token.type not in ENDS) + width // SCAN
            piece = token.type == tokenize.NAME \
                or token.type == tokenize.ERRORTOKEN and ("a" + token.string).isidentifier()
            if piece:   # a part of a dotted name, charged the name read up to it; 3.9 to 3.11 end a NAME at a mark,
                going = token.start == after    # so a piece where the last one ended goes on with its part
                was = joined * (WIDE_JOIN if wide else 1) // JOIN if going and charging else 0
                joined = joined + _bytes(token.string) if going else joined + 1 + _bytes(token.string) if dot \
                    else _bytes(token.string)
                wide = (going or dot) and wide or not token.string.isascii()
                charging = charging if going else dot and importing
                tokens += joined * (WIDE_JOIN if wide else 1) // JOIN - was if charging else 0
                importing = importing or token.string in IMPORTS
            after = token.end if piece else None
            dot = token.type == tokenize.OP and token.string == "."
            depth += (token.type == FSTRING[0]) - (token.type == FSTRING[1])
            if depth and token.type == tokenize.OP and token.string[:1] in ("{", "}", ":", "!"):
                tokens += (rest[0] + own) // REST     # the lines not yet read, and its own
            if token.type == tokenize.ERRORTOKEN:
                spaces = BLANK.match(token.line, token.start[1]).end() - token.start[1]
                tokens += spaces + (len(token.line) - token.start[1]) // RESCAN if spaces else 0
            blank = token.type == tokenize.ERRORTOKEN and token.string.isspace()
            blanks = blanks + 1 if blank else 0
            if blanks > BLANKS or token.type == tokenize.ERRORTOKEN and not blank \
                    and not ("a" + token.string).isidentifier():
                raise Unparsed("no Python")
            if token.type == tokenize.NEWLINE:
                count, importing = 0, False
            elif token.type == tokenize.OP and token.string not in FLAT \
                    or token.type == tokenize.NAME and keyword.iskeyword(token.string):
                count += 1
                elifs += token.string == "elif"
            elif token.type == tokenize.STRING and "f" in token.string[:token.string.find(token.string[-1])].lower():
                # Before Python 3.12 an f-string is one token, however many fields it parses into: each character counts.
                tokens += len(token.string) + len(token.string) * token.string.count("{") // FIELD_SCAN
                if tokens > most:   # before the scans below, which need not read a text already refused
                    raise Unparsed("too many tokens")
                if not token.string.isascii() and _marked(token.string):
                    raise Unparsed("too many marks")
                count += sum(1 for _ in INNER.finditer(token.string))
                # Digits in its plain text or a format spec are refused too: safe, since none is that long.
                if any(run.end() - run.start() > DIGITS for run in RUN.finditer(token.string)):
                    raise Unparsed("too long a number")
            elif token.type == tokenize.NUMBER:     # by the run it starts: 3.9 scans all of `0_1_1`, makes `0` the number
                run = RUN.match(token.line, token.start[1])
                tokens += max(len(token.string), run.end() - token.start[1] if run else 0) // FIGURES
                if len(token.string) > DIGITS:
                    raise Unparsed("too long a number")
            if tokens > most:
                raise Unparsed("too many tokens")
            if count > DEEPEST or elifs > DEEPEST:
                raise Unparsed("too deep")
        return ast.parse(text), tokens
    except Unparsed as err:
        err.tokens = tokens
        raise
    except (SyntaxError, ValueError, RecursionError, MemoryError, tokenize.TokenError) as err:
        unparsed = Unparsed(type(err).__name__)
        unparsed.tokens = tokens
        raise unparsed from None


def _marked(text: str) -> bool:
    run = 0
    for char in text:
        for part in unicodedata.normalize("NFKD", char):      # U+0F73, of class 0, is two marks
            run = run + 1 if unicodedata.combining(part) else 0
            if run > MARKS:
                return True
    return False


def touched(diff: str, replaced: dict = None) -> tuple:
    """({a path at the head: the lines the change touches}, how many files of Python with paths not plain were left
    out). A removal touches the line before it, unless as many lines replace it: `replaced[path]` gains both."""
    found, unsafe = {}, 0
    for part in FILE_START.split(diff):
        new = NEW_PATH.search(part)
        if not new or new.group(1) is None or not new.group(1).endswith(".py"):
            continue
        if not PATH.fullmatch(new.group(1)):
            unsafe += 1
            continue
        lines, at, gone, put, before = found.setdefault(new.group(1), set()), None, 0, [], 0
        for row in part.split("\n") + [""]:
            if row.startswith("\\"):
                continue
            head = HUNK.match(row)
            if gone and not row.startswith(("-", "+")):
                if len(put) < gone:
                    lines.add(before)
                elif replaced is not None:
                    replaced.setdefault(new.group(1), []).append((before, put))
                gone, put = 0, []
            if head:
                at = int(head.group(1)) + (head.group(2) == "0")
            elif at is not None and row.startswith("+"):
                lines.add(at)
                put += [at] if gone else []
                at += 1
            elif at is not None and row.startswith("-"):
                before = before if gone else max(at - 1, 1)
                gone += 1
            elif at is not None and row.startswith(" "):
                at += 1
    return found, unsafe


def _placed(tree: ast.Module, lines: set, runs: list) -> None:
    """Add to `lines` the line before each run of `runs` replaced only outside every top-level function or class."""
    spans = [(min([n.lineno] + [d.lineno for d in n.decorator_list]), n.end_lineno) for n in tree.body
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    starts = [first for first, _ in spans]
    for before, put in runs:
        if not any(spans[i][1] >= at for at in put for i in [_before(starts, at + 1) - 1] if i >= 0):
            lines.add(before)


def module_of(rel: str) -> str:
    """The dotted name `rel`, a path under the tree, is imported by."""
    name = rel[:-3].replace("/", ".")
    return name[:-len(".__init__")] if name.endswith(".__init__") else name


# The loop of tools/untested_verdict.py's imports(), copied, not imported: that file is neither protected nor a model
# Lens's input, so a Role could push a change to what a review is shown (decisions 0052, 0188; record 2313).
def imports(tree: ast.AST, package: str) -> dict:
    """{the name or dotted chain it binds: the module, or the name in one, it names} of each import in `tree`, a file
    of the dotted `package`, as untested_verdict's, less "from" keys, any past MODULE and any `_rebound` drops."""
    bound = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".") if package else []
                # Python refuses an import past the top package; sliced, it would bind a name in a package above.
                if node.level > len(parts):
                    continue
                parts = parts[:len(parts) - node.level + 1] if node.level > 1 else parts
                base = ".".join(parts + ([node.module] if node.module else []))
            if len(base) > MODULE:
                for alias in node.names:    # it still rebinds each name, to nothing searched for
                    bound.pop(alias.asname or alias.name, None)
                continue
            for alias in node.names:
                bound[alias.asname or alias.name] = base + "." + alias.name
    rebound = _rebound(tree, {name.split(".", 1)[0] for name in bound if "." in name})
    for name in [name for name in bound if "." in name and name.split(".", 1)[0] in rebound]:
        del bound[name]
    return bound


def _rebound(tree: ast.AST, firsts: set) -> set:
    """Those of `firsts` `tree` names only by top dotted imports, one rebinding, then reads."""
    body, chains, rebinds = getattr(tree, "body", ()), {}, {}
    for at, top in enumerate(body):
        for alias in top.names if isinstance(top, (ast.Import, ast.ImportFrom)) else ():
            if alias.asname in firsts and alias.name != alias.asname:
                rebinds.setdefault(alias.asname, []).append((at, alias))
            elif isinstance(top, ast.Import) and alias.asname is None and "." in alias.name:
                chains.setdefault(alias.name.split(".", 1)[0], []).append((at, alias))
    later = {first: places[0][0] for first, places in rebinds.items()
             if len(places) == 1 and all(at < places[0][0] for at, _ in chains.get(first, ()))}
    known = {id(alias): first for first, places in [*chains.items(), *rebinds.items()] for _, alias in places}
    for at, top in enumerate(body if later else ()):
        for node in ast.walk(top):
            read = isinstance(node, ast.Name) and type(node.ctx) is ast.Load
            for _, value in ast.iter_fields(node):
                for first in [text.split(".", 1)[0] for text in (value if isinstance(value, list) else [value])
                              if isinstance(text, str)]:
                    if first == "*" and isinstance(node, ast.alias):
                        return set()
                    if known.get(id(node)) != first and not (read and at > later.get(first, at)):
                        later.pop(first, None)
    return set(later)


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
    found, lines = [], sorted(lines)
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        first = min([node.lineno] + [d.lineno for d in node.decorator_list])
        hits = _count(lines, (first, node.end_lineno))
        if not hits:
            continue
        if isinstance(node, ast.ClassDef):
            methods = [m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
            for m in methods:
                start = min([m.lineno] + [d.lineno for d in m.decorator_list])
                inner = _count(lines, (start, m.end_lineno))
                if inner:
                    found.append((node.name + "." + m.name, "method", start, m.end_lineno))
                hits -= inner
            if hits:
                found.append((node.name, "class", first, node.end_lineno))
        else:
            found.append((node.name, "function", first, node.end_lineno))
    return found


def index(tree: ast.Module, rel: str) -> dict:
    """What the file `rel` imports, and the lines of each name read, dotted chain and attribute, walked once. A
    chain is read from its outermost attribute alone, its first CHAIN parts kept."""
    package = rel.rsplit("/", 1)[0].replace("/", ".") if "/" in rel else ""
    found, inner = {"imports": imports(tree, package), "name": {}, "chain": {}, "attr": {}}, set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            found["name"].setdefault(node.id, []).append(node.lineno)
        elif isinstance(node, ast.Attribute):
            found["attr"].setdefault(node.attr, []).append(node.lineno)
            if isinstance(node.value, ast.Attribute):
                inner.add(id(node.value))
            if id(node) not in inner:
                parts = _chain(node).split(".")
                for end in range(2, min(len(parts), CHAIN) + 1):
                    found["chain"].setdefault(".".join(parts[:end]), []).append(node.lineno)
    return found


def _lines(table: dict, keys, skip: tuple) -> list:
    """The lines, in order, on which `table` holds a key of `keys`, those `skip` spans left out."""
    return sorted(at for key in keys for at in table.get(key, ()) if not skip[0] <= at <= skip[1])


def _before(lines: list, line) -> int:
    """How many of `lines`, in order, are before `line`, found by halving."""
    at, end = 0, len(lines)
    while at < end:
        middle = (at + end) // 2
        at, end = (middle + 1, end) if lines[middle] < line else (at, middle)
    return at


def _count(lines: list, window: tuple) -> int:
    """How many of `lines`, in order, are in `window`."""
    return _before(lines, window[1] + 1) - _before(lines, window[0])


def _within(lines: list, window: tuple) -> bool:
    return _count(lines, window) > 0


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
    tests = (ast.FunctionDef, ast.AsyncFunctionDef)
    return [node.name for node in tree.body if (
        isinstance(node, ast.ClassDef) and any(isinstance(m, tests) and m.name.startswith("test") for m in node.body)
        or isinstance(node, tests) and node.name.startswith("test"))
            and uses((min([node.lineno] + [d.lineno for d in node.decorator_list]), node.end_lineno))]


def reach(trees: dict, indexes: dict, rel: str, name: str, span: tuple) -> tuple:
    """([each file but tests that calls `name`, defined in `rel` over the lines `span`], [each test that reaches it, as
    path::case, or a path alone where no one case does], [each such case not plain]), from `trees` and `indexes`."""
    top, _, attr = name.partition(".")
    dunder = attr.startswith("__") and attr.endswith("__")
    module, callers, tests, odd = module_of(rel), [], [], []
    for path in sorted(trees):
        own = path == rel
        names, chains = ({top}, set()) if own else _bindings(indexes[path], module, top)
        skip, found = span if own else (0, -1), indexes[path]
        named = sorted(_lines(found["name"], names, skip) + _lines(found["chain"], chains, skip))
        called = _lines(found["attr"], (attr,), skip)

        # A method is used where its name is, beside its class's, or alone in the file that defines it.
        def uses(window, named=named, called=called, own=own):
            if dunder:      # called by its class's syntax, Foo(1) or len(x), or by its name in a file naming its class
                return _within(named, window) or _within(called, window) and (own or _within(named, (1, float("inf"))))
            return _within(called, window) and (own or _within(named, window)) if attr else _within(named, window)
        if not uses((1, float("inf"))):
            continue
        if not path.startswith(TESTS):
            callers.append(path)
            continue
        cases = _cases(trees[path], uses)
        plain = [case for case in cases if NAME.fullmatch(case)]
        shown = set(plain)
        odd.extend(path + "::" + case for case in cases if case not in shown)
        tests.extend([path + "::" + case for case in plain] + ([path] if len(plain) < len(cases) or not cases else []))
    return callers, tests, odd


def _named(found: list) -> str:
    shown = ", ".join(found[:NAMED]) or "none found"
    return shown + (", and %d more" % (len(found) - NAMED) if len(found) > NAMED else "")


def text(files: dict, diff: str) -> str:
    """The text a review is shown of what `diff` touches in `files`, {a path at the head: its text}; "" where the
    change touches no Python."""
    replaced = {}
    lines, unsafe = touched(diff, replaced)
    if not lines and not unsafe:
        return ""
    left = ["%d changed files of Python whose paths are not plain" % unsafe] if unsafe else []
    absent = sum(1 for path in lines if not isinstance(files.get(path), str))
    if absent:
        left.append("%d changed files of Python the head's files lack" % absent)
    order = sorted(lines) + sorted(p for p in files if p not in lines)
    trees, unread, size, past, hidden, spent = {}, [], 0, [], 0, 0
    for path in order:
        body = files.get(path)
        if not isinstance(body, str):
            continue
        if not PATH.fullmatch(path):
            hidden += path.endswith(".py")
            continue
        if len(trees) + len(unread) >= FILES:
            past.append(path)
        elif len(body) > FILE_BYTES:
            unread.append(path)
        elif size + len(body) > BYTES:
            past.append(path)
        else:
            size += len(body)
            room = min(FILE_TOKENS, TOKENS - spent)
            try:
                trees[path], tokens = _parse(body, room)
                spent += tokens
            except Unparsed as err:
                spent += err.tokens
                # Refused for the trees' room alone: past the bound.
                (past if str(err) == "too many tokens" and room < FILE_TOKENS else unread).append(path)
    for path, runs in replaced.items():
        if path in trees:
            _placed(trees[path], lines[path], runs)
    touched_unread = [p for p in unread if p in lines]
    if touched_unread:
        left.append("changed files too deep or too large to parse: " + _named(touched_unread))
    # A changed file past the bounds is said whether or not anything was found, so its changes are never lost unsaid.
    touched_past = [p for p in past if p in lines]
    if touched_past:
        left.append("changed files past the bound of %d files, %d characters or %d tokens, so not parsed: %s" % (
            FILES, BYTES, TOKENS, _named(touched_past)))
    found = [(path, sym) for path in sorted(lines) if path in trees for sym in symbols(trees[path], lines[path])]
    named = [(path, sym) for path, sym in found if all(NAME.fullmatch(part) for part in sym[0].split("."))]
    if len(named) < len(found):
        left.append("%d changed functions or classes whose names are not plain" % (len(found) - len(named)))
    # Unsearched files matter only where something was searched for.
    if len(past) > len(touched_past) and named:
        left.append("%d files past the bound of %d files, %d characters or %d tokens, so not searched" % (
            len(past) - len(touched_past), FILES, BYTES, TOKENS))
    if hidden and named:    # the changed ones among them too, since the diff's count of those may not match
        left.append("%d files of Python whose paths are not plain, changed or not, so not searched" % hidden)
    if len(unread) > len(touched_unread) and named:
        left.append("%d other files too deep or too large to parse, so not searched" % (len(unread) - len(touched_unread)))
    if len(named) > SYMBOLS:
        left.append("%d changed functions or classes past the first %d" % (len(named) - SYMBOLS, SYMBOLS))
    indexes = {path: index(tree, path) for path, tree in trees.items()} if named else {}
    entries, odd = [], set()
    for path, (name, kind, first, last) in named[:SYMBOLS]:
        callers, tests, unshown = reach(trees, indexes, path, name, (first, last))
        odd.update(unshown)
        entries.append("%s:%d %s (%s)\n  called from: %s\n  tests: %s\n" % (path, first, name, kind, _named(callers),
                                                                            _named(tests)))
    if odd:
        left.append("%d test cases whose names are not plain, so named by their files alone" % len(odd))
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
