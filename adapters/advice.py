"""An advisory Lens's Result, built from what its reader answered (decision 0224). It is pure: it reads no file, no clock
and no network, and is handed the schemas it holds an answer and its own Result to. `read` takes the answer the second
transport returned, `{status, headers, body}`, and `unasked` takes the reason no answer is in hand. Each returns an
`advice/1`: `completed` only when the call completed, the answer was not cut short, it names the pinned model and it is
one object held to `advice-answer/1`; otherwise `incomplete` or `failed`, with one code and no Finding. A cost not
known is never nought: the advise step counts it at the reader's worst case (decision 1939).

What the reader says is the author's diff at one remove, so nothing of it is trusted. Its severity is kept as its
opinion, its category and criterion as hints beside its text, and its title and message under `body` alone. A Finding
is `uncategorised` with no criterion, on an annotation whose key is its id, and its id is its Lens's name and half a
sha256 of its source, the content id, its path, its line, its severity and its place among the Findings that share all
five: never of its text, and short enough to be the key `result/1` adopts from. A reader's file is compared, whole and
as it is written, with the change's paths, and is never opened, joined or made tidy: a Finding whose path the change
does not hold, or that is no one word, is counted and left out.

The shapes read here are the two APIs' as their own documents give them; no trial has recorded one yet (the record's
"What is owed"), so a state this file does not know is `transport` or `unparsed`, never a read.
"""
from __future__ import annotations

import hashlib
import json
import re

from tools.jsonschema_lite import validate

# `no_credit`: the host says the reader's credit or quota is spent, which no wait mends (record 2365).
FAILED = ("unparsed", "not_the_model", "no_key", "no_credit", "transport")
# What the step may say with no answer in hand: nothing was asked, or nothing came back. `rerun` is a later attempt's,
# which asks no reader (the Solution Architect, 2026-11-28); `not_called` a fallback's not asked (record 2294).
UNASKED = ("too_large", "budget", "no_key", "not_called", "timed_out", "transport", "rate_limited", "rerun")
REASONS = FAILED + UNASKED + ("cut_short", "refused")      # advice/1's reasons: a check run's title shows no other
# An answer wrapped in one fence, which a model asked for JSON alone still writes: the object inside is the answer.
FENCED = re.compile(r"```(?:json)?[ \t]*\r?\n(.*)\r?\n[ \t]*```", re.S)
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,127}")   # as advice/1 holds a model, in either case
# A path advice/1 holds: one word, with no control and nothing that turns the line it is shown on.
PLACE = re.compile(r"[^\s\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]{1,1024}")
DIGITS = 64             # a whole number of this many digits no count or line needs: Python reads one of any length
COUNTED = 1000000000    # the most tokens advice/1 holds a count of; one Azure gives above it is not known
MOST = 100              # the findings one answer may hold, as its schema says: more are not handed to the validator
MILLION = 1000000
DEAREST = 100000        # the most dollars advice/1 holds a cost of; a cost above it is not known
# The name of the check run that shows an advisory Lens's Result. It is always neutral, and no ruleset may name it
# (tools/check_rulesets.py), since a ruleset counts a neutral check as met.
CHECK = "advisory-%s"
# What `apply` shows of a Result (decision 0224, "What is shown"). No annotation is a `failure`: a reader is wrong
# too often for a red mark, so the two graver severities are a `warning`, the others a `notice`.
SEVERITIES = ("blocking", "major", "minor", "info")
LEVEL = {"blocking": "warning", "major": "warning", "minor": "notice", "info": "notice"}
ANNOTATIONS = 50        # GitHub takes at most fifty annotations in one request, and one request is all that is sent
HEADLINE = 255          # the characters of an annotation's title, GitHub's own bound
MESSAGE = 8000          # the characters of an annotation's message: under GitHub's 64 KiB whatever they are
# What no annotation's words or path hold: a control but a message's newline and tab, a mark that turns a line, a
# blank no space, a variation selector, half a surrogate pair; and a line's end, shown as a space.
UNSHOWN = ("[\x00-\x08\x0b-\x1f\x7f-\x9f\xad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e"
           "\u200b-\u200f\u2028-\u202e\u2060-\u206f\u3164\ud800-\udfff\ufe00-\ufe0f\ufeff\uffa0\ufff9-\ufffb"
           "\U0001d173-\U0001d17a\U000e0000-\U000e007f\U000e0100-\U000e01ef]")
PARTED = "[\r\x0b\x0c\x85\u2028\u2029]"
CODED = re.compile(r"(completed|incomplete \([a-z_]{1,31}\)|failed \([a-z_]{1,31}\)): ([0-9]{1,3}) blocking, ([0-9]{1,3}) "
                   r"major, ([0-9]{1,3}) minor, ([0-9]{1,3}) info; [0-9]{1,3} off the change")
SUMMARY = "An advisory read: it gates nothing. %d finding(s): %d annotated, %d with no line, %d left out past %d."
SUMMED = re.compile(re.escape(SUMMARY).replace("%d", "([0-9]{1,3})"))
# The reasons a chat completion's one choice may say it ended for: any other has not ended.
ENDINGS = ("stop", "length", "content_filter", "tool_calls", "function_call")
LARGEST = 4 * 1024 * 1024   # the bytes of a Result's file `apply` reads: one larger is not taken
# The other usage fields the log names, in this order; any other is counted, so no outside name reaches it (issue
# 2333). Google's, then DeepSeek's; a details object's are OpenAI's, as tools/check_trials.py's KEY_COUNTS.
KNOWN = ("thoughts_token_count", "cached_content_token_count", "tool_use_prompt_token_count",
         "prompt_cache_hit_tokens", "prompt_cache_miss_tokens")
KNOWN_DETAILS = ("audio_tokens", "accepted_prediction_tokens", "rejected_prediction_tokens", "text_tokens", "image_tokens")


def _count(value):
    return value if type(value) is int and 0 <= value <= COUNTED else None


def _over(part, whole) -> bool:
    """Whether a figure Azure gives as part of a count, or as its total, is above it, as a float too: one that is no
    number says nothing."""
    return type(part) in (int, float) and whole is not None and not part <= whole


def _detail(usage: dict, name: str, key: str):
    details = usage.get(name + "_details")
    return details.get(key) if isinstance(details, dict) else None


def _rule(usage: dict, names: tuple, silent: bool, thinking=None) -> tuple:
    """`(code, asked, answered)`: the first rule that fired, or `missing` or `counted`, and `_counts`' counts. Where
    only an answer of none or a total above the two fired, `thinking` caps `derived`: the total less the prompt."""
    asked, answered = _count(usage.get(names[0])), _count(usage.get(names[1]))
    total = usage.get("total_tokens")
    fired = [code for code, hit in (
        ("prompt_none", asked == 0), ("answer_none", answered == 0 and not silent),
        ("cached_above", _over(_detail(usage, names[0], "cached_tokens"), asked)),
        ("total_above", asked is not None and answered is not None and _over(total, asked + answered)),
        ("reasoning_above", _over(_detail(usage, names[1], "reasoning_tokens"), answered))) if hit]
    whole = _count(total)
    if fired and set(fired) <= {"answer_none", "total_above"} and type(thinking) is int and asked is not None \
            and whole is not None and asked < whole <= asked + thinking:
        return "derived", asked, whole - asked
    if fired:
        return fired[0], None, None
    return "missing" if asked is None or answered is None else "counted", asked, answered


def thinking_cap(told: dict):
    """The output cap of a reader whose host counts its thinking in its total alone, Google's chat (trial P-113), else
    None (record 2368)."""
    cap = told.get("output_tokens")
    return cap if (told.get("family"), told.get("api")) == ("google", "chat") and type(cap) is int else None


def _counts(usage: dict, names: tuple, silent: bool, thinking=None) -> tuple:
    """`(asked, answered)`, the tokens of a read that ended, each a whole count or None. A count that contradicts
    itself is not known, neither of its two, so that the cost is never below the bill: a prompt of no tokens, an answer
    of no tokens from any read but one a content filter ended with no words, a total above the two, cached input above
    the input or reasoning above the output it is part of, each told with the other count or without it, save Google's
    chat answer derived from its total (record 2368). A total below the two is priced at their sum, the higher figure."""
    return _rule(usage, names, silent, thinking)[1:]


def _coded(holder: dict, name: str):
    count = _count(holder[name]) if name in holder else None
    return "absent" if name not in holder else "not_count" if count is None else count


def _others(holder: dict, prefix: str, written: tuple, known: tuple) -> list:
    # Each `known` name given, in order, then a count of the others the line does not write.
    named, written = [name for name in known if name in holder], frozenset(written)    # one test a name, whatever the count
    unnamed = sum(1 for name in holder if name not in written) - len(named)
    return ["%s%s=%s" % (prefix, name, _coded(holder, name)) for name in named] + ["%sunnamed=%d" % (prefix, unnamed)]


def usage_line(told: dict, answer) -> str | None:
    """An ended read's usage as `name=value` words, for the log alone: the rule of `_counts` that fired, counts or codes."""
    if not has_ended(told, answer):
        return None
    body = answer["body"]
    usage = body.get("usage")
    if not isinstance(usage, dict):
        return "nulled=missing usage=" + ("absent" if "usage" not in body else "not_count")
    first, second = ("input_tokens", "output_tokens") if told["api"] == "responses" else ("prompt_tokens", "completion_tokens")
    details = [usage.get(name + "_details") for name in (first, second)]
    details = [held if isinstance(held, dict) else {} for held in details]
    words = ["nulled=" + _rule(usage, (first, second), _silent(body, told["api"]), thinking_cap(told))[0]]
    words += ["%s=%s" % (name, _coded(usage, name)) for name in (first, second, "total_tokens")]
    words += ["cached_tokens=%s" % _coded(details[0], "cached_tokens"),
              "reasoning_tokens=%s" % _coded(details[1], "reasoning_tokens")]
    written = (first, second, "total_tokens") + tuple(name + "_details" for name in (first, second)
                                                       if isinstance(usage.get(name + "_details"), dict))
    # A detail given flat, not in its object, is counted apart, never shown (issue 2333).
    flat = [name for name in usage if type(name) is str and name.startswith((first + "_details_", second + "_details_"))]
    others = _others(usage, "", written + tuple(flat), KNOWN)
    words += others[:-1] + ["flat=%d" % len(flat)] + others[-1:]
    for name, held, kept in ((first, details[0], "cached_tokens"), (second, details[1], "reasoning_tokens")):
        if isinstance(usage.get(name + "_details"), dict):
            words += _others(held, name + "_details_", (kept,), KNOWN_DETAILS)
    return " ".join(words)


def _usage(told: dict, model, tokens: tuple, asks: int, seconds, undeleted: int) -> dict:
    asked, answered = tokens
    cost = None
    # Only the pinned model's answer is priced: another's is not the model's, and its prices are not the pinned one's.
    # A cost is counted in millionths of a dollar and rounded up to a whole one, never down to nought: a float's noise
    # above a whole millionth costs one more, which errs toward the ceiling. One above what advice/1 holds is not known.
    # Every input token is priced at `input`, cached or not: so `input` is the dearest rate any input token is billed
    # at, a cache write's where it is dearer, and a cached read is counted above its price, never below. The sum is
    # exact, in whole numbers from each price's own ratio, since a float's sum may round a billed fraction away.
    if asked is not None and answered is not None and model == told["model"]:
        price = told["usd_per_million"]
        (inp, inq), (outp, outq) = price["input"].as_integer_ratio(), price["output"].as_integer_ratio()
        whole = -(-(asked * inp * outq + answered * outp * inq) // (inq * outq))
        cost = whole / MILLION if whole <= DEAREST * MILLION else None
    return {"api": told["api"], "deployment": told["deployment"], "model": told["model"],
            "answering_model": model if type(model) is str and MODEL.fullmatch(model) else None,
            "effort": told["effort"], "asks": asks, "input_tokens": asked, "output_tokens": answered,
            "cost_usd": cost, "seconds": seconds, "undeleted": undeleted}


def _status(reason) -> str:
    return "completed" if reason is None else "failed" if reason in FAILED else "incomplete"


def unsuited(result: dict) -> list:
    """What advice/1's schema cannot say of a Result it holds, as `$.place: problem` lines: its status is the one its
    reason gives, a read not completed holds no Finding, text or count, no more are told of than one answer holds, and
    each Finding is of one content and its Lens's and its reader's own, keyed by its own id, which no other shares,
    with one text of that id in its order. tools/check_examples.py holds every example to it, and the parser every
    Result it builds."""
    lens, found, problems = result["lens"], result["findings"], []
    reader = "%s@%s" % (result["usage"]["deployment"], result["usage"]["model"])
    if result["status"] != _status(result["reason"]):
        problems.append("$.status: not the one its reason gives")
    if result["status"] != "completed" and (found or result["texts"] or result["off_change"]):
        problems.append("$.findings: a read not completed holds Findings, texts or a count off the change")
    if len(found) + result["off_change"] > MOST:
        problems.append("$.off_change: more Findings are told of than one answer holds")
    for at, finding in enumerate(found):
        if finding["surface"]["key"] != finding["id"] or finding["source"]["lens"] != lens \
                or finding["id"].split(":")[0] != lens or finding["source"]["actor"] != reader:
            problems.append("$.findings[%d]: not keyed by its own id, or not its Lens's or its reader's own" % at)
    if len({finding["content_id"] for finding in found}) > 1:
        problems.append("$.findings: of more than one content")
    if len({finding["id"] for finding in found}) != len(found):
        problems.append("$.findings: two share an id")
    if [finding["id"] for finding in found] != [text["id"] for text in result["texts"]]:
        problems.append("$.texts: not one for each Finding, by its id and in its order")
    return problems


def _result(told: dict, reason, findings: list, texts: list, off: int, usage: dict, schemas: dict) -> dict:
    status = _status(reason)
    result = {"schema": "advice/1", "run": told["run"], "release": told["release"], "lens": told["lens"],
              "status": status, "reason": reason, "findings": findings, "texts": texts, "off_change": off, "usage": usage}
    if validate(result, schemas["advice"], schemas=schemas) or unsuited(result):
        raise ValueError("what the step was told builds no advice/1")
    return result


def unasked(told: dict, reason: str, asks: int, seconds, schemas: dict, undeleted: int = 0) -> dict:
    """The Result of a read that has no answer: over the day's ceiling, too large to ask, no key, out of time, Azure
    not reached, or a re-run's or an uncalled fallback's, which ask nobody."""
    if reason not in UNASKED:
        raise ValueError("no answer in hand is one of %s" % ", ".join(UNASKED))
    return _result(told, reason, [], [], 0, _usage(told, None, (None, None), asks, seconds, undeleted), schemas)


def _error(body) -> dict:
    """The host's own error object, or an empty one. A list of one object holding `error`, as Google's chat answers a
    fault, is that object (record 2365)."""
    if isinstance(body, list) and len(body) == 1 and isinstance(body[0], dict) and "error" in body[0]:
        body = body[0]
    error = body.get("error") if isinstance(body, dict) else None
    return error if isinstance(error, dict) else {}


def _fault(body) -> str:
    """The code of what the host's own error says, where it says one this file knows: else None."""
    code = _error(body).get("code")
    return {"content_filter": "refused", "context_length_exceeded": "too_large", "insufficient_quota": "no_credit",
            "rate_limit_exceeded": "rate_limited"}.get(code if isinstance(code, str) else None)


def out_of_credit(answer) -> bool:
    """Whether an answer says the reader's credit or quota is spent: a 402, or an error coded `insufficient_quota` at
    any status. The one test `read` and the advise step's wait both use (record 2365)."""
    return isinstance(answer, dict) and (answer.get("status") == 402 or _fault(answer.get("body")) == "no_credit")


# The error codes a transport line shows, each as a host's own documents give it at `error.code`, `.status` or `.type`:
# OpenAI's and Azure's, then Google's. Any other is `unnamed`, so no outside text reaches the log (record 2369).
FAULTS = ("content_filter", "context_length_exceeded", "insufficient_quota", "rate_limit_exceeded", "server_error",
          "invalid_prompt", "invalid_api_key", "model_not_found", "invalid_request_error", "authentication_error",
          "permission_error", "not_found_error", "rate_limit_error", "DeploymentNotFound", "INVALID_ARGUMENT",
          "FAILED_PRECONDITION", "PERMISSION_DENIED", "NOT_FOUND", "RESOURCE_EXHAUSTED", "INTERNAL", "UNAVAILABLE",
          "DEADLINE_EXCEEDED", "UNAUTHENTICATED", "CANCELLED")
STATES = ("completed", "incomplete", "failed", "cancelled", "queued", "in_progress")     # a response's, the log shows


def fault_line(told: dict, answer) -> str:
    """An answer's status, a response's state and the host's error code, as `name=value` words for the log alone:
    each a whole status or a listed code, else `absent`, `not_count` or `unnamed` (record 2369)."""
    held = answer if isinstance(answer, dict) else {}
    status, body = held.get("status"), held.get("body")
    words = ["status=" + ("absent" if "status" not in held else str(status)
                          if type(status) is int and 100 <= status <= 599 else "not_count")]
    if told["api"] == "responses":
        state = body.get("status") if isinstance(body, dict) else None
        words.append("state=" + (state if state in STATES else
                                 "absent" if not isinstance(body, dict) or "status" not in body else "unnamed"))
    error = _error(body)
    said = [error.get(name) for name in ("code", "status", "type") if type(error.get(name)) is str]
    known = [code for code in said if code in FAULTS]
    return " ".join(words + ["code=" + (known[0] if known else "unnamed" if said else "absent")])


def _responses(body: dict) -> tuple:
    """`(reason, text)` of a response of the Responses API."""
    state, details = body.get("status"), body.get("incomplete_details")
    if state in ("queued", "in_progress"):
        return "timed_out", None
    if state == "incomplete" or details is not None:
        filtered = isinstance(details, dict) and details.get("reason") == "content_filter"
        return ("refused" if filtered else "cut_short"), None
    if state != "completed" or body.get("error") is not None:
        return _fault(body) or "transport", None
    output = body.get("output") if isinstance(body.get("output"), list) else []
    items = [item for item in output if isinstance(item, dict)]
    messages = [item for item in items if item.get("type") == "message"]
    if any(item.get("status") == "incomplete" for item in items):
        return "cut_short", None            # a message cut short, or the reasoning beside it
    if any(item.get("status", "completed") != "completed" for item in items) \
            or any(item.get("role", "assistant") != "assistant" or not isinstance(item.get("content"), list)
                   for item in messages):
        return "unparsed", None             # an item unfinished, or a message unreadable or not the reader's, is none
    parts = [part for item in messages for part in item["content"]]
    if any(isinstance(part, dict) and part.get("type") == "refusal" for part in parts):
        return "refused", None
    if len(items) != len(output) or any(item.get("type") not in ("message", "reasoning") for item in items):
        return "unparsed", None             # an item of a kind not known here, a tool's call among them, is no answer
    if any(not isinstance(part, dict) or part.get("type") != "output_text" for part in parts):
        return "unparsed", None             # a part of a kind not known here is never passed over unread
    said = [part.get("text") for part in parts]
    return (None, said[0]) if len(said) == 1 and type(said[0]) is str else ("unparsed", None)


def _chat(body: dict) -> tuple:
    """`(reason, text)` of a chat completion."""
    if body.get("error") is not None:
        return _fault(body) or "transport", None
    choices = body.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        return "unparsed", None
    ended, message = choices[0].get("finish_reason"), choices[0].get("message")
    if ended == "length":
        return "cut_short", None
    if ended == "content_filter" or (isinstance(message, dict) and message.get("refusal") is not None):
        return "refused", None
    if ended != "stop" or not isinstance(message, dict) or message.get("role", "assistant") != "assistant" \
            or type(message.get("content")) is not str or message.get("tool_calls") not in (None, []) \
            or message.get("function_call") is not None or message.get("audio") is not None:
        return "unparsed", None             # a call of a tool or a sound, neither offered a reader, is a shape not read
    return None, message["content"]


def _finished(body: dict) -> bool:
    """Whether a chat completion holds its one choice, ended for a reason the API names: one that does not has not
    answered."""
    choices = body.get("choices")
    return isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict) \
        and type(choices[0].get("finish_reason")) is str and choices[0]["finish_reason"] in ENDINGS


def _empty(part) -> bool:
    """Whether an object of an answer is shown to hold no words: every field but its kind and its role is null, an
    empty text or an empty list. A field this file does not know, a reasoning's text among them, is words if it holds
    anything, and so is a text that is no text."""
    return isinstance(part, dict) and all(value in (None, "", []) for key, value in part.items()
                                          if key not in ("type", "role"))


def _silent(body: dict, api: str) -> bool:
    """Whether a read that ended was ended by a content filter and is shown to hold no words: the one read that may
    have answered no tokens. An output this file cannot read, any item but a message or any part but a text or a
    refusal is not shown to be empty."""
    if api == "responses":
        details, output = body.get("incomplete_details"), body.get("output")
        filtered = body.get("status") == "incomplete" and isinstance(details, dict) \
            and details.get("reason") == "content_filter"
        items = output if isinstance(output, list) else [None]
        return filtered and all(isinstance(item, dict) and item.get("type") == "message"
                                and isinstance(item.get("content"), list) for item in items) \
            and all(_empty(part) and part.get("type") in ("output_text", "refusal")
                    for item in items for part in item["content"])
    choice = body["choices"][0]
    message = choice.get("message")
    return choice.get("finish_reason") == "content_filter" and _empty(message)


def _whole(digits: str) -> int:
    if len(digits) >= DIGITS:
        raise ValueError("a whole number of more digits than a count or a line has")
    return int(digits)


def _once(pairs: list) -> dict:
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("a key is given twice")
    return dict(pairs)


def _answered(text: str, schemas: dict):
    """The object a reader's text is, held to advice-answer/1, or None. A key given twice is no answer: JSON would keep
    the last, and a second `findings` that is empty would make a read with findings a clean one."""
    text = text.strip(" \t\r\n")           # JSON's own whitespace: a control character before the object is no answer
    fenced = FENCED.fullmatch(text)
    try:
        answer = json.loads(fenced.group(1) if fenced else text, object_pairs_hook=_once, parse_int=_whole)
    except (ValueError, RecursionError):
        return None
    if not isinstance(answer, dict) or (isinstance(answer.get("findings"), list) and len(answer["findings"]) > MOST):
        return None             # before the validator, which would write an error for each of a million
    return answer if isinstance(answer, dict) and not validate(answer, schemas["advice-answer"], schemas=schemas) else None


def _findings(told: dict, answer: dict) -> tuple:
    actor = "%s@%s" % (told["deployment"], told["model"])
    changed, shared, findings, texts, off = set(told["changed_paths"]), {}, [], [], 0
    for said in answer["findings"]:
        path = said["file"]
        line = said["line"] if path is not None else None       # a line of no file names no place
        if path is not None and (path not in changed or not PLACE.fullmatch(path)):
            off += 1
            continue
        key = json.dumps([told["lens"], "advisory", actor, told["content_id"], path, line, said["severity"]])
        shared[key] = shared.get(key, -1) + 1
        ident = "%s:%s" % (told["lens"], hashlib.sha256(("%s#%d" % (key, shared[key])).encode()).hexdigest()[:32])
        finding = {"schema": "finding/1", "id": ident, "source": {"lens": told["lens"], "kind": "advisory", "actor": actor},
                   "surface": {"type": "annotation", "key": ident}, "category": "uncategorised",
                   "severity": said["severity"], "criterion": None, "content_id": told["content_id"]}
        if path is not None:
            finding["location"] = {"path": path} if line is None else {"path": path, "start_line": line}
        findings.append(finding)
        texts.append({"id": ident, "category": said["category"], "criterion": said["criterion"],
                      "body": ("%s\n\n%s" % (said["title"], said["message"]))[:told["characters"]]
                      .encode("utf-8", "replace").decode("utf-8")})       # a lone surrogate JSON allows is a "?"
    return findings, texts, off


def has_ended(told: dict, answer) -> bool:
    """Whether an answer has ended, and so may name the model that answered: `send` in `harness/advise.py` holds the same."""
    body = answer.get("body") if isinstance(answer, dict) else None
    known = isinstance(body, dict) and answer.get("status") == 200
    # What a response says of its tokens while it is still running, or once it is cancelled, is not what it cost:
    # only one that has ended, a response as completed or incomplete and a chat completion with its one choice's
    # reason, is priced, and any other read's cost is not known.
    ended = known and body.get("error") is None \
        and (body.get("status") in ("completed", "incomplete") if told["api"] == "responses" else _finished(body))
    return ended


def read(told: dict, answer: dict, asks: int, seconds, schemas: dict, undeleted: int = 0) -> dict:
    """The Result of what the transport returned for the last ask. `told` is the step's own: the run, the release, the
    Lens, the content id, the change's paths, the API, the deployment, the pinned model, the effort, the cap on a text
    and the prices. Only the last ask is priced, so a cost is never lower than billed only if every ask before it billed
    nothing: the step asks again only after one that was not billed, and holds that itself."""
    if type(asks) is not int or asks < 1:
        raise ValueError("an answer read was asked")
    status, body = answer.get("status"), answer.get("body")
    known = isinstance(body, dict) and status == 200
    ended = has_ended(told, answer)
    usage = body.get("usage") if ended and isinstance(body.get("usage"), dict) else {}
    names = ("input_tokens", "output_tokens") if told["api"] == "responses" else ("prompt_tokens", "completion_tokens")
    model = body.get("model") if ended else None      # one that has not answered names no model that did
    reason, text = (None, None) if not known else _responses(body) if told["api"] == "responses" else _chat(body)
    counts = _counts(usage, names, ended and _silent(body, told["api"]), thinking_cap(told))
    spent = _usage(told, model, counts, asks, seconds, undeleted)
    if not known:
        reason = "no_credit" if out_of_credit(answer) else \
            "rate_limited" if status == 429 else "no_key" if status in (401, 403) else _fault(body) or "transport"
        return _result(told, reason, [], [], 0, spent, schemas)
    if reason is None and model != told["model"]:
        reason = "not_the_model"
    found = _answered(text, schemas) if reason is None else None
    if found is None:
        return _result(told, reason or "unparsed", [], [], 0, spent, schemas)
    findings, texts, off = _findings(told, found)
    return _result(told, None, findings, texts, off, spent, schemas)


def held(data, digest, lens: str, admit: dict, schemas: dict) -> tuple:
    """`(result, None)` for Lens `lens`'s Result that `apply` may take, or `(None, code)`: its bytes taken by `digest`,
    then held to `advice/1`, to `unsuited`, and to the admitted Run's run, Release, Lens and content."""
    if not isinstance(data, bytes) or not isinstance(digest, str):
        return None, "advice_missing"
    if len(data) > LARGEST:     # delivered with a digest, so not missing: past what `apply` reads (issue 2046)
        return None, "advice_too_large"
    if digest != "sha256:" + hashlib.sha256(data).hexdigest():
        return None, "advice_digest_differs"
    try:
        result = json.loads(data.decode("utf-8"), object_pairs_hook=_once)
        bad = validate(result, schemas["advice"], schemas=schemas) or unsuited(result)
    except (ValueError, RecursionError):
        bad = True
    if bad:
        return None, "advice_invalid"
    if (result["run"], result["release"]) != (admit["run"], admit["release"]):
        return None, "advice_not_the_runs"
    if result["lens"] != lens:
        return None, "advice_not_the_lens"
    if any(found["content_id"] != admit["content_id"] for found in result["findings"]):
        return None, "advice_not_the_content"
    return result, None


def _words(text: str, parted: str) -> str:
    return re.sub(UNSHOWN, "", re.sub(parted, " ", text)).strip()


def shown(result: dict) -> dict:
    """A check run's output for a Result `held` took (decision 0224): a title and summary of codes and counts; a
    reader's words in annotations alone. One with no line, or past the fiftieth, the graver first, is counted alone."""
    findings = result["findings"]
    status = result["status"] if result["reason"] is None else "%s (%s)" % (result["status"], result["reason"])
    counts = ", ".join("%d %s" % (sum(f["severity"] == s for f in findings), s) for s in SEVERITIES)
    bodies = {text["id"]: text["body"] for text in result["texts"]}
    placed = sorted((f for f in findings if "start_line" in f.get("location", {})
                     and not re.search(UNSHOWN, f["location"]["path"])),
                    key=lambda f: SEVERITIES.index(f["severity"]))
    notes = []
    for f in placed[:ANNOTATIONS]:
        first, _, rest = bodies[f["id"]].partition("\n")
        first, rest = _words(first, PARTED + "|\t"), _words(rest, PARTED)
        line = f["location"]["start_line"]
        note = {"path": f["location"]["path"], "start_line": line, "end_line": line,
                "annotation_level": LEVEL[f["severity"]], "message": (rest or first or "(no text)")[:MESSAGE]}
        if first and rest:
            note["title"] = first[:HEADLINE]
        notes.append(note)
    summary = SUMMARY % (len(findings), len(notes), len(findings) - len(placed), len(placed) - len(notes), ANNOTATIONS)
    return {"title": "%s: %s; %d off the change" % (status, counts, result["off_change"]), "summary": summary,
            "annotations": notes}


def _lined(value) -> bool:
    return type(value) is int and 1 <= value <= 999999999


def _note(note) -> bool:
    if not isinstance(note, dict) or set(note) - {"title"} != {"path", "start_line", "end_line", "annotation_level",
                                                              "message"}:
        return False
    words = [note["message"]] + ([note["title"]] if "title" in note else [])
    return isinstance(note["path"], str) and PLACE.fullmatch(note["path"]) is not None \
        and not re.search(UNSHOWN, note["path"]) and _lined(note["start_line"]) \
        and type(note["end_line"]) is int and note["end_line"] == note["start_line"] and note["annotation_level"] in ("warning", "notice") \
        and all(isinstance(said, str) and said.strip() and not re.search(UNSHOWN, said) for said in words) \
        and len(note["message"]) <= MESSAGE and len(note.get("title", "")) <= HEADLINE and not re.search("[\n\t]", note.get("title", ""))


def showable(output) -> bool:
    """Whether a check run's output is of the form `shown` builds, and nothing beside it: codes and counts, then at
    most fifty annotations, each a path, a line, a level that is no failure and bounded words."""
    if not isinstance(output, dict) or set(output) != {"title", "summary", "annotations"}:
        return False
    notes, title, summary = output["annotations"], output["title"], output["summary"]
    summed = SUMMED.fullmatch(summary) if isinstance(summary, str) else None
    coded = CODED.fullmatch(title) if isinstance(title, str) else None
    status, _, reason = coded.group(1).partition(" (") if coded else ("", "", "")
    if coded is None or summed is None or reason[:-1] not in REASONS + ("",) or _status(reason[:-1] or None) != status:
        return False
    total, counted = int(summed.group(1)), [int(n) for n in summed.groups()]
    return total == sum(int(n) for n in coded.groups()[1:]) == sum(counted[1:4]) and counted[4] == ANNOTATIONS \
        and isinstance(notes, list) and len(notes) <= ANNOTATIONS and counted[1] == len(notes) \
        and all(_note(note) for note in notes)
