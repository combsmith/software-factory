"""The comments and docstrings of a Python file, held to caps of words; a file over them only shrinks.

A block is a run of comment lines on their own, a function's or a class's docstring, or a module's docstring. Each
has a cap of words, counted as `tools/check_context.py` counts a record's (record 1166). A file's excess is the words
its blocks hold over their caps, summed. It may not grow past the same path's excess at the merge base, read as
`tools/check_decisions.py` reads it; a path the base does not hold starts at none. With no `.git` the tree is an
export, and nothing is compared. The files of mutants are data, and left out.
"""
from __future__ import annotations

import ast
import hashlib
import io
import pathlib
import tokenize

from tools import walk
from tools.check_context import _words
from tools.check_decisions import AREA, NOT_DATA, ROOT, Unreadable, _git, base

COMMENT_WORDS = 40
DOCSTRING_WORDS = 40       # a function's or a class's
MODULE_WORDS = 150
UNREAD = (UnicodeDecodeError, SyntaxError, ValueError, LookupError, tokenize.TokenError)


def excess(text: str) -> int:
    """The words `text`'s blocks hold over their caps. Raises SyntaxError for a text that is not Python."""
    text = text[1:] if text.startswith("\ufeff") else text
    tree = walk.parse(text)
    over = [_words(ast.get_docstring(tree, clean=False) or "") - MODULE_WORDS]
    over += [_words(ast.get_docstring(node, clean=False) or "") - DOCSTRING_WORDS for node in ast.walk(tree)
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    blocks, last = [], 0
    # A lone carriage return ends a line for ast but not for tokenize, which would read the rest as one line.
    flat = text.replace("\r\n", "\n").replace("\r", "\n")
    for token in tokenize.generate_tokens(io.StringIO(flat).readline):
        if token.type == tokenize.COMMENT and not token.line[:token.start[1]].strip() \
                and not (token.start[0] == 1 and token.string.startswith("#!")):
            if token.start[0] != last + 1 or not blocks:
                blocks.append(0)
            blocks[-1] += _words(token.string[1:])
            last = token.start[0]
    return sum(max(0, n) for n in over + [n - COMMENT_WORDS for n in blocks])


def _data(rel: str) -> bool:
    """Whether `rel` is a file of mutants that tools/check_decisions.py holds to be data."""
    folder, _, name = rel.rpartition("/")
    return rel == "tools/mutants.py" or folder == "tools/mutants_of" and bool(AREA.fullmatch(name)) \
        and name not in NOT_DATA


def _blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _then(root: pathlib.Path, blob) -> int:
    """The excess of a file at the base, by its blob; none where the base has no such file or it is not Python."""
    if blob is None:
        return 0
    try:
        return excess(_git(root, "cat-file", "blob", blob))
    except UNREAD:
        return 0


def _grown(root: pathlib.Path, at: str) -> list:
    ids = {}
    for line in _git(root, "ls-tree", "-r", "-z", at).split("\0"):
        if "\t" in line:
            head, rel = line.split("\t", 1)
            mode, _, blob = head.split()
            if mode in ("100644", "100755"):        # a file, never a link, whose target is no Python
                ids[rel] = blob
    problems = []
    for path in walk.files(root):
        rel = path.relative_to(root).as_posix()
        if path.suffix != ".py" or path.is_symlink() or _data(rel):
            continue
        try:
            data = path.read_bytes()
            if ids.get(rel) == _blob(data):
                continue        # the base's own file, with the base's excess
            now = excess(data.decode(tokenize.detect_encoding(io.BytesIO(data).readline)[0]))
        except UNREAD + (OSError,):
            problems.append("%s cannot be read as Python, so its comments and docstrings cannot be counted" % rel)
            continue
        then = _then(root, ids.get(rel)) if now else 0
        if now > then:
            problems.append("%s: its comments and docstrings are %d words over their caps, and at the merge base %d; "
                            "trim a block in it" % (rel, now, then))
    return problems


def run(root: pathlib.Path = ROOT) -> list:
    try:
        at = base(root)
        return _grown(root, at) if at else []
    except Unreadable as err:
        return ["the comments and docstrings cannot be compared with the merge base (%s); fetch main's whole history "
                "and run again" % err]
