"""An issue's Run's item read again, and the `work` `apply`'s `job` gives a push and an opening (issue 838).

`issue` reads the issue as the pass does (`controller/__main__.py`), through the Run's own credential (decision 0064):
the Runs on it, held to the pass record that admitted the Run (`harness/reread.held`), the issues port's facts and
the branch they tell, the Pause, and the context with no records before. That record is the one before for the
closing references' spans; with none, they are unread and the Kernel defers. `admitted_at` is the commit a push lands
on, from the admission, never from this read (decision 0226). `work` names the branch the one read told (decision
1208). `harness/read.py` calls `facts_of`, `drafts` and `chosen`; `harness/apply_step.py` the rest. `fixing` gives a fix's
work on a pull request the Factory opened, from `harness/reread.item`'s one read."""
from __future__ import annotations

from adapters import facts as facts_, issues as issues_, pause as pause_, records
from adapters.github import Unanswered
from controller import __main__ as entry, pass_, reads as reads_
from guards import contracted
from harness import apply, reread, shared
from kernel import issue as rule

FIX = "fix-findings"     # the author Role's Intent on a pull request the Factory opened (decision 0216)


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


def facts_of(transport, config: dict, number: int, now: str, clock, record=None, contracts=None) -> tuple:
    """`(facts, listed, branch)`: `issue`'s read of the issues port's facts, the run list they were read with, and the
    branch they tell, or None, with no Pause; `contracts` keeps the drafts' approved contracts. A failed read raises."""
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
                controller=(own_app["id"], own_app["type"]) if own_app else None, contracts=contracts)
        except issues_.Tracking:
            # The Controller's tracking issue is no Work item: a read not answered, the Factory's, never the item's.
            raise Unanswered("the issue is the Controller's tracking issue") from None
    return facts, listed, named


def issue(transport, config: dict, number: int, now: str, clock, record=None) -> tuple:
    """`(facts, runs, context, told)` of issue `number` of the home repo, read through `transport` with
    `config`. `told` is that one read's `{branch, branch_head, runs, drafts}`, or None where no branch was
    told. A failed read raises, named by its stage."""
    home, contracts = config["controller"]["home"]["repo"], {}
    facts, listed, named = facts_of(transport, config, number, now, clock, record, contracts)
    with shared.staged("pause"):
        paused = pause_.read(transport, home.split("/")[0], [home])
    with shared.staged("context"):
        rules = reads_.configured(config["controller"])
        listed_, _, runs, _, _, _, context = pass_.context_of(listed, paused, [home], rules, now)
    if not listed_:
        with shared.staged("run_records"):
            raise Unanswered("the run records cannot be read")
    told = None if named is None else {"branch": named, "branch_head": facts["branch_head"], "runs": listed,
                                       "drafts": drafts(facts, contracts)}
    return facts, runs, context, told


def drafts(facts: dict, contracts: dict) -> dict:
    """Each linked draft whose head the read told, by number: that head, its contract's word, and the contract a person
    approved that the same read kept, or None. The contract stays out of the facts."""
    return {p["number"]: {"head": p["head"], "contract": p.get("contract"), "judged": contracts.get(p["number"])}
            for p in facts["linked"] if "head" in p}


def admitted_at(admit: dict):
    """The commit the Run was admitted for, which its push lands on: the admission's branch head where it names one,
    else its base head, else None (decision 0226)."""
    for part in ("branch_head", "base_head"):
        sha = admit.get(part)
        if isinstance(sha, str) and apply.sending.SHA.fullmatch(sha):
            return sha
    return None


def work(told, admit: dict, role: dict, config: dict, reader):
    """`job`'s `work`. An implementing Run's is `implementing`'s. The contract writer's opening's is `reader`, the
    branch and head `told` gives, the Role's App's login, the Runs as listed, and no contract judged. Else None."""
    if not isinstance(told, dict) or not role.get("name") or admit.get("role") != role["name"] \
            or (admit.get("item") or {}).get("type") != "issue":
        return None
    login = _login(config)
    if login is None:
        return None
    if "pull_request" in admit:
        return implementing(told, admit, role, config, reader, login)
    if role["name"] != contracted.ROLE:
        return None
    return {"reader": reader, "branch": told["branch"], "branch_head": told["branch_head"], "login": login,
            "judged": None, "runs": told["runs"]}


def _login(config: dict):
    """The login of the Role's own App, its name and `[bot]`, or None where no App is named (dev-lead's until the
    Maintainer registers it)."""
    name = config["app"].get("name") if isinstance(config.get("app"), dict) else None
    return name + "[bot]" if isinstance(name, str) and name else None


def _judges(judged, item: dict) -> bool:
    """Whether `judged` is `(contract, at)` of `item`, read from that issue's own contract file."""
    if type(judged) is not tuple or len(judged) != 2 or type(judged[0]) is not dict:
        return False
    return judged[1] == contracted.FOLDER + str(item["number"]) + contracted.SUFFIX and judged[0].get("item") == item


def implementing(told, admit: dict, role: dict, config: dict, reader, login: str):
    """The author Role's implementing Run's work: its draft's branch and head as the one read told them, and `judged`,
    the contract a person approved as that read kept it, or None where none is asked. Else None (I-29)."""
    found = chosen(told.get("drafts"), admit, role["name"], config)
    if found is None:
        return None
    head, judged = found
    return {"reader": reader, "branch": head["ref"], "branch_head": head["sha"], "login": login, "judged": judged,
            "runs": told["runs"]}


def chosen(drafts, admit: dict, role_name, config: dict):
    """`(head, judged)` of the draft an implementing Run of the author Role was admitted on, from `drafts` as one read
    told them, or None. `harness/read.py` reads its Task by it, `implementing` its work."""
    author = (config.get("kernel") or {}).get("author_role")
    if role_name == contracted.ROLE or role_name != author or admit.get("intent") != rule.IMPLEMENT:
        return None
    number = admit["pull_request"]
    draft = drafts.get(number) if isinstance(drafts, dict) and type(number) is int else None
    if not isinstance(draft, dict):
        return None
    head = draft.get("head")
    if not rule.draft_head({"head": head}, admit["item"]["number"]):
        return None
    # The word the Kernel admits on and the contract the push is held to agree, from one read: approved with a contract
    # of the admitted issue kept from its own file, none with nothing kept.
    judged = draft.get("judged")
    word = draft.get("contract")
    if not (judged is None if word == "none" else word == "approved" and _judges(judged, admit["item"])):
        return None
    return head, judged


def fixing(told, admit: dict, role: dict, config: dict, reader):
    """The author Role's fix Run's work on a pull request the Factory opened: the branch and head
    `harness/reread.item` told, on its issue's work branch, and the approved contract kept, or None where its facts
    ask none. Else None."""
    author = (config.get("kernel") or {}).get("author_role")
    facts = told.get("facts") if isinstance(told, dict) else None
    if not isinstance(facts, dict) or role.get("name") in (None, contracted.ROLE) or role["name"] != author \
            or admit.get("role") != author or admit.get("intent") != FIX or not author \
            or (admit.get("item") or {}).get("type") != "pull_request":
        return None
    login, number = _login(config), facts.get("opened_for")
    if login is None or type(number) is not int or not rule.work_branch_of(told.get("branch"), number) \
            or told.get("number") != admit["item"].get("number") \
            or not rule.is_commit(told.get("branch_head")):
        return None
    # The facts the Kernel decides on again and the contract the push is held to come from one read: one approved
    # needs a contract kept from the issue's own file, one not asked, read whole, needs none kept.
    asked, judged = facts.get("acceptance"), told.get("judged")
    whole = (facts.get("complete") or {}).get("acceptance") is True
    if not (judged is None and whole if asked is None else isinstance(asked, dict) and asked.get("approved") is not None
            and _judges(judged, dict(admit["item"], type="issue", number=number))):
        return None
    return {"reader": reader, "branch": told["branch"], "branch_head": told["branch_head"], "login": login,
            "judged": judged, "runs": told["runs"]}
