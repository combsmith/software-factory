"""A Run's outcome, `outcome/1`, read from its artifact, for a Run that did not succeed and for no other (design section
3.10, decisions 0039 and 0049).

The outcome is the artifact named `outcome` the run lists, a zip of one file, `outcome.json`, a few bytes long. It is
downloaded through the transport's one redirect, to GitHub's artifact storage (decision 0045, the Maintainer's ruling on
#192), and bounded at every step: the size the listing gives, the bytes downloaded, the file's size in the zip
and the bytes read out of it. Its digest, where the listing gives one, is checked against the bytes. The file is held
to `outcome/1` and must name the Run whose artifact it is.

A Run that left no outcome, as a killed one does, is read whole with none, and so is one whose outcome is past its
retention: that is a fact, and what it means is the Kernel's (decision 0049 and design section 3.10). An outcome not yet
listed just after its Run completed reads the same, until the next pass lists it: a failed Run then counts as an
attempt for that pass, on the safe side. What cannot be read, two of the name,
a zip of anything else, or a file that is not `outcome/1` of this Run, is not whole: the Kernel defers, and never reads
it as no attempt. A failed Run's file that names no fault contradicts itself, and is not whole either. The zip's file is
read only stored or deflated, the two ways whose output Python bounds as it reads.
"""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import re
import zipfile
import zlib

from adapters.github import PASSED, STORED, Answered, download, raw, request
from tools.jsonschema_lite import validate

NAME = "outcome"           # the artifact a Run's final step uploads
MEMBER = "outcome.json"    # its one file
ZIPPED = 64 * 1024         # bytes the zip may be, as listed and as downloaded
HELD = 4 * 1024            # bytes the file may be, as the zip says and as read out of it
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
SCHEMA = json.loads((pathlib.Path(__file__).resolve().parent.parent / "schemas" / "outcome.schema.json").read_text())
# The record a Run's `apply`, or the approving act, uploads: what it wrote, as read back, which reconciliation matches
# each write a Factory identity made to (decision 0061). Larger than an outcome: it holds each Finding posted.
APPLIED = "applied"
APPLIED_MEMBER = "applied.json"
APPLIED_MOST = 256 * 1024
SCHEMAS = {p.name[: -len(".schema.json")]: json.loads(p.read_text())
           for p in sorted((pathlib.Path(__file__).resolve().parent.parent / "schemas").glob("*.schema.json"))}


# An `applied/1` past the artifact retention: what its Run recorded can no longer be read (issue 346).
EXPIRED = object()

def _listed(transport, repo: str, github_id: int, seen=None, name: str = NAME, fresh: bool = False, passing=None):
    """The one artifact named `name`, `outcome` unless asked, the run lists, None if it lists none, or False if the list
    cannot be read. `seen`, where given, is handed the list's answer, so the caller can record what the read cost.
    `fresh` asks for the list uncached, as the records port asks for its own (decision 0036)."""
    answer = transport.send(request("GET", "/repos/%s/actions/runs/%d/artifacts?name=%s&per_page=100"
                                    % (repo, github_id, name), headers={"Cache-Control": "no-cache"} if fresh else None))
    if answer["status"] != 200 or not isinstance(answer["body"], dict):
        raise Answered(answer["status"], "the artifacts of run %d" % github_id, listing=True)
    if seen is not None:
        seen(answer)
    listed, total = answer["body"].get("artifacts"), answer["body"].get("total_count")
    if not isinstance(listed, list) or not isinstance(total, int) or isinstance(total, bool) or total != len(listed):
        if passing is not None:
            passing.append(github_id)
        return False
    named = [a for a in listed if isinstance(a, dict) and a.get("name") == name]
    if len(named) != len(listed) and passing is not None:
        passing.append(github_id)
    if len(named) != len(listed) or len(named) > 1:
        return False
    return named[0] if named else None


def _member(zipped: bytes, member: str = MEMBER, held: int = HELD):
    """The bytes of the zip's one file, `member`, `outcome.json` unless asked, at most `held` of them, or None if the zip
    holds anything else or cannot be read."""
    try:
        with zipfile.ZipFile(io.BytesIO(zipped)) as archive:
            files = archive.infolist()
            # One file, by name, stored or deflated, and no larger than the bound as the zip gives it, or it is never
            # opened. An encrypted one Python refuses to open, and a zip that under-states the file fails its check.
            if len(files) != 1 or files[0].filename != member \
                    or files[0].compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) \
                    or files[0].file_size > held:
                return None
            with archive.open(files[0]) as opened:
                return opened.read(held)
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, ValueError, NotImplementedError, RuntimeError):
        return None


def read(transport, repo: str, github_id: int, seen=None, name: str = NAME, member: str = MEMBER,
         zipped_most: int = ZIPPED, held_most: int = HELD, required: bool = False, expired=None,
         fresh: bool = False, passing=None) -> tuple:
    """`(bytes, whole)` of the one file of the one artifact named `name` the run GitHub numbers `github_id` lists, read
    in the bounds given: None and whole for a run that lists none, or one past its retention; None and not whole for
    what cannot be read, and for a run that lists none where one is `required`. `outcome`'s bounds unless asked; a
    wider `zipped_most` is downloaded under `PASSED`. `expired`, a list, is told when the artifact is past its
    retention, so that a caller can tell it from one never uploaded (issue 346). `fresh` asks for the list uncached."""
    found = _listed(transport, repo, github_id, seen, name, fresh, passing)
    if found is None:
        return None, not required
    if found and found.get("expired") is True:
        if expired is not None:
            expired.append(github_id)
        return None, True
    ident, size, digest = (found or {}).get("id"), (found or {}).get("size_in_bytes"), (found or {}).get("digest")
    shaped = bool(found) and found.get("expired") is False and isinstance(ident, int) and not isinstance(ident, bool) \
        and ident > 0 and isinstance(size, int) and not isinstance(size, bool) and size > 0 \
        and (digest is None or isinstance(digest, str) and DIGEST.fullmatch(digest) is not None)
    if found and not shaped and passing is not None:
        passing.append(github_id)
    if not shaped or size > zipped_most:
        return None, False
    bound = STORED if zipped_most <= STORED else PASSED
    answer = transport.send(download("/repos/%s/actions/artifacts/%d/zip" % (repo, ident), bound))
    if answer["status"] != 200 or not isinstance(answer["body"], str):
        raise Answered(answer["status"], "the artifact of run %d" % github_id)
    zipped = raw(answer["body"])
    if len(zipped) != size or (digest is not None and digest != "sha256:" + hashlib.sha256(zipped).hexdigest()):
        if passing is not None:
            passing.append(github_id)
        return None, False
    held = _member(zipped, member, held_most)
    return held, held is not None


ADVICE_COST = "advice-cost"                 # the artifact the advise step's cost is uploaded as (decision 0224)
ADVICE_COST_MEMBER = "advice-cost.json"     # its one file, read in the outcome's own bounds


def advice_cost(transport, repo: str, github_id: int, run: str, attempt: int, seen=None) -> tuple:
    """`(cost, whole)` of the review Run GitHub numbers `github_id` and the Factory names `run`, at its `attempt`: its `advice-cost/1`
    as `{asks, cost_usd}`, or None. It is read as an outcome is, one small file in the same bounds, through the same
    requests, and never a Lens's Result. None for a Run that left none, one past its retention, and one that cannot be
    read, is over the bounds, breaks its schema or is another Run's or another attempt's, as a re-run may list: whatever the reason, the pass counts a cost it
    does not hold at the worst case, so None is never nought. `whole` is true for a cost read and for nothing to
    read, and false for something that could not be read; it says nothing of the run records, and is never a reason to
    defer. A list GitHub does not answer raises
    `Unanswered`, as an outcome's does."""
    held, whole = read(transport, repo, github_id, seen, ADVICE_COST, ADVICE_COST_MEMBER)
    if held is None:
        return None, whole

    def once(pairs: list) -> dict:
        if len({key for key, _ in pairs}) != len(pairs):
            raise ValueError("a key is given twice")        # JSON would keep the last of them, whatever the first said
        return dict(pairs)
    try:
        record = json.loads(held.decode("utf-8"), object_pairs_hook=once)
    except (ValueError, RecursionError):
        record = None
    if not isinstance(record, dict) or validate(record, SCHEMAS["advice-cost"]) or record["run"] != run \
            or type(attempt) is not int or record["attempt"] != attempt:
        return None, False      # the validator refuses NaN and the infinities as no finite number
    return {"asks": record["asks"], "cost_usd": record["cost_usd"]}, True


def outcome(transport, repo: str, github_id: int, run: str, seen=None, started=None, reset=None) -> tuple:
    """`(outcome, whole)` of the Run GitHub numbers `github_id` and the Factory names `run`: the fault its outcome
    names, None for a Run that left none, and whether it was read whole. `seen` is handed the list's answer,
    `started` whether the Run's Engine step started, where its outcome says (issue 757), and `reset` when GitHub's
    limit resets, where it says (issue 838)."""
    held, whole = read(transport, repo, github_id, seen)
    if held is None:
        return None, whole
    try:
        record = json.loads(held.decode("utf-8"))
    except (ValueError, RecursionError):
        # A body nested deeper than Python parses is no outcome, never an error that ends the pass.
        record = None
    # One that names no fault, from a Run that failed after its act, as at a hung upload, is whole: no outcome, an
    # attempt (decisions 0049, 2210; issue 2237).
    if not isinstance(record, dict) or validate(record, SCHEMA) or record["run"] != run:
        return None, False
    if started is not None and "engine_started" in record:
        started.append(record["engine_started"])
    if reset is not None and "github_reset" in record:
        reset.append(record["github_reset"])
    return record["outcome"], True


def applied(transport, repo: str, github_id: int, run: str, seen=None, required: bool = False, fresh: bool = False,
            passing=None) -> tuple:
    """`(applied/1, whole)` of the Run GitHub numbers `github_id` and the Factory names `run`: None and whole for a Run
    that uploaded none, as one that wrote nothing or was killed; None and not whole for one that cannot be read, is not
    `applied/1` or is another Run's, so that reconciliation is short and never matches a write to it (decision 0061).
    Read as the outcome is: bounded at every step, its digest checked. The archive is held to an outcome's bound and
    downloaded under `STORED`, since `PASSED` is a pass record's alone; only the file in it may be larger, as JSON
    zipped is (issue 329). `required`, for a Run that succeeded, which uploads one whatever it wrote: one that lists
    none was deleted, and is not whole (decision 0069). One past its retention is `EXPIRED`, whole: it recorded what
    can no longer be read, and its Lens's review is asked for again (issue 346). `fresh` asks for the list uncached, for
    a look that a second look must not find answered from the first's (issue 709)."""
    told = []
    held, whole = read(transport, repo, github_id, seen, APPLIED, APPLIED_MEMBER, ZIPPED, APPLIED_MOST, required,
                       expired=told, fresh=fresh, passing=passing)
    if told:
        return EXPIRED, True
    if held is None:
        return None, whole
    try:
        record = json.loads(held.decode("utf-8"))
    except (ValueError, RecursionError):
        return None, False
    if not isinstance(record, dict) or validate(record, SCHEMAS["applied"], schemas=SCHEMAS) or record["run"] != run:
        return None, False
    return record, True
