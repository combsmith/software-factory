"""The item read again by a Run's own credential, as the pass reads it, for `apply` and the approving act (decisions
0054 and 0055): the facts, the head commit the snapshot was held to, the run records and the context.

The run records are the records port's list of the Role workflow files, counted by the pass's own token's account;
the Pause is `FACTORY_PAUSED` on the org and on the item's repo; the facts are the facts port's snapshot of the pull
request, with the accounts `controller/1` holds, the App that opens pull requests (issue 295), whether the run
records were read whole and what the item's Lenses recorded in them (`adapters/applied.py`), and how the issue it was
opened for stands, as the pass joins it (decision 0232). The context is built from
them by `controller/pass_.context_of`, as one pass builds it, with no pass records before, so `passes_since` is
unreadable, which defers nothing. What cannot be read raises, named by its stage (`harness/shared.unread`), a fault of
a read's own code as a read GitHub did not answer, and the job that asked records whose fault it was. The Pause's port
raises nothing: a Pause it could not read is the context's, unless the job asks for it by name, and then it is raised
as a read of the `pause` stage, its part the port's (decision 0192)."""
from __future__ import annotations

from adapters import applied, facts as facts_, issues as issues_, pause as pause_, pull, records, timeline
from adapters.github import Unanswered
from controller import issue_holds, pass_, reads as reads_
from harness import shared


def _parted(err: Exception, part: str) -> Exception:
    err.part = part
    return err


def issue_stood(transport, config: dict, home: str, facts: dict, who) -> dict:
    """`facts`, with how the issue the Factory opened the pull request for stands, as the pass joins it (decision 0232,
    issue 964): issue N read by the issues port's `stood`, its state and its own label events told by `who`, the account
    reader the pull request was read with, and `issue_stands` filled by `controller/issue_holds.join`, so by the Kernel's
    `stands`. One that cannot be read, or that moved while read, gives null, and the Kernel defers the act. A pull
    request opened for no issue asks nothing."""
    number = issue_holds.opened_for(facts)
    if number is None:
        return facts
    try:
        stood = {number: issues_.stood(transport, home, number, who)}
    except Unanswered:
        stood = {}
    return issue_holds.join([{"facts": facts}], stood, pass_.issue_config(config["kernel"]))[0]["facts"]


def held(record) -> dict:
    """What the pass record that admitted the Run already read of the Runs' outcomes, for the records port to keep and
    not read again: `kept` and `engines`, as a pass keeps them from the records before it (`records.known` and
    `records.engines`), from that one record; none from what is not a `pass/1` record. An outcome is written once, by
    its attempt's last step, so one the pass read stands for that attempt; a Run that ended after the pass, or whose
    outcome the pass read as none, is read as before. So a Run reads the outcomes of the Runs that failed since its
    pass, not of every Run that ever failed."""
    if not isinstance(record, dict) or shared.errors(record, "pass"):
        return {"kept": {}, "engines": {}}
    return {"kept": records.known([record]), "engines": records.engines([record])}


def floor(transport, home: str, number: int, now: str, record=None, pulled=None):
    """Where this item's read of the run list may stop (issue 1742): the earliest of its creation less `LIFE`, now less
    `BEHIND`, and the unnamed Runs' creations `record` lists, as they are (decisions 1794, 1822). None where any is
    unread."""
    try:
        made = pull.read(transport, home, number)
    except Unanswered:
        return None
    if pulled is not None and isinstance(made, dict):
        pulled.update(made)
    created, seen = made.get("created_at") if isinstance(made, dict) and made.get("number") == number else None, []
    if record is not None:
        valid = isinstance(record, dict) and not shared.errors(record, "pass")
        seen = record["context"].get("unidentified_runs") if valid else None
        if not isinstance(seen, list):
            return None
    return records.floor([created], now, [u.get("created_at") if isinstance(u, dict) else None for u in seen])


def item(transport, config: dict, number: int, now: str, clock, name_pause: bool = False, record=None,
         told=None) -> tuple:
    """`(facts, head, runs, context)` of pull request `number` of the home repo, read through `transport`. `config` is
    `controller/configuration.load`'s; `clock` gives the facts' `read_at`, `now` the time the context is built at. With
    `name_pause`, a Pause that is unreadable because the port could not read a scope is raised, named by that scope's
    part, the org's before the repo's; a scope that pauses, or a value that is no Pause, is the context's as before.
    `record`, the admitting pass record, gives the outcomes it read, not read again (`held`); `told`, `told_of`'s."""
    controller = config["controller"]
    home, branch = controller["home"]["repo"], controller["home"]["branch"]
    pulled, contracts = {}, {}
    with shared.staged("pull"):     # its own read, named apart from the run list's (decision 0187)
        bottom = floor(transport, home, number, now, {} if record is None else record, pulled)
    with shared.staged("run_records"):
        listed = records.runs(transport, home, branch, facts_.run_files_of(controller), facts_.dispatcher_of(controller),
                              began={}, on={"repo": home, "type": "pull_request", "number": number}, **held(record),
                              floor=bottom)
    identities, approver, lenses, factory = facts_.accounts_of(controller)
    who = timeline.Accounts(transport, home, approver, lenses, factory, facts_.queue_of(controller))
    with shared.staged("lens_records"):
        found = applied.recorded(transport, home, listed, [number], set(config["kernel"]["required_lenses"]["model"]),
                                 config["authority"])
    with shared.staged("opened_records"):
        opened = applied.opened(transport, home, listed, facts_.opener_role(config["kernel"]))
    with shared.staged("snapshot"):
        facts, _, head = facts_.snapshot(transport, home, number, identities, who, listed.get("complete") is True, clock,
                                         with_head=True, opener=facts_.opener_of(controller, config["kernel"], config["apps"]),
                                         recorded=found[number], opened=opened, contracts=contracts)
    with shared.staged("issue_stood"):    # one not answered gives null; a fault of its own code is named (0187)
        facts = issue_stood(transport, config, home, facts, who)
    unread = []
    with shared.staged("pause"):
        if name_pause:
            paused, unread = pause_.explained(transport, home.split("/")[0], [home])
        else:
            paused = pause_.read(transport, home.split("/")[0], [home])
    with shared.staged("context"):     # no read: built from what the reads gave, and named as they are (decision 0187)
        rules = reads_.configured(controller)
        listed_, _, runs, _, _, _, context = pass_.context_of(listed, paused, [home], rules, now)
    if not listed_:
        with shared.staged("run_records"):
            raise Unanswered("the run records cannot be read")
    if unread and context["paused"] is None:
        with shared.staged("pause"):
            raise _parted(Unanswered("the Pause cannot be read"), unread[0])
    if told is not None:
        told.update(told_of(pulled, facts, head, home, number, listed, contracts))
    return facts, head, runs, context


def told_of(pulled: dict, facts: dict, head: str, home: str, number: int, listed: dict, contracts: dict) -> dict:
    """A fix's work from the one read: the head's branch, None unless `pulled`, the floor's read, was this pull
    request at the snapshot's head in the home repo; that head; the facts; the run list; the number; the contract kept."""
    ref = pulled.get("head") if pulled.get("number") == number else None
    same = isinstance(ref, dict) and ref.get("sha") == head and isinstance(ref.get("repo"), dict) \
        and (ref.get("repo") or {}).get("full_name") == home
    return {"branch": ref.get("ref") if same else None, "branch_head": head, "facts": facts, "runs": listed,
            "number": number, "judged": contracts.get("approved")}
