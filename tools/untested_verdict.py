"""The half of `tools/untested.py` that reads a change and gives its verdict, without running the head (issue 2278).

It is a library: it runs nothing of the head and has no entry point. `tools/untested.py` imports what it shares from
here, never the reverse, and this imports none of the tools but `walk`, `check_decisions` and `jsonschema_lite`. Its
parts come here one pull request at a time; these tell which files of mutants are data, and what a file imports.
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
