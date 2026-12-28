"""An issue's Run's item read again, and the `work` `apply`'s `job` gives a push and an opening (issue 838).

`issue` reads the issue as the pass does (`controller/__main__.py`), through the Run's own credential (decision 0064):
the Runs on it, held to the pass record that admitted the Run (`harness/reread.held`), the issues port's facts and
the branch they tell, the Pause, and the context with no records before. That record is the one before for the
closing references' spans; with none, they are unread and the Kernel defers. `admitted_at` is the commit a push lands
on, from the admission, never from this read (decision 0226). `work` names the branch the one read told (decision
1208). `harness/read.py` calls `facts_of`; `harness/apply_step.py` wires the rest later."""
from __future__ import annotations

from adapters import facts as facts_, issues as issues_, pause as pause_, records
from adapters.github import Unanswered
from controller import __main__ as entry, pass_, reads as reads_
from guards import contracted
from harness import apply, reread, shared


def floor(transport, home: str, number: int, now: str, record):
    """Where the issue's read of the run list may stop (issue 1742), as `reread.floor` has it for a pull request: from
    the issue's own creation, and the unnamed Runs' creations `record` lists. None where any is unread."""
    try:
        made = issues_.own(transport, home, number)
    except Unanswered:
        return None
    seen = []
    if record is not None:
        valid = isinstance(record, dict) and not shared.errors(record, "pass")
        seen = record["context"].get("unidentified_runs") if valid else None
        if not isinstance(seen, list):
            return None
    return records.floor([made.get("created_at")], now, [u.get("created_at") if isinstance(u, dict) else None
                                                         for u in seen])


def facts_of(transport, config: dict, number: int, now: str, clock, record=None) -> tuple:
    """`(facts, listed, branch)`: `issue`'s read of the issues port's facts, the run list they were read with, and the
    branch they tell, or None, with no Pause. A failed read raises, named by its stage."""
    controller = config["controller"]
    home, branch = controller["home"]["repo"], controller["home"]["branch"]
    valid = isinstance(record, dict) and not shared.errors(record, "pass")
    with shared.staged("issue"):
        bottom = floor(transport, home, number, now, {} if record is None else record)
    with shared.staged("run_records"):
        listed = records.runs(transport, home, branch, facts_.run_files_of(controller), facts_.dispatcher_of(controller),
                              began={}, on={"repo": home, "type": "issue", "number": number}, **reread.held(record),
                              floor=bottom)
    own_app = controller["accounts"]["controller"]
    with shared.staged("issue_facts"):
        # The pass's own account reader, its reserved names and Role Apps among it (issue 901).
        identities, who, refused = entry.reader(transport, config)
        if refused:
            raise Unanswered("an App the issues name is the queue's or a Lens's")
        try:
            facts, _, named = issues_.told(
                transport, home, number, who, clock, identities=identities, earlier=[record] if valid else None,
                kernel=config["kernel"], base_head=issues_.default_head(transport, home),
                opener=facts_.opener_of(controller, config["kernel"], config["apps"]), runs=listed,
                role=facts_.opener_role(config["kernel"]),
                controller=(own_app["id"], own_app["type"]) if own_app else None)
        except issues_.Tracking:
            # The Controller's tracking issue is no Work item: a read not answered, the Factory's, never the item's.
            raise Unanswered("the issue is the Controller's tracking issue") from None
    return facts, listed, named


def issue(transport, config: dict, number: int, now: str, clock, record=None) -> tuple:
    """`(facts, runs, context, told)` of issue `number` of the home repo, read through `transport` with
    `controller/configuration.load`'s `config`. `told` is that one read's `{branch, branch_head, runs}`, or None where
    no branch was told. A failed read raises, named by its stage."""
    home = config["controller"]["home"]["repo"]
    facts, listed, named = facts_of(transport, config, number, now, clock, record)
    with shared.staged("pause"):
        paused = pause_.read(transport, home.split("/")[0], [home])
    with shared.staged("context"):
        rules = reads_.configured(config["controller"])
        listed_, _, runs, _, _, _, context = pass_.context_of(listed, paused, [home], rules, now)
    if not listed_:
        with shared.staged("run_records"):
            raise Unanswered("the run records cannot be read")
    told = None if named is None else {"branch": named, "branch_head": facts["branch_head"], "runs": listed}
    return facts, runs, context, told


def admitted_at(admit: dict):
    """The commit the Run was admitted for, which its push lands on: the admission's branch head where it names one,
    else its base head, else None (decision 0226)."""
    for part in ("branch_head", "base_head"):
        sha = admit.get(part)
        if isinstance(sha, str) and apply.sending.SHA.fullmatch(sha):
            return sha
    return None


def work(told, admit: dict, role: dict, config: dict, reader):
    """`job`'s `work` for the contract writer's own opening: `reader`, the branch and head `told` gives, the Role's
    App's login, the Runs as listed, and no contract judged. None for anything else, which `job` refuses."""
    if not isinstance(told, dict) or "pull_request" in admit or role.get("name") != contracted.ROLE:
        return None
    if admit.get("role") != role["name"] or (admit.get("item") or {}).get("type") != "issue":
        return None
    name = config["app"].get("name") if isinstance(config.get("app"), dict) else None
    if not (isinstance(name, str) and name):
        return None
    return {"reader": reader, "branch": told["branch"], "branch_head": told["branch_head"], "login": name + "[bot]",
            "judged": None, "runs": told["runs"]}
