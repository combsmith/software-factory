"""A decision record states what is decided now; to change one, add a record that replaces it.

Each record in `docs/decisions/` that the base holds is compared with this working tree, all of it
but two parts. Its Status may change once, in the change that replaces it, and only to "replaced
by" and the path, in backticks, of the record that replaces it: a record new in that change, whose
own Status says it replaces this one. After that the Status is fixed too. Its Boundaries may gain
rows, and a row's Check cell may change, since a row is added when the check for it is written and
that changes nothing decided; no row is taken away and no Boundary cell is changed. Everything
else, the title, the Decision and the Why among it, stays line for line as it was. A new record is
always allowed, but one whose Status says it replaces records replaces each of them, as above. In
every record a title comes first, then one `Status:` line; there is no HTML comment, which hides
text from a reader; and nothing in `docs/decisions/` is a link.

The base is the merge base of HEAD and refs/remotes/origin/main, named in full, read as the Stop
hook reads it (`tools/hooks/rules_changed.py`): git's replacement refs, grafts and commit graph off.
CI checks out the whole history for it. With a `.git` here, a directory or a worktree's file, and no
base to read, a shallow clone, no origin, no git, the check fails: it never passes what it could not
compare. With no `.git` at all the tree is an export, which has no history, and the comparison is
skipped; `verify` says so. In GitHub Actions a missing `.git` fails, so CI cannot skip it.

A row's mutant is judged here only where a file of data in `tools/mutants_of/` holds it, read through ast (issue 1388).
Every file there is data, and tools/mutants.py reads them so, never importing one; its own lists are empty, so a row
naming a mutant no file of data holds is not held (issue 1887). `stale` finds a mutant whose text is not found once in its
target.
"""
from __future__ import annotations

import ast
import io
import keyword
import os
import pathlib
import re
import shutil
import subprocess
import tokenize

from tools import walk
from tools.check_context import LINK, PENDING, TOKEN, WAITING, _cells, _is_pending, _rows, _sections

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "refs/remotes/origin/main"
NO_GRAFTS = "/dev/null/grafts"      # a path that cannot exist: below a file, not a directory
SECONDS = 30                        # for each git command
FOLDER = "docs/decisions"
PATH = r"`(%s/([0-9]{4,})-[^`/\s]+\.md)`" % FOLDER
# How decision 0012 says it was replaced, from the start of its Status: the path, then a comma, a stop or the end.
REPLACED = re.compile(r"^Status: replaced by %s(?=[,.]|$)" % PATH)
# How decision 0015 says what it replaces: one record, or a list of them, straight after its own Status.
REPLACES = re.compile(r"^Status: accepted\. Replaces (`[^`]+`(?:(?:, and |, | and )`[^`]+`)*)(?=[,.]|$)")
# Words that claim a replacement. Past the one declaration a Status makes, none of them, and no record's path, stands.
CLAIM = re.compile(r"replace|supersede", re.I)
# A record's number, at least four digits, compared as a number: one of five digits comes after 9999 (decision 1121).
NUMBER = re.compile(r"^([0-9]{4,})-")
BOUNDARIES = "## Boundaries"
# A mutant a row names, by its description in tools/mutants.py (issue 590).
MUTANT = re.compile(r'mutant: "([^"\n]+)"')


class Unreadable(Exception):
    """The base could not be read, so nothing could be compared."""


def _git(root: pathlib.Path, *args: str) -> str:
    exe = shutil.which("git")
    if exe is None:
        raise Unreadable("git is not on PATH")
    # Only this tree's .git is read: no GIT_DIR or the like from whatever runs this. Replacement refs,
    # grafts and the commit graph are off, since any of them could make the base read as the change.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_GRAFT_FILE"] = NO_GRAFTS
    try:
        done = subprocess.run([exe, "--no-replace-objects", "-c", "core.commitGraph=false", *args], cwd=str(root),
                              env=env, capture_output=True, timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        raise Unreadable("git %s did not finish" % args[0])
    if done.returncode != 0:
        raise Unreadable("git %s failed" % args[0])
    return done.stdout.decode("utf-8", "replace")


def base(root: pathlib.Path = ROOT):
    """The commit the records are compared with; None in an export, which has no `.git`. Raises Unreadable."""
    if not os.path.lexists(str(root / ".git")):
        if os.environ.get("GITHUB_ACTIONS"):
            raise Unreadable("there is no .git, and in GitHub Actions the checkout always writes one")
        return None
    if _git(root, "rev-parse", "--is-shallow-repository").strip() != "false":
        raise Unreadable("this clone is shallow")
    _git(root, "rev-parse", "--verify", "--quiet", BASE + "^{commit}")
    return _git(root, "merge-base", "HEAD", BASE).strip()


def described(root: pathlib.Path = ROOT) -> str:
    """What the records were compared with, for `verify` to print."""
    try:
        at = base(root)
    except Unreadable as err:
        return "unreadable (%s)" % err
    if at is None:
        return "skipped: no .git here, so this is an export with no history to compare with"
    return "compared with %s, the merge base with origin/main" % at[:12]


def _recorded(root: pathlib.Path, at: str) -> dict:
    """{path: text} of each record the base holds."""
    names = _git(root, "ls-tree", "-z", "--name-only", at, "--", FOLDER + "/").split("\0")
    return {name: _git(root, "cat-file", "blob", "%s:%s" % (at, name))
            for name in names if name.endswith(".md") and name.count("/") == FOLDER.count("/") + 1}


def _words(lines: list) -> str:
    return " ".join(" ".join(lines).split())


def parse(text: str):
    """(status, rest, rows) of a record, or a sentence saying why it cannot be read as one.

    `status` is the Status paragraph, its words joined by single spaces. `rows` is the Boundary
    cells, all but the Check, of each row of the first table under Boundaries. `rest` is every other
    line, as it stands but for space at its end, with the blank lines at the end of the file left out.
    """
    lines = [line.rstrip() for line in text.splitlines()]
    if "<!--" in text:
        return "it holds an HTML comment, which hides text from a reader"
    if not lines or not lines[0].startswith("# "):
        return "it must open with its title, on a line that opens '# '"
    starts = [i for i, line in enumerate(lines) if line.startswith("Status:")]
    first = next((i for i in range(1, len(lines)) if lines[i]), None)
    if len(starts) != 1 or starts[0] != first:
        return "it must have one line that opens 'Status:', the first after the title"
    end = next((i for i in range(first, len(lines)) if not lines[i]), len(lines))
    heads = [i for i, line in enumerate(lines) if line == BOUNDARIES]
    if len(heads) != 1 or heads[0] < end:
        return "it must have one line '%s', after its Status" % BOUNDARIES
    region = lines[heads[0]:]
    body = _body(region)
    rows = [tuple(" ".join(cell.split()) for cell in _cells(region[i])[:-1]) for i in body]
    rest = lines[:first] + lines[end:heads[0]] + [line for i, line in enumerate(region) if i not in body]
    while rest and not rest[-1]:
        rest.pop()
    return _words(lines[first:end]), rest, rows


def _body(region: list) -> range:
    """The rows of the first table in `region`, below its header and the line under it."""
    # A table may be indented, as Markdown and `check_context` read one (issue 590).
    top = next((i for i, line in enumerate(region) if line.lstrip().startswith("|")), len(region))
    bottom = next((i for i in range(top, len(region)) if not region[i].lstrip().startswith("|")), len(region))
    return range(top + 2, bottom)


def boundaries(text: str) -> list:
    """(Boundary cells, Check cell) of each row of the first table under Boundaries, as `check_context` reads the table,
    outside any fence and however it is indented; [] for a record `parse` cannot read (issue 590)."""
    if isinstance(parse(text), str):
        return []
    rows = _rows(dict(_sections(text, "## ")).get("Boundaries", ""))
    return [(tuple(" ".join(cell.split()) for cell in row[:-1]), " ".join(row[-1].split()) if row else "") for row in rows]


def _names(cell: str) -> list:
    """Every name a cell gives, as `check_context` reads them: in backticks, or as a link's target."""
    return TOKEN.findall(cell) + [m for m in LINK.findall(cell) if "://" not in m and not m.startswith("mailto:")]


def _tokens(cell: str) -> set:
    return set(_names(cell))


def _named_tests(cell: str) -> list:
    """(path, name) of each test a cell names as path::name, its path as the repo holds it, under `tests/`."""
    out = []
    for name in _names(cell):
        path, _, test = name.partition("::")
        path = _path(re.sub(r":\d+$", "", path))
        if test and path.split("/")[0] == "tests":
            out.append((path, test))
    return out


def _tests(cell: str) -> list:
    """(module, name) of each test a cell names as path::name."""
    return [(path[:-len(".py")].replace("/", "."), name) for path, name in _named_tests(cell)]


def _exempt(cell: str, root: pathlib.Path) -> bool:
    """Whether a row has no test that can kill a mutant yet: it waits on a planned part, or says it is not held yet,
    and every test it names is marked @pending (issue 590)."""
    return bool(WAITING.search(cell) or PENDING in cell) and \
        all(_is_pending("%s::%s" % (path, name), root, root) for path, name in _named_tests(cell))


def _is_tests(token: str) -> bool:
    return _path(token.partition("::")[0]).split("/")[0] == "tests"


def _same_check(old: str, new: str) -> bool:
    """Whether a row's Check is the one it was: the same names, but that a test file the old one named bare may now be
    named as a test of that file; the same mutants; and the same wait or the same word that it is not held yet, so a
    rule that stops waiting is a changed row (issue 590)."""
    was = _tokens(old)
    now = {t.partition("::")[0] if "::" in t and t.partition("::")[0] in was and _is_tests(t) else t for t in _tokens(new)}
    return (now == was and MUTANT.findall(old) == MUTANT.findall(new)
            and WAITING.findall(old) == WAITING.findall(new) and (PENDING in old) == (PENDING in new))


def _changed(old: list, new: list) -> list:
    """(number, row) of each row of `new` that is new or whose Check changed, against `old`, in order (issue 590)."""
    left, out = list(old), []
    for at, row in enumerate(new, 1):
        if row in left:
            left.remove(row)
            continue
        same = next((o for o in left if o[0] == row[0] and _same_check(o[1], row[1])), None)
        if same is not None:
            left.remove(same)
        else:
            out.append((at, row))
    return out


# A file of tools/mutants_of/ is data, read here through ast and never run (issue 1388). It holds a docstring, at most one
# `from tools.mutants_of.common import A, B`, and `NAME = value` lines, each name bound once; a value is made of
# constants, tuples, lists, dicts, names bound above, a sum of tuples or of lists, and one level of list comprehension,
# in which alone a text written out is formatted with %s. common.py imports nothing.
COMMON = "tools.mutants_of.common"
AREA = re.compile(r"[a-z_][a-z0-9_]*\.py")   # a file the runner loads, at the folder's top, as its AREA_NAME reads one
# The most operators and keywords a file may hold, each a token that can nest one expression in another: an opening
# bracket counts, since a chain of calls or subscripts nests as deep as a chain of +. Python 3.9.6's ast.parse has no
# bound on depth and crashes the process at about 116,000 such tokens (`**` chained), well inside DATA_BYTES (issue
# 1522). The largest file holds about 2,300. Counted from tokenize before ast.parse, in the main thread.
DATA_OPERATORS = 10000
FLAT = (")", "]", "}", ",")
DATA_BYTES = 1000000        # the most a file of mutants may hold, with the text it formats: five times the largest
TARGET_BYTES = 8000000      # the most a mutant's target may hold: four times tests/test_tools.py, the largest
DATA_ITEMS = 50000          # the most items one file may build, a name counted whole each time; the trials' file builds
#                             about 39,100, so it has little room left, and a file past the bound fails closed


class NotData(ValueError):
    """Why a file of mutants is not data."""


def data(raw: bytes, common: dict = None) -> dict:
    """{name: value} that `raw`, the bytes of a file of mutants `_bytes` bounded, binds, read through ast and never run;
    from its bytes, so that a coding it declares is read as an import reads it, and refused unless UTF-8. `common` is
    what common.py binds; None where the file is common.py, which imports nothing. What it builds is bounded in items
    and in the bytes of the file and of each text it formats, as it is built. Raises NotData."""
    try:
        _shallow(raw)
        body = ast.parse(raw).body
        names, sizes, built, imported = {}, {}, [0, len(raw)], False
        for at, node in enumerate(body):
            if at == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) \
                    and isinstance(node.value.value, str):
                continue
            if isinstance(node, ast.ImportFrom) and common is not None and not imported and node.module == COMMON \
                    and not node.level and all(a.asname is None and a.name in common for a in node.names):
                imported = True
                for alias in node.names:
                    _bind(names, sizes, alias.name, (common[alias.name], _size(common[alias.name])), node)
                continue
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                _bind(names, sizes, node.targets[0].id, _value(node.value, names, sizes, built), node)
                continue
            raise NotData("line %d: %s is not data" % (node.lineno, type(node).__name__))
        return names
    except NotData:
        raise
    except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError) as err:
        raise NotData("it cannot be read as data (%s)" % type(err).__name__)


def _shallow(raw: bytes) -> None:
    """Refuse `raw` when it declares a coding other than UTF-8, holds an f-string, whose inner text ast.parse parses as
    code though tokenize on Python 3.9 reads it as one token, or holds more than DATA_OPERATORS operators and keywords,
    so that ast.parse never sees a file deep enough to crash it (issue 1522). A line ends at \\n, \\r\\n or \\r, as
    ast.parse reads one, and the count stops at the first token past the bound, or at the first that is no Python,
    which ast.parse would refuse too. Raises NotData, SyntaxError, or the UnicodeDecodeError of bytes not UTF-8."""
    lines = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    codings = {tokenize.detect_encoding(io.BytesIO(text).readline)[0].lower().replace("_", "-") for text in (raw, lines)}
    if not codings <= {"utf-8", "utf8", "utf-8-sig"}:       # its first two lines read either way, as ast.parse may
        raise NotData("it declares a coding other than UTF-8")
    coding = "utf-8-sig" if "utf-8-sig" in codings else "utf-8"
    count, starts = 0, (tokenize.STRING, getattr(tokenize, "FSTRING_START", tokenize.STRING))
    try:
        for token in tokenize.generate_tokens(io.StringIO(lines.decode(coding)).readline):
            if token.type == tokenize.ERRORTOKEN:         # which ast.parse refuses too, and tokenize may read slowly on
                raise SyntaxError("line %d" % token.start[0])     # Python 3.9, a quote unclosed at a time
            if token.type in starts and "f" in token.string[:token.string.find(token.string[-1])].lower():
                raise NotData("line %d: JoinedStr is not data" % token.start[0])
            if token.type == tokenize.OP and token.string not in FLAT \
                    or token.type == tokenize.NAME and keyword.iskeyword(token.string):
                count += 1
                if count > DATA_OPERATORS:
                    raise NotData("it holds more than %d operators and keywords, so ast.parse could crash on it"
                                  % DATA_OPERATORS)
    except tokenize.TokenError as err:
        raise SyntaxError(str(err))


def _bind(names: dict, sizes: dict, name: str, value: tuple, node) -> None:
    """Bind `name` to `value`, (what it is, how many items it holds at any depth), once alone."""
    if name in names:
        raise NotData("line %d: %s is bound twice" % (node.lineno, name))
    if name.startswith("__"):       # a module's own name, __path__ or __getattr__, changes how it is imported
        raise NotData("line %d: %s is a name Python gives a meaning" % (node.lineno, name))
    names[name], sizes[name] = value


def _size(value) -> int:
    """How many items `value`, which common.py's own read bounded, holds at any depth."""
    if isinstance(value, dict):         # as `_value` counts a dict: each key and value, no pair of its own
        return 1 + sum(_size(k) + _size(v) for k, v in value.items())
    return 1 + sum(_size(item) for item in value) if isinstance(value, (tuple, list)) else 1


def _value(node, names: dict, sizes: dict, built: list, loop: dict = None) -> tuple:
    """(what `node` builds, of constants, tuples, lists, dicts, the names in `names`, `+` and one level of comprehension,
    how many items it holds at any depth). `built` counts every item built, a name's whole size each time it is used, so
    a doubling is bounded, then the bytes of the file and of each text `%` formats. `loop` is None outside a comprehension,
    and inside one {name: (value, size)} of the names its `for` binds, the only place a text is formatted."""
    if isinstance(node, ast.Constant) and type(node.value) in (str, int, bool, type(None)):
        return node.value, 1
    if isinstance(node, (ast.Tuple, ast.List)):
        items = [_value(item, names, sizes, built, loop) for item in node.elts]
        out = tuple(v for v, _ in items) if isinstance(node, ast.Tuple) else [v for v, _ in items]
        size = 1 + sum(n for _, n in items)
    elif isinstance(node, ast.Dict) and None not in node.keys:
        pairs = [(_value(k, names, sizes, built, loop), _value(v, names, sizes, built, loop))
                 for k, v in zip(node.keys, node.values)]
        out, size = {k[0]: v[0] for k, v in pairs}, 1 + sum(k[1] + v[1] for k, v in pairs)
    elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and loop and node.id in loop:
        out, size = loop[node.id]
    elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in names:
        out, size = names[node.id], sizes[node.id]
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        out, size = _summed(node, names, sizes, built, loop)
    elif isinstance(node, ast.ListComp):     # never within one: `_plain` refuses it in the element and the tuple
        out, size = _listed(node, names, sizes, built)
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and loop is not None:
        out, size = _formatted(node, loop, built), 1
    else:
        raise NotData("line %d: %s is not data" % (getattr(node, "lineno", 0), type(node).__name__))
    built[0] += size
    if built[0] > DATA_ITEMS:
        raise NotData("it builds more than %d items" % DATA_ITEMS)
    return out, size


def _summed(node, names: dict, sizes: dict, built: list, loop: dict) -> tuple:
    """(what the sum at `node` builds, its size), walked with a stack of its own, so a long sum never exhausts Python's,
    each value read in Python's order. A sum of lists is counted once: each list it adds as it is built, then the list it
    makes, by its items, where the sum is (issue 1388); its parts are kept as a span of the lists read, never joined
    until then. A sum of tuples is counted at each `+` the source writes, as before, and bounded at each."""
    lists, done, stack = [], [], [(node, False)]
    while stack:
        each, ready = stack.pop()
        if not (isinstance(each, ast.BinOp) and isinstance(each.op, ast.Add)):
            value, size = _value(each, names, sizes, built, loop)
            kind = type(value)
            if kind is list:
                lists.append(value)
                value = (len(lists) - 1, len(lists))
            done.append((kind, value, size))
            continue
        if not ready:
            stack += [(each, True), (each.right, False), (each.left, False)]
            continue
        (kind_r, right, two), (kind_l, left, one) = done.pop(), done.pop()
        if not (kind_l is kind_r and kind_l in (tuple, list)):
            raise NotData("line %d: + joins only two tuples or two lists" % each.lineno)
        if kind_l is list:
            done.append((list, (left[0], right[1]), one + two - 1))
            continue
        done.append((tuple, left + right, one + two))
        if each is not node:        # the last `+` is counted where the sum is, as each value is
            built[0] += one + two
            if built[0] > DATA_ITEMS:       # at each join, so the work is bounded too
                raise NotData("it builds more than %d items" % DATA_ITEMS)
    kind, value, size = done.pop()
    return ([item for part in lists[value[0]:value[1]] for item in part] if kind is list else value), size


# The nodes a comprehension's element may hold, and those of the tuple it runs over: no call, comprehension or other.
ELEMENT = (ast.Constant, ast.Tuple, ast.List, ast.Dict, ast.Name, ast.Load, ast.BinOp, ast.Add, ast.Mod)
OVER = (ast.Constant, ast.Tuple, ast.List, ast.Dict, ast.Name, ast.Load, ast.BinOp, ast.Add)


def _plain(node, kinds: tuple) -> None:
    """Refuse `node` unless each node within it is of `kinds`, even one that no item of its comprehension reaches."""
    for each in ast.walk(node):
        if not isinstance(each, kinds) or isinstance(each, ast.Dict) and None in each.keys:
            raise NotData("line %d: %s is not data" % (getattr(each, "lineno", node.lineno), type(each).__name__))


def _listed(node, names: dict, sizes: dict, built: list) -> tuple:
    """(the list that `node`, a comprehension, builds, its size): one `for`, with no `if`, over a tuple written out or a
    name bound to one, into a name or a tuple of distinct names that each item, a tuple, unpacks into exactly; its
    element, checked whole first, built once per item."""
    over, into = node.generators[0].iter, node.generators[0].target
    if len(node.generators) != 1 or node.generators[0].ifs or node.generators[0].is_async:
        raise NotData("line %d: a comprehension takes one for and no if" % node.lineno)
    _plain(over, OVER)
    _plain(node.elt, ELEMENT)
    each = _value(over, names, sizes, built, {})[0] if isinstance(over, (ast.Tuple, ast.Name)) else None
    if not isinstance(each, tuple):
        raise NotData("line %d: a comprehension runs over a tuple or a name bound to one" % node.lineno)
    if not each:    # each form the element holds is read on an item, so one with none would pass unread (cubic)
        raise NotData("line %d: a comprehension runs over one item at least" % node.lineno)
    unpacks = isinstance(into, ast.Tuple)
    targets = into.elts if unpacks else [into]
    if not targets or not all(isinstance(t, ast.Name) and not t.id.startswith("__") for t in targets) \
            or len({t.id for t in targets}) != len(targets):
        raise NotData("line %d: a comprehension binds a name or a tuple of names" % node.lineno)
    items = []
    for item in each:
        if unpacks and not (isinstance(item, tuple) and len(item) == len(targets)):
            raise NotData("line %d: an item does not unpack into the comprehension's names" % node.lineno)
        bound = {t.id: (v, _size(v)) for t, v in zip(targets, item if unpacks else (item,))}
        items.append(_value(node.elt, names, sizes, built, bound))
    return [v for v, _ in items], 1 + sum(n for _, n in items)


def _formatted(node, loop: dict, built: list) -> str:
    """What `"text" % x` builds, where the text holds %s alone and x is a name the loop binds, a constant, or a tuple of
    those, each a constant, as many as the text's %s; a name bound to a tuple is the tuple of values, as Python reads it.
    A number is at most 64 bits, so its text is short. Each value is counted in `built`, and the bytes of the text before
    it is built."""
    text, right = node.left, node.right
    if not (isinstance(text, ast.Constant) and type(text.value) is str and "%" not in text.value.replace("%s", "")):
        raise NotData("line %d: %% formats only a text written out that holds %%s alone" % node.lineno)
    values = []
    for part in right.elts if isinstance(right, ast.Tuple) else [right]:
        if isinstance(part, ast.Name) and isinstance(part.ctx, ast.Load) and part.id in loop:
            values.append(loop[part.id][0])
        elif isinstance(part, ast.Constant) and type(part.value) in (str, int, bool, type(None)):
            values.append(part.value)
        else:
            raise NotData("line %d: %% formats only the comprehension's names and constants" % node.lineno)
    if not isinstance(right, ast.Tuple) and isinstance(values[0], tuple):
        values = list(values[0])
    if not all(type(v) in (str, bool, type(None)) or type(v) is int and v.bit_length() <= 64 for v in values) \
            or text.value.count("%s") != len(values):
        raise NotData("line %d: %% formats as many constants as its text holds %%s" % node.lineno)
    built[0] += len(values)
    built[1] += len(text.value.encode()) - 2 * len(values) + sum(len(str(v).encode()) for v in values)
    if DATA_ITEMS < built[0]:
        raise NotData("it builds more than %d items" % DATA_ITEMS)
    if built[1] > DATA_BYTES:
        raise NotData("it holds and formats more than %d bytes" % DATA_BYTES)
    return text.value % tuple(values)


def _a_file_of_mutants(names: dict) -> bool:
    """Whether `names` holds TARGETS, a tuple of paths, and MUTANTS, a list of (description, file, old, new, tests)."""
    mutants, targets = names.get("MUTANTS"), names.get("TARGETS")
    return isinstance(targets, tuple) and all(isinstance(t, str) for t in targets) and isinstance(mutants, list) and all(
        isinstance(m, tuple) and len(m) == 5 and all(isinstance(x, str) for x in m[:4]) and isinstance(m[4], tuple)
        and all(isinstance(test, str) for test in m[4]) for m in mutants)


def _bytes(path: pathlib.Path) -> bytes:
    """What the file at `path` holds, read only when it is a file of its own and within its bound. Raises NotData."""
    try:
        if path.is_symlink():
            raise NotData("it is a link, which the checks never follow")
        if path.stat().st_size > DATA_BYTES:
            raise NotData("it holds more than %d bytes" % DATA_BYTES)
        return path.read_bytes()
    except OSError as err:
        raise NotData("it cannot be read (%s)" % type(err).__name__)


def conforming(root: pathlib.Path = ROOT) -> tuple:
    """({description: (file, tests)} of `_data_mutants`, its problems and which two share a description)."""
    mutants, problems = _data_mutants(root)
    held = {}
    for name, mutant in mutants:
        if mutant[0] in held:
            problems.append('tools/mutants_of/%s: mutant "%s" shares its description with another' % (name, mutant[0]))
        held[mutant[0]] = (mutant[1], mutant[4])
    return held, problems


def _data_mutants(root: pathlib.Path) -> tuple:
    """([(file name, mutant)] of the files of tools/mutants_of/, why any file is not data or
    __init__.py holds more than its docstring). Only a file at the folder's top, named as AREA reads one, is read: those
    the runner loads, and __init__.py. A tree with no such folder has no file to hold."""
    folder, mutants, problems = root / "tools" / "mutants_of", [], []
    if not folder.is_dir():
        return mutants, problems
    try:
        found = {p.name: p for p in walk.files(root, "tools/mutants_of") if p.parent == folder and AREA.fullmatch(p.name)}
    except OSError as err:
        return mutants, ["tools/mutants_of/ cannot be read (%s), so no file of it is data" % type(err).__name__]
    common = {}
    if "common.py" in found:
        try:
            common = data(_bytes(found["common.py"]))
        except NotData as err:
            problems.append("tools/mutants_of/common.py: is not data: %s; it imports nothing (issue 1388)" % err)
    for name, path in sorted(found.items()):
        if name == "common.py":
            continue
        if name == "__init__.py":       # it runs before any file of the package is imported, so it binds nothing
            try:
                bound = data(_bytes(path))
            except NotData as err:
                bound = str(err)
            if bound:
                problems.append("tools/mutants_of/__init__.py: holds more than its docstring (issue 1388)")
            continue
        try:
            names = data(_bytes(path), common)
            why = "" if _a_file_of_mutants(names) else "it holds no TARGETS and MUTANTS as tools/mutants.py runs them"
        except NotData as err:
            names, why = {}, str(err)
        if why:
            problems.append("tools/mutants_of/%s: is not data: %s; write it as data, or keep it as it was (issue 1388)"
                            % (name, why))
            continue
        mutants += [(name, mutant) for mutant in names["MUTANTS"]]
    return mutants, problems


def stale(root: pathlib.Path = ROOT, environ=os.environ) -> list:
    """Why a mutant of tools/mutants_of/ is STALE: its text is not once in its target (issue 1887). A copy the mutants
    break (MUTATING) is not read."""
    if environ.get("MUTATING"):
        return []
    texts, problems = {}, []
    for name, mutant in _data_mutants(root)[0]:
        rel, old = mutant[1], mutant[2]
        if rel not in texts:
            texts[rel] = _target(root, rel)
        if texts[rel] is None:
            problems.append('tools/mutants_of/%s: mutant "%s" is stale: its target %s is not a plain UTF-8 file in the '
                            'tree' % (name, mutant[0], rel))
        elif texts[rel].count(old) != 1:
            problems.append('tools/mutants_of/%s: mutant "%s" is stale: its text is not found once in %s; update it to '
                            'the code as it now reads' % (name, mutant[0], rel))
    return problems


def _target(root: pathlib.Path, rel: str):
    """The UTF-8 text of `rel`, a plain path in the tree, outside .git and any other working tree, through no link and
    of at most TARGET_BYTES, or None."""
    parts = rel.split("/")
    if set(parts) & {"", ".", ".."} or parts[0] == ".git":       # not plain, from the root, out of the tree, or in .git
        return None
    try:
        path = root / rel
        if any(root.joinpath(*parts[:at]).is_symlink() for at in range(1, len(parts) + 1)) or not path.is_file():
            return None
        if any(walk.elsewhere(root.joinpath(*parts[:at])) for at in range(1, len(parts))):
            return None         # another working tree, which the copy the mutants run in leaves out
        return None if path.stat().st_size > TARGET_BYTES else path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _is_test(killer: str, module: str, name: str) -> bool:
    """Whether a mutant's killer is the test `name` of `module`: a test of one class, by its module, its class and its
    own name, which the row gives as `Class.name`, or as `name` alone. A module or a class is not a test, whatever it
    is called (issue 590)."""
    parts = killer.split(".")
    if not killer.startswith(module + ".") or len(parts) != module.count(".") + 3:
        return False
    return ".".join(parts[-2:]) == name if "." in name else parts[-1] == name


def _path(name: str) -> str:
    """A path as the repo holds it, so that `./tests/x.py` and `tools/../tests/x.py` are `tests/x.py`. One that climbs
    out of the repo keeps its `..`, and so names nothing here."""
    parts = []
    for part in name.split("/"):
        if part in ("", "."):
            continue
        if part == ".." and parts and parts[-1] != "..":
            parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


def _named_mutant(rel: str, at: int, row: tuple, root: pathlib.Path, mutants: dict, held: dict = None) -> list:
    """Why the row at boundary `at` does not name the mutant its test kills, or [] (issue 590). With `held` None, as
    `run` judges: `mutants` are those of the files of data, all the runner runs, so one none holds is not held (issue
    1887). Otherwise `mutants` are all the runner runs, and only one `held` lacks is judged, the row being `run`'s."""
    where, cell = "%s, boundary %d" % (rel, at), row[1]
    if _exempt(cell, root):
        return []
    named = MUTANT.findall(cell)
    if not named:
        return [] if held is not None else [
            '%s: a new or changed row names no mutant; name one as mutant: "<its description in tools/mutants.py>"' % where]
    tests = _tests(cell)
    if not tests:
        return [] if held is not None else ["%s: names no test for its mutant to be killed by; name it as path::name"
                                            % where]
    names = {_path(t.partition("::")[0]) for t in _tokens(" ".join(row[0]) + " " + cell)}
    problems = []
    for name in named:
        if held is not None and name in held:
            continue        # `later` leaves what `run` judged
        if name not in mutants:
            problems.append('%s: names mutant "%s", which tools/mutants.py does not hold' % (where, name))
            continue
        changed, killers = mutants[name]
        changed = _path(changed)
        if changed.split("/")[0] == "tests" or changed not in names:
            problems.append('%s: mutant "%s" changes %s, which this row does not name' % (where, name, changed))
        # The mutant is run against the tests it lists alone (tools/mutants.py), so each is one this row names.
        if not killers or not all(any(_is_test(k, module, test) for module, test in tests) for k in killers):
            problems.append('%s: mutant "%s" lists a test this row does not name, or none' % (where, name))
    return problems


def unnamed(root: pathlib.Path = ROOT) -> str:
    """How many Boundary rows name no mutant, of how many that could, for `verify` to print (issue 590)."""
    rows = [cell for path in sorted((root / FOLDER).glob("*.md"))
            for _, cell in boundaries(path.read_text(encoding="utf-8", errors="replace")) if not _exempt(cell, root)]
    return "%d of %d boundary rows name no mutant" % (sum(1 for c in rows if not MUTANT.search(c)), len(rows))


def held_by_rows(root: pathlib.Path = ROOT) -> set:
    """The description of each mutant a Boundary row names, which `tools/mutants.py` runs against its own tests alone."""
    return {name for path in sorted((root / FOLDER).glob("*.md"))
            for _, cell in boundaries(path.read_text(encoding="utf-8", errors="replace")) for name in MUTANT.findall(cell)}


def _declared(pattern, status: str):
    """`pattern` matched at the start of `status`, or None when it is not, or when what follows it claims more."""
    found = pattern.match(status)
    rest = status[found.end():] if found else ""
    if found is None or CLAIM.search(rest) or FOLDER + "/" in rest:
        return None
    return found


def _status(rel: str, old: str, new: str, before: dict, root: pathlib.Path) -> str:
    """Why the Status at `rel` may not change from `old` to `new`, or "" when it may."""
    if new == old:
        return ""
    if REPLACED.match(old):
        return "its Status named the record that replaces it, and is fixed from then on"
    named = _declared(REPLACED, new)
    if named is None:
        return ("its Status changes only to say what replaces it: 'Status: replaced by' and the path in backticks, "
                "as decision 0012's does, and nothing more of replacing or of another record")
    path, number = named.group(1), named.group(2)
    own = NUMBER.match(rel.rsplit("/", 1)[-1])
    if path in before:
        return "it names %s, which is not new in this change; the record that replaces it is" % path
    target = root / path
    if target.is_symlink() or not target.is_file():
        return "it names %s, which does not exist" % path
    if own is None or int(number) <= int(own.group(1)):
        return "it names %s, which is not a later record" % path
    said = parse(target.read_text(encoding="utf-8", errors="replace"))
    if rel not in (_replaces(said[0]) if isinstance(said, tuple) else []):
        return "%s's Status does not say it replaces this one: 'Status: accepted. Replaces' and its path" % path
    return ""


def _replaces(status: str) -> list:
    """The paths a Status names, in decision 0015's words, as the records it replaces."""
    listed = _declared(REPLACES, status)
    return re.findall(r"`([^`]+)`", listed.group(1)) if listed else []


def _replacing(rel: str, status: str, before: dict, current: dict) -> list:
    """Why the new record at `rel` does not replace what its Status says it does: each record it names is in the
    base, earlier, and in this change has its Status set to 'replaced by' this one."""
    if not CLAIM.search(status):
        return []
    names = _replaces(status)
    if not names:
        return ["its Status says what it replaces only as 'Status: accepted. Replaces' and each path in backticks, "
                "and nothing more of replacing or of another record"]
    own, why = NUMBER.match(rel.rsplit("/", 1)[-1]), []
    for name in names:
        number = NUMBER.match(name.rsplit("/", 1)[-1]) if re.fullmatch(PATH, "`%s`" % name) else None
        now = current.get(name)
        said = _declared(REPLACED, now[0]) if isinstance(now, tuple) else None
        if name not in before or number is None or now is None:
            why.append("it replaces %s, which is not a record main holds" % name)
        elif own is None or int(number.group(1)) >= int(own.group(1)):
            why.append("it replaces %s, which is not an earlier record" % name)
        elif said is None or said.group(1) != rel:
            why.append("it replaces %s, whose Status does not say 'replaced by' and this record's path" % name)
    return why


def _boundaries(old: list, new: list) -> str:
    """Why the Boundaries rows may not change from `old` to `new`, or "" when they may."""
    left = list(new)
    for row in old:
        if row not in left:
            return ("the row '%s' is gone or its Boundary changed; a row is only added, or its Check changed"
                    % " | ".join(row))
        left.remove(row)
    return ""


def _linked(root: pathlib.Path) -> list:
    folder = root / FOLDER
    if folder.is_symlink():
        return ["%s: is a link; the records are files here, which this check reads" % FOLDER]
    entries = sorted(folder.iterdir()) if folder.is_dir() else []
    return ["%s: is a link; a record is a file, which this check reads where it stands" % p.relative_to(root).as_posix()
            for p in entries if p.is_symlink()]


def _mutants_named(root: pathlib.Path, before: dict, texts: dict, held: dict, listed=None) -> list:
    """Why each Boundary row new in this change, or whose Check changed, or that names a mutant, does not name the
    mutant its test kills. Rows main holds that name none are left as they are (issue 590). `held` are the mutants of
    the files of data. Given `listed`, a function of the root that reads every mutant the runner runs, this judges the
    rest, as `later` in tools/decisions_later.py does; this file never starts the child that reads them (issue 1388)."""
    problems, mutants = [], held if listed is None else None
    for rel, text in sorted(texts.items()):
        rows = boundaries(text)
        fresh = dict(_changed(boundaries(before[rel]), rows) if rel in before else enumerate(rows, 1))
        for at, row in enumerate(rows, 1):
            if at not in fresh and not MUTANT.search(row[1]):
                continue
            if mutants is None and not _exempt(row[1], root) and any(n not in held for n in MUTANT.findall(row[1])):
                try:
                    mutants = listed(root)
                except Unreadable as err:
                    return problems + ["%s, boundary %d: %s, so no mutant it names can be read" % (rel, at, err)]
            problems += _named_mutant(rel, at, row, root, mutants or {}, None if listed is None else held)
    return problems


def _records(root: pathlib.Path) -> tuple:
    """({path: text}, {path: the record parsed, or why it cannot be}) of each record of this tree that is a file."""
    folder = root / FOLDER
    current, texts = {}, {}
    for path in sorted(folder.glob("*.md")) if folder.is_dir() and not folder.is_symlink() else []:
        rel = path.relative_to(root).as_posix()
        if path.is_symlink() or not path.is_file():
            continue
        try:
            texts[rel] = path.read_text(encoding="utf-8")
            current[rel] = parse(texts[rel])
        except UnicodeDecodeError:
            current[rel] = "it is not UTF-8"
    return texts, current


def run(root: pathlib.Path = ROOT) -> list:
    held, problems = conforming(root)
    problems = _linked(root) + problems
    texts, current = _records(root)
    problems += ["%s: %s" % (rel, why) for rel, why in sorted(current.items()) if isinstance(why, str)]
    try:
        at = base(root)
        before = _recorded(root, at) if at else {}
    except Unreadable as err:
        return problems + ["the decision records cannot be compared with the merge base of HEAD and %s (%s); fetch "
                           "main's whole history (git fetch --unshallow origin, or git fetch origin main) and run "
                           "again" % (BASE, err)]
    for rel, new in sorted(current.items()):
        if at and rel not in before and isinstance(new, tuple):     # with no base, nothing is known to be new
            problems += ["%s: %s" % (rel, why) for why in _replacing(rel, new[0], before, current)]
    if at:
        problems += _mutants_named(root, before, texts, held)
    for rel, text in sorted(before.items()):
        old, new = parse(text), current.get(rel)
        if new is None:
            problems.append("%s: is gone; a record is never removed or renamed, so restore it, and add a record "
                            "that replaces it" % rel)
            continue
        if isinstance(new, str):
            continue        # said above
        if isinstance(old, str):
            problems.append("%s: the base's copy cannot be read as a record (%s), so it cannot be compared" % (rel, old))
            continue
        why = [w for w in (_status(rel, old[0], new[0], before, root),
                           "its title, Decision or Why changed" if old[1] != new[1] else "",
                           _boundaries(old[2], new[2])) if w]
        if why:
            problems.append("%s: %s; a record is never edited, only replaced: restore it, add a record that replaces "
                            "it, and set this one's Status to 'replaced by' and that record's path" % (rel, "; ".join(why)))
    return problems
