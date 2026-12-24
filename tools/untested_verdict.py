"""The half of `tools/untested.py` that reads a change and gives its verdict, without running the head (issue 2278).

It is a library: it runs git, nothing of the head, and has no entry point. `tools/untested.py` imports what it shares
from here, never the reverse, and this imports none of the tools but `walk`, `check_decisions` and `jsonschema_lite`.
It runs git, tells which files and lines of mutants are data, what a file imports, what a change's hunks are, what
the head's tests handed back, which trailers stand, what the counts are and what the log says, and gives the verdict.
"""
from __future__ import annotations

import ast
import json
import pathlib
import re
import subprocess
import tempfile

from tools import check_decisions, walk
from tools.jsonschema_lite import validate

ROOT = pathlib.Path(__file__).resolve().parent.parent

# The lists in tools/mutants.py that are its data, the mutants themselves; the runner below them is read.
# A file of tools/mutants_of/ holds the mutants of its targets, and its MUTANTS alone is data as well.
DATA = ("tools/mutants.py", ("ISSUE", "MUTANTS"))
DATA_FOLDER = ("tools/mutants_of/", ("MUTANTS",))
HUNK = re.compile(r"^@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@")
# What the half that runs the head's tests hands the verdict: one file of codes, in a folder of its own in the base's
# checkout (issue 2278).
OUTCOMES = "untested-outcomes"
OUTCOMES_FILE = "outcomes.json"
ARTIFACT = re.compile(r"untested-outcomes-[a-z0-9-]{1,40}")
OUTCOMES_MOST = 2 * 1024 * 1024
# The most seconds an artifact may give: the tests job's limit, as the schema holds it.
SECONDS_MOST = 36 * 60
KEY = ("path", "old", "old_n", "new", "new_n")
# The key of a head commit's trailer and what one holds; the verdict's words for two UNCHECKED.
TRAILER = "Behaviour-preserving"
SPAN = re.compile(r"^([\w./-]+\.py):([1-9][0-9]*)-([1-9][0-9]*)$")
UNREACHED = "no test reaches it"
NARROWED = "the tests that name it pass, not all that reach it"
# Where a changed line is not read: the tests themselves (the issue's own rule), and the trees that hold no Python.
LEFT_OUT = ("tests/", "trials/", "examples/", "schemas/")
# A path this prints: a path a pull request named, so held to plain characters before it reaches a log or a summary.
SAFE = re.compile(r"[\w./-]{1,297}\.py", re.ASCII)     # held whole, and as long as the outcomes' schema lets a path be
LINES_MOST = 10_000_000     # as the outcomes' schema
# The verdict's words for a hunk whose outcome did not come back, and the start of its last line.
NOT_BACK = "its outcome did not come back"
SUMMARY = "untested/1"
UNEXPORTED = "git archive writes it other than as its blob"
# Each code an outcome's `why` comes back as, and what the verdict prints for it; no text of the head's reaches it.
WHY = {"none": "", "over_budget": "over budget", "unparsable": "the edit does not parse",
       "unimportable": "the edited module does not import", "crashed": "a test noticed it only by a crash",
       "timed_out": "a run took longer than its limit", "run_failed": "the run of its edit failed and no one test was shown to fail",
       "flaky": "a test failed on it and the failure was not confirmed", "stale": "the code it mutates has changed",
       "mutants_ran": "%d of %d mutants of its added lines ran", "no_test_reaches": UNREACHED,
       "unexported": UNEXPORTED, "narrowed": NARROWED}
SECONDS = 120          # for each git command


def package_of(rel: str) -> str:
    """The dotted package a relative import in `rel` starts from: its folder, which for an __init__.py is its own."""
    return rel.rsplit("/", 1)[0].replace("/", ".") if "/" in rel else ""


def holds_data(rel: str) -> tuple:
    """The names of the lists that are data in `rel`: DATA's in tools/mutants.py, DATA_FOLDER's in a
    module directly in tools/mutants_of/ but its common.py and __init__.py, the files tools/mutants.py
    loads as mutants, and none in any other file."""
    plain = rel[len(DATA_FOLDER[0]):] not in ("common.py", "__init__.py") and re.fullmatch(
        r"[a-z_][a-z0-9_]*\.py", rel[len(DATA_FOLDER[0]):]) is not None
    return DATA[1] if rel == DATA[0] else DATA_FOLDER[1] if rel.startswith(DATA_FOLDER[0]) and plain else ()


def data_files(tree: pathlib.Path) -> tuple:
    """(what the head's common.py binds, None where it is not data; whether a file outside tests/ reaches the folder
    through imports at any remove, through tests/ too, or cannot be read to tell), of `tree`, the head, read once."""
    try:
        common = check_decisions.data(check_decisions._bytes(tree / DATA_FOLDER[0] / "common.py"))
    except check_decisions.NotData:
        common = None
    importers, todo, outside = {}, [], set()
    for path in walk.files(tree):
        name = path.relative_to(tree).as_posix()
        if path.suffix != ".py" or name.startswith(DATA_FOLDER[0]):
            continue
        module = re.sub(r"\.__init__$", "", name[:-3].replace("/", "."))
        outside |= set() if name.startswith("tests/") else {module}
        if path.is_symlink():       # read through no link, as check_decisions reads one
            todo.append(module)
            continue
        try:
            found = imported(walk.parse(path.read_text()), package_of(name))
        except (SyntaxError, ValueError, OSError):
            todo.append(module)
            continue
        if any("mutants_of" in named.split(".") for named in found):
            todo.append(module)
        for named in found:
            parts = named.split(".")
            for end in range(1, len(parts) + 1):     # an import of a.b.c runs a and a.b too
                importers.setdefault(".".join(parts[:end]), set()).add(module)
    seen, todo = set(), todo + [DATA_FOLDER[0][:-1].replace("/", ".")]     # the folder, for a star import of tools
    while todo:
        module = todo.pop()
        if module in outside:
            return common, True
        if module not in seen:
            seen.add(module)
            todo.extend(importers.get(module, ()))
            # A star import may load any module of its package, as its __all__ can name them; each is read once.
            stars = {".".join(module.split(".")[:end + 1]) + ".*" for end in range(module.count("."))} - seen
            seen |= stars
            todo.extend(found for star in stars for found in importers.get(star, ()))
    return common, False


def data_file(tree: pathlib.Path, rel: str, common, imported: bool) -> bool:
    """Whether `rel` is a file of tools/mutants_of/ that the base's check_decisions reads, and as data, in `tree`, the
    head; never while `imported`, since code then reads the folder."""
    if imported or not rel.startswith(DATA_FOLDER[0]) or not check_decisions.AREA.fullmatch(rel[len(DATA_FOLDER[0]):]):
        return False
    if rel == DATA_FOLDER[0] + "common.py":
        return common is not None
    try:
        if rel == DATA_FOLDER[0] + "__init__.py":
            return not check_decisions.data(check_decisions._bytes(tree / rel))
        if common is None:
            return False
        check_decisions.data(check_decisions._bytes(tree / rel), common)
    except check_decisions.NotData:
        return False
    return True


# harness/structure.py's imports() keeps a copy of this loop, as the Harness may not import this file (decisions
# 0052, 0188); a test holds the two alike.
def imports(tree: ast.AST, package: str) -> dict:
    """{the name or dotted chain it binds: the module it names} of each import in `tree`, a file of the dotted
    `package`. A name brought from a module may be a module itself, so both are given."""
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
            for alias in node.names:
                bound[alias.asname or alias.name] = base + "." + alias.name
                bound.setdefault("from " + base, base)
    return bound


def imported(tree: ast.AST, package: str) -> set:
    """Every module an import in `tree` names, read one name of one import at a time: in `imports()`'s map, two imports
    that bind one name keep only the last (issue 2321)."""
    found = set()
    for node in ast.walk(tree):
        for alias in node.names if isinstance(node, (ast.Import, ast.ImportFrom)) else ():
            one = ast.Import([alias]) if isinstance(node, ast.Import) else ast.ImportFrom(node.module, [alias], node.level)
            found.update(imports(one, package).values())
    return found


def hunks(diff: str, rel: str) -> list:
    """Each hunk of `diff`, `git diff -U0` of the one file `rel`, as a dict: its path, the start and count of its lines
    on each side, the base's first, and whether it only removes."""
    found = []
    for line in diff.split("\n"):
        head = HUNK.match(line)
        if head:
            old, old_n, new, new_n = (int(head.group(i)) if head.group(i) is not None else 1 for i in range(1, 5))
            found.append({"path": rel, "old": old, "old_n": old_n, "new": new, "new_n": new_n, "removes": new_n == 0})
    return found


def revert(head_lines: list, base_lines: list, hunk: dict) -> list:
    """The head's lines with `hunk` put back as the base had it. A hunk that adds no line stands after its line."""
    old = base_lines[hunk["old"] - 1:hunk["old"] - 1 + hunk["old_n"]] if hunk["old_n"] else []
    at = hunk["new"] - 1 if hunk["new_n"] else hunk["new"]
    return head_lines[:at] + old + head_lines[at + hunk["new_n"]:]


def shape(text: str) -> str:
    """What Python sees of `text`: its tree, without docstrings, and without annotations where the module puts off
    their evaluation, as every module here does. Raises SyntaxError where it does not parse."""
    tree = walk.parse(text)
    later = any(isinstance(node, ast.ImportFrom) and node.module == "__future__"
                and any(alias.name == "annotations" for alias in node.names) for node in tree.body)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
        if later and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            node.returns = None
        if later and isinstance(node, ast.arg):
            node.annotation = None
        if later and isinstance(node, ast.AnnAssign):
            node.annotation = ast.Constant(value=None)
    try:
        return ast.dump(tree)
    except RecursionError:      # ast.dump spends frames of its own on each level (issue 1537)
        raise walk.TooDeep("its tree nests too deep for ast.dump to write") from None


def _literal(node, bound: dict) -> bool:
    """Whether `node` is a mutant's entry, as its helpers build one, and nothing that decides: constants, names,
    attributes and items alone, in tuples, lists, sums, products and calls, maybe unpacked. `bound` is `_bind`'s
    read of the module before the list."""
    if isinstance(node, ast.Constant):
        return True
    # Anything read from a name an import binds, as `os.environ` or `sys.platform`, may read the world, so it is code
    # (decision 0166).
    if isinstance(node, ast.Name):
        return bound.get("*") != "code" and bound.get(node.id) in ("text", "value", "helper", "text helper")
    if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
        return False        # a function's __globals__, a class's __dict__: the module's every name, read
    if isinstance(node, (ast.Attribute, ast.Starred)):
        return _literal(node.value, bound)
    if isinstance(node, ast.Subscript):
        return _literal(node.value, bound) and _literal(node.slice, bound)
    if isinstance(node, (ast.Tuple, ast.List)):
        return all(_literal(item, bound) for item in node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mult)):
        return _literal(node.left, bound) and _literal(node.right, bound)
    if isinstance(node, ast.Call):
        # Only a helper the module defines, or `replace` on a text, given no keyword: a builtin's call or another
        # module's may read the world too.
        func = node.func
        named = (isinstance(func, ast.Name) and bound.get("*") != "code"
                 and bound.get(func.id) in ("helper", "text helper")) or (
            isinstance(func, ast.Attribute) and func.attr == "replace" and _text(func.value, bound))
        return named and not node.keywords and all(_literal(arg, bound) for arg in node.args)
    return False


def _text(node, bound: dict) -> bool:
    """Whether `node` is a text: a str constant, a name the module gives one, or what a helper that says it gives one,
    or a text's `replace`, gives; any other helper may give a path, whose `replace` renames a file."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.Name):
        return bound.get("*") != "code" and bound.get(node.id) == "text"
    if not (isinstance(node, ast.Call) and _literal(node, bound)):
        return False
    return (isinstance(node.func, ast.Name) and bound.get(node.func.id) == "text helper") or (
        isinstance(node.func, ast.Attribute) and node.func.attr == "replace")


def is_data(hunk: dict, head_lines: set, base_lines: set) -> bool:
    """Whether every line `hunk` adds is data at the head, and every line it removes was data at the base."""
    new = set(range(hunk["new"], hunk["new"] + hunk["new_n"]))
    old = set(range(hunk["old"], hunk["old"] + hunk["old_n"]))
    return bool(new | old) and new <= head_lines and old <= base_lines


def source_lines(text: str) -> list:
    """The lines of `text` as git and Python number them, each with its ending: ended by a newline alone, never by
    the other breaks str.splitlines knows, as a form feed or U+2028 in a string."""
    return [line for line in re.split(r"(?<=\n)", text) if line]


def data_lines(text: str, names: tuple = DATA[1]) -> set:
    """The lines of a mutants' file's `text` that are its data: each line of a literal entry, as `_literal` reads one,
    of a list or tuple assigned to a name in `names`, and each blank or comment line of it."""
    try:
        tree = walk.parse(text)
    except SyntaxError:
        return set()
    lines, found, code = source_lines(text), set(), set()
    bound = {}
    for node in tree.body:
        listed = isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in names
                                                      for target in node.targets)
        _unsettle(bound, node)
        if not listed:
            _bind(bound, node)
            continue
        found.update(at for at in range(node.lineno, node.end_lineno + 1)
                     if not lines[at - 1].strip() or lines[at - 1].strip().startswith("#"))
        todo = [node.value]
        while todo:
            inner = todo.pop()
            if hasattr(inner, "lineno"):
                code.update((inner.lineno, inner.end_lineno))
            for child in ast.iter_child_nodes(inner):
                if isinstance(inner, (ast.List, ast.Tuple)) and child in inner.elts and _literal(child, bound):
                    found.update(range(child.lineno, child.end_lineno + 1))
                else:
                    todo.append(child)
        _bind(bound, node)
    # No line on which any other part of the value starts or ends is data, so that code there, a comprehension's
    # clause or a condition, beside an entry or not, never is.
    return found - code


def _bind(bound: dict, node) -> None:
    """Read into `bound` what the statement `node`, at the module's top, binds each name to, as the module runs in
    order: "helper" for a function it defines, "text" for a text it gives, "value" for a value `_literal` takes."""
    # Anything else any statement binds is "code": an import's name wherever it stands, and a name bound a second
    # time, which may then be anything. A name no statement binds before the list is in none, and is code.
    named = []
    if isinstance(node, ast.FunctionDef):
        # A decorator may make the name anything; a helper that says it gives a text is taken at its word.
        gives = isinstance(node.returns, ast.Name) and node.returns.id == "str"
        named = [(node.name, "code" if node.decorator_list else "text helper" if gives else "helper")]
    elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            # A, B = x, y binds each name to its own value; any other unpacking may bind anything.
            pairs = [(target, node.value)] if isinstance(target, ast.Name) else (
                list(zip(target.elts, node.value.elts)) if isinstance(target, ast.Tuple)
                and isinstance(node.value, ast.Tuple) and len(target.elts) == len(node.value.elts)
                and not any(isinstance(e, ast.Starred) for e in target.elts + node.value.elts) else [])
            for name, value in pairs:
                if not isinstance(name, ast.Name):
                    named += [(inner.id, "code") for inner in ast.walk(name) if isinstance(inner, ast.Name)]
                elif isinstance(value, ast.Constant) and isinstance(value.value, str):
                    named.append((name.id, "text"))
                else:
                    named.append((name.id, "value" if _literal(value, bound) else "code"))
            if not pairs:
                named += [(inner.id, "code") for inner in ast.walk(target) if isinstance(inner, ast.Name)]
    else:
        for inner in ast.walk(node):
            if isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Store):
                named.append((inner.id, "code"))
            elif isinstance(inner, (ast.Import, ast.ImportFrom)):
                named += [(alias.asname or alias.name.split(".")[0], "code") for alias in inner.names]
            elif isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                named.append((inner.name, "code"))
    for name, kind in named:
        bound[name] = "code" if name in bound else kind


REFLECTS = ("globals", "locals", "vars", "exec", "eval", "setattr", "delattr")
TEXT_METHODS = ("replace", "format", "join", "split", "strip", "startswith", "endswith", "upper", "lower", "index",
                "count", "find", "splitlines", "partition")


def _unsettle(bound: dict, node) -> None:
    """Make code in `bound` each name the statement `node` may bind or change other than as an assignment's target: by
    a walrus anywhere in it, a `global` or `nonlocal` in a function it defines, or a method called on it."""
    # A call of `globals`, `exec` or the like may bind any name, so after one every name is code.
    for inner in ast.walk(node):
        if isinstance(inner, ast.NamedExpr):
            bound[inner.target.id] = "code"
        elif isinstance(inner, (ast.Global, ast.Nonlocal)):
            bound.update((name, "code") for name in inner.names)
        elif isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id in REFLECTS:
            bound["*"] = "code"
    own = set()
    for inner in ast.walk(node):
        if isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            own.update(arg.arg for arg in ast.walk(inner.args) if isinstance(arg, ast.arg))
            own.update(name.id for name in ast.walk(inner) if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store))
    # A name is changed at the top, or in a function where it is not the function's own; a text alone, which no
    # method changes, is left as it is.
    for inner in ast.walk(node):
        changed = None
        if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute) and isinstance(inner.func.value, ast.Name):
            # A method on a text changes nothing; on a name not bound yet, only one no text has may change what it
            # will be, as a helper defined before its list fills it when called.
            name = inner.func.value.id
            if bound.get(name) != "text" and not (name not in bound and inner.func.attr in TEXT_METHODS):
                changed = name
        elif (isinstance(inner, (ast.Subscript, ast.Attribute)) and isinstance(inner.ctx, (ast.Store, ast.Del))
              and isinstance(inner.value, ast.Name)):
            changed = inner.value.id        # X[0] = ..., del X[0], X.y = ..., in a function or at the top
        elif isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Del):
            changed = inner.id              # del X: it may then be a builtin
        if changed is not None and changed not in own:
            bound[changed] = "code"


def _artifact(place: pathlib.Path, base: str, head: str, keys: set, schema: dict) -> tuple:
    """(what is wrong with the artifact at `place`, or "", {key: outcome} it gives for `keys`, its seconds)."""
    if place.is_symlink() or not place.is_dir():
        return "it is not a folder", {}, None
    if sorted(item.name for item in place.iterdir()) != [OUTCOMES_FILE]:
        return "it holds a file besides %s" % OUTCOMES_FILE, {}, None
    path = place / OUTCOMES_FILE
    if path.is_symlink() or not path.is_file():
        return "its %s is not a file" % OUTCOMES_FILE, {}, None
    with open(str(path), "rb") as held:
        data = held.read(OUTCOMES_MOST + 1)
    if len(data) > OUTCOMES_MOST:
        return "it is larger than %d bytes" % OUTCOMES_MOST, {}, None
    try:
        value = json.loads(data.decode(), object_pairs_hook=_once)
    except (ValueError, RecursionError):
        return "it is not JSON, or names a key twice", {}, None
    try:
        wrong = validate(value, schema)
    except (ValueError, RecursionError):    # a value nested deeper than the checker's frames
        wrong = ["too deep"]
    if wrong:
        return "it does not hold to %s/1" % OUTCOMES, {}, None
    if (value["base"], value["head"]) != (base, head):
        return "it is of another base or head", {}, None
    found = {}
    for entry in value["outcomes"]:
        key = tuple(entry[name] for name in KEY)
        if key not in keys:
            return "it gives an outcome of a hunk the verdict did not read to run", {}, None
        if key in found:
            return "it gives one hunk two outcomes", {}, None
        if entry["why"] == "mutants_ran" and entry["ran"] > entry["mutants"]:     # the schema holds that both are given
            return "it says more mutants ran than there were", {}, None
        found[key] = entry
    return "", found, value["seconds"]


def _once(pairs: list) -> dict:
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("a key is written twice")
    return dict(pairs)


def outcome_schema() -> dict:
    """The schema of what the head's tests hand back, read from this checkout before any of the head's code runs."""
    return json.loads((ROOT / "schemas" / (OUTCOMES + ".schema.json")).read_text())


def returned(folder: pathlib.Path, base: str, head: str, keys: set, schema: dict = None) -> tuple:
    """({key: outcome} the head's tests handed back for `keys` in `folder`'s artifacts, [why each one left unread was],
    the most seconds of those taken or None). Only a folder ARTIFACT names is read; two giving one hunk are unread."""
    if folder.is_symlink() or not folder.is_dir():
        return {}, [], None
    schema = outcome_schema() if schema is None else schema
    given, unread = {}, []
    try:
        places = sorted(folder.iterdir())
    except OSError:     # the folder itself unreadable: every hunk is left unchecked
        return {}, ["the folder of outcomes could not be read"], None
    for place in places:
        if not ARTIFACT.fullmatch(place.name):
            continue
        try:
            problem, found, seconds = _artifact(place, base, head, keys, schema)
        except OSError:
            problem, found, seconds = "it could not be read", {}, None
        if problem:
            unread.append("the outcomes in %s were left unread: %s" % (place.name, problem))
        else:
            given[place.name] = found, seconds
    twice = {key for name, (found, _) in given.items() for key in found
             if any(key in other for other_name, (other, _) in given.items() if other_name != name)}
    back, taken = {}, []
    for name, (found, seconds) in sorted(given.items()):
        if twice & set(found):
            unread.append("the outcomes in %s were left unread: another artifact gives a hunk it gives" % name)
        else:
            back.update(found)
            taken.append(seconds)
    return back, unread, max(taken) if taken else None


def changed_lines(hunk: dict) -> set:
    """The head's lines `hunk` adds; for a hunk that only removes, the line after where it removed."""
    return set(range(hunk["new"], hunk["new"] + hunk["new_n"])) if hunk["new_n"] else {hunk["new"] + 1}


def read_trailers(said: list, every: list) -> tuple:
    """([(path, start, end)] of the trailers in `said` that can stand, [what is wrong with each that cannot]), against
    `every` hunk of the change."""
    spans, problems = [], []
    paths = {hunk["path"] for hunk in every}
    for value in said:
        found = SPAN.match(value)
        if found is None or int(found.group(2)) > int(found.group(3)):
            problems.append("a %s trailer is not <path>:<start>-<end>, its lines the head's" % TRAILER)
            continue
        path, start, end = found.group(1), int(found.group(2)), int(found.group(3))
        if path not in paths:
            problems.append("the %s trailer %s names a file this change leaves as it was" % (TRAILER, value))
            continue
        touched = set().union(*(changed_lines(hunk) for hunk in every if hunk["path"] == path))
        if not any(start <= line <= end for line in touched):      # never every line of a span a trailer names
            problems.append("the %s trailer %s names lines no hunk changed" % (TRAILER, value))
            continue
        spans.append((path, start, end))
    return spans, problems


def covered(hunk: dict, spans: list) -> bool:
    """Whether one of `spans` holds every line `hunk` changed."""
    lines = changed_lines(hunk)
    return any(path == hunk["path"] and start <= min(lines) and max(lines) <= end for path, start, end in spans)


def counts(found: dict) -> dict:
    """The numbers the weekly list in issue 589 is made from."""
    every = found["hunks"]
    by = lambda outcome: [h for h in every if h["outcome"] == outcome]
    # A kill of the file's revert may be a neighbour's: it is never counted as the hunk's own.
    return {"hunks": len(every), "killed": len([h for h in by("killed") if h.get("by") != "file"]),
            "killed_by_file": len([h for h in by("killed") if h.get("by") == "file"]), "survived": len(by("SURVIVED")),
            "survived_removing": len([h for h in by("SURVIVED") if h["removes"]]),
            "unchecked": len(by("UNCHECKED")), "over_budget": len([h for h in by("UNCHECKED") if h["why"] == "over budget"]),
            "unreached": len([h for h in by("UNCHECKED") if h["why"] == UNREACHED]),
            "narrowed": len([h for h in by("UNCHECKED") if h["why"] == NARROWED]),
            "not_back": len([h for h in every if h.get("not_back")]),
            "flaky": len(by("FLAKY")), "error": len(by("ERROR")),
            # Each fallback tried, whatever edit gave the outcome: the month counts how often they run.
            "fallback_file": len([h for h in every if "file" in h.get("tried", ())]),
            "fallback_mutants": len([h for h in every if "mutants" in h.get("tried", ())]),
            "covered": len([h for h in every if h["covered"]]), "trailers": found["trailers"],
            "trailer_problems": len(found["problems"]),
            **({"seconds": found["seconds"]} if "seconds" in found else {}), **found["skipped"]}


def exported(path: pathlib.Path, text: str) -> bool:
    """Whether git archive wrote `path` as the blob `text` was read from: a plain file, not a link, of its bytes."""
    return not path.is_symlink() and path.is_file() and path.read_bytes() == text.encode()


def judge(tree: pathlib.Path, shared: list):
    """`changed`'s data_file_of over `tree`, an export of the head: a file of mutants the export writes otherwise is code.
    `shared` keeps `data_files(tree)` once read."""

    def data_file_of(rel: str, text: str) -> bool:
        if rel.startswith(DATA_FOLDER[0]) and not shared:
            shared.append(data_files(tree))
        return data_file(tree, rel, *(shared[0] if shared else (None, True))) and exported(tree / rel, text)
    return data_file_of


def _flat(text: str) -> str:
    """`text` on one line, so that nothing of it can stand at the start of a line of the log."""
    return " ".join(str(text).split())


def report(found: dict) -> tuple:
    """(the lines for the job's log, the job's summary in Markdown)."""
    log, rows = [], []
    for hunk in found["hunks"]:
        span = "%s:%d-%d" % (hunk["path"], hunk["new"], hunk["new"] + max(hunk["new_n"], 1) - 1)
        notes = [note for note, on in (("by its file's revert", hunk.get("by") == "file"),
                                       ("by mutants of its lines", hunk.get("by") == "mutants"),
                                       ("only removes", hunk["removes"]), ("covered by its trailer", hunk["covered"])) if on]
        log.append("%-10s %s%s%s" % (hunk["outcome"], span, " (%s)" % _flat(hunk["why"]) if hunk["why"] else "",
                                       "; " + ", ".join(notes) if notes else ""))
        if hunk["outcome"] != "killed" or hunk.get("by") == "file":
            rows.append("| %s | `%s` | %s |" % (hunk["outcome"], span, ", ".join(notes)))
        if (hunk["outcome"] == "SURVIVED" or hunk["why"] == UNREACHED) and not hunk["covered"]:
            first = hunk["new"] if hunk["new_n"] else hunk["new"] + 1
            log.append("::warning file=%s,line=%d,endLine=%d::no test notices this hunk reverted; if it keeps behaviour, "
                       "say so in the head commit: %s: %s" % (hunk["path"], first, first + max(hunk["new_n"], 1) - 1,
                                                               TRAILER, span if hunk["new_n"] else "%s:%d-%d" % (hunk["path"], first, first)))
    log += ["PROBLEM    %s" % _flat(problem) for problem in found["problems"]]
    log += ["UNREAD     %s" % _flat(line) for line in found.get("unread", ())]
    total = counts(found)
    log.append("%s %s" % (SUMMARY, json.dumps(total, sort_keys=True)))
    summary = ["## untested (advisory)", "",
               "%(hunks)d hunks read: %(killed)d noticed by a test, %(killed_by_file)d only with their file's every hunk, "
               "%(survived)d survived, %(unchecked)d unchecked, "
               "%(flaky)d flaky, %(error)d in error" % total + (", in %(seconds)d s." % total if "seconds" in total else "."),
               ""]
    if rows:
        summary += ["| Outcome | Lines | Notes |", "|---|---|---|"] + rows + [""]
    summary += ["- %s" % _flat(problem) for problem in found["problems"] + list(found.get("unread", ()))]
    return log, "\n".join(summary) + "\n"


def git(root: pathlib.Path, *args: str) -> str:
    """What git prints for `args` in `root`; raises ValueError where it fails or takes too long."""
    try:
        done = subprocess.run(["git", *args], cwd=str(root), capture_output=True, timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ValueError("git %s could not run: %s" % (args[0], err)) from None
    if done.returncode:
        raise ValueError("git %s failed: %s" % (args[0], done.stderr.decode(errors="replace").strip()[:200]))
    return done.stdout.decode(errors="surrogateescape")     # a carriage return stays; a bad byte fails SAFE or SPAN


def export(root: pathlib.Path, head: str, to: pathlib.Path) -> None:
    """Write the tree of `head` to `to`, a directory that exists, as git archive gives it, with no .git."""
    try:
        archive = subprocess.Popen(["git", "archive", "--format=tar", head], cwd=str(root), stdout=subprocess.PIPE)
        untar = subprocess.run(["tar", "-x", "-C", str(to)], stdin=archive.stdout, capture_output=True, timeout=SECONDS)
        archive.stdout.close()
        status = archive.wait(timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ValueError("the head could not be exported: %s" % err) from None
    if status or untar.returncode:
        raise ValueError("the head could not be exported: git archive %s, tar %s" % (status, untar.returncode))


def blob(root: pathlib.Path, head: str, rel: str):
    """The bytes git holds for `rel` at `head`, read with no file of the head written; None where it holds no file.
    A blob git names and cannot give is an error, never a file the change deletes."""
    meta, _, path = git(root, "--literal-pathspecs", "ls-tree", "-z", head, "--", rel).split("\0")[0].partition("\t")
    fields = meta.split()       # <mode> <type> <sha>, of `rel` alone; a folder, a submodule or a link holds no file
    if path != rel or len(fields) != 3 or fields[0] not in ("100644", "100755"):
        return None
    try:
        done = subprocess.run(["git", "cat-file", "blob", fields[2]], cwd=str(root), capture_output=True,
                              timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ValueError("git cat-file could not run: %s" % err) from None
    if done.returncode != 0:
        raise ValueError("git cat-file could not read %s: %d" % (rel, done.returncode))
    return done.stdout


def trailers(root: pathlib.Path, head: str) -> list:
    """Each `Behaviour-preserving` trailer of the commit `head`, as git's own parser reads the message's last block."""
    said = git(root, "log", "-1", "--format=%(trailers:key=" + TRAILER + ",valueonly,unfold)", head)
    return [line.strip() for line in said.split("\n") if line.strip()]


def finish(root: pathlib.Path, head: str, change: dict) -> dict:
    """What `change` holds that no test notices, once each hunk has its outcome, with the head commit's trailers read."""
    # A trailer is held to every hunk of the change, those never run among them, so that one on a docstring is no problem.
    spans, problems = read_trailers(trailers(root, head), change["read"])
    for hunk in change["every"]:
        hunk["covered"] = hunk["outcome"] in ("SURVIVED", "UNCHECKED") and covered(hunk, spans)
        hunk.pop("text", None)
    return {"hunks": change["every"], "problems": problems, "skipped": change["skipped"],
            "trailers": len(spans) + len(problems)}


def changed(root: pathlib.Path, base: str, head: str, data_file_of=None) -> dict:
    """The change from the merge base of `base` and `head` to `head`, read by git and ast alone: {"every": each hunk
    to run, "read": each hunk, "skipped": counts, "texts": {path: (head, base)}}; a file
    `data_file_of` calls data is skipped."""
    since = git(root, "merge-base", base, head).strip()
    every, read, skipped = [], [], {"unsafe_path": 0, "deleted": 0, "same": 0, "data": 0, "data_file": 0,
                                    "unparsed_head": 0, "undecodable": 0}
    texts = {}
    for rel in git(root, "diff", "--name-only", "-z", "--no-renames", since, head, "--", "*.py").split("\0"):
        if not rel or rel.startswith(LEFT_OUT):
            continue
        if not SAFE.fullmatch(rel):
            skipped["unsafe_path"] += 1
            continue
        held = blob(root, head, rel)
        if held is None:
            skipped["deleted"] += 1
            continue
        try:
            head_text = held.decode()    # its line endings as git holds them, as `attempt` reads them
            base_text = (blob(root, since, rel) or b"").decode()     # empty for a file the change adds
        except UnicodeDecodeError:
            skipped["undecodable"] += 1
            continue
        diff = git(root, "diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames", since, head, "--", rel)
        if data_file_of is not None and data_file_of(rel, head_text):
            listed = hunks(diff, rel)
            read += listed
            skipped["data_file"] += len(listed)
            continue
        names = holds_data(rel)
        data = (data_lines(head_text, names), data_lines(base_text, names)) if names else (set(), set())
        texts[rel] = (head_text, base_text)
        try:
            head_shape = shape(head_text)
        except (SyntaxError, ValueError):
            head_shape = None
        for hunk in hunks(diff, rel):
            read.append(hunk)
            if max(hunk[name] for name in KEY[1:]) > LINES_MOST:
                skipped["unsafe_path"] += 1
                continue
            if is_data(hunk, *data):
                skipped["data"] += 1
                continue
            hunk["text"] = "".join(revert(source_lines(head_text), source_lines(base_text), hunk))
            if head_shape is None:
                skipped["unparsed_head"] += 1
                hunk.update(outcome="UNCHECKED", why="the head's file does not parse")
                every.append(hunk)
                continue
            try:
                if shape(hunk["text"]) == head_shape:
                    skipped["same"] += 1
                    continue
            except (SyntaxError, ValueError):
                pass
            every.append(hunk)
    return {"every": every, "read": read, "skipped": skipped, "texts": texts}


def said(entry: dict) -> str:
    """What the verdict prints for an outcome's `why`, from its code alone."""
    code = entry["why"]
    if code == "mutants_ran":
        return WHY[code] % (entry.get("ran", 0), entry.get("mutants", 0))
    if entry["outcome"] == "UNCHECKED" and code in ("unparsable", "unimportable", "crashed"):
        return "%s: %s" % (code.upper(), WHY[code])
    return WHY[code]


def verdict(root: pathlib.Path, base: str, head: str, folder: pathlib.Path, schema: dict = None) -> dict:
    """What the change holds that no test notices, read by git and ast alone, with the outcome of each hunk to run taken
    from the head's tests' artifacts in `folder`: a hunk none of them gives is UNCHECKED, NOT_BACK."""
    with tempfile.TemporaryDirectory() as made:     # the head's files, written by git alone, and none of them run
        export(root, head, pathlib.Path(made))
        change = changed(root, base, head, judge(pathlib.Path(made), []))
    waiting = {tuple(hunk[name] for name in KEY): hunk for hunk in change["every"] if "outcome" not in hunk}
    back, unread, seconds = returned(folder, base, head, set(waiting), schema)
    missing = 0
    for key, hunk in waiting.items():
        entry = back.get(key)
        if entry is None:
            missing += 1
            hunk.update(outcome="UNCHECKED", why=NOT_BACK, not_back=True)
            continue
        hunk.update(outcome=entry["outcome"], why=said(entry), by=entry["by"])
        hunk.update({name: entry[name] for name in ("tried", "mutants") if name in entry})
    found = finish(root, head, change)
    if seconds is not None:     # the head's tests' own time
        found["seconds"] = seconds
    if missing:
        unread.append("the outcomes of %d hunk%s did not come back from the head's tests"
                      % (missing, "" if missing == 1 else "s"))
    found["unread"] = unread
    return found
