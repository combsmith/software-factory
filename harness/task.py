"""The Task one Run is given, built from the Decision that admitted it and nothing else (design section 3.5, issue 194).

`build(record, run, facts, texts, role, findings, config, diff)` finds the Decision in the pass record by the Run id the
Controller minted beside it, and builds `task/1` from it, the item's facts, the texts read for it, the Role's manifest
and the configuration, and, for a pull request, the change itself. A Run started any other way finds no Decision and is refused: nothing that can merely start a
workflow can choose what a Run does. Each text is labelled by its trust class from who wrote it, read from the facts'
actor and the configuration, never from the text. A Task carries texts up to the configuration's characters, and says
what it left out, and how much (L-56); the change has a budget of its own. Nothing here reads a clock, a file or the network.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re

from adapters import advice
from harness import shared

ADMIT = "admit"
# The order texts are kept in when not all fit: a person with the Maintainer's word first, then the Roles', then
# advisory reviewers', then anyone else's, each kind in the order given, newest first as the reads give them (L-56).
RANK = ("maintainer", "role", "advisory", "outside")
TEXT_ID = re.compile(r"[a-z]+:[A-Za-z0-9_-]+")
# A writer's name as task/1 carries it in `source`.
SOURCE = re.compile(r"[A-Za-z0-9-]+(\[bot\])?")
# Where one file's part of a diff begins, as git writes it: the diff is cut only there, never inside a file.
FILE_START = re.compile(r"(?=^diff --git )", re.M)
# A hunk's header, as git writes it: the base's lines it holds, and the head's first line and how many it holds. Each
# number is of nine digits at most, so no header is a number Python will not read; a longer one is no header.
HUNK = re.compile(r"@@ -\d{1,9}(?:,(\d{1,9}))? \+(\d{1,9})(?:,(\d{1,9}))? @@")
# One row of a diff as git ends it, at a newline alone: a form feed, a lone carriage return or a Unicode line separator
# inside a line is the line's own text, never the start of another row. A row is a line's text with its newline, the
# last line's without one, or a bare newline; the two alternatives never match at one place, so nothing backtracks.
ROW = re.compile(r"[^\n]+\n?|\n")
# What leads a line the head's file holds, after its number there (decision 0137).
SEPARATOR = "|"
# The Intent the advisory reads are handed to, and the switch that hands them (decision 0224, "The switch"). The
# committed configuration does not switch it on. `advised` is each Lens's Result and digest, as the run step read them.
REVIEWING = "review-change"
# What a replay hands for a Lens whose read is of another content: any string there is told by this code (issue 2081).
OTHER_CONTENT = "advice_not_the_content"
# The most reads task/1's `advisory` holds, however many Lenses the configuration names.
READS = 8
HAND_OVER = "advisory_hand_over"
# An opening admitted at a commit an earlier opening Run pushed opens from it alone: it may push none (decision 0238).
OPENING = "open-pull-request"
PUSH = "push_commits"
# A fix's Task carries its Decision (2729).
FIX = "fix-findings"


class Refused(ValueError):
    """No Task can be built: the Run has no Decision that admitted it, or what was read does not agree with it."""


def permitted(admit: dict, intent: dict) -> list:
    """The Effects a Run admitted for `admit` may ask: its Intent's, but a push where it opens at a commit, or at a
    branch head not told."""
    kinds = list(intent["permitted_effects"])
    if admit["intent"] == OPENING and ("branch_head" not in admit or admit["branch_head"] is not None):
        return [kind for kind in kinds if kind != PUSH]
    return kinds


def decision_of(record: dict, run: str):
    """The entry of the pass record whose Run id is `run` and whose Decision admitted a Run, or None."""
    found = [e for e in record["pull_requests"] + record["issues"] if e["run"] == run]
    if len(found) != 1 or found[0]["decision"]["outcome"] != ADMIT:
        return None
    return found[0]


def trust(actor, config: dict) -> str:
    """A text's trust class, from who wrote it as the facts name them, never from the text (decision 0038). The
    Maintainer is the one person the configuration names; a Factory App or Lens, or the machine user, is a Role; a
    third-party reviewer the configuration lists is advisory; anyone else, a colleague with write access among them, is
    outside."""
    if not isinstance(actor, dict):
        return "outside"
    kind, name = actor.get("kind"), actor.get("name")
    if kind == "human" and name == config["maintainer"]:
        return "maintainer"
    if (kind == "machine_user" and name == config["approver"]) or (kind in ("app", "lens") and name in config["roles"]):
        return "role"
    if kind == "lens" and name in config["harness"]["advisory"]:
        return "advisory"
    return "outside"


def readable_text(text) -> bool:
    """A text as the reads give one: an id of its kind, who wrote it as the facts name an actor, and its body. No read
    gives a text of kind `diff`: the change is the Task's own text, built from the bytes the Decision admitted. A text
    left out is held to this as one kept is, so a text no Task could carry is refused, not dropped unseen."""
    return (isinstance(text, dict) and set(text) == {"id", "by", "body"} and isinstance(text["id"], str)
            and TEXT_ID.fullmatch(text["id"]) is not None and not text["id"].startswith("diff:")
            and isinstance(text["body"], str) and shared.errors(text["by"], "actor") == []
            and SOURCE.fullmatch(text["by"]["name"]) is not None)


def class_of(text: dict, config: dict) -> str:
    """A text's trust class. An issue's is `outside`, whoever opened it: anyone who can write can edit its body, and GitHub
    gives its opener and not who wrote what it says now, so who wrote it cannot be read (decision 0110)."""
    return "outside" if text["id"].startswith("issue:") else trust(text["by"], config)


def carried(body: str) -> int:
    """How long a text is as the Task carries it to the CLI, escaped as JSON, so that the budget bounds the bytes of
    the one argument the CLI is given and not only its characters."""
    return len(json.dumps(body)) - 2


def numbered(diff: str) -> str:
    """The diff as a Task carries it: each line of a hunk that the head's file holds, a context line or an added one, led
    by its number in that file and SEPARATOR; a removed line, git's note that a file has no last newline, and every line
    outside a hunk as git wrote them (decision 0137). A row ends at a newline alone, as git ends one, so no text of a
    line can start a row of its own. Each side of a hunk is counted on its own: a removed line is one while the base's
    count lasts, an added line while the head's does, and a context line while both do; any other line ends the hunk, so
    a file's next header is never read as a removed line. The model is given the head's numbers, not left to count them
    from the header: on a long diff it counted one off."""
    out, old, new, line = [], 0, 0, 0
    for row in ROW.findall(diff):
        mark = row[:1]
        # Git's note that a file has no last newline is no line of either side, and ends nothing.
        if mark == "\\":
            out.append(row)
            continue
        if mark == "-" and old > 0:
            old -= 1
            out.append(row)
            continue
        context = mark in (" ", "\r", "\n")
        if (mark == "+" and new > 0) or (context and old > 0 and new > 0):
            out.append("%d%s%s" % (line, SEPARATOR, row))
            line, new, old = line + 1, new - 1, old - context
            continue
        header = HUNK.match(row)
        old, new = (int(header.group(1) or 1), int(header.group(3) or 1)) if header else (0, 0)
        line = int(header.group(2)) if header else 0
        out.append(row)
    return "".join(out)


def texts_of(texts: list, config: dict) -> tuple:
    """`(kept, omitted)`: the texts, the Maintainer's first and then each trust class in turn (RANK), each with its
    class, up to the configuration's characters as the Task carries them; and for each kind of text left out, how many
    and how many characters (L-56). A text is kept whole or left out whole, so no text reaches the model cut short."""
    room = config["harness"]["texts"]["characters"]
    kept, omitted = [], {}
    ranked = sorted(((class_of(t, config), i, t) for i, t in enumerate(texts)), key=lambda x: (RANK.index(x[0]), x[1]))
    for klass, _, text in ranked:
        body = text["body"]
        if carried(body) <= room:
            kept.append({"id": text["id"], "trust": klass, "source": text["by"]["name"], "body": body})
            room -= carried(body)
            continue
        kind = text["id"].split(":")[0]
        seen = omitted.setdefault(kind, {"kind": kind, "texts": 0, "characters": 0})
        seen["texts"] += 1
        seen["characters"] += len(body)
    return kept, [omitted[k] for k in sorted(omitted)]


def quoted(found: dict, said: dict) -> str:
    """A reader's Finding as a review is handed it, every line quoted: its severity, category, criterion and place
    first, then its words, each line led by a bar, so no line of its words reads as one of its claims."""
    where = found.get("location") or {}
    place = where.get("path") or "none"
    if where.get("start_line") is not None:
        place += ", line %d" % where["start_line"]
    claims = ["severity: %s" % found["severity"], "category: %s" % said["category"],
              "criterion: %s" % (said["criterion"] or "none"), "place: %s" % place]
    return "\n".join(["> " + claim for claim in claims] + [">"]
                     + ["> |" + (" " + line if line else "") for line in said["body"].splitlines() or [""]])


def advisory_of(advised: dict, names: list, admit: dict, run: str, release: str) -> tuple:
    """`(texts, reads)`: each Finding of each Result `advice.held` takes, quoted as its Lens's text; and what became of
    each Lens's read, in codes. `advised` is `{lens: (bytes, digest)}`, or any string, `OTHER_CONTENT`."""
    texts, reads = [], []
    held_to = {"run": run, "release": release, "content_id": admit["content_id"]}
    for lens in names:
        if isinstance(advised.get(lens), str):
            reads.append({"lens": lens, "status": "unread", "reason": OTHER_CONTENT})
            continue
        data, digest = advised.get(lens, (None, None))
        result, why = advice.held(data, digest, lens, held_to, shared.SCHEMAS)
        if result is None:
            reads.append({"lens": lens, "status": "unread", "reason": why})
            continue
        reads.append({"lens": lens, "status": result["status"], "reason": result["reason"]})
        said = {text["id"]: text for text in result["texts"]}
        texts += [(found, said[found["id"]], lens) for found in result["findings"]]
    # The gravest first, whichever Lens read it, so that what the room leaves out is the least.
    ranked = sorted(texts, key=lambda one: advice.SEVERITIES.index(one[0]["severity"]))
    return [{"id": found["id"], "by": {"kind": "lens", "name": lens, "can_write": False}, "body": quoted(found, words)}
            for found, words, lens in ranked], reads


def diff_of(diff, facts: dict, admit: dict, config: dict) -> tuple:
    """`(text, omitted)`: the change a pull request's Run judges, as the Task's text `diff:<content hex>`, and what of it
    was left out, or `(None, None)` for an issue, which has none; a pull request with no diff has no Task. The diff is the bytes whose sha256 is the content id
    the Decision admitted, as the facts port takes it (decision 0044), so a Run is given only the content it was admitted
    for. It is `outside` text, whoever pushed it: what a review judges is where an injection arrives. It has its own
    budget, counted as the Task carries it, numbered (decision 0137) and escaped; over it, it is cut at a file's
    boundary, never inside a file, and what is cut is said, as kind `diff`, by files and characters (L-56)."""
    if facts["item"]["type"] != "pull_request":
        if diff:
            raise Refused("an issue's Run is given no diff")
        return None, None
    if not isinstance(diff, bytes) or not diff:
        raise Refused("a pull request's Run is given no diff")
    if "sha256:" + hashlib.sha256(diff).hexdigest() != admit["content_id"]:
        raise Refused("the diff is not the content the Decision admitted")
    try:
        body = diff.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused("the diff is not text") from None
    room = config["max_diff_characters"]
    kept, cut, characters = [], 0, 0
    for part in [numbered(p) for p in FILE_START.split(body) if p]:
        if not cut and carried(part) <= room:
            kept.append(part)
            room -= carried(part)
        else:
            cut += 1
            characters += len(part)
    text = {"id": "diff:" + admit["content_id"].split(":", 1)[1], "trust": "outside", "source": facts["last_pusher"],
            "body": "".join(kept)}
    return text, ({"kind": "diff", "texts": cut, "characters": characters} if cut else None)


def build(record: dict, run: str, facts: dict, texts: list, role: dict, findings: list, config: dict,
          diff: bytes = None, advised: dict = None) -> dict:
    """The Task of Run `run`, validated, or Refused. Every input is held to its schema first: what cannot be read is
    no Task, never a crash."""
    if shared.errors(record, "pass"):
        raise Refused("the pass record is no pass/1")
    entry = decision_of(record, run)
    if entry is None:
        raise Refused("no Decision in pass %s admitted Run %s" % (record.get("pass"), run))
    return from_admission(entry["decision"]["admit"], entry["decision"]["item"], run, facts, texts, role, findings, config,
                          diff, advised, entry["decision"])


def from_admission(admit: dict, item: dict, run: str, facts: dict, texts: list, role: dict, findings: list, config: dict,
             diff: bytes = None, advised: dict = None, decided: dict = None) -> dict:
    """The Task of Run `run`, admitted for `admit`'s Role, Intent and content on `item`, validated, or Refused. `build`
    reads the admission, and a fix's `decided`, from the pass record; the eval job gives a held-out case's own, so a
    case's Task is built by this one function, as a live Run's (issue 309)."""
    # The facts are the item's as the Run reads them: the item and the content the Decision admitted, or the Run is
    # about something else, and is superseded before anything is asked.
    kind = "facts" if item["type"] == "pull_request" else "issue-facts"
    if shared.errors(facts, kind):
        raise Refused("the facts are no %s" % kind)
    # Facts read short are no reading of the item: a Task built from them could leave out what a person said.
    if not all(v is True for v in facts["complete"].values()):
        raise Refused("the facts of Run %s were read short" % run)
    if shared.errors(role, "role") or not isinstance(texts, list) or not all(readable_text(t) for t in texts):
        raise Refused("the manifest or the texts cannot be read")
    if not isinstance(findings, list):
        raise Refused("the findings cannot be read")
    if facts["item"] != item or facts["content_id"] != admit["content_id"]:
        raise Refused("the facts are not of the item and content Run %s was admitted for" % run)
    if role["name"] != admit["role"]:
        raise Refused("the manifest is %s's, and Run %s is %s's" % (role["name"], run, admit["role"]))
    intents = [i for i in role["intents"] if i["name"] == admit["intent"]]
    if len(intents) != 1:
        raise Refused("%s's manifest declares no Intent %s" % (role["name"], admit["intent"]))
    intent = intents[0]
    kept, omitted = texts_of(texts, config)
    # The advisory reads go to a review alone, where the hand-over is on, never of a dependency's. They take only the
    # room the item's own texts leave, so a reader's claims never crowd out what a person wrote (decision 0224).
    handed = config["harness"].get(HAND_OVER) is True and admit["intent"] == REVIEWING and isinstance(advised, dict) \
        and facts.get("class") != "dependency"
    if handed:
        names = [lens for lens in config["harness"]["advisory"] if lens in config["harness"].get("readers", {})][:READS]
        more, reads = advisory_of(advised, names, admit, run, config["release"])
        left = config["harness"]["texts"]["characters"] - sum(carried(text["body"]) for text in kept)
        also, unsaid = texts_of(more, dict(config, harness=dict(config["harness"], texts={"characters": left})))
        kept, omitted = kept + also, omitted + unsaid
    # The change is the first text a pull request's Task carries, apart from the others and their budget.
    change, cut = diff_of(diff, facts, admit, config)
    kept = ([change] if change is not None else []) + kept
    omitted = sorted(omitted + ([cut] if cut is not None else []), key=lambda o: o["kind"])
    task = {"schema": "task/1", "run": run, "release": config["release"], "role": admit["role"],
            "intent": admit["intent"], "item": copy.deepcopy(facts["item"]), "content_id": admit["content_id"],
            "findings": list(findings), "texts": kept,
            "limits": copy.deepcopy(config["harness"]["limits"][intent["tier"]]), "tier": intent["tier"],
            "permitted_effects": permitted(admit, intent), "result_schema": "result/1",
            "omitted": omitted}
    if handed:
        task["advisory"] = reads
    if admit["intent"] == FIX and decided is not None:
        task["decision"] = fixed(decided)
    return shared.checked(task, "task", Refused)


def fixed(decided: dict) -> dict:
    """A fix's Decision as its Task carries it, `{reason, evidence}`, and `apply` holds its Result to (issue 2572)."""
    return {"reason": decided["reason"], "evidence": list(decided["evidence"])}
