"""The context an author builds from is part of the product, and is checked like the rest.

Every rule written for an author names the check that holds it: a file under one of the places
checks live, or a test in one. A rule whose check cannot exist yet says what it is `waiting on`;
once that part of the repo exists, this check fails until the rule names a real one. A rule that
is decided and not built names a test marked `@pending`, and says `not held yet`. A path in
backticks is a path in this repo, and must exist.
"""
from __future__ import annotations

import pathlib
import re

from tools import walk

ROOT = pathlib.Path(__file__).resolve().parent.parent
ROOT_LINES = 60     # the root AGENTS.md is read in full on every task
LOCAL_LINES = 40    # a directory's AGENTS.md carries that directory's rules only
WIDTH = 260         # and a line is not a way round the limit
ROOT_WORDS = 800    # nor are wide lines a way round it: words, counted as a record's budget counts them (issue 1553)
LOCAL_WORDS = 400
# A file over its cap when the cap came in may shrink but never grow past the words it held then. It leaves this list
# once it is within the cap, so that it cannot grow back. harness/ and harness/eval/ shrink only in a hand PR.
SHRINKING = {"adapters/AGENTS.md": 691, "controller/AGENTS.md": 716, "evals/AGENTS.md": 810, "guards/AGENTS.md": 862,
             "harness/AGENTS.md": 759, "harness/eval/AGENTS.md": 816, "release/AGENTS.md": 679, "tools/AGENTS.md": 669,
             "trials/AGENTS.md": 717}
PAGE_LINES = 120    # a standard is one page
# The workflows page shows the required check's workflow word for word, its first yaml block, as
# tools/check_workflows.py holds it, however long that grows. The page's own words are held to one page.
COPIED = re.compile(r"```yaml\n.*?```", re.S)
STANDARDS = ("code", "tests", "workflows", "shims", "security-boundaries")
# The design, brought in as it was written. It cites the proof of concept as evidence, by that
# repo's paths and numbers, so it is read and not held to the rules below. Nothing else is exempt.
RECORD = (("docs", "prd"), ("docs", "architecture"), ("docs", "research"))
# The parts not built yet. A rule may wait only on one of these, so that no wait can be forgotten.
PLANNED = ("adapters", "harness", "controller", "roles", "release", "evals", ".github")
# Where a check can live. A document or a file of settings is not a check.
CHECKS = ("tools", "tests", "examples", "schemas", "sim")
# Files other tools load as rules. There is one set of rules, so there are none of these but the
# root CLAUDE.md, which holds one line that imports AGENTS.md.
OTHER_RULES = {"CLAUDE.md", "GEMINI.md", "copilot-instructions.md", ".cursorrules", ".windsurfrules"}
# A procedure done rarely and exactly is a skill: `.claude/skills/<name>/SKILL.md`, loaded when a task
# calls for it. Loading on demand alone was measured as unreliable, so the root file points to each.
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)

TOKEN = re.compile(r"`([^`\n]+)`")
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
PATHLIKE = re.compile(r"^[\w.-]+(/[\w.-]+)*/?$")
SUFFIXES = (".py", ".json", ".md", ".yml", ".yaml")
EXTENSION = re.compile(r"\.[a-z0-9]{1,5}$")
PENDING = "not held yet"
# From this record on, a record's title after "# NNNN. " is at most RECORD_TITLE characters, and its file is named by it:
# the title lowercased, every character but an ASCII letter, a digit, a space or a dash dropped, the spaces at either
# end left out, then each run of spaces turned to one dash (decision 0245). A title with no letter or digit names nothing.
# The records before keep their names, since a record is never edited.
FIRST_SHORT = 245
RECORD_TITLE = 72
# A record is numbered by the pull request that adds it, which tools/commits_are_the_maintainers.py holds, so numbers
# leave gaps; the number is the file's, at least four digits, and no two records share one (decision 1121).
RECORD_NUMBER = re.compile(r"^([0-9]{4,})-")
# From this record on, a record is a short why-log that points to the code, held to a budget (decision 1166). A word is
# a run between spaces with a letter or a digit in it, so a table's pipes are none; the Status counts none in backticks.
# From it on, a record may also give an issue or a pull request by its number alone, never as a bare #N.
BUDGET_FROM = 1166
STATUS_WORDS = 40
REASONS_WORDS = 300     # the Decision and the Why together
REPLACING_WORDS = 450   # the same, for a record whose Status replaces others or was replaced
CELL_WORDS = 40         # a cell of a Decision table
DECISION_ROWS = 8       # the rows of the Decision's tables together
BEHAVIOUR_WORDS = 30    # a Boundary row's first cell
# The one form tools/check_decisions.py lets a Status replace records in, which gives the larger budget.
REPLACING = re.compile(r"\AStatus: accepted\. Replaces `")
# From this record on, a record's Status names who ruled: the Maintainer or the Solution Architect, never the Factory
# Builder alone, since a record is for a ruling (decision 1604). It is read in the Status's first paragraph, the one
# tools/check_decisions.py reads, and words in backticks name no one.
RULED_FROM = 1604
RULER = re.compile(r"\b[Tt]he (?:Maintainer|Solution Architect)\b")
# A record replaced later says only by what, in the form tools/check_decisions.py holds; its ruler is the new one's.
REPLACED_BY = re.compile(r"\AStatus: replaced by `")
ROW_MUTANT = re.compile(r'mutant: "[^"\n]+"')
WAITING = re.compile(r"waiting on `([^`\n]+)`", re.I)
MODULE = re.compile(r"python3 -m ([\w.]*\w)")
BARE_NUMBER = re.compile(r"(?<![&`])(?<!\]\()#\d+\b")
DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
NUMBERED = re.compile(r"\b(?:[Ii]ssue|[Pp]ull request|PR)(?: number)? #?\d+\b")
# A title: an opening quote, eight characters or more, and a closing one. Only the first opening quote after a
# closing one or a line's start is tried, since a later one inside the same run is shorter and fails if it does;
# trying every one took time in the square of the length of a line of opening quotes left unclosed (issue 369).
# S8786 reads it as super-linear. It is not:
# tests/test_tools.py::test_a_line_of_unclosed_quotes_is_read_in_time_and_a_title_is_found_as_before
# holds its CPU linear on the shape it feared.
TITLE = re.compile(r"(?:\"|(?:^|(?<=[”\n]))[^\"“”\n]*“)[^\"”\n]{8,}[\"”]")  # NOSONAR


def _text(path: pathlib.Path) -> str:
    return path.read_text(errors="replace")


def _kept(root: pathlib.Path, pattern: str) -> list:
    return [p for p in walk.files(root) if p.match(pattern)]


def _markdown(root: pathlib.Path) -> list:
    """The files an author is told to read: every AGENTS.md, every skill, and everything under docs/ but the record."""
    found = [p for p in _kept(root, "*.md") if p.relative_to(root).parts[:2] not in RECORD]
    return [p for p in found if p.name == "AGENTS.md" or p.relative_to(root).parts[0] == "docs"] + _skill_files(root)


def _skill_files(root: pathlib.Path) -> list:
    folder = root / ".claude" / "skills"
    return sorted(folder.glob("*/SKILL.md")) if folder.is_dir() else []


def _named(text: str, root: pathlib.Path, here: pathlib.Path) -> list:
    """(token, exists, path in the repo) for each backticked token or link that claims to be a path here."""
    top = {p.name for p in root.iterdir()}
    out = []
    for token in TOKEN.findall(text) + [m for m in LINK.findall(text) if "://" not in m and not m.startswith("mailto:")]:
        name, _, test = token.partition("::")
        name = re.sub(r":\d+$", "", name)
        if not PATHLIKE.match(name):
            continue
        first = name.split("/")[0]
        if not (first in top or name.endswith(SUFFIXES) or ("/" in name and EXTENSION.search(name))
                or (name.endswith("/") and first not in PLANNED)):
            continue
        target = root / name if (root / name).exists() else here / name
        ok = target.exists()
        if ok and test:
            parts = test.split(".")
            source = _text(target) if target.is_file() else ""
            ok = re.search(r"(?m)^\s*(async\s+)?def %s\(" % re.escape(parts[-1]), source) is not None and \
                all(re.search(r"(?m)^class %s\b" % re.escape(c), source) for c in parts[:-1])
        rel = target.resolve().relative_to(root.resolve()) if ok else pathlib.PurePath(name)
        out.append((token, ok, rel))
    return out


# A directory that is built in parts lists, in its own AGENTS.md, the files not built yet, in one line of plain words.
PLANNED_FILES = re.compile(r"^Not built yet[^:\n]*:([^\n]*)$", re.M)
# A word of the plan, read with one class of characters so that no input can make it backtrack.
FILE_WORD = re.compile(r"[\w./-]+")


def _planned_files(root: pathlib.Path, top: str) -> set:
    path = root / top / "AGENTS.md"
    found = PLANNED_FILES.search(_text(path)) if path.is_file() else None
    words = (word.strip(".") for word in FILE_WORD.findall(found.group(1))) if found else ()
    return {word for word in words if "." in word}


def _arrived(root: pathlib.Path, path: str) -> bool:
    """Has the part a rule is waiting on been built? The first directory of the path decides, unless that directory's
    own AGENTS.md lists the file the wait names as not built yet: then the file decides. So one story can build a part
    of a directory while every rule another story holds still names the file it waits on, and a wait on any other file
    there has arrived, as a forgotten wait would."""
    if path.rstrip("/").endswith("CODEOWNERS"):
        return any((root / where / "CODEOWNERS").exists() for where in (".", "docs", ".github"))
    if path.startswith(".github/"):
        return (root / path).exists()
    top, _, rest = path.rstrip("/").partition("/")
    if rest and (root / top).is_dir() and rest in _planned_files(root, top):
        return (root / path).exists()
    return (root / top).exists()


def _held(cell: str, where: str, root: pathlib.Path, here: pathlib.Path) -> list:
    """A rule's check is a check that exists, or a part it is waiting on that does not exist yet."""
    problems = []
    waits = WAITING.findall(cell)
    for path in waits:
        if path.split("/")[0] not in PLANNED:
            problems.append("%s: waits on %s, which is not a planned part of this repo" % (where, path))
        elif _arrived(root, path):
            problems.append("%s: %s exists now; name the check that holds this rule" % (where, path))
    named = _named(WAITING.sub("", cell), root, here)
    found = [(token, rel) for token, ok, rel in named if ok and rel.parts[:1] and rel.parts[0] in CHECKS]
    checks = [token for token, _ in found]
    if not waits and not checks:
        problems.append("%s: names no check; a check is a file or a test under %s" % (where, ", ".join(CHECKS)))
    # A test file holds every rule its tests hold and none in particular: a test is named as one (issue 590).
    for token, rel in found:
        test = token.partition("::")[2]
        if rel.parts[0] != "tests":
            continue
        if not test:
            problems.append("%s: names %s, a file of tests; name the test that holds it, as path::name" % (where, token))
        elif not test.split(".")[-1].startswith("test"):
            problems.append("%s: names %s, which is not a test; name the test that holds it" % (where, token))
    # A test marked @pending is expected to fail: it holds nothing yet, and the rule must say so.
    unheld = [token for token in checks if _is_pending(token, root, here)]
    if unheld and PENDING not in cell:
        problems.append("%s: %s is expected to fail; say '%s'" % (where, unheld[0], PENDING))
    if PENDING in cell and not unheld:
        problems.append("%s: says '%s' and names no test marked @pending" % (where, PENDING))
    return problems


def _is_pending(token: str, root: pathlib.Path, here: pathlib.Path) -> bool:
    name, _, test = token.partition("::")
    target = root / name if (root / name).exists() else here / name
    if not test or not target.is_file():
        return False
    # A test named in its class is read in that class alone: another class's test of its name says nothing of it.
    *classes, method = test.split(".")
    source = _text(target)
    for cls in classes:
        found = re.search(r"(?m)^( *)class %s\b.*$" % re.escape(cls), source)
        if found is None:
            return False
        rest = source[found.end():]
        end = re.search(r"(?m)^ {0,%d}\S" % len(found.group(1)), rest)
        source = rest[:end.start()] if end else rest
    return re.search(r"@pending\s+def %s\(" % re.escape(method), source) is not None


def _plain(text: str) -> list:
    """The lines of `text` that are not inside a code fence."""
    out, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
            continue
        out.append("" if fenced else line)
    return out


def _sections(text: str, mark: str) -> list:
    """(heading, body) for each section that opens with `mark`, up to the next heading of that depth or less."""
    out, head, body = [], None, []
    depth, fenced = len(mark.strip()), False
    for line in text.splitlines():
        hashes = len(line) - len(line.lstrip("#"))
        if line.startswith("```"):
            fenced = not fenced
        if fenced:
            hashes = 0      # a comment inside an example is not a heading
        if hashes and line.startswith(mark):
            if head is not None:
                out.append((head, "\n".join(body)))
            head, body = line[len(mark):].strip(), []
        elif head is not None and 0 < hashes <= depth and line[hashes:hashes + 1] == " ":
            out.append((head, "\n".join(body)))
            head, body = None, []
        elif head is not None:
            body.append(line)
    if head is not None:
        out.append((head, "\n".join(body)))
    return out


def _cells(line: str) -> list:
    """The cells of one table row. A pipe inside backticks, or after a backslash, is not a divider."""
    cells, cell, ticked, i = [], "", False, 0
    row = line.strip()
    row = row[1:] if row.startswith("|") else row
    while i < len(row):
        if row[i] == "\\" and row[i + 1:i + 2] == "|":
            cell, i = cell + "|", i + 2
            continue
        ticked = ticked != (row[i] == "`")
        if row[i] == "|" and not ticked:
            cells.append(cell.strip())
            cell = ""
        else:
            cell += row[i]
        i += 1
    return cells + ([cell.strip()] if cell.strip() else [])


def _tables(text: str) -> list:
    """Every table outside a code fence, as rows of cells, header first."""
    tables, table = [], []
    for line in _plain(text) + [""]:
        if line.lstrip().startswith("|"):
            table.append(_cells(line))
        elif table:
            tables.append(table)
            table = []
    return tables


def _rows(body: str) -> list:
    """The rows of the first table in `body`, without its header."""
    tables = _tables(body)
    return tables[0][2:] if tables else []


def _references(path: pathlib.Path, text: str, root: pathlib.Path) -> list:
    rel = path.relative_to(root)
    top = {p.name for p in root.iterdir()}
    problems = []
    record = RECORD_NUMBER.match(path.name) if rel.parent.as_posix() == "docs/decisions" else None
    # A replaced record's words are fixed, so a file they name may go; what it may still change is read (issue 1935).
    read = _editable(text) if record and REPLACED_BY.match(_status(text)[1]) else text
    for token, ok, _ in _named(WAITING.sub("", read), root, path.parent):
        if not ok:
            problems.append("%s: names %s, which is not in this repo" % (rel, token))
    for module in MODULE.findall(read):
        if module.split(".")[0] in top and not (root / (module.replace(".", "/") + ".py")).exists():
            problems.append("%s: runs %s, which is not in this repo" % (rel, module))
    if BARE_NUMBER.search(text):
        problems.append("%s: a bare issue or pull-request number; give its title" % rel)
    titled = record is None or int(record.group(1)) < BUDGET_FROM
    for block in re.split(r"\n\s*\n", text):
        for part in (block.splitlines() if block.lstrip().startswith("|") else [block]):
            if titled and NUMBERED.search(part) and not TITLE.search(part):
                problems.append("%s: an issue or pull request is numbered without its title" % rel)
    return problems


def _agents_files(root: pathlib.Path) -> list:
    problems = []
    if not (root / "AGENTS.md").exists():
        return ["AGENTS.md is missing"]
    for path in _kept(root, "AGENTS.md"):
        rel, text = path.relative_to(root), _text(path)
        limit = ROOT_LINES if path.parent == root else LOCAL_LINES
        lines = text.splitlines()
        if len(lines) > limit:
            problems.append("%s is %d lines; the limit is %d. Move detail to a directory or to docs/"
                            % (rel, len(lines), limit))
        if any(len(line) > WIDTH for line in lines):
            problems.append("%s has a line over %d characters; the limit on lines is a limit on words" % (rel, WIDTH))
        cap, listed = ROOT_WORDS if path.parent == root else LOCAL_WORDS, rel.as_posix()
        words, ceiling = _words(text), SHRINKING.get(listed, cap)
        if words > ceiling:
            problems.append("%s is %d words; the limit is %d. Move detail to code, a check or docs/"
                            % (rel, words, ceiling))
        elif listed in SHRINKING and words <= cap:
            problems.append("%s is %d words, within its cap of %d: take it off SHRINKING" % (rel, words, cap))
        if DATE.search(text):
            problems.append("%s holds a date; what is read on every task does not change with the day" % rel)
        held = 0
        for table in _tables(text):
            header = [c.lower() for c in table[0]]
            if header[-1:] != ["held by"]:
                if "rule" in header or "check" in header or "enforced by" in header:
                    problems.append("%s: a table of rules must end in a column headed 'Held by'" % rel)
                continue
            held += 1
            for cells in table[2:]:
                problems += _held(cells[-1], "%s, rule '%s'" % (rel, cells[0][:50]), root, path.parent)
        if not held:
            problems.append("%s: no table of rules and the checks that hold them" % rel)
    entry = root / "CLAUDE.md"
    if not entry.exists() or _text(entry).strip() != "@AGENTS.md":
        problems.append("CLAUDE.md must hold the one line @AGENTS.md, so that there is one set of rules")
    for name in sorted(OTHER_RULES):
        for path in _kept(root, name):
            if path != entry:
                problems.append("%s is a second set of rules; there is one, in AGENTS.md" % path.relative_to(root))
    for folder in (p for p in walk.folders(root) if not p.name.startswith(".")):
        if not (folder / "AGENTS.md").exists():
            problems.append("%s/ has no AGENTS.md" % folder.name)
    return problems


def _frontmatter(text: str) -> dict:
    """The top-level fields of the YAML frontmatter, quotes taken off; a folded or literal value is joined."""
    fields, key = {}, None
    for line in text.splitlines():
        if line[:1] in (" ", "\t") and key:
            fields[key] = (fields[key] + " " + line.strip()).strip()
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        fields[key] = "" if value in (">", "|", ">-", "|-", ">+", "|+") else value.strip("\"'")
    return fields


def _skills(root: pathlib.Path) -> list:
    """Each skill opens with the name and description its loader reads, and the root AGENTS.md points to it."""
    problems = []
    agents = root / "AGENTS.md"
    pointed = {rel.as_posix() for _, ok, rel in _named(_text(agents), root, root) if ok} if agents.exists() else set()
    for path in _skill_files(root):
        rel = path.relative_to(root).as_posix()
        if rel not in pointed:
            problems.append("%s: the root AGENTS.md does not point to it, and a skill loaded on demand alone is often "
                            "not loaded" % rel)
        front = FRONTMATTER.match(_text(path))
        if not front:
            problems.append("%s: opens with no frontmatter holding its name and description" % rel)
            continue
        fields = _frontmatter(front.group(1))
        if fields.get("name") != path.parent.name:
            problems.append("%s: is named %s; a skill is named for its directory" % (rel, fields.get("name") or "nothing"))
        if not fields.get("description"):
            problems.append("%s: no description; it is how a task finds the skill" % rel)
    return problems


def _decisions(root: pathlib.Path) -> list:
    problems = []
    records = sorted((root / "docs" / "decisions").glob("*.md"))
    if not records:
        return ["docs/decisions/ holds no record"]
    seen = {}
    for path in records:
        text = _text(path)
        named = RECORD_NUMBER.match(path.name)
        number = int(named.group(1)) if named else None
        if named is None:
            problems.append("docs/decisions/%s: a record's file opens with its number, four digits or more, and a dash"
                            % path.name)
        elif number in seen:
            problems.append("docs/decisions/%s: shares its number with %s; no two records do" % (path.name, seen[number]))
        seen.setdefault(number, path.name)
        if named is None or not text.startswith("# %s. " % named.group(1)):
            problems.append("docs/decisions/%s: the title must open with its number" % path.name)
        if named and number >= FIRST_SHORT and text.startswith("# %s. " % named.group(1)):
            problems += _short(path.name, number, text)
        parts = dict(_sections(text, "## "))
        for need in ("Decision", "Why", "Boundaries"):
            if not parts.get(need, "").strip():
                problems.append("docs/decisions/%s: no section %s" % (path.name, need))
        for extra in sorted(set(parts) - {"Decision", "Why", "Boundaries"}):
            problems.append("docs/decisions/%s: a section '%s'; a record has Decision, Why and Boundaries"
                            % (path.name, extra))
        if named and number >= BUDGET_FROM:
            problems += _budget("docs/decisions/" + path.name, text, _sections(text, "## "), number >= RULED_FROM)
        rows = _rows(parts.get("Boundaries", ""))
        if not rows:
            problems.append("docs/decisions/%s: names no boundary a check can assert" % path.name)
        for i, cells in enumerate(rows, 1):
            problems += _held(cells[-1], "docs/decisions/%s, boundary %d" % (path.name, i), root, path.parent)
    return problems


def _words(text: str) -> int:
    """The words in `text`: each run between spaces with a letter or a digit in it."""
    return sum(1 for word in text.split() if any(c.isalpha() or c.isdigit() for c in word))


def _status(text: str) -> tuple:
    """A record's Status and its first paragraph. The Status is all that comes before the first section, its lines
    joined; it replaces, or was replaced, only as its first paragraph says, which is the Status tools/check_decisions.py
    reads (issue 1780). Sections are told as `_sections` and tools/check_decisions.py tell them: a fenced line opens
    none."""
    lines, fenced, cut = text.splitlines(), False, None
    for at, line in enumerate(lines):
        fenced = fenced != line.startswith("```")
        if not fenced and line.startswith("## "):
            cut = at
            break
    lines = lines[1:cut]
    status = " ".join(" ".join(lines).split())
    start = next((i for i, line in enumerate(lines) if line.strip()), len(lines))
    end = next((i for i in range(start, len(lines)) if not lines[i].strip()), len(lines))
    first = " ".join(" ".join(lines[start:end]).split())
    return status, first


def _editable(text: str) -> str:
    """What a replaced record may still change: the paragraph its Status opens, and each Boundary row's Check cell. Both
    are read no narrower than `parse` in tools/check_decisions.py tells them, which lets them change: the paragraph to
    its first blank line though a heading comes sooner, and every table line under the Boundaries heading, fenced or
    not."""
    lines = [line.rstrip() for line in text.splitlines()]
    start = next((i for i in range(1, len(lines)) if lines[i]), len(lines))
    end = next((i for i in range(start, len(lines)) if not lines[i]), len(lines))
    under = lines[lines.index("## Boundaries"):] if "## Boundaries" in lines else []
    table = [line for line in under if line.lstrip().startswith("|")]
    return "\n".join(lines[start:end] + [cell for line in table for cell in _cells(line)[-1:]])


def _budget(where: str, text: str, sections: list, ruled: bool) -> list:
    """Why a record from BUDGET_FROM on is over its budget of words, rows or mutants, or, if `ruled`, names no ruler:
    nothing where it is neither. A section given twice is counted whole, and a heading of one # after the title, which
    would end a section unread, is refused (issue 1174)."""
    status, first = _status(text)
    parts = {name: "\n\n".join(body for heading, body in sections if heading == name)
             for name in ("Decision", "Why", "Boundaries")}
    problems = ["%s: a heading '%s' after the title; a record's one heading of one # is its title" % (where, line)
                for line in _plain(text)[1:] if line.startswith("# ")]
    said = _words(TOKEN.sub("", status[len("Status:"):] if status.startswith("Status:") else status))
    if said > STATUS_WORDS:
        problems.append("%s: the Status is %d words, and the most is %d, not counting words in backticks"
                        % (where, said, STATUS_WORDS))
    if ruled and not REPLACED_BY.match(first) and not RULER.search(TOKEN.sub(" ", first)):
        problems.append("%s: the Status names neither the Maintainer nor the Solution Architect, and from record %d on "
                        "it names who ruled" % (where, RULED_FROM))
    most = REPLACING_WORDS if REPLACING.match(first) or REPLACED_BY.match(first) else REASONS_WORDS
    reasons = _words(parts["Decision"]) + _words(parts["Why"])
    if reasons > most:
        problems.append("%s: the Decision and the Why are %d words, and the most is %d" % (where, reasons, most))
    rows = [cells for table in _tables(parts["Decision"]) for cells in table[2:]]
    if len(rows) > DECISION_ROWS:
        problems.append("%s: the Decision has %d rows, and the most is %d" % (where, len(rows), DECISION_ROWS))
    heads = [table[0] for table in _tables(parts["Decision"])]
    for i, cells in enumerate(rows, 1):
        if any(_words(cell) > CELL_WORDS for cell in cells):
            problems.append("%s: Decision row %d has a cell over %d words" % (where, i, CELL_WORDS))
    if any(_words(cell) > CELL_WORDS for cells in heads for cell in cells):
        problems.append("%s: a Decision table's header has a cell over %d words" % (where, CELL_WORDS))
    for i, cells in enumerate(_rows(parts["Boundaries"]), 1):
        if _words(cells[0]) > BEHAVIOUR_WORDS:
            problems.append("%s, boundary %d: the behaviour is over %d words" % (where, i, BEHAVIOUR_WORDS))
        if len(ROW_MUTANT.findall(cells[-1])) > 1:
            problems.append("%s, boundary %d: the Check names more than one mutant; name one" % (where, i))
    return problems


def _slug(title: str) -> str:
    """A record's file name for `title`: lowercased, spaces to dashes, all but an ASCII letter, a digit or a dash dropped."""
    return re.sub(r" +", "-", re.sub(r"[^a-z0-9 -]", "", title.lower()).strip())


def _short(name: str, number: int, text: str) -> list:
    """Why a record from FIRST_SHORT on has a long title, or a file not named by its title: nothing where it has neither.
    Its digits are its file's, as written, so a number padded with zeros is held too."""
    digits = name.split("-", 1)[0]
    title = text.split("\n", 1)[0][len("# %s. " % digits):].rstrip()
    problems = [] if re.search(r"[a-z0-9]", _slug(title)) else ["docs/decisions/%s: the title names nothing" % name]
    if len(title) > RECORD_TITLE:
        problems.append("docs/decisions/%s: the title is %d characters, and from record %04d on the most is %d"
                        % (name, len(title), FIRST_SHORT, RECORD_TITLE))
    if name != "%s-%s.md" % (digits, _slug(title)):
        problems.append("docs/decisions/%s: from record %04d on the file is named by its title, %s-%s.md"
                        % (name, FIRST_SHORT, digits, _slug(title)))
    return problems


def _lessons(root: pathlib.Path) -> list:
    path = root / "docs" / "lessons.md"
    if not path.exists():
        return ["docs/lessons.md is missing"]
    text = _text(path)
    problems, seen = [], set()
    for line in _plain(text):
        if re.match(r"#+\s+L-\d+", line) and not line.startswith("### "):
            problems.append("docs/lessons.md: '%s' must be a third-level heading to be read as a lesson" % line[:40])
    lessons = [(h, b) for h, b in _sections(text, "### ") if re.match(r"L-\d+\b", h)]
    if not lessons:
        problems.append("docs/lessons.md holds no lesson")
    for head, body in lessons:
        tag = head.split()[0].rstrip(".")
        if tag in seen:
            problems.append("docs/lessons.md: %s is used twice" % tag)
        seen.add(tag)
        fields = {}
        for line in body.splitlines():
            for name in ("Failure", "Rule", "Check"):
                if line.startswith("**%s.**" % name):
                    fields[name] = line
        for name in ("Failure", "Rule", "Check"):
            if name not in fields:
                problems.append("docs/lessons.md: %s has no %s" % (tag, name))
        if "Check" in fields:
            problems += _held(fields["Check"], "docs/lessons.md, %s" % tag, root, path.parent)
    return problems


def _standards(root: pathlib.Path) -> list:
    problems = []
    folder = root / "docs" / "standards"
    for name in STANDARDS:
        path = folder / (name + ".md")
        if not path.exists():
            problems.append("docs/standards/%s.md is missing" % name)
            continue
        text = _text(path)
        copied = COPIED.search(text) if name == "workflows" else None
        if len(text.splitlines()) - (len(copied.group(0).splitlines()) if copied else 0) > PAGE_LINES:
            problems.append("docs/standards/%s.md is over one page (%d lines)" % (name, PAGE_LINES))
        sections = _sections(text, "## ")
        if not sections:
            problems.append("docs/standards/%s.md states no rule" % name)
        for head, body in sections:
            where = "docs/standards/%s.md, '%s'" % (name, head)
            held = [ln for ln in body.splitlines() if ln.startswith("Held by:")]
            if not held:
                problems.append("%s: no 'Held by:' line" % where)
                continue
            cited = [ln for ln in body.splitlines() if ln.startswith("Org standard:")]
            if not cited or not (cited[0].startswith("Org standard: none") or '"' in cited[0] or "/" in cited[0]):
                problems.append("%s: no 'Org standard:' line naming a file and a heading, or saying none" % where)
            if "```" not in body.split("Held by:")[0]:
                problems.append("%s: the example comes before the prose, and there is none" % where)
            problems += _held(held[0], where, root, folder)
    # The review standard is the rubric, as data, and a standard is one of the four pages.
    for path in sorted(folder.glob("*")) if folder.exists() else []:
        if "review" in path.name:
            problems.append("docs/standards/%s: the review standard is config/rubric-pr-review.json" % path.name)
        elif path.stem not in STANDARDS or path.suffix != ".md":
            problems.append("docs/standards/%s: the standards are %s; a new one is added to this check first"
                            % (path.name, ", ".join(STANDARDS)))
    return problems


def run(root: pathlib.Path = ROOT) -> list:
    problems = []
    for path in _markdown(root):
        problems += _references(path, _text(path), root)
    return problems + _agents_files(root) + _skills(root) + _decisions(root) + _lessons(root) + _standards(root)
