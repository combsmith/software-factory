"""A cut's fixture, `release-fixture/1`, built from the reads a session made once the cut's run ended and from the run's
`release-exchanges` artifact (issue 2659). It reads files alone, never GitHub.

The artifact names the Deployment the step recorded and the commit `next` moved off. The page of `next`'s Deployments
read after the run is held to those two, never taken by its order. Each answer keeps what the newest cut's fixture
before it keeps: its fields, its headers and what its `removed` says was taken out. A page that no longer shows the cut
as it stood, or a fixture `tools/check_release.py` refuses, stops it with a code, and nothing is written.

    python3 -m release.fixture RUN ARTIFACT READS OUT

READS is the folder of the reads, each `gh api --include`'s output, named as `READS` below; the skill
`.claude/skills/cut-a-release/SKILL.md` makes them.
"""
from __future__ import annotations

import datetime
import email.utils
import json
import pathlib
import re
import sys

from adapters import deployments, tags
from release import current
from tools import check_release, redact_trial

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
# Each read, in the order a cut's fixture keeps them, by the name of its file in READS; a status by its Deployment's id.
READS = ("run", "jobs", "log", "eval", "release", "next", "previous", "deployments", "statuses.%d", "statuses.%d",
         "eval-runs")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
TOKEN = re.compile(r"token", re.I)      # a step named for the token keeps no name, as tools/redact_trial.py drops it
JOB = "items[*].exchanges[1].response.body: "
STEPS = re.compile(r", and the name of (steps\[[0-9]+\](?: and steps\[[0-9]+\])*).*$")
NAMED = ", and the name of %s, which tools/redact_trial.py took out as lines naming a token"


class Refused(Exception):
    """The fixture cannot be built; its one argument is the code."""


def captured(text: str) -> tuple:
    """`(status, headers, body)` of `gh api --include`'s output: its status line, headers, a blank line, the body."""
    head, gap, body = text.replace("\r\n", "\n").partition("\n\n")
    lines = head.split("\n")
    if not gap or not re.fullmatch(r"HTTP/[0-9.]+ [0-9]{3}( .*)?", lines[0]):
        raise Refused("read_unreadable")
    headers = {}
    for line in lines[1:]:
        name, colon, value = line.partition(":")
        if not colon:
            raise Refused("read_unreadable")
        headers[name.strip().lower()] = value.strip()
    return int(lines[0].split(" ")[1]), headers, body


def shaped(value, shape):
    """`value` with the fields `shape`, a fixture's answer, keeps, at any depth; a list's items as all its items'."""
    if isinstance(shape, dict):
        if not isinstance(value, dict):
            raise Refused("read_unreadable")
        return {key: shaped(value[key], shape[key]) for key in shape if key in value}
    if isinstance(shape, list):
        if not isinstance(value, list) or (value and not shape):
            raise Refused("read_unreadable")
        return [shaped(item, union(shape)) for item in value]
    if isinstance(value, (dict, list)):      # where the fixture before it kept a value, an object keeps nothing of it
        raise Refused("read_unreadable")
    return value


def union(shapes: list):
    """One shape of a list's items: every field any of them keeps, at any depth."""
    dicts = [s for s in shapes if isinstance(s, dict)]
    if dicts:
        merged = {}
        for one in dicts:
            for key, value in one.items():
                merged[key] = union([merged[key], value]) if key in merged else value
        return merged
    lists = [s for s in shapes if isinstance(s, list)]
    if lists:
        items = [item for one in lists for item in one]
        return [union(items)] if items else []
    return shapes[0]


def trimmed(log: str) -> str:
    """The job's log as a fixture keeps it: the step's group, its inputs and its last line, its colours taken out."""
    lines = [ANSI.sub("", line) for line in log.replace("\r\n", "\n").split("\n")]
    said = [check_release.LOG_LINE.match(line) for line in lines]
    group = [i for i, line in enumerate(said) if line and line.group(2) == check_release.GROUP]
    if len(group) != 1:
        raise Refused("log_unreadable")
    inputs = [lines[group[0]]]
    for line, match in zip(lines[group[0] + 1:], said[group[0] + 1:]):
        if match and match.group(2).startswith("##[endgroup]"):
            break
        if match and check_release.INPUT.match(match.group(2)):
            inputs.append(line)
    step = []       # the step's own lines: up to the next step's group
    for line, match in zip(lines[group[0] + 1:], said[group[0] + 1:]):
        if match and match.group(2).startswith("##[group]"):
            break
        step.append((line, match))
    printed = [line for line, match in step if match and match.group(2).startswith(check_release.PRINTED)]
    if len(printed) != 1:
        raise Refused("log_unreadable")
    return "\n".join(inputs + printed) + "\n"


def moved(artifact: dict, repo: str, channel: str) -> tuple:
    """`(the Deployment recorded, the commit `channel` moved off, refs before the move)` as the step's exchanges say."""
    exchanges = artifact.get("exchanges") if isinstance(artifact, dict) else None
    if not isinstance(exchanges, list) or not all(isinstance(e, dict) for e in exchanges):
        raise Refused("artifact_unreadable")
    calls = [str((e.get("request") or {}).get("call")) for e in exchanges]
    posted = [e["response"].get("body") for e, call in zip(exchanges, calls)
              if call == "POST /repos/%s/deployments" % repo and e.get("response", {}).get("status") == 201]
    answered = [e.get("response", {}).get("status") for e in exchanges]
    moves = [i for i, call in enumerate(calls) if call == "PATCH /repos/%s/git/refs/tags/%s" % (repo, channel)
             and answered[i] == 200]      # a move GitHub refused moved nothing
    if len(posted) != 1 or not isinstance(posted[0], dict) or type(posted[0].get("id")) is not int or len(moves) != 1:
        raise Refused("artifact_unreadable")
    read = []       # the last read of the tags before the move, each page of it, as adapters/tags.py reads them
    for e, call, status in zip(exchanges[:moves[0]], calls, answered):
        if status != 200:
            continue
        if call == "GET " + tags.path(repo):
            read = [e["response"]["body"]]
        elif call.startswith("GET ") and tags.PAGED.fullmatch(call[4:]) and read:
            read.append(e["response"]["body"])
    refs = {r["ref"][len("refs/tags/"):]: r["object"]["sha"] for page in read for r in page
            if isinstance(r, dict) and isinstance(r.get("ref"), str) and isinstance(r.get("object"), dict)}
    if channel not in refs:
        raise Refused("artifact_unreadable")
    return posted[0]["id"], refs[channel], refs


def asked_off(artifact: dict, repo: str, own: int) -> set:
    """The Deployments but `own` whose statuses the step read after its move, as its artifact says."""
    call = re.compile(r"GET /repos/%s/deployments/([0-9]+)/statuses" % re.escape(repo))
    named = [call.fullmatch(str((e.get("request") or {}).get("call"))) for e in artifact["exchanges"]]
    return {int(m.group(1)) for m in named if m} - {own}


def built(run: int, artifact: dict, reads: pathlib.Path, folder: pathlib.Path = FIXTURES) -> dict:
    """The fixture of the cut run `run` made, from its artifact, the reads in `reads`, and the newest cut's fixture
    before it in `folder`."""
    answers = {}

    def read(name, code="read_unreadable"):
        try:
            answers[name] = captured((reads / (name + ".txt")).read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            raise Refused(code) from None

    for name in ("run", "jobs", "log", "eval", "eval-runs", "deployments"):
        read(name)
    body = lambda name: _json(answers[name][2])
    log = trimmed(answers["log"][2])
    said = [check_release.LOG_LINE.match(line).group(2) for line in log.splitlines()]
    printed = _json(said[-1], "log_unreadable")
    asked = {m.group(1).lower(): m.group(2) for m in map(check_release.INPUT.match, said) if m}
    writes = printed.get("writes") if isinstance(printed, dict) else None
    if [w[0] if isinstance(w, list) and len(w) == 3 else None for w in writes or []] != ["create", "move"]:
        raise Refused("no_cut")
    version, channel, commit = writes[0][1], writes[1][1], writes[1][2]
    template = template_for(version, folder)
    repo = template["repo"]
    api, shape = "/repos/%s" % repo, template["items"][0]["exchanges"]
    try:
        own, off, refs = moved(artifact, repo, channel)
    except (LookupError, TypeError, AttributeError):
        raise Refused("artifact_unreadable") from None
    previous = current.resolve(off, refs)
    page = body("deployments")
    # As the step reads it: a page past the four asked is no newest page.
    earlier = 'rel="prev"' in answers["deployments"][1].get("link", "")      # a page after the first
    if not isinstance(page, list) or len(page) > deployments.PAGE or earlier:
        raise Refused("read_unreadable")
    if len(page) < deployments.PAGE and 'rel="next"' in answers["deployments"][1].get("link", ""):
        raise Refused("read_unreadable")      # the step asks for four: a shorter page with more after it is not its read
    listed, off_id = deployments.pair(page, own, off)
    if listed is None or printed.get("deployments") != [own]:      # the log's own line names the same one
        raise Refused("own_unlisted")
    if page[0].get("id") != own:
        raise Refused("next_moved_since")
    if off_id is None or previous is None or asked_off(artifact, repo, own) - {off_id}:
        raise Refused("off_unlisted")      # where the step read the statuses of one moved off, it is that one
    for name in ("release", "next", "previous"):
        read(name)
    for ident in (own, off_id):
        read("statuses.%d" % ident, "statuses_unread")
        found = body("statuses.%d" % ident)
        linked = answers["statuses.%d" % ident][1].get("link", "")      # a page beside another is not the whole list
        if not isinstance(found, list) or len(found) >= deployments.LISTED \
                or 'rel="next"' in linked or 'rel="prev"' in linked:
            raise Refused("read_unreadable")
    job = (body("jobs").get("jobs") or [{}])[0] if isinstance(body("jobs"), dict) else {}
    ran = body("eval")
    if not isinstance(job, dict) or not isinstance(ran, dict) or not isinstance(body("run"), dict):
        raise Refused("read_unreadable")
    listing = "deployments?environment=%s&per_page=%d" % (deployments.ENVIRONMENTS["next"], deployments.PAGE)
    calls = ["actions/runs/%d" % run, "actions/runs/%d/jobs" % run, "actions/jobs/%s/logs" % job.get("id"),
             "actions/runs/%s" % ran.get("id"), "git/ref/tags/" + version, "git/ref/tags/" + channel,
             "git/ref/tags/" + previous, listing, "deployments/%d/statuses" % own, "deployments/%d/statuses" % off_id,
             "actions/workflows/%s/runs?head_sha=%s" % (ran.get("workflow_id"), commit)]
    names = list(READS[:8]) + ["statuses.%d" % own, "statuses.%d" % off_id, READS[10]]
    exchanges, dropped = [], []
    for i, (name, call) in enumerate(zip(names, calls)):
        status, headers, text = answers[name]
        kept = {key: headers[key] for key in shape[i]["response"]["headers"] if key in headers}
        if i == 2:
            kept_body = log
        else:
            kept_body = shaped(_json(text), shape[i]["response"]["body"])
        if i == 1:
            for n, step in enumerate(kept_body["jobs"][0].get("steps", [])):
                if TOKEN.search(str(step.get("name", ""))):
                    del step["name"]
                    dropped.append("steps[%d]" % n)
        was = shape[i]["request"]["call"]
        said_as = was[was.rfind(" ("):] if " (" in was else ""      # how the fixture before it says it was read
        exchanges.append({"request": dict(shape[i]["request"], call="GET %s/%s%s" % (api, call, said_as)),
                          "response": {"status": status, "headers": kept, "body": kept_body}})
    if any(e["response"]["status"] != 200 for e in exchanges):
        raise Refused("read_unreadable")
    dates = [email.utils.parsedate_to_datetime(e["response"]["headers"]["date"]) for e in exchanges
             if "date" in e["response"]["headers"]]
    if len(dates) != len(exchanges) or any(d.tzinfo is None for d in dates):
        raise Refused("read_unreadable")
    finished = body("run")
    if finished.get("status") != "completed":
        raise Refused("run_unfinished")
    ended = datetime.datetime.strptime(finished["updated_at"], "%Y-%m-%dT%H:%M:%SZ")
    ended = ended.replace(tzinfo=datetime.timezone.utc)
    if min(dates) <= ended:      # a read in the second the run ended cannot be told from one before it ended
        raise Refused("read_too_soon")
    newest = body("statuses.%d" % own)
    if newest and not isinstance(newest[0]["state"], str):
        raise Refused("read_unreadable")      # a state of null is unreadable, not a move of next
    if not newest or newest[0]["state"] != "success":      # after read_too_soon; a status with no state is unreadable
        raise Refused("next_moved_since")      # its own newest status is not success: next has moved again
    at = min(dates).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    removed = named(template["removed"], dropped)
    item = {"item": "cut_and_move_of_next", "run": run, "asked": asked, "printed": printed,
            "conclusion": body("run").get("conclusion"), "read_at": at, "exchanges": exchanges}
    return {"schema": "release-fixture/1", "version": version, "repo": repo, "items": [item], "removed": removed}


def named(removed: list, dropped: list) -> list:
    """`removed`, its job's entry naming the steps `dropped`, whatever steps the fixture before it named, or none."""
    if dropped and not any(said.startswith(JOB) for said in removed):
        raise Refused("removed_unmatched")      # no entry to say the steps that lost their names
    steps = " and ".join(dropped)
    kept = []
    for said in removed:
        was = STEPS.search(said) if said.startswith(JOB) else None
        if was and was.group(1) == steps:
            kept.append(said)      # the same steps: the words of the fixture before it stand
        elif said.startswith(JOB):
            kept.append(STEPS.sub("", said) + (NAMED % steps if dropped else ""))
        else:
            kept.append(said)
    return kept


def _json(text: str, code: str = "read_unreadable"):
    try:
        return json.loads(text)
    except ValueError:
        raise Refused(code) from None


def template_for(version: str, folder: pathlib.Path = FIXTURES) -> dict:
    """The newest cut's fixture in `folder` below `version`."""
    found = [json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("cut.v*.json")]
    below = [f for f in found if () < current.version(f.get("version")) < current.version(version)]
    if not below:
        raise Refused("no_template")
    return max(below, key=lambda f: current.version(f["version"]))


def main(argv, folder: pathlib.Path = FIXTURES) -> int:
    if len(argv) != 4 or not re.fullmatch(r"[0-9]+", argv[0]):
        print("usage: python3 -m release.fixture RUN ARTIFACT READS OUT", file=sys.stderr)
        return 2
    run, artifact, reads, out = int(argv[0]), pathlib.Path(argv[1]), pathlib.Path(argv[2]), pathlib.Path(argv[3])
    try:
        try:
            given = json.loads(artifact.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            raise Refused("artifact_unreadable") from None
        try:
            fixture = built(run, given, reads, folder)
        except (LookupError, TypeError, AttributeError, ValueError):      # a read not of the shape GitHub answers
            raise Refused("read_unreadable") from None
        said = []
        fixture = redact_trial.redact_json(fixture, said)
        if said:
            raise Refused("credential_shaped")
        problems = check_release.fixture_problems(fixture, out.name)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            raise Refused("fixture_refused")
        with open(out, "x", encoding="utf-8") as written:      # never over a file
            written.write(json.dumps(fixture, indent=2, ensure_ascii=False) + "\n")
    except Refused as refused:
        print(json.dumps({"refused": refused.args[0]}))
        return 1
    except FileExistsError:
        print(json.dumps({"refused": "fixture_exists"}))
        return 1
    print(json.dumps({"written": str(out), "version": fixture["version"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
