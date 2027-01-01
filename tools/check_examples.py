"""Every golden example validates; every counter-example is rejected."""
from __future__ import annotations

import json
import pathlib
import re

from kernel import decide, derive, issue
from kernel import terms
from kernel.coverage import covered
from tools import walk
from tools.jsonschema_lite import ANNOTATIONS, FILE, KEYWORDS, SchemaError, _pair, _resolve, validate

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Data files that are the real thing, not illustrations, and their schema.
LIVE = {"lifecycle/pull_request.json": "lifecycle", "lifecycle/issue.json": "lifecycle", "roles/pr-review.json": "role",
        "roles/qa-lead.json": "role",
        "roles/pr-review/checklist.json": "checklist",
        "config/authority.json": "authority",
        "config/defaults.json": "config", "config/rubric-pr-review.json": "rubric", "config/apps.json": "apps",
        "config/hooks.json": "hooks", "config/feed.json": "feed", "config/controller.json": "controller", "config/harness.json": "harness",
        "config/rulesets.json": "rulesets", "config/credential-ages.json": "credential-ages", "config/machine-user.json": "machine-user",
        "evals/pr-review/cases.json": "eval-set", "evals/qa-lead/cases.json": "eval-set",
        "evals/dev-lead-fix-findings/cases.json": "eval-set",
        "evals/dev-lead/cases.json": "eval-set", "evals/context/task.json": "context-eval", "release/rings.json": "rings",
        "release/decision-points.json": "decision-points"}
# What a coverage example is judged against beyond its schema (decision 0029): the review's rubric, the Finding of
# examples/finding.json, and the paths examples/facts.json changes. No schema can say every criterion that applies is
# reported on; kernel/coverage.py does.
COVERAGE_AGAINST = ("config/rubric-pr-review.json", "examples/finding.json", "examples/facts.json")
# One envelope, on what crosses a boundary whole (decision 0039). Each schema is in one class: a document crosses a
# boundary whole and carries `schema`, its identity and `release`; a record travels inside a document and is also given
# alone to a reader, so it carries `schema` and nothing else of the envelope; a part is only ever inside another, by
# reference, and carries nothing; a data file a person edits carries `schema`, its path being its identity and the commit
# its Release. A document's class names its identity.
ENVELOPE = {"task": ("document", "run"), "result": ("document", "run"), "applied": ("document", "run"),
            "outcome": ("document", "run"), "verdict": ("document", "run"), "advice": ("document", "run"), "advice-cost": ("document", "run"), "pass": ("document", "pass"), "writes": ("document", "pass"),
            "written": ("document", "pass"), "view-meta": ("document", "pass"),
            "view-items": ("document", "pass"), "view-consumers": ("document", "pass"), "health": ("document", "pass"),
            "eval-report": ("document", "commit"), "eval-aggregate": ("document", "commit"), "eval-ledger": ("document", "commit"),
            "facts": "record", "issue-facts": "record", "seen": "record", "decision": "record", "issue-decision": "record", "finding": "record",
            "advice-answer": "record", "finding-outcome": "record", "outcome-handoff": "record", "scorecard": "record",
            "effect": "part", "disposition": "part", "coverage": "part", "run-name": "part", "run-record": "part",
            "view-item": "part",
            "config": "data", "hooks": "data", "lifecycle": "data", "authority": "data", "apps": "data", "rubric": "data", "checklist": "data",
            "acceptance": "data", "trial": "data", "role": "data", "feed": "data", "eval-case": "data",
            "eval-set": "data", "context-eval": "data", "controller": "data", "harness": "data", "rulesets": "data", "credential-ages": "data", "machine-user": "data",
            "rings": "data", "consumer": "data", "release-fixture": "data", "release-exchanges": "record", "decision-points": "data",
            "untested-outcomes": "record"}
RELEASE = "^factory/v(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)$"
# What one Run carries, and what is written from it, holds codes, never text: a string in these schemas is held by an
# enum, a const or a pattern anchored at both ends, unless it is a property named `body`, or sits under one named
# `untrusted`. A body goes out to GitHub or in to the model as data, and nothing reads one back into a decision; what is
# untrusted is marked for whatever reads the feed, and only view-item has it. A reference out of this set reaches only
# a record RECORDS names, held by that kind's own rules, so the existing records are not swept.
CODES_ONLY = ("task", "result", "effect", "disposition", "run-name", "coverage", "run-record",
              "scorecard", "pass", "writes", "written", "applied", "outcome", "view-meta", "view-items", "view-item", "view-consumers", "health", "role", "feed", "outcome-handoff",
              "untested-outcomes",
              "eval-set", "eval-report", "eval-aggregate", "eval-ledger", "rings", "advice", "advice-cost", "finding-outcome")
# The references out of CODES_ONLY into a record, each by the kind that makes it and the record whole, as they stand: the
# pass record keeps facts and decisions as the ports and the Kernel made them, and the applied artifact keeps each
# posted Finding's finding/1, whose path and criterion are free strings of its own (a limit record 0038 names). Any
# other reference out of the set, by another kind, to another kind or by a fragment into a record, is refused, so that
# a record whole of text from outside, a model's answer say, is never carried as codes by a reference (issue 913). A
# pair joins by a reviewed change to this line.
RECORDS = (("pass", "facts"), ("pass", "decision"), ("pass", "issue-facts"), ("pass", "issue-decision"),
           ("applied", "finding"))
# What a pattern's class, `.` or escape must match none of to hold a code: every character Python's \s matches.
SPACES = ("\t\n\x0b\x0c\r\x1c\x1d\x1e\x1f \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009"
          "\u200a\u2028\u2029\u202f\u205f\u3000")
TEXT_FIELD = "body"
# What the control room publishes holds no body either: its repo is public (issue 1674).
PUBLISHED = ("finding-outcome", "scorecard")
UNTRUSTED_FIELD = "untrusted"
UNTRUSTED_KIND = "view-item"
# The feed's one plain sentence for each reason a pull request's Decision carries, shown to a person beside the codes
# and never read back: the feed's own schema holds each to a capital, plain punctuation and a full stop, with no @,
# link, backtick, line break or placeholder, and _table holds the map to the Kernel's set exactly.
SENTENCES_FIELD = "sentences"
SENTENCES_KIND = "feed"
SENTENCE_MOST = 100
# One plain sentence, the one pattern its schema may give it: a capital, then letters, digits, spaces and plain marks,
# and one full stop, at the end. No @, backtick, line break, placeholder, slash or Markdown mark.
SENTENCE_PATTERN = "^[A-Z][A-Za-z0-9 ,;:'()-]*[.]$"
# What GitHub would still make of a plain sentence: a code between colons an emoji, letters, a dash and digits a
# reference, an advisory's id a link, and a word of seven or more hex digits, in either case, a commit.
AUTOLINKED = re.compile(r":[a-z0-9+-]+:|\b[A-Z]+-[0-9]+\b|\bGHSA-|\b(?i:[0-9a-f]{7,})\b")
# The reasons the Kernel gives `needs_you` beside its own sets: a Hold deferred under a Pause, or one it cannot read
# (tests/test_decide.py::test_an_approver_who_is_the_author_or_last_pusher_takes_it_out_of_the_queue,
# tests/test_issue.py::test_placing_a_hold_is_stopped_only_by_the_pause_and_not_once_the_hold_is_there,
# tests/test_tools.py::test_every_reason_that_needs_a_person_says_what_is_asked), an issue's unmerged closes past
# their bound (tests/test_issue.py::test_unmerged_closes_past_the_bound_place_a_hold), and a conflict
# (tests/test_decide.py::test_a_conflict_calls_a_person_only_on_a_pull_request_the_factory_opened).
ALSO_NEEDS_YOU = frozenset({"conflict", "paused", "pause_unreadable", "unmerged_closes"})
# What a held-out case, or a piece of one, looks like: its schema's name, a diff's header, or a diff field.
CASE_MARKS = re.compile(r'eval-case/1|^(---|\+\+\+) [ab]/|^@@ |"diff"', re.M)


def _once(pairs: list) -> dict:
    seen, twice = set(), set()
    for key, _ in pairs:
        (twice if key in seen else seen).add(key)
    twice = sorted(twice)
    if twice:
        raise ValueError("a key is written twice: %s" % ", ".join(twice))
    return dict(pairs)


def _load(path: pathlib.Path):
    return json.loads(path.read_text(), object_pairs_hook=_once)


def _open(schema, path: str = "$", names: bool = False, narrows: bool = False) -> list:
    """Where an object schema leaves unknown fields unchecked. `names`: a `properties` or `$defs` map. An `if` is no
    shape, nor a `then` or an `allOf`'s pair beside one (issues 2168, 2192); `additionalProperties` closes only where
    it types a field."""
    out = []
    if isinstance(schema, dict):
        extra = schema.get("additionalProperties", True)
        kinds = schema.get("type")
        shape = "object" in (kinds if isinstance(kinds, list) else [kinds]) or "properties" in schema
        if not names and not narrows and shape and not (extra is False or (isinstance(extra, dict) and set(extra)
                                                                                 & {"type", "enum", "const", "$ref"})):
            out.append(path)
        for key, value in schema.items():
            if key == "if" and not names:
                continue
            if key == "allOf" and not names and isinstance(value, list):
                for i, member in enumerate(value):
                    if isinstance(member, dict):
                        out += _open(member.get("then"), "%s.allOf[%d].then" % (path, i), False, shape)
                continue
            out += _open(value, "%s.%s" % (path, key), not names and key in ("properties", "$defs"),
                         not names and key == "then" and shape)
    return out


def _unread(schema, path: str = "$", active: tuple = ()) -> list:
    """Each subschema, by path, naming a keyword validate() does not read: it refuses one only where a value goes (L-29)."""
    if not isinstance(schema, dict) or id(schema) in active:
        return []
    active += (id(schema),)
    out = ["%s: %s" % (path, sorted(set(schema) - KEYWORDS - ANNOTATIONS))] if set(schema) - KEYWORDS - ANNOTATIONS else []
    if ("if" in schema or "then" in schema) and not all(isinstance(schema.get(key), dict) for key in ("if", "then")):
        out.append("%s: an if without its then, or one not a schema" % path)
    members = schema.get("allOf")
    if "allOf" in schema and not (isinstance(members, list) and members and all(_pair(m) for m in members)):
        out.append("%s: an allOf not a list of if and then pairs alone" % path)
    for i, member in enumerate(members if isinstance(members, list) else ()):
        out += _unread(member, "%s.allOf[%d]" % (path, i), active)
    for key in ("properties", "$defs"):
        if isinstance(schema.get(key), dict):
            for name, sub in schema[key].items():
                out += _unread(sub, "%s.%s.%s" % (path, key, name), active)
    for key in ("items", "additionalProperties", "if", "then"):
        out += _unread(schema.get(key), "%s.%s" % (path, key), active)
    return out


def _anchored(pattern) -> bool:
    """Whether `pattern` holds the whole string: it opens with ^, closes with an unescaped $, and no alternative at
    its top level escapes those anchors. An escaped $ or a top-level | is a way of writing ^...$ that holds nothing."""
    if not isinstance(pattern, str) or not pattern.startswith("^") or not pattern.endswith("$"):
        return False
    depth, in_class, i = 0, False, 0
    while i < len(pattern):
        c = pattern[i]
        if c == "\\":
            if i == len(pattern) - 2:
                return False        # the closing $ is escaped: a literal, not an anchor
            i += 2
            continue
        if in_class:
            in_class = c != "]"
        elif c == "[":
            in_class = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif c == "|" and depth == 0:
            return False
        i += 1
    return True


def _coded(pattern) -> bool:
    """Whether `pattern` holds a code: it is anchored, and no class of it, no `.` and no escape matches whitespace, so
    no words with whitespace between them pass it (issue 913). A literal space, U+0020 alone, outside every group
    and with no quantifier, is a fixed separator, as a Run's name has; one a quantifier or a group may repeat is refused, and so are an inline flag, which
    may change what each part reads, and a comment, which hides what this would read as a class. A class such as `\S` or `\w` still admits a run of letters with no whitespace in
    it, a limit record 0038 names."""
    if not _anchored(pattern) or re.search(r"\(\?[#aiLmsux-]", pattern):
        return False
    try:        # a pattern that is no pattern holds nothing, and validate() would fail on it (cubic's read)
        re.compile(pattern)
    except re.error:
        return False
    parts, i, depth = [], 0, 0
    while i < len(pattern):
        c = pattern[i]
        if c in SPACES and (c != " " or depth or pattern[i + 1:i + 2] in ("*", "+", "?", "{")):
            return False
        depth += {"(": 1, ")": -1}.get(c, 0)
        if c == "[":
            j = i + 1 + (pattern[i + 1:i + 2] == "^")
            j += pattern[j:j + 1] == "]"        # a ] first in a class is a literal
            while j < len(pattern) and pattern[j] != "]":
                j += 2 if pattern[j] == "\\" else 1
            parts.append(pattern[i:j + 1])
            i = j + 1
        elif c == "\\":
            digits = re.match(r"[0-9]{1,3}", pattern[i + 1:])     # an octal escape, \040 a space; or a group's number
            size = len(digits.group()) + 1 if digits else {"x": 4, "u": 6, "U": 10}.get(pattern[i + 1:i + 2], 2)
            parts.append(pattern[i:i + size])
            i += size
        else:
            if c == ".":
                parts.append(c)
            i += 1
    try:
        return not any(re.fullmatch(part, space) for part in parts for space in SPACES)
    except re.error:
        return False


def _envelope(kind: str, schema) -> list:
    """What is wrong with `schema`'s envelope for its class in ENVELOPE: nothing, or each sentence."""
    out = []
    if kind not in ENVELOPE:
        return ["schema %s is in no class of ENVELOPE; name it a document, a record, a part or a data file" % kind]
    cls = ENVELOPE[kind]
    cls, identity = cls if isinstance(cls, tuple) else (cls, None)
    props = schema.get("properties", {}) if isinstance(schema, dict) else {}
    required = schema.get("required", []) if isinstance(schema, dict) else []
    if cls == "part":
        if "schema" in props:
            out.append("schema %s is a part, and carries a schema field; only what crosses a boundary whole does" % kind)
        if "release" in props:
            out.append("schema %s is a part, and carries a release; its Release is the document's it is inside" % kind)
        return out
    const = props.get("schema", {}).get("const") if isinstance(props.get("schema"), dict) else None
    if not (isinstance(const, str) and re.fullmatch(r"%s/[1-9][0-9]*" % re.escape(kind), const)):
        out.append("schema %s: its schema field is not a const naming %s and a major version" % (kind, kind))
    if "schema" not in required:
        out.append("schema %s does not require its schema field" % kind)
    if cls == "document":
        for name in (identity, "release"):
            if name not in required:
                out.append("schema %s is a document and does not require %s" % (kind, name))
        if not (isinstance(props.get("release"), dict) and props["release"].get("pattern") == RELEASE
                and props["release"].get("type") == "string"):
            out.append("schema %s: a document's release is a string in the Factory's release pattern" % kind)
        if not (isinstance(props.get(identity), dict) and _anchored(props[identity].get("pattern"))
                and props[identity].get("type") == "string"):
            out.append("schema %s: a document's identity, %s, is a string with a pattern anchored at both ends"
                       % (kind, identity))
    elif "release" in props:
        out.append("schema %s is a %s and carries a release; its Release is its document's, or the commit" % (kind, cls))
    return out


def _string_only(node) -> bool:
    """Whether `node` admits a string, null or nothing else: the shape of a body."""
    if not isinstance(node, dict):
        return False
    kinds = node.get("type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    return "string" in kinds and not (set(kinds) - {"string", "null"})


def _sentence_shaped(node) -> bool:
    """Whether `node` has the shape of the feed's sentences: an object whose every value is a string held by
    SENTENCE_PATTERN itself and a length of at most SENTENCE_MOST, with nothing beside them that could let text in."""
    if not (isinstance(node, dict) and node.get("type") == "object"
            and not set(node) - ANNOTATIONS - {"type", "additionalProperties"}):
        return False
    value = node.get("additionalProperties")
    return isinstance(value, dict) and value.get("type") == "string" \
        and not set(value) - ANNOTATIONS - {"type", "pattern", "maxLength"} and value.get("pattern") == SENTENCE_PATTERN \
        and type(value.get("maxLength")) is int and 0 < value["maxLength"] <= SENTENCE_MOST


def _free(schema, schemas: dict, root, kind: str, path: str, seen: set, active: tuple = (), owner: str = None,
          condition: bool = False) -> list:
    """What is wrong with `schema`, of the kind named, as the schema of what one Run carries: where it admits a string
    that no enum, const or anchored pattern holds, and a reference it makes that cannot be followed, has a keyword
    beside it, or comes round to itself. validate() reads a reference only where a value reaches it, so a branch no
    example takes is held here. `active` is the chain of references followed at this path, and `owner` the kind the
    walk began in, which alone a reference into a record is read for: a fragment of another kind of codes lends it
    none of that kind's records."""
    owner = kind if owner is None else owner
    if not isinstance(schema, dict):
        return []
    ref = schema.get("$ref")
    if isinstance(ref, str):
        beside = set(schema) - ANNOTATIONS - {"$ref"}
        if beside:
            return ["schema %s has %s beside a $ref at %s; a $ref stands alone" % (kind, sorted(beside), path)]
        try:
            target, target_root = _resolve(ref, root, schemas)
        except SchemaError as err:
            return ["schema %s cannot be followed at %s: %s" % (kind, path, err)]
        if id(target) in active:
            return ["schema %s comes round to itself at %s" % (kind, path)]
        named = FILE.match(ref)
        if named and (owner, named.group(1)) in RECORDS and ref == named.group(1) + ".schema.json":
            return []       # a record, held by its own rules and counter-examples; the existing records are not swept
        if named and named.group(1) not in CODES_ONLY:
            return ["schema %s refers at %s to %s, which is neither a kind of codes nor a record RECORDS names for it, "
                    "whole; hold it to codes, or name it there by a reviewed change" % (kind, path, named.group(1))]
        return _free(target, schemas, target_root, named.group(1) if named else kind, path, seen, active + (id(target),),
                     owner, condition)
    # A schema is swept once of each kind, and once more where it stands at the top: what the top alone exempts, the
    # feed's sentences, is swept wherever a reference brings it below (issue 1179).
    if (kind, id(schema), path == "$", condition) in seen:
        return []
    seen.add((kind, id(schema), path == "$", condition))
    out = []
    kinds = schema.get("type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    # A condition narrows the object it stands in: with no type it admits no text of its own.
    strings = "string" in kinds or (kinds == [None] and not condition and not ("enum" in schema or "const" in schema))
    if strings and not ("enum" in schema or "const" in schema or _coded(schema.get("pattern"))):
        out.append("schema %s admits text at %s; a string a Run carries is a code, unless it is named %s"
                   % (kind, path, TEXT_FIELD))
    for name, prop in schema.get("properties", {}).items():
        # A body is one string, and what is untrusted is marked only on the feed: neither exempts an object of strings
        # under its name in a Task.
        if name == TEXT_FIELD and _string_only(prop) and kind not in PUBLISHED:
            continue
        if name == UNTRUSTED_FIELD and kind == UNTRUSTED_KIND:
            continue
        # The feed's own sentences alone, at its top: never deeper, nor the feed's schema reached from another kind.
        if name == SENTENCES_FIELD and kind == SENTENCES_KIND and owner == SENTENCES_KIND and path == "$" \
                and _sentence_shaped(prop):
            continue
        out += _free(prop, schemas, root, kind, "%s.%s" % (path, name), seen, owner=owner)
    if isinstance(schema.get("items"), dict):
        out += _free(schema["items"], schemas, root, kind, path + "[]", seen, owner=owner)
    if isinstance(schema.get("additionalProperties"), dict):
        out += _free(schema["additionalProperties"], schemas, root, kind, path + ".*", seen, owner=owner)
    for key in ("if", "then"):      # read with the chain that reached them
        if isinstance(schema.get(key), dict):
            out += _free(schema[key], schemas, root, kind, "%s.%s" % (path, key), seen, active, owner, True)
    for i, member in enumerate(schema["allOf"] if isinstance(schema.get("allOf"), list) else ()):
        out += _free(member, schemas, root, kind, "%s.allOf[%d]" % (path, i), seen, active, owner, True)
    return out


def _table(feed, decision_schema) -> list:
    """What is wrong with the feed's table, valid to its schema: a reason the Kernel gives needs_you with no row, a row
    for one it never does, a reason with two rows, a pull request's reason with no sentence or a sentence for none, and
    an attention class with no rule or with two."""
    needs = set(decide.NEEDS_YOU_REASONS) | set(issue.NEEDS_YOU_REASONS) | ALSO_NEEDS_YOU
    out = []
    reasons = [row["reason"] for row in feed["decision_required"]]
    for reason in sorted(needs - set(reasons)):
        out.append("feed: the reason %s needs a person, and no row says what is asked" % reason)
    for reason in sorted(set(reasons) - needs):
        out.append("feed: a row for %s, a reason the Kernel never gives needs_you" % reason)
    for reason in sorted({r for r in reasons if reasons.count(r) > 1}):
        out.append("feed: the reason %s has two rows" % reason)
    said = set(feed["sentences"])
    for reason in sorted(terms.REASONS - said):
        out.append("feed: the reason %s has no sentence" % reason)
    for reason in sorted(said - terms.REASONS):
        out.append("feed: a sentence for %s, which is no reason a pull request's Decision carries" % reason)
    for reason, sentence in sorted(feed["sentences"].items()):
        if not re.fullmatch(SENTENCE_PATTERN, sentence) or len(sentence) > SENTENCE_MOST:
            out.append("feed: the sentence for %s is not a plain sentence" % reason)
        elif AUTOLINKED.search(sentence):
            out.append("feed: the sentence for %s would be shown as a link, an emoji or a reference" % reason)
    classes = decision_schema["properties"]["attention"]["enum"]
    ruled = [row["attention"] for row in feed["next_actor"]["by_attention"]]
    for name in classes:
        if ruled.count(name) != 1:
            out.append("feed: the attention class %s has %s" % (name, "no rule" if name not in ruled else "two rules"))
    # The rules read first-wins in order, so a key ruled twice would hide its second rule.
    states = [row["state"] for row in feed["next_actor"]["by_state"]["rows"]]
    for name in sorted({name for name in states if states.count(name) > 1}):
        out.append("feed: the State %s has two rules" % name)
    outcomes = [name for row in feed["next_actor"]["by_outcome"] for name in row["outcome"]]
    for name in sorted({name for name in outcomes if outcomes.count(name) > 1}):
        out.append("feed: the outcome %s has two rules" % name)
    return out


STEP_SECONDS = 1440      # the advise step's whole, the most `schemas/harness.schema.json` lets one share be


def _readers(harness) -> list:
    """What harness/1 cannot say of its readers, since a schema here has no rule on a key: each is an advisory Lens of
    the same file, by a name advice/1 can hold, and of another family than the Engine's (decision 0224)."""
    out = []
    for name in sorted(harness.get("readers", {})):
        if name not in harness["advisory"]:
            out.append("harness: the reader %s is no advisory Lens; name it under advisory, or take its block out" % name)
        elif not re.fullmatch(r"[a-z]{1,31}", name):
            out.append("harness: the reader %s has a name advice/1 cannot hold: letters alone, 31 at most" % name)
        elif any("claude" in str(harness["readers"][name].get(pin, "")).casefold() for pin in ("model", "deployment")):
            # A second family's read is never the Engine's own family's (decision 0224).
            out.append("harness: the reader %s is of the Engine's own family; an advisory Lens reads with a second family" % name)
        elif (str(harness["readers"][name].get("host")).endswith((".amazonaws.com", ".googleapis.com"))
              and harness["readers"][name].get("api") != "chat"):
            # adapters/azure.py asks a Bedrock or Google host a chat completion alone (decisions 1771, 1893).
            out.append("harness: the reader %s is on Bedrock or Google, which are asked a chat alone; set its api to chat" % name)
    out += _fallbacks(harness)
    # The worst case one read is counted at is no less than what one Run may cost by the readers' own caps and prices:
    # each reader's largest prompt at a token a byte, which is the most a prompt of that many bytes can be and what the
    # step that asks holds a prompt to (`prompt_characters` bounds its bytes of UTF-8), and its whole output cap. A
    # figure under it would count a read whose cost is not known at less than it may have spent (decision 0224, Spend).
    # Each reader's turn runs until only the shares of the readers after it in its host family's lane are left of the
    # advise step's whole, so a lane's shares fit in it, or a reader before them has no turn (decisions 0243, 1885).
    from adapters import azure
    lanes = {}
    for block in harness.get("readers", {}).values():
        lanes.setdefault(azure.family(block.get("host")), []).append(block.get("share"))
    for shares in lanes.values():
        if all(type(share) is int for share in shares) and sum(shares) > STEP_SECONDS:
            out.append("harness: one lane's shares come to %d seconds, past the advise step's whole of %d; lower one"
                       % (sum(shares), STEP_SECONDS))
    worst = harness.get("advisory_worst_case_usd")
    if worst is not None and not out:
        most = sum((r["prompt_characters"] * r["usd_per_million"]["input"] + r["output_tokens"] * r["usd_per_million"]["output"])
                   / 1000000 for r in harness.get("readers", {}).values())
        least = -(-round(most * 1000000, 3) // 1) / 1000000    # up to a millionth, past a float's noise alone
        if worst < least:
            out.append("harness: the worst case one read is counted at, %s, is under what the readers' caps and prices let "
                       "one Run cost, %s; raise it, or lower a cap" % (worst, least))
    return out


def _fallbacks(harness) -> list:
    """What harness/1 cannot say of `fallback_of`: it names a reader before it, of another family, that is no fallback
    and has no other; it is its lane's last; and the first's lane with its share fits the whole (record 2294)."""
    from adapters import azure
    out, readers, order, taken = [], harness.get("readers", {}), harness.get("advisory", []), set()
    for name in [lens for lens in order if "fallback_of" in readers.get(lens, {})]:
        first = readers[name]["fallback_of"]
        family = azure.family(readers.get(first, {}).get("host"))
        if first not in readers:
            out.append("harness: the reader %s stands in for %s, which is no reader" % (name, first))
        elif first not in order[:order.index(name)]:
            out.append("harness: the reader %s stands in for %s, which is not before it in advisory" % (name, first))
        elif "fallback_of" in readers[first]:
            out.append("harness: the reader %s stands in for %s, itself a fallback; a fallback has none" % (name, first))
        elif family == azure.family(readers[name].get("host")):
            out.append("harness: the reader %s is of its first reader's host family; a fallback is of another" % name)
        elif first in taken:
            out.append("harness: two readers stand in for %s; it has one fallback at most" % first)
        else:
            taken.add(first)
            lane = [block.get("share") for block in readers.values() if azure.family(block.get("host")) == family]
            lane.append(readers[name].get("share"))
            if any(azure.family(readers.get(later, {}).get("host")) == azure.family(readers[name].get("host"))
                   for later in order[order.index(name) + 1:] if later in readers):
                # Its turn waits on its first's Result, so a reader after it in its own lane could leave it no time.
                out.append("harness: the reader %s has a reader of its own host family after it in advisory; a fallback "
                           "is its lane's last" % name)
            if all(type(seconds) is int for seconds in lane) and sum(lane) > STEP_SECONDS:
                out.append("harness: %s's lane and its fallback's share come to %d seconds, past the advise step's whole of "
                           "%d; lower one" % (first, sum(lane), STEP_SECONDS))
    return out


def _unprotected(value) -> list:
    """What is wrong with `value`, a Consumer entry valid to its schema: nothing, or its setup or test script that none
    of its protected paths names, by the Kernel's own matcher, so that an author could weaken the tests it is judged by
    (design section 3.12, issue 141). One problem, naming each such script."""
    verify = value["verify"]
    left = [verify[k] for k in ("setup", "test") if not any(derive.matches(p, verify[k]) for p in verify["protected_paths"])]
    if len(left) > 1:
        return ["$.verify: protects neither its own %s nor %s" % tuple(left)]
    return ["$.verify: does not protect its own %s" % left[0]] if left else []


def _uncovered(value, root: pathlib.Path) -> list:
    """What kernel/coverage.py says is wrong with `value`, a coverage example valid to its schema: nothing, or one
    problem naming what it left uncovered, or why it could not be judged."""
    missing = [rel for rel in COVERAGE_AGAINST if not (root / rel).exists()]
    if missing:
        return ["cannot be judged: %s is missing" % ", ".join(missing)]
    try:
        rubric, finding, facts = (_load(root / rel) for rel in COVERAGE_AGAINST)
    except ValueError as err:
        return ["cannot be judged: %s" % err]
    said, ids = covered(rubric, value, [finding], facts.get("changed_paths") if isinstance(facts, dict) else None)
    return [] if said == "covered" else ["$: %s %s" % (said, ", ".join(ids) or "against what it is judged by")]


def _reason_unsuited(result: dict) -> list:
    """What no schema here can say of a Result, an example's or a counter-example's: a reason its status may not give,
    which harness/engine.py refuses (decision 0146)."""
    from harness import engine
    return [] if engine.reason_given(result) else ["$.reason: not one its status may give"]


def _advice_unsuited(result: dict) -> list:
    """What no schema here can say of an advisory Lens's Result: that its status, its reason, its Findings and its
    texts agree, as adapters/advice.py's parser builds them (issue 1175)."""
    from adapters import advice
    return advice.unsuited(result)


def _stamped_late(record: dict) -> list:
    """What no schema here can say of a pass record: a waiting issue stamped after its `now` (issue 1802)."""
    from controller import reads
    return reads.stamped_late(record)


def _outcome_unsuited(line: dict) -> list:
    """What no schema here can say of a line of a dated outcome file: section 8.7's refusals, as its writer holds them."""
    from controller import outcomes
    return outcomes.unsuited(line)


def _held(found: dict) -> list:
    """A manifest's example as the eval job and the gate read it, `harness.eval.held`, and not by its schema alone: a
    gate set's groups, bars and least of a kind among it (the Claude review of issue 613)."""
    from harness.eval import Stop, held
    try:
        held(json.dumps(found).encode("utf-8"))
    except Stop as stop:
        return ["is refused where it is read: %s" % stop.code]
    return []


def _bars_stated(root: pathlib.Path, found: dict) -> list:
    """A gate set's bars and least of a kind, as its record states them word for word, so that nothing reads a record at
    run time (issue 613)."""
    from harness.eval import bars_said
    path = root / found.get("record", "")
    if "record" not in found or not path.is_file():
        return ["names no record that states its bars"]
    try:
        said = bars_said(found)
    except (KeyError, TypeError, ValueError, IndexError):     # bars or a least the schema leaves out (Muse's read of #642)
        return ["gives no bars and least of a kind that can be stated"]
    if said not in path.read_text(encoding="utf-8"):
        return ["its record does not say %r" % said]
    return []


def _preflight_held(root: pathlib.Path, found: dict) -> list:
    """A gate set's preflight as its job reads it, `harness.eval.preflight_of`: each a case of the development set, and
    none a case of any gate set, by its id or its hash (issue 613)."""
    from harness.eval import Stop, preflight_of
    try:
        preflight_of(root, found)
    except Stop as stop:
        return ["its preflight is refused where it is read: %s" % stop.code]
    return []


def run(root: pathlib.Path = ROOT) -> list:
    problems = []

    def load(path: pathlib.Path):
        """The JSON in `path`, or None with the reason recorded: a check reports, it does not crash."""
        try:
            return _load(path)
        except ValueError as err:
            problems.append("%s cannot be read: %s" % (path.relative_to(root), err))
            return None

    schemas = {p.name[: -len(".schema.json")]: load(p) for p in sorted((root / "schemas").glob("*.schema.json"))}
    schemas = {kind: schema for kind, schema in schemas.items() if schema is not None}
    if not schemas:
        return problems + ["there are no schemas to check"]
    for kind, schema in sorted(schemas.items()):
        for where in _open(schema):
            problems.append("schema %s accepts unknown fields at %s" % (kind, where))
        for where in _unread(schema):
            problems.append("schema %s holds what the validator does not read at %s" % (kind, where))
    for kind, schema in sorted(schemas.items()):
        problems += _envelope(kind, schema)
    for kind in sorted(set(ENVELOPE) - set(schemas)):
        problems.append("ENVELOPE names %s, and there is no such schema" % kind)
    for kind in CODES_ONLY:
        if kind not in schemas:
            problems.append("schema %s is missing, and what one Run carries is held to codes" % kind)
            continue
        problems += _free(schemas[kind], schemas, schemas[kind], kind, "$", set())
    for path in sorted((root / "examples").glob("*.json")):
        kind = path.name.split(".")[0]
        if kind not in schemas:
            problems.append("%s: no schema named %s" % (path.name, kind))
            continue
        value = load(path)
        errors = validate(value, schemas[kind], schemas=schemas)
        if kind == "coverage" and not errors:
            errors = _uncovered(value, root)
        errors = errors or (_reason_unsuited(value) if kind == "result" else [])
        errors = errors or (_advice_unsuited(value) if kind == "advice" else [])
        errors = errors or (_outcome_unsuited(value) if kind == "finding-outcome" else [])
        errors = errors or (_stamped_late(value) if kind == "pass" else [])
        errors = errors or (_held(value) if kind == "eval-set" else [])
        errors = errors or (_unprotected(value) if kind == "consumer" else [])
        for err in errors:
            problems.append("%s: %s" % (path.name, err))
    for path in sorted((root / "examples" / "invalid").glob("*.json")):
        kind = path.name.split(".")[0]
        if kind not in schemas:
            problems.append("invalid/%s: no schema named %s" % (path.name, kind))
            continue
        value = load(path)
        errors = validate(value, schemas[kind], schemas=schemas)
        if kind == "coverage" and not errors:
            errors = _uncovered(value, root)
        if kind == "trial" and not errors:
            # A fixture's rules beyond its schema are tools/check_trials.py's: a counter-example of one is refused there.
            from tools import check_trials
            errors = check_trials.fixture_problems(value, root)
        if kind == "rings" and not errors:
            # What no schema can say of a ring file is tools/check_release.py's: a counter-example of it is refused there.
            from tools import check_release
            errors = check_release.ring_problems(value)
        if kind == "decision-points" and not errors:
            # Whose decision a point is, and when, is tools/check_release.py's to say: a counter-example is refused there.
            from tools import check_release
            errors = check_release.point_problems(value, check_release.maintainer(root))
        if kind == "release-fixture" and not errors:
            # An item that says other than its own exchanges is tools/check_release.py's to refuse.
            from tools import check_release
            errors = check_release.fixture_problems(value, "invalid/" + path.name)
        if kind == "result" and not errors:
            errors = _reason_unsuited(value)
        if kind == "advice" and not errors:
            errors = _advice_unsuited(value)
        if kind == "finding-outcome" and not errors:
            errors = _outcome_unsuited(value)
        if kind == "pass" and not errors:
            errors = _stamped_late(value)
        if kind == "config" and not errors:
            # A Role named to open pull requests before its writer (issue 808), the work branch's read (issue 1059)
            # and a case in its eval set (issue 1907) is tools/check_authority.py's to refuse: the first part missing
            # is named, so each counter-example is wrong in one way.
            from tools import check_authority
            errors = check_authority.opening_problems(value, root)
            errors = errors or check_authority.branch_read_problems(value, root)
            errors = errors or check_authority.eval_set_problems(value, root)
        if kind == "consumer" and not errors:
            errors = _unprotected(value)
        if kind == "harness" and not errors:
            errors = _readers(value)
        if not errors:
            problems.append("invalid/%s: was accepted, and must be rejected" % path.name)
        elif len(errors) > 1:
            problems.append("invalid/%s: is wrong in %d ways; a counter-example is wrong in one, named in its file name"
                            % (path.name, len(errors)))
    for rel, kind in sorted(LIVE.items()):
        if not (root / rel).exists():
            problems.append("%s is missing" % rel)
            continue
        if kind not in schemas:
            problems.append("%s: no schema named %s" % (rel, kind))
            continue
        value = load(root / rel)
        errors = validate(value, schemas[kind], schemas=schemas)
        if kind == "feed" and not errors and "decision" in schemas:
            errors = _table(value, schemas["decision"])
        if kind == "harness" and not errors:
            errors = _readers(value)
        if kind == "eval-set" and not errors:
            # Every set held first as the job reads it: the job reads every manifest under evals/, so one it refuses
            # stops every set's run. A gate set's own parts then, named, never a crash further on (#642, #1909).
            errors = _held(value)
            if not errors and value.get("gate") is True:
                errors = _bars_stated(root, value) + _preflight_held(root, value)
        for err in errors:
            problems.append("%s: %s" % (rel, err))
    for folder in ("config", "lifecycle", "evals"):
        for path in (walk.files(root, folder) if (root / folder).is_dir() else []):
            rel = path.relative_to(root).as_posix()
            if path.suffix == ".json" and rel not in LIVE:
                problems.append("%s is validated against no schema; add it to LIVE" % rel)
            # A held-out case lives in the private home and never here: evals/ holds manifests in LIVE and its rules,
            # nothing else, and every file there is read for what looks like a case, since a mark can hide in any.
            if folder == "evals" and not (rel in LIVE or path.name == "AGENTS.md"):
                problems.append("%s is neither a manifest in LIVE nor the directory's rules; nothing else lives under "
                                "evals/" % rel)
            if folder == "evals" and CASE_MARKS.search(path.read_text(errors="replace")):
                problems.append("%s holds what looks like a held-out case; only a case's hash and id may be here" % rel)
    covered = {p.name.split(".")[0] for p in (root / "examples").glob("*.json")} | set(LIVE.values())
    for kind in sorted(set(schemas) - covered):
        problems.append("schema %s has no example" % kind)
    return problems
