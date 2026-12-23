"""The half of `tools/untested.py` that reads a change and gives its verdict, without running the head (issue 2278).

It is a library: it runs nothing of the head and has no entry point. `tools/untested.py` imports what it shares from
here, never the reverse, and this imports none of the tools but `walk` and `check_decisions`. Its parts come here
one pull request at a time; these tell which files and lines of mutants are data, what a file imports, and
what a hunk changes.
"""
from __future__ import annotations

import ast
import pathlib
import re

from tools import check_decisions, walk

# The lists in tools/mutants.py that are its data, the mutants themselves; the runner below them is read.
# A file of tools/mutants_of/ holds the mutants of its targets, and its MUTANTS alone is data as well.
DATA = ("tools/mutants.py", ("ISSUE", "MUTANTS"))
DATA_FOLDER = ("tools/mutants_of/", ("MUTANTS",))
HUNK = re.compile(r"^@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@")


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
    """(what the head's common.py binds, None where it is not data; whether a file outside tests/ imports the folder,
    or cannot be read to tell), of `tree`, the head, read once a check."""
    try:
        common = check_decisions.data(check_decisions._bytes(tree / DATA_FOLDER[0] / "common.py"))
    except check_decisions.NotData:
        common = None
    for path in walk.files(tree):
        name = path.relative_to(tree).as_posix()
        if path.suffix != ".py" or name.startswith(("tests/", DATA_FOLDER[0])):
            continue
        if path.is_symlink():       # read through no link, as check_decisions reads one
            return common, True
        try:
            found = imported(walk.parse(path.read_text()), package_of(name))
        except (SyntaxError, ValueError, OSError):
            return common, True
        if any("mutants_of" in named.split(".") for named in found):
            return common, True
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
