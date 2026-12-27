"""The outcome job's read step (issue 2004): `python3 -m adapters.outcome_step [FIRST LAST]`.

It reads each due date's `close` lines through `controller/outcome_job.derived`, under the job's own token,
`GITHUB_TOKEN`, with reads alone, and writes the `outcome-handoff/1` it gives to HANDOFF in the folder it runs in. It
prints one `DATE code` line for each date skipped, then its own code. Given no dates it reads the TRAILING days ending
yesterday; given two, each a date as `controller/days.py` names a file, the first not after the last. With no
arguments, the dates are FIRST and LAST of its environment where set: a workflow's step runs a module bare. Nothing is
written to the view yet: the publish step waits on the view App (issue 1686). A date skipped for any code but
`past_bound` or `past_retention` fails the step, so its workflow calls a person (decision 2033)."""
from __future__ import annotations

import datetime
import json
import os
import pathlib
import sys
import time

from adapters import facts, timeline
from adapters.github import Live
from controller import configuration, days, outcome_job, outcome_reads
from controller.shared import Refused

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOKEN = "GITHUB_TOKEN"
DATES = ("FIRST", "LAST")       # a dispatch's dates, which a workflow hands on by the step's env
HANDOFF = "outcome-handoff.json"
TRAILING = 3        # the days read when none are given, ending yesterday
WAITS = (outcome_reads.PAST_BOUND, days.PAST_RETENTION)   # a later walk may read the one; no read mends the other


def _utc(clock) -> str:
    return datetime.datetime.fromtimestamp(int(clock()), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def trailing(now: str) -> tuple:
    """`(first, last)`: the TRAILING days ending the day before `now`'s."""
    last = datetime.datetime.strptime(now[:10], "%Y-%m-%d").date() - datetime.timedelta(days=1)
    return (last - datetime.timedelta(days=TRAILING - 1)).isoformat(), last.isoformat()


def _dates(argv: list):
    """`(first, last)` as given, `()` for none, or None where they are not two dates `days.path` names a file by."""
    if not argv:
        return ()
    try:
        return tuple(argv) if len(argv) == 2 and all(days.path(outcome_reads.STAGE, d) for d in argv) \
            and argv[0] <= argv[1] else None
    except Refused:
        return None


def read(transport, config: dict, now: str, first: str, last: str, sleep) -> dict:
    """The handoff of `first` to `last` at `now`, read through `transport` as `config` names the home repo, its Runs
    and its Lenses."""
    controller, kernel = config["controller"], config["kernel"]
    home = controller["home"]["repo"]
    _, approver, lenses, factory = facts.accounts_of(controller)
    who = timeline.Accounts(transport, home, approver, lenses, factory, facts.queue_of(controller))
    return outcome_job.derived(transport, home, controller["home"]["branch"], facts.run_files_of(controller),
                               facts.dispatcher_of(controller), controller["workflows"]["poller"], kernel["owner_role"],
                               list(kernel["required_lenses"]["model"]), who, now, first, last, sleep)


def main(argv=None, environ=None, base=None, clock=time.time, sleep=time.sleep, connect=Live, root=ROOT) -> int:
    """The step: 0 when it wrote the handoff and no date was skipped for a fault or is past the bound in its last
    days, 1 otherwise, 2 for unreadable arguments. No fault's text, path or token is printed."""
    argv = sys.argv[1:] if argv is None else argv
    environ = os.environ if environ is None else environ
    argv = argv or [environ[name] for name in DATES if environ.get(name)]
    given = _dates(argv)
    out = pathlib.Path.cwd() if base is None else pathlib.Path(base)
    if given is None:
        print("usage: python3 -m adapters.outcome_step [FIRST LAST], each a date as YYYY-MM-DD; nothing was read")
        return 2
    token = environ.get(TOKEN)
    if not isinstance(token, str) or not token:
        print("token_unreadable")
        return 1
    if os.path.lexists(os.path.join(str(out), HANDOFF)):
        print("handoff_there")      # a file is written once, never over another
        return 1
    try:
        now = _utc(clock)
        first, last = given or trailing(now)
        document = read(connect(token), configuration.load(root, "", "controller"), now, first, last, sleep)
        with open(os.path.join(str(out), HANDOFF), "x") as file:
            json.dump(document, file, sort_keys=True)
    except Refused:
        code = "handoff_refused"
    except Exception:       # a message could quote what GitHub answered: a code alone
        code = "read_failed"
    else:
        lines = outcome_job.told(document, {}, [])
        print("\n".join(lines + ["read"]))
        return 1 if any(skip["code"] not in WAITS for skip in document["skipped"]) else 0
    print(code)
    return 1


if __name__ == "__main__":
    sys.exit(main())
