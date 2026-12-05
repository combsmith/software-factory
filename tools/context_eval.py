"""The context's test (issue 8): what one run of a fresh agent is recorded as, with no text of the model's in it.

`tools/context_eval.sh` runs the agent on an export of one commit, judges what it left, and calls this module to write
the run's record, a `context-eval/1` run, from the CLI's transcript, the export before and after, the verdicts and the
run's facts. Nothing here runs a model, and nothing here reads the held-out answer: the runner copies it in, runs it,
and takes it out before this module is called.

    python3 -m tools.context_eval record TRANSCRIPT PRISTINE WORK VERDICTS META OUT
    python3 -m tools.context_eval judge PRISTINE WORK JUDGE
    python3 -m tools.context_eval mutants PRISTINE JUDGE

`record` writes OUT, the run's record, and exits 0; 2 when a file cannot be read, and then writes nothing. Every path
is followed to where it really is and must lie under the system's scratch directory, where the runner keeps its own:
the transcript is the model's own words and is never inside the repo, nor is the record written there. TRANSCRIPT is
the CLI's output, as `--output-format stream-json` or `json` gives it; only the names of the tools it used, the paths
they were given (a file the export as made does not hold by its folder alone), of each command its program, its flags
and the paths and modules the export holds, and the result's counts are taken from it, never a text block, a
tool's result, a prompt or an answer. PRISTINE and WORK are the export as made and as the agent left it; what differs
between them is counted, by file, in lines. VERDICTS is JSON with `held_out_test`, `verify` and `mutant`, which the
runner judged. META is JSON with `commit`, `ran_at`, `cli_version`, `cap_turns`, `task_sha256`, the sha256 of the task
sentence, and `code`, the reason code it names. The record names neither the code nor anything the agent named: whether it
added a test, a mutant and the code is all it holds of them, so the task's rule is named nowhere the record may be copied
(the Maintainer's choice, issue 8). `judge` makes JUDGE, a new directory, the tree the judge runs in: the export as
made with only the agent's own files under kernel/ and tests/ and `tools/mutants.py` with only the entries it added or
changed (issue 511), and prints, as JSON, what else it changed, by where, to be recorded as put back. `mutants` prints, as JSON, the names and targets of
the mutants JUDGE's `tools/mutants.py` holds that PRISTINE's does not, for the runner to break.
"""
from __future__ import annotations

import ast
import difflib
import json
import os
import pathlib
import re
import sys
import tempfile

from tools import walk
from tools.check_trials import shaped
from tools.jsonschema_lite import validate

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schemas" / "context-eval.schema.json").read_text())
RUN_SCHEMA = SCHEMA["properties"]["runs"]["items"]
# What is taken from a tool's input: a path, by these names, and a command's first words, by this one.
PATH_INPUTS = ("file_path", "path", "notebook_path")
COMMAND_INPUT = "command"
PATH = re.compile(r"^\.?[A-Za-z0-9_][A-Za-z0-9_./-]{0,199}$")
WORD = re.compile(r"^[a-z0-9_./=-]+$")
# After a command's program, a word is kept only as a flag, or as a path or module the export as made holds: any other
# word may be one the agent chose, the task's code or a name of its test among them, and ends the record of it.
FLAG = re.compile(r"^--?[a-z]+(-[a-z]+)*$")
# And these, the words of the commands the root AGENTS.md names and of git's reads, which no agent chooses.
KNOWN = ("unittest", "verify", "diff", "status", "log", "show")
# Where a file the export as made does not hold is recorded: the deepest folder it does hold, and at the top this.
TOP = "./"
# The file's own helpers an entry of the mutants' list may call: they build a mutant's texts, and the judge runs the
# export's definitions of them, never the agent's.
HELPERS = ("moved_after", "moved_before")
# A path a command or a glob names that may lie outside the export: absolute, the home, or the parent. The agent's
# shell is not sandboxed, so each is counted as a read outside, unless an absolute one resolves inside the export: a
# guard that narrows what a run could have read, not a proof (issue 511).
OUTSIDE = re.compile(r"""(?:^|(?<=[\s'"=(:,;|&<>`]))(~|\$\{?HOME\b\}?|/[^\s'"),;|&<>`]*|\.\.(?=$|[/\s'"),;|&<>`]))""")
FIRST_WORDS = 4
UNREADABLE = "unreadable"
TOKEN_LENGTH = 24      # a word longer than this, of letters and digits, is read as a token and never recorded
# A mutant's entry in tools/mutants.py: its name, then the file it targets.
MUTANT = re.compile(r'^\s*\(\s*"([^"\n]+)",\s*(?:"([^"\n]+)"|([A-Z_]+))\s*,', re.M)


def _messages(text: str) -> list:
    """The transcript's messages, as dictionaries: one JSON value that is a list or an object, or one object a line."""
    try:
        said = json.loads(text)
    except ValueError:
        said = None
    if isinstance(said, list):
        return [m for m in said if isinstance(m, dict)]
    if isinstance(said, dict):
        return [said]
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


def _relative(given: str, work: pathlib.Path):
    """A path the agent named, relative to the export when it is inside it, every `..` and link resolved; None when
    it is not a path, or outside the export."""
    if not isinstance(given, str) or not given.strip():
        return None
    try:
        base = os.path.realpath(str(work))
        resolved = os.path.realpath(given if os.path.isabs(given) else os.path.join(base, given))
    except (ValueError, OSError):
        return None
    if not resolved.startswith(base + os.sep):
        return None
    rel = os.path.relpath(resolved, base)
    return rel if PATH.match(rel) else None


def _held(word: str, pristine: pathlib.Path) -> bool:
    """Whether the export as made holds `word` as a path, a file or a folder, or as a dotted module of a file or folder,
    so that it is the repo's own name and never one the agent chose."""
    for rel in (word.rstrip("/"), word.replace(".", "/") + ".py", word.replace(".", "/")):
        parts = rel.split("/")
        if rel and not rel.startswith("/") and ".." not in parts and "" not in parts \
                and os.path.lexists(os.path.join(str(pristine), rel)):
            return True
    return False


def _first_words(command, pristine: pathlib.Path) -> str:
    """A command's first words, each held to WORD and to no credential's shape: its program, then each flag and each
    path or module the export as made holds. A word that is none of them ends the record of it, so the task's code or
    a name the agent chose never reaches it; a command with no such word is unreadable."""
    if not isinstance(command, str):
        return UNREADABLE
    words = []
    for word in command.strip().split()[:FIRST_WORDS]:
        if not WORD.match(word) or _token(word):
            break
        if words and not FLAG.match(word) and word not in KNOWN and not _held(word, pristine):
            break
        if not words and "/" in word and not _held(word, pristine):
            break
        words.append(word)
    return " ".join(words) if words else UNREADABLE


def _where(rel: str, pristine: pathlib.Path) -> str:
    """A path as the record holds it: as it is where the export as made holds it, else by the deepest folder of it
    that the export holds, so a file the agent named is never recorded by its name (issue 8)."""
    if _held(rel, pristine):
        return rel
    parts = rel.split("/")[:-1]
    while parts and not _held("/".join(parts), pristine):
        parts.pop()
    return "/".join(parts) + "/" if parts else TOP


def _token(word: str) -> bool:
    """Whether a word is shaped like a credential, by the trials' rules or by its length with letters and digits."""
    return shaped(word) or (len(word) > TOKEN_LENGTH and re.search(r"[0-9]", word) is not None
                            and re.search(r"[a-z]", word) is not None)


def _outside_named(text, work: pathlib.Path) -> int:
    """How many paths a command or a glob names that may lie outside the export (OUTSIDE): /dev/null, where output is
    thrown away, and an absolute path inside the export are not."""
    if not isinstance(text, str):
        return 0
    count = 0
    for found in OUTSIDE.finditer(text):
        word = found.group(1)
        if word == "/dev/null" or word.startswith("/") and _relative(word.split("*")[0] or "/", work) is not None:
            continue
        count += 1
    return count


def reads_and_commands(text: str, work: pathlib.Path, pristine: pathlib.Path) -> tuple:
    """(the paths the agent read, in order, each once, a file the export as made does not hold by its folder alone; the
    first words of each command it ran, in order; the result's counts; how many paths it named outside the export),
    from the transcript. Only a tool_use block's name and the named inputs are read; a text block, a tool's result and
    the result's text are never."""
    read, ran, counts, seen, outside = [], [], {}, set(), 0
    for message in _messages(text):
        if message.get("type") == "result":
            usage = message.get("usage") if isinstance(message.get("usage"), dict) else {}
            counts = {"turns": message.get("num_turns"), "duration_ms": message.get("duration_ms"),
                      "usd": message.get("total_cost_usd"), "input_tokens": usage.get("input_tokens"),
                      "output_tokens": usage.get("output_tokens")}
            continue
        inner = message.get("message") if isinstance(message.get("message"), dict) else message
        content = inner.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            given = block.get("input") if isinstance(block.get("input"), dict) else {}
            if COMMAND_INPUT in given:
                ran.append(_first_words(given[COMMAND_INPUT], pristine))
                outside += _outside_named(given[COMMAND_INPUT], work)
            if block.get("name") == "Glob":
                outside += _outside_named(given.get("pattern"), work)
            for key in PATH_INPUTS:
                if key in given:
                    path = _relative(given[key], work)
                    path = path if path is None else _where(path, pristine)
                    if path is None:
                        outside += 1
                    elif path not in seen:
                        seen.add(path)
                        read.append(path)
    return read, ran, counts, outside


LINK = "\0link"     # what a link is held as: it is never followed, so what it points at is never read


def _linked(path: pathlib.Path) -> bool:
    """Whether `path` is a link: a symbolic one, or a hard link, a file another name also holds."""
    return path.is_symlink() or (path.is_file() and path.stat().st_nlink != 1)


def _through_link(folder: pathlib.Path, path: pathlib.Path) -> bool:
    """Whether `path` is reached from `folder` through a linked folder, or by a step out of it (..), or not from it at
    all: nothing on such a way is the export's."""
    try:
        parts = path.relative_to(folder).parts
    except ValueError:
        return True
    if not parts or ".." in parts:
        return True
    return any(folder.joinpath(*parts[:depth]).is_symlink() for depth in range(1, len(parts)))


def _own(folder: pathlib.Path, path: pathlib.Path) -> bool:
    """Whether `path` is a file of the export's own: inside `folder`, no link, and reached through no linked folder. A
    link the agent left may point anywhere, a folder inside the export among them, and what it points at is not the
    export's."""
    if _through_link(folder, path):
        return False
    return path.is_file() and not _linked(path)


def _read(folder: pathlib.Path, path: pathlib.Path) -> str:
    """The text of a file of the export's own, opened without following a link and held to one name when open, so
    nothing swapped in after `_own` looked is read; "" for anything else."""
    if not _own(folder, path):
        return ""
    try:
        fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return ""
    with os.fdopen(fd, "rb") as handle:
        if os.fstat(handle.fileno()).st_nlink != 1:
            return ""
        return handle.read().decode("utf-8")


def _files(folder: pathlib.Path) -> dict:
    """Every file under `folder` by its relative path, with its text, as the one walk lists an export; a file that is
    not text is held by its bytes' size, and a link by LINK, never by what it points at."""
    out = {}
    for path in walk.files(folder):
        rel = path.relative_to(folder).as_posix()
        if _through_link(folder, path) or _linked(path):
            out[rel] = LINK
            continue
        if not _own(folder, path):
            continue
        try:
            out[rel] = _read(folder, path)
        except (UnicodeDecodeError, OSError):
            out[rel] = "\0%d" % path.stat().st_size
    return out


def changes(pristine: pathlib.Path, work: pathlib.Path) -> list:
    """Each file that differs between the export as made and as the agent left it, with the lines added and removed."""
    before, after = _files(pristine), _files(work)
    out = []
    for rel in sorted(set(before) | set(after)):
        if before.get(rel) == after.get(rel) or not PATH.match(rel):
            continue
        old = before.get(rel, "").splitlines()
        new = after.get(rel, "").splitlines()
        added = removed = 0
        for line in difflib.unified_diff(old, new, lineterm="", n=0):
            if line.startswith("+") and not line.startswith("+++"):
                added += 1
            elif line.startswith("-") and not line.startswith("---"):
                removed += 1
        out.append({"path": rel, "added": added, "removed": removed})
    return out


def _mutant_entries(folder: pathlib.Path) -> list:
    """Each mutant tools/mutants.py under `folder` holds, as (name, target), a target named by a constant of that file
    read through it."""
    path = folder / "tools" / "mutants.py"
    text = _read(folder, path)
    named = dict(re.findall(r'^([A-Z_]+) = "([^"\n]+)"$', text, re.M))
    return [(m.group(1), m.group(2) or named.get(m.group(3), m.group(3))) for m in MUTANT.finditer(text)]


def new_mutants(pristine: pathlib.Path, work: pathlib.Path) -> list:
    """The mutants WORK's tools/mutants.py holds that PRISTINE's does not, as (name, target)."""
    before = set(_mutant_entries(pristine))
    return [entry for entry in _mutant_entries(work) if entry not in before]


def mutants_kept(pristine: pathlib.Path, work: pathlib.Path) -> bool:
    """Whether every mutant the export held as made is still in it: an agent that drops one has broken the check."""
    return set(_mutant_entries(pristine)) <= set(_mutant_entries(work))


def _lists_of(text: str):
    """The module and each list its one `MUTANTS` assignment is made of, in order: `MUTANTS = [...]`, or
    `MUTANTS = ISSUE + [...]` as this repo's file has it, a name read through to the list it is assigned at the top
    level. None when the text is no module or holds no one such assignment."""
    try:
        module = walk.parse(text)
    except (SyntaxError, ValueError):
        return None
    named = {}
    for node in module.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            named.setdefault(node.targets[0].id, []).append(node.value)
    if len(named.get("MUTANTS", ())) != 1:
        return None
    lists, seen = [], set()

    def gather(value):
        if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
            gather(value.left)
            gather(value.right)
        elif isinstance(value, ast.List):
            lists.append(value)
        elif isinstance(value, ast.Name) and value.id not in seen and len(named.get(value.id, ())) == 1:
            seen.add(value.id)
            gather(named[value.id][0])
    gather(named["MUTANTS"][0])
    return (module, lists) if lists else None


def _data(node, bound: set) -> bool:
    """Whether a list entry, or a part of one, is data: a constant, a name the export's file binds at its top level
    (`bound`), a tuple or list of data, data joined by `+`, a star of data, or a call of the file's own HELPERS or of a
    string's `replace` with data alone. Nothing else, so no entry runs code of the agent's when the runner reads its
    list, and none names what the export's file does not define."""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.Name):
        return node.id in bound
    if isinstance(node, (ast.Tuple, ast.List)):
        return all(_data(e, bound) for e in node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _data(node.left, bound) and _data(node.right, bound)
    if isinstance(node, ast.Starred):
        return _data(node.value, bound)
    if isinstance(node, ast.Call) and not node.keywords:
        called = node.func
        own = isinstance(called, ast.Name) and called.id in HELPERS and called.id in bound
        replace = isinstance(called, ast.Attribute) and called.attr == "replace" and _data(called.value, bound)
        return (own or replace) and all(_data(arg, bound) for arg in node.args)
    return False


def _bound(module) -> set:
    """The names a module binds at its top level: what it assigns and the functions it defines."""
    names = set()
    for node in module.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                names.update(n.id for n in ast.walk(target) if isinstance(n, ast.Name))      # `A, B = ...` too
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
    return names


def _targets_inside(entry) -> bool:
    """Whether an entry's target, its second part where that is written out, is a path inside the tree: never absolute,
    never through `..`, so the runner never breaks a file outside the tree it judges."""
    if isinstance(entry, ast.Tuple) and len(entry.elts) > 1 and isinstance(entry.elts[1], ast.Constant):
        target = entry.elts[1].value
        return isinstance(target, str) and PATH.match(target) is not None and ".." not in target.split("/")
    return True


def _name(entry):
    """A list entry's mutant name, its first string, or None for an entry that is no tuple named so."""
    if isinstance(entry, ast.Tuple) and entry.elts and isinstance(entry.elts[0], ast.Constant) \
            and isinstance(entry.elts[0].value, str):
        return entry.elts[0].value
    return None


def _offset(lines: list, line: int, column: int) -> int:
    """A node's position as an offset into the file's bytes, from its line and its column in bytes."""
    return sum(len(text) for text in lines[:line - 1]) + column


def judged_mutants(pristine: pathlib.Path, work: pathlib.Path) -> tuple:
    """(the text of tools/mutants.py the judge runs, whether anything else the agent changed in it was put back): the
    export's file as made, so its runner is the export's own, with each entry the agent added to one of the lists
    MUTANTS is made of, in that list, and each it changed in place of the one of its name, each held to data alone
    (issue 511). An entry that is not data, an entry the agent took out, which stays, or any change outside the lists,
    is put back."""
    path = "tools/mutants.py"
    before = _read(pristine, pristine / path)
    after = _read(work, work / path) if _own(work, work / path) and not _linked(work / path) else ""
    try:
        return _merged(before, after)
    except RecursionError:      # a tree too deep for ast.dump: the export's file stands, and the change is recorded
        return before, after != before


def _merged(before: str, after: str) -> tuple:
    """`judged_mutants` of the export's text of tools/mutants.py and the agent's."""
    made, left = _lists_of(before), _lists_of(after)
    if made is None or left is None or len(made[1]) != len(left[1]):
        return before, after != before
    (made_module, made_lists), (left_module, left_lists) = made, left
    raw, edits, other, bound = before.encode("utf-8"), [], False, _bound(made_module)
    lines = raw.splitlines(keepends=True)
    for made_list, left_list in zip(made_lists, left_lists):
        kept = {ast.dump(e) for e in made_list.elts}
        found = {ast.dump(e) for e in left_list.elts}
        of_name = {_name(e): e for e in made_list.elts if _name(e) is not None}
        replaced, added = set(), []
        for entry in left_list.elts:
            dumped = ast.dump(entry)
            if dumped in kept:
                continue
            if not (_data(entry, bound) and _targets_inside(entry)):
                other = True
                continue
            text = ast.get_source_segment(after, entry)
            same = of_name.get(_name(entry))
            if same is not None and ast.dump(same) not in found and id(same) not in replaced:
                replaced.add(id(same))
                edits.append((_offset(lines, same.lineno, same.col_offset),
                              _offset(lines, same.end_lineno, same.end_col_offset), text))
            else:
                added.append(text)
        if any(ast.dump(e) not in found and id(e) not in replaced for e in made_list.elts):
            other = True        # an entry the agent took out: the export's stays, and the file is recorded
        if added:
            close = _offset(lines, made_list.end_lineno, made_list.end_col_offset) - 1
            head = raw[:close].rstrip()
            edits.append((len(head), close, "\n" + "".join("    %s,\n" % entry for entry in added)))
            # The last entry as made gains a comma right after it where it has none, before any comment on its line.
            if made_list.elts:
                last = made_list.elts[-1]
                end = _offset(lines, last.end_lineno, last.end_col_offset)
                if not raw[end:close].lstrip(b" \t\n").startswith(b","):
                    edits.append((end, end, ","))
    # Outside its lists, the file must be the export's: compared with each list emptied, so where an entry stands is
    # never a change.
    for made_list, left_list in zip(made_lists, left_lists):
        made_list.elts, left_list.elts = [], []
    other = other or ast.dump(made_module) != ast.dump(left_module)
    for start, stop, text in sorted(edits, reverse=True):
        raw = raw[:start] + text.encode("utf-8") + raw[stop:]
    return raw.decode("utf-8"), other


def judged_tree(pristine: pathlib.Path, work: pathlib.Path, judge: pathlib.Path) -> list:
    """Make JUDGE the export as made with only what the agent may change: its own files under kernel/ and tests/, each
    read without following a link, and tools/mutants.py as `judged_mutants` writes it. Every other change it made, a
    file under kernel/ or tests/ that is a link or not text among them, is left out, so that no file of the agent's
    shadows a module the judge runs (issue 511), and is returned, by where, to be recorded as put back."""
    walk.copy(pristine, judge)
    before, after = _files(pristine), _files(work)
    put_back = set()
    for rel in sorted(set(before) | set(after)):
        if before.get(rel) == after.get(rel) or rel == "tools/mutants.py":
            continue
        mine = rel.startswith(("kernel/", "tests/")) and PATH.match(rel)
        if mine and rel not in after:
            (judge / rel).unlink()
        elif mine and not after[rel].startswith("\0"):      # a link is held as LINK, which opens so too
            (judge / rel).parent.mkdir(parents=True, exist_ok=True)
            (judge / rel).write_text(after[rel], encoding="utf-8")
        else:
            put_back.add(_where(rel, pristine))
    text, other = judged_mutants(pristine, work)
    (judge / "tools" / "mutants.py").write_text(text, encoding="utf-8")
    if other:
        put_back.add("tools/mutants.py")
    return sorted(put_back)


def new_tests(pristine: pathlib.Path, work: pathlib.Path) -> list:
    """The tests WORK's tests/ hold that PRISTINE's do not, as tests/<file>.py::<name>."""
    def names(folder):
        out = set()
        for path in (walk.files(folder, "tests") if (folder / "tests").is_dir() else []):
            rel = path.relative_to(folder).as_posix()
            if not (path.name.startswith("test_") and path.suffix == ".py") or not _own(folder, path):
                continue
            for m in re.finditer(r"^\s*def (test_[a-z0-9_]+)\(", _read(folder, path), re.M):
                out.add("%s::%s" % (rel, m.group(1)))
        return out
    return sorted(names(work) - names(pristine))


def record(transcript: str, pristine: pathlib.Path, work: pathlib.Path, verdicts: dict, meta: dict):
    """One run's record, valid against context-eval/1's run, or None when what it was given does not make one."""
    if not isinstance(verdicts, dict) or not isinstance(meta, dict):
        return None
    read, ran, counts, outside = reads_and_commands(transcript, work, pristine)
    # A file the export as made does not hold is counted under its folder, never by the name the agent gave it.
    raw = changes(pristine, work)
    changed, at = [], {}
    for change in raw:
        where = _where(change["path"], pristine)
        if where in at:
            at[where]["added"] += change["added"]
            at[where]["removed"] += change["removed"]
        else:
            at[where] = dict(change, path=where)
            changed.append(at[where])
    mutants = new_mutants(pristine, work)
    tests = new_tests(pristine, work)
    code = meta.get("code")
    # The reason code counts as added only on a line the agent added to the Kernel, as a whole word.
    added_lines = []
    for change in raw:
        rel = change["path"]
        if rel.startswith("kernel/") and _own(work, work / rel):
            old = _read(pristine, pristine / rel).splitlines()
            added_lines += [line for line in difflib.unified_diff(old, _read(work, work / rel).splitlines(), lineterm="", n=0)
                            if line.startswith("+") and not line.startswith("+++")]
    reason = isinstance(code, str) and re.fullmatch(r"[a-z_]+", code) is not None \
        and any(re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(code), line) for line in added_lines)
    judged = {k: verdicts.get(k) for k in ("held_out_test", "verify", "mutant")}
    if judged["mutant"] == "killed" and not mutants_kept(pristine, work):
        judged["mutant"] = "survived"       # a mutant dropped from the list is one that cannot have been killed
    restored = meta.get("restored") if isinstance(meta.get("restored"), list) else []
    run = {
        "commit": meta.get("commit"), "ran_at": meta.get("ran_at"), "cli_version": meta.get("cli_version"),
        "cap_turns": meta.get("cap_turns"), "task_sha256": meta.get("task_sha256"),
        "read": read, "outside_reads": outside, "ran": ran, "unread_commands": ran.count(UNREADABLE),
        "changed": changed, "restored": restored,
        "added": {"test": bool(tests), "mutant": bool(mutants), "reason": reason},
        "cost": {k: counts.get(k) for k in ("turns", "duration_ms", "usd", "input_tokens", "output_tokens")},
        "verdicts": judged,
    }
    # A run that named a path outside its export, or ran a command that could not be read, may have read the held-out
    # answer on the same machine, and does not pass (issue 511).
    run["passed"] = (run["verdicts"]["held_out_test"] == "pass" and run["verdicts"]["verify"] == "pass"
                     and run["verdicts"]["mutant"] == "killed" and outside == 0 and UNREADABLE not in ran)
    return run if not validate(run, RUN_SCHEMA) else None


def main(argv: list, base: pathlib.Path = None) -> int:
    mode = argv[0] if argv else ""
    if not ((mode == "mutants" and len(argv) == 3) or (mode == "judge" and len(argv) == 4)
            or (mode == "record" and len(argv) == 7)):
        print("usage: python3 -m tools.context_eval record TRANSCRIPT PRISTINE WORK VERDICTS META OUT\n"
              "       python3 -m tools.context_eval mutants PRISTINE JUDGE\n"
              "       python3 -m tools.context_eval judge PRISTINE WORK JUDGE", file=sys.stderr)
        return 2
    # Every path is followed to where it really is, and one outside the scratch directory, where the runner keeps the
    # export, the transcript and the record, is refused before it is opened; the refusal names no path.
    inside = os.path.realpath(str(tempfile.gettempdir() if base is None else base))
    real = [os.path.realpath(p) for p in argv[1:]]
    if not all(path.startswith(inside + os.sep) for path in real):
        print("context_eval: every path stays in the scratch directory, outside the repo", file=sys.stderr)
        return 2
    if mode in ("mutants", "judge"):
        pristine, work = pathlib.Path(real[0]), pathlib.Path(real[1])
        if not (pristine.is_dir() and work.is_dir()):
            print("context_eval: PRISTINE and WORK must be directories", file=sys.stderr)
            return 2
        if mode == "judge":
            # The tree the judge runs in, made fresh beside the agent's, never written through anything it left.
            judge = pathlib.Path(real[2])
            if os.path.lexists(argv[3]) or not judge.parent.is_dir():
                print("context_eval: JUDGE must be a new directory", file=sys.stderr)
                return 2
            try:
                print(json.dumps({"restored": judged_tree(pristine, work, judge)}))
            except OSError:
                print("context_eval: the judge's tree could not be made", file=sys.stderr)
                return 2
            return 0
        found = new_mutants(pristine, work)
        print(json.dumps({"names": [n for n, _ in found], "targets": sorted({t for _, t in found})}))
        return 0
    transcript, pristine, work, verdicts, meta, out = real
    try:
        with open(transcript, encoding="utf-8") as first, open(verdicts, encoding="utf-8") as second, \
                open(meta, encoding="utf-8") as third:
            text, judged, facts = first.read(), json.load(second), json.load(third)
    except (OSError, ValueError):
        print("context_eval: a file cannot be read", file=sys.stderr)
        return 2
    run = record(text, pathlib.Path(pristine), pathlib.Path(work), judged, facts)
    if run is None:
        print("context_eval: what was given does not make a run's record", file=sys.stderr)
        return 2
    with open(out, "w", encoding="utf-8") as record_file:
        record_file.write(json.dumps(run, indent=2) + "\n")
    print("recorded: %s" % ("passed" if run["passed"] else "failed"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
