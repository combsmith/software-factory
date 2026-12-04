"""The files of this working tree, and of no other nested inside it.

A session's git worktree sits inside the main checkout, a whole copy of the repo with a `.git`
file; a full clone has a `.git` directory. Either is another working tree, and nothing in it is
this repo's. Every check that walks the tree walks it here, and every copy of the repo is made
here, so that all of them skip the same things. A link is listed, never followed, and is never
taken for another working tree, whatever it points at.

Local output, Python's caches and the corpus, is skipped only while git's index does not hold it.
CI checks out the commit afresh, with its index, so there what the index does not hold was written
by the run itself. The index is read as a file, so no git is needed; an export, with no `.git`,
cannot tell local output from committed, and skips it all, as a working tree always did.

A check that reads a Python file of the tree through ast reads it by `parse`, which first bounds how deep the text can
nest, since ast.parse on Python 3.9.6 crashes the process on a text deep enough (issue 1537).
"""
from __future__ import annotations

import ast
import hashlib
import io
import keyword
import os
import pathlib
import re
import shutil
import tokenize

# Local output, skipped unless git's index holds it. A file of either name is a file.
# Python's caches, at any depth:
SKIP = {"__pycache__"}
# and the corpus `make_corpus.py` writes, at the root only. A `.git` at the root is this tree's own
# and always skipped; one below the root marks another working tree, and the whole of that is skipped.
ROOT_ONLY = {"corpus"}
GITLINK = 0o160000      # the mode git's index gives a submodule
# The most operators and keywords one logical line may hold, and the most `elif` a text may: each a token that can nest
# one expression, or one `if`, in another, an opening bracket too, since a chain of calls nests as deep as a chain of +.
# Python 3.9.6's ast.parse has no bound on depth and crashes the process at about 116,000 `**` chained in one line
# (record 1534) or 150,000 `elif`. A statement nests in another only by its indent, which ast.parse bounds at 100. The
# longest line here holds about 2,000 such tokens, the most `elif` in a file about 70. tools/check_decisions.py holds a
# file of mutants to the same number, counted over the whole file.
DEEPEST = 10000
FLAT = (")", "]", "}", ",")
# What may nest within an f-string, which tokenize on Python 3.9 reads as one token though ast.parse parses its inner
# text as code: each character but a word's, a space, a quote, a closing bracket or a comma, and each keyword. That is
# more than its expressions hold, so that the count refuses, never misses: a keyword is counted inside any word, since
# Python 3.9 reads `1if` as a number and a keyword.
INNER = re.compile(r"[^\w\s'\")\]},]|%s" % "|".join(keyword.kwlist))
# The deepest tree `parse` gives, a node below its parent one deeper, two in a list, and the module 1, so that no check's
# own walk of it reaches Python's bound of 1,000 frames: ast.dump and ast.unparse spend a frame or two on each node and
# list, and the checks' own walks up to three on Python 3.9, so 250 levels leave about 250 frames for the callers'. The
# deepest file here is 107. A check that dumps or writes a tree also catches RecursionError (issue 1537).
DEPTH = 250
# The most blanks in a row that Python 3.9's tokenize may read as error tokens, before a part of a name.
BLANKS = 16


class TooDeep(SyntaxError):
    """A text ast.parse is never given, since it could crash the process."""


def parse(text: str, filename: str = "<unknown>", **given) -> ast.Module:
    """`ast.parse(text, filename, **given)`, once `shallow` has found `text` within its bounds, and no deeper than DEPTH.
    Raises SyntaxError, as ast.parse does, for a text past a bound, too deep for ast.parse, or that tokenize cannot
    read: TooDeep for each of the first two."""
    shallow(text, filename)
    try:
        tree = ast.parse(text, filename, **given)
    except (RecursionError, MemoryError):       # how ast.parse on Python 3.12 refuses a text too deep for it
        raise TooDeep("it nests too deep for ast.parse to read", (filename, 1, 1, None)) from None
    todo = [(tree, 1, 1)]           # a node, its depth, and its line or, for a node with none, its parent's
    while todo:
        node, depth, line = todo.pop()
        if depth > DEPTH:
            raise TooDeep("its tree is more than %d deep, deeper than a check's own walk of it may go" % DEPTH,
                          (filename, line, 1, None))
        for _, value in ast.iter_fields(node):     # a list of nodes is a level too, as ast.dump reads it
            for child, deeper in ([(value, 1)] if isinstance(value, ast.AST) else
                                  [(item, 2) for item in value if isinstance(item, ast.AST)] if isinstance(value, list) else []):
                todo.append((child, depth + deeper, getattr(child, "lineno", line)))
    return tree


def shallow(text: str, filename: str = "<unknown>") -> None:
    """Raise TooDeep where a logical line of `text` holds more than DEEPEST operators and keywords, an opening bracket
    counted but no closing one or comma, or `text` holds more than DEEPEST `elif`, each of which nests an `if` in the
    one before; and SyntaxError at the first token that is no Python, or where tokenize cannot finish, which ast.parse
    refuses too. On Python 3.9 tokenize rereads a line once for each quote left open, so it stops at the first. A line
    ends at \\n, \\r\\n or \\r, as ast.parse reads one. Each error names `filename` and the line, as ast.parse's do."""
    count, elifs, blanks = 0, 0, 0
    lines = io.StringIO(text.replace("\r\n", "\n").replace("\r", "\n")).readline
    try:
        for token in tokenize.generate_tokens(lines):
            at = (filename, token.start[0], token.start[1] + 1, None)
            # Python 3.9 gives an error token for a part of a name, and one for each blank before it, rereading the rest
            # of the line for each: so a run of more than BLANKS of them is refused, else it takes time that grows with
            # the square of its length.
            blank = token.type == tokenize.ERRORTOKEN and token.string.isspace()
            blanks = blanks + 1 if blank else 0
            if blanks > BLANKS:
                raise SyntaxError("a run of blanks tokenize cannot read", at)
            if token.type == tokenize.ERRORTOKEN and not ("a" + token.string).isidentifier() and not blank:
                raise SyntaxError("a token that is no Python", at)
            if token.type == tokenize.NEWLINE:
                count = 0
            elif token.type == tokenize.OP and token.string not in FLAT \
                    or token.type == tokenize.NAME and keyword.iskeyword(token.string):
                count += 1
                elifs += token.string == "elif"
            elif token.type == tokenize.STRING and "f" in token.string[:token.string.find(token.string[-1])].lower():
                count += sum(1 for _ in INNER.finditer(token.string))
            if count > DEEPEST:
                raise TooDeep("a line holds more than %d operators and keywords, so ast.parse could crash on it"
                              % DEEPEST, at)
            if elifs > DEEPEST:
                raise TooDeep("it holds more than %d elif, so ast.parse could crash on it" % DEEPEST, at)
    except IndentationError as err:     # which tokenize raises naming itself, not the file
        raise IndentationError(err.msg, (filename, err.lineno, err.offset, err.text)) from None
    except tokenize.TokenError as err:
        raise SyntaxError("tokenize cannot read it to its end: %s" % err.args[0],
                          (filename, err.args[1][0], err.args[1][1] + 1, None)) from None


def elsewhere(path: pathlib.Path) -> bool:
    """Is `path` a directory that holds another working tree? Its `.git` may be a file or a directory."""
    return os.path.isdir(str(path)) and os.path.lexists(os.path.join(str(path), ".git"))


def _varint(data: bytes, at: int) -> tuple:
    """The number git's index writes at `at` in its own varint, and where what follows it starts."""
    byte = data[at]
    value = byte & 0x7F
    while byte & 0x80:
        at += 1
        byte = data[at]
        value = ((value + 1) << 7) | (byte & 0x7F)
    return value, at + 1


def _size(gitdir: pathlib.Path) -> int:
    """How many bytes name an object here: 32 where the repo's config says SHA-256, else SHA-1's 20.

    A worktree's gitdir keeps no config of its own; its `commondir` names the directory that does.
    """
    common = gitdir
    if (gitdir / "commondir").is_file():
        common = gitdir / (gitdir / "commondir").read_text(errors="replace").strip()
    config = common / "config"
    section = ""
    for line in config.read_text(errors="replace").splitlines() if config.is_file() else ():
        line = line.split("#")[0].split(";")[0].strip()
        if line.startswith("["):
            section = (line.strip("[]").split() or [""])[0].lower()
        elif section == "extensions" and "=" in line:
            key, value = (part.strip().strip('"').lower() for part in line.split("=", 1))
            if key == "objectformat":
                if value not in ("sha1", "sha256"):
                    raise ValueError("its objects are named by %s, which this does not read" % value)
                return 32 if value == "sha256" else 20
    return 20


def _read(data: bytes, size: int) -> dict:
    """{path: mode} for every entry of git's index, versions 2 to 4, whose object ids are `size` bytes; or ValueError."""
    if data[:4] != b"DIRC":
        raise ValueError("it is not an index")
    version, count = int.from_bytes(data[4:8], "big"), int.from_bytes(data[8:12], "big")
    if version not in (2, 3, 4):
        raise ValueError("version %d is not one this reads" % version)
    if len(data) < 12 + size:
        raise ValueError("it ends early")
    # It ends in a hash of all before it, by the repo's own hash, or in zeros where index.skipHash is set.
    digest = hashlib.sha256(data[:-size]) if size == 32 else hashlib.sha1(data[:-size], usedforsecurity=False)
    if any(data[-size:]) and digest.digest() != data[-size:]:
        raise ValueError("its checksum does not match")
    end, at, previous, held = len(data) - size, 12, b"", {}
    for _ in range(count):
        mode = int.from_bytes(data[at + 24:at + 28], "big")
        flags = int.from_bytes(data[at + 40 + size:at + 42 + size], "big")
        start, strip = at + 42 + size + (2 if version > 2 and flags & 0x4000 else 0), len(previous)
        if version == 4:        # the path is what remains of the one before, once `strip` bytes are cut
            strip, start = _varint(data, start)
            if strip > len(previous):
                raise ValueError("a path is cut by more than it holds")
        stop = data.find(b"\0", start, end)
        if stop < 0:
            raise ValueError("it ends early")
        previous = previous[:len(previous) - strip] + data[start:stop]
        held[previous.decode("utf-8", "surrogateescape")] = mode
        at = stop + 1 if version == 4 else at + (stop - at + 8) // 8 * 8      # padded with NULs to 8
    while at < end:                 # extensions: a four-letter name, a length, and that much
        if data[at:at + 4] == b"link":
            raise ValueError("it is split; `git update-index --no-split-index` joins it")
        at += 8 + int.from_bytes(data[at + 4:at + 8], "big")
    if at != end:
        raise ValueError("it ends early")
    return held


def index(root: pathlib.Path) -> dict | None:
    """{path: mode} for every path git's index holds, read from the file; None where there is no `.git`.

    Empty while nothing has been added. ValueError where it cannot be read whole, for the caller to
    fail closed on.
    """
    gitdir = root / ".git"
    if not os.path.lexists(str(gitdir)):
        return None
    try:
        if gitdir.is_file():            # a worktree's: it names the directory its index is in
            line = gitdir.read_text(errors="replace").strip()
            if not line.startswith("gitdir:"):
                raise ValueError(".git is a file that names no gitdir")
            gitdir = root / line[len("gitdir:"):].strip()
        if not gitdir.is_dir():
            raise ValueError("the gitdir .git names is not there")
        if not os.path.lexists(str(gitdir / "index")):
            return {}
        return _read((gitdir / "index").read_bytes(), _size(gitdir))
    except OSError as err:
        raise ValueError("it cannot be opened: %s" % (err.strerror or err)) from None
    except IndexError:
        raise ValueError("it ends early") from None


def _local(root: pathlib.Path):
    """Whether a path, by its name from `root` and whether it is a directory, is local output to skip."""
    def output(rel: str, folder: bool) -> bool:
        # In any case: a file system may fold it, and Python then opens __PYCACHE__/ for __pycache__/.
        dirs = [d.casefold() for d in (rel.split("/") if folder else rel.split("/")[:-1])]
        return bool(SKIP.intersection(dirs)) or (bool(dirs) and dirs[0] in ROOT_ONLY)
    try:
        held = index(root)
    except ValueError:
        return lambda rel, folder: False    # it cannot be told what is committed, so nothing is skipped
    if held is None:
        return output
    kept = {p.casefold() for path in held for p in [path] + [d.as_posix() for d in pathlib.PurePosixPath(path).parents]}
    return lambda rel, folder: output(rel, folder) and rel.casefold() not in kept


def _skip(root: pathlib.Path):
    """What to leave out of each folder below `root`, in the form `shutil.copytree` takes."""
    local = _local(root)

    def skipped(folder: str, names: list) -> set:
        here = os.path.relpath(folder, str(root)).replace(os.sep, "/")
        out = set()
        for name in names:
            path = os.path.join(folder, name)
            directory = os.path.isdir(path) and not os.path.islink(path)
            if here == "." and name == ".git":
                out.add(name)       # this tree's own, file or directory
            elif (directory and elsewhere(pathlib.Path(path))) or \
                    local(name if here == "." else here + "/" + name, directory):
                out.add(name)
        return out
    return skipped


def _entries(root: pathlib.Path, under: str) -> list:
    """Every path below `root / under` that is not a directory, and every link, but none skipped."""
    skipped, out = _skip(root), []
    for folder, dirs, names in os.walk(str(root / under)):
        gone = skipped(folder, dirs + names)
        linked = {d for d in dirs if os.path.islink(os.path.join(folder, d))}
        dirs[:] = sorted(d for d in dirs if d not in gone and d not in linked)
        out += [pathlib.Path(folder, n) for n in sorted(linked) + names if n not in gone]
    return sorted(out)


def folders(root: pathlib.Path) -> list:
    """The directories at the top of `root`, sorted, but none skipped and no link."""
    names = os.listdir(str(root))
    gone = _skip(root)(str(root), names)
    return sorted(root / n for n in names if n not in gone and (root / n).is_dir() and not (root / n).is_symlink())


def directories(root: pathlib.Path) -> list:
    """Every directory below `root`, at any depth and empty or not, sorted, but none skipped and no link."""
    skipped, out = _skip(root), []
    for folder, dirs, names in os.walk(str(root)):
        gone = skipped(folder, dirs + names)
        dirs[:] = sorted(d for d in dirs if d not in gone and not os.path.islink(os.path.join(folder, d)))
        out += [pathlib.Path(folder, d) for d in dirs]
    return sorted(out)


def files(root: pathlib.Path, under: str = "") -> list:
    """Every file below `root / under`, sorted, but none skipped and no link that points at nothing."""
    return [p for p in _entries(root, under) if p.is_file()]


def links(root: pathlib.Path) -> list:
    """Every link below `root`, sorted, whether it points at a file, a directory or nothing."""
    return [p for p in _entries(root, "") if p.is_symlink()]


def copy(root: pathlib.Path, to: pathlib.Path) -> None:
    """Copy this working tree to `to`, which must not exist, leaving out what `files` leaves out."""
    shutil.copytree(str(root), str(to), ignore=_skip(root), symlinks=True)
