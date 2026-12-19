"""The dated outcome files (design section 8.7, decision 1687): which dates are due, and a date's file as text.
Pure, and given nothing from the control room."""
from __future__ import annotations

import datetime
import json

from controller import outcomes
from controller.shared import Refused, errors, moment

# A stage's folder, and the days from the item's date until its file may be written.
STAGES = {"close": ("view/outcomes", 1), "later": ("view/later", 61)}
# A day is read this long after it ends: a search may lag, and a file is written once.
MARGIN = datetime.timedelta(hours=6)
# The days after a date, in `ready`'s measure, past which its Runs' records may have expired (design section 8.7): such a
# date is not walked, and its caller tells it by PAST_RETENTION (issue 2025).
HORIZON, PAST_RETENTION = 89, "past_retention"
# The day, in the same measure, from which a date past the walk's bound calls a person before the horizon (decision 2033).
EXPIRING = 76


def _day(text):
    try:
        day = datetime.datetime.strptime(text, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return day if day.isoformat() == text and text[:2] == "20" else None     # the one form, as the schema's


def ready(stage: str, date: str, now: str) -> bool:
    """Whether `date`'s file may be written at `now`; never for what is no date or time."""
    day, at = _day(date), moment(now)
    if day is None or at is None:
        return False
    return ((at - MARGIN).date() - day).days >= STAGES[stage][1]


def _past(date: str, now: str) -> bool:
    """Whether a date `ready` holds due at `now` is past the horizon."""
    return ((moment(now) - MARGIN).date() - _day(date)).days > HORIZON


def expiring(date: str, now: str) -> bool:
    """Whether `date` is on its day EXPIRING or later at `now` and not past the horizon; never for what is no date or
    time."""
    day, at = _day(date), moment(now)
    return day is not None and at is not None and EXPIRING <= ((at - MARGIN).date() - day).days <= HORIZON


def _range(stage: str, now: str, first: str, last: str) -> list:
    start, end = _day(first), _day(last)
    if start is None or end is None:
        return []
    days = [(start + datetime.timedelta(days=n)).isoformat() for n in range((end - start).days + 1)]
    return [day for day in days if ready(stage, day, now)]


def due(stage: str, now: str, first: str, last: str) -> list:
    """The dates from `first` to `last`, both counted, whose file may be written at `now` and that are not past the
    horizon, oldest first."""
    return [day for day in _range(stage, now, first, last) if not _past(day, now)]


def past(stage: str, now: str, first: str, last: str) -> list:
    """The dates from `first` to `last` that would be due at `now` but are past the horizon, oldest first: none is
    walked, and the caller tells each by PAST_RETENTION."""
    return [day for day in _range(stage, now, first, last) if _past(day, now)]


def path(stage: str, date: str) -> str:
    if _day(date) is None:
        raise Refused("finding-outcome: a file named for no date")
    return "%s/%s.jsonl" % (STAGES[stage][0], date)


def _stated(line):
    events = line["events"] and [dict(event, lenses=sorted(event["lenses"], key=_verdict)) for event in line["events"]]
    return dict(line, findings=sorted(line["findings"], key=lambda finding: finding["finding"]), events=events)


def _verdict(verdict):
    return verdict["lens"], verdict["verdict"], verdict["unmapped"]


def file(stage: str, date: str, lines: list, whole: bool):
    """`date`'s file: a line to an item, by repo and number. None unless every read was whole: a file is written
    once, so a short read would stand for good. A whole day with no item is an empty file."""
    if whole is not True:
        return None
    if _day(date) is None or not isinstance(lines, list):
        raise Refused("finding-outcome: no date, or no list of lines")
    for line in lines:
        problems = errors(line, "finding-outcome") or outcomes.unsuited(line)
        if problems:
            raise Refused("finding-outcome: %s" % "; ".join(problems))
        if (line["stage"], line["date"]) != (stage, date):
            raise Refused("finding-outcome: a line of another stage or date")
    keys = [(line["item"]["repo"], line["item"]["number"]) for line in lines]
    if len(set(keys)) != len(keys):
        raise Refused("finding-outcome: an item is given twice")
    ordered = sorted(lines, key=lambda line: (line["item"]["repo"], line["item"]["number"]))
    return "".join(json.dumps(_stated(line), sort_keys=True, separators=(",", ":")) + "\n" for line in ordered)


def files(stage: str, now: str, days: dict) -> tuple:
    """Each file to write at `now`, path to text, from `days`: a date to its `(lines, whole)`; and the dates
    refused, which cost no other date its file. A date with no file, not past the horizon, is tried later."""
    found, refused = {}, []
    for date in sorted(date for date in days if ready(stage, date, now) and not _past(date, now)):
        lines, whole = days[date]
        try:
            text = file(stage, date, lines, whole)
        except Refused:
            refused.append(date)
            continue
        if text is not None:
            found[path(stage, date)] = text
    return found, refused
