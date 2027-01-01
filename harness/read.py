"""The `run` job's first step: what the Task is built from, read with the reader App's key, before the model's step
(#196's ruling 7, the Maintainer's answer (b); design section 3.5).

    python3 -m harness.read NAME ITEM PASS OUT

NAME is the Run's run-name, ITEM its pull request as `owner/repo#number`, PASS the id of the pass record that holds its
Decision: the three inputs the pass dispatched it with. The step mints the reader App's token, from `READER_APP_KEY`,
for the home repo with the reads its grant allows and no write; finds the pass record by PASS among the poller's runs;
finds in it the Decision of the Run id the run-name names, which must be of the item and the content the run-name names;
reads the pull request's facts, its threads held to what its Lenses recorded, and the bytes of its diff, which must be the content the Decision admitted;
reads the tarball of its head, the commit the diff was read at, through the transport's one redirect to codeload, and
that commit's tree, which the head unpacked is held to file by file (decision 0142); and writes,
into the new folder OUT, the record, the Run id, the facts, the diff, the texts, the Role's manifest and the Findings,
and the head unpacked by hand into `head/` (decision 0138), which is read as data and never run,
for `python3 -m harness.run OUT RESULT`. A head that cannot be read or unpacked whole, or is not its commit's tree, stops
the step, `head_unreadable`. The token is revoked before the step ends, whatever happened, and a token
GitHub did not revoke fails the step, so the model's step never starts beside a live reader token.

Before anything else is read, the Run's own Release is named: the one Release tag, among the `factory/` tags read with
that token, on the commit the job checked out, `steps.commit()`, the one the job hands on (#197's rulings 8 and 11). A
Run whose own Release is not its pass record's builds no Task: OUT holds its `outcome/1` alone, `superseded`,
`release_moved`, and the step stops by that code. One whose own Release cannot be named stops `release_unresolved` and
writes nothing; the pass record's Release is never taken for it; a checkout `steps.commit()` cannot read stops
`release_unreadable`, before any key is read. Of the texts, the issues the change serves are read (`adapters/texts.py`),
and what the Run's own Lens said on each Finding the review is shown, `apply.shown` of the facts as the Kernel reads
them, marked by the Runs read: its open threads that gate. Each is the Task's text `finding:` and the Finding's id, and
the ids are the Task's Findings, so that the review rules on each (issue 856). One whose words are not the Lens's own,
an edited comment among them, is listed and given no text: `run` then asks nothing and ends as the item's own,
`findings_not_shown`, and the thread gates on. A read GitHub did not answer stops the step, `finding_texts_unreadable`.
`opening` and `implementing` read issue Runs. Not read yet, by the stories that hold them: any other thread's text; the
Finding records a Decision names (`harness/apply.py` writes them, `adapters/applied.py` reads them for threads alone)."""
from __future__ import annotations

import contextlib
import hashlib
import os
import re
import sys
import time

from adapters import applied, facts as facts_, identity, passes, pull, records, tags, texts, timeline
from adapters.github import Live, Unanswered
from controller import configuration
from guards import contracted
from harness import apply, approve, head as head_, reread, shared, steps, task, work
from harness.steps import Stop
from kernel import derive, gate, terms as t
from release import current, cut

APP = "reader"
KEY = "READER_APP_KEY"
ITEM = re.compile(r"([A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100})#([1-9][0-9]{0,8})")
# The reasons the author's fix (decision 0216) is not built for yet: a person's words go unread (2572), and a
# conflict is a person's (2723).
NOT_BUILT = {"human_finding": "human_finding_not_built", "conflict": "conflict_not_built"}
FILES = ("record.json", "run", "facts.json", "diff", "texts.json", "role.json", "findings.json")


@contextlib.contextmanager
def reading(read, moved: str = "pull_moved"):
    """A read GitHub did not answer stops the step by its code, `shared.unread`'s for the stage `read`, or its reads'
    own where None; an item that moved while it was read stops `moved`."""
    try:
        with shared.staged(read) if read else contextlib.nullcontext():
            yield
    except facts_.Moved:
        raise Stop(moved) from None
    except Unanswered as err:
        raise Stop(shared.unread(err)) from None


class ReleaseMoved(Stop):
    """The Run's own Release is not its pass record's: it builds no Task, and ends `superseded`."""

    def __init__(self, release: str):
        super().__init__("release_moved")
        self.release = release


def own_release(transport, home: str, commit) -> str:
    """The Release the job runs: the one Release tag on the commit it checked out; Stop `release_unresolved` when the
    commit is not a full sha, the tags cannot be read whole, or no one Release names it."""
    refs = tags.read(transport, home) if cut.sha(commit) else None      # a cheap guard: `resolve` refuses it too
    found = current.resolve(commit, refs) if refs is not None else None
    if found is None:
        raise Stop("release_unresolved")
    return found


def wanted(config: dict) -> dict:
    """Every read the reader App is granted, and no write."""
    names = [n for grant in config["app"]["permissions"].values() for n in grant["needs"] if n.startswith("read:")]
    return identity.granted(config["app"], config["needs"], names, "read")


def asked(name: str, item: str, pass_id: str, home: str, author=None) -> dict:
    """The run-name read, held to the item and the home repo it was dispatched with; Stop otherwise. Of issue Runs, the
    contract writer's opening, and `author`'s implementing Run where the Kernel names an author not the writer."""
    parts = records.named(name)
    if parts is None:
        raise Stop("run_name_unreadable")
    found = ITEM.fullmatch(item) if isinstance(item, str) else None
    if not found or (found.group(1), int(found.group(2))) != (parts["item"]["repo"], parts["item"]["number"]):
        raise Stop("item_not_the_run_names")
    if parts["item"]["repo"] != home:
        raise Stop("item_not_home")
    # No Role in a run-name is None or empty, so an author the Kernel does not name matches none.
    implements = ("issue", t.IMPLEMENT, author) if author != contracted.ROLE else None
    if parts["item"]["type"] != "pull_request" and (parts["item"]["type"], parts["intent"], parts["role"]) not in \
            (("issue", task.OPENING, contracted.ROLE), implements):
        raise Stop("issue_not_built")     # an issue's Run of another Role or Intent
    if not isinstance(pass_id, str) or not passes.PASS_ID.fullmatch(pass_id):
        raise Stop("pass_unreadable")
    return parts


def decided(record, parts: dict, owner_role: str) -> dict:
    """The Decision the run-name names in `record`: an admission of the run-name's item, Intent, Role and content, or
    an act issuing the approval of its item and content under the owner Role; Stop `not_the_decision` otherwise. A Run
    dispatched by hand with another Run's id finds none. A record that is no `pass/1` is `record_unreadable`."""
    if shared.errors(record, "pass"):
        raise Stop("record_unreadable")
    if parts["intent"] == t.ISSUE_APPROVAL:    # the run-name's Intent; `approve.APPROVAL` is the Decision's action
        act = approve.decision_of(record, parts["run"])
        if act is None or act["item"] != parts["item"] or act.get("content_id") != parts["content_id"] \
                or parts["role"] != owner_role:
            raise Stop("not_the_decision")
        return act
    entry = task.decision_of(record, parts["run"])
    admit = entry["decision"].get("admit") if entry else None
    if admit is None or entry["decision"]["item"] != parts["item"] or \
            (admit["intent"], admit["role"], admit["content_id"]) != (parts["intent"], parts["role"], parts["content_id"]):
        raise Stop("not_the_decision")
    return admit


def unmarked(facts: dict) -> dict:
    """The facts with each thread's `superseded` mark taken off (issue 1971). An arriving `expired` mark is kept: it can
    only show a review more."""
    threads = facts.get("threads")
    if not isinstance(threads, list):
        return facts
    return dict(facts, threads=[{k: v for k, v in th.items() if k != "superseded"} if isinstance(th, dict) else th
                                for th in threads])


def reads(transport, config: dict, parts: dict, pass_id: str, clock, commit=None) -> dict:
    """Each file the step writes, by its name, read through `transport`."""
    controller = config["controller"]
    home, branch = controller["home"]["repo"], controller["home"]["branch"]
    with reading("release_refs"):
        own = own_release(transport, home, commit)
    with reading("pass_record"):
        record = passes.find(transport, home, branch, controller["workflows"]["poller"], pass_id)
    if record is None:
        raise Stop("record_not_found")
    admit = decided(record, parts, config["kernel"]["owner_role"])
    # Once the record holds this Run's Decision, so that no outcome is left for a Run id it does not hold: a pass of
    # another Release than the Run's own builds no Task. Nothing of the Decision has been used yet.
    if record["release"] != own:
        raise ReleaseMoved(own)
    if "intent" not in admit:
        raise Stop("not_the_decision")       # an approval is the approving act's, and runs no Task
    identities, approver, lenses, factory = facts_.accounts_of(controller)
    who = timeline.Accounts(transport, home, approver, lenses, factory, facts_.queue_of(controller))
    number = parts["item"]["number"]
    fix = task.decision_of(record, parts["run"])["decision"] if parts["item"]["type"] == "pull_request" \
        and admit["intent"] == task.FIX and admit["role"] == config["kernel"].get("author_role") else None
    if fix is not None and fix["reason"] in NOT_BUILT:
        raise Stop(NOT_BUILT[fix["reason"]])
    if parts["item"]["type"] == "issue" and parts["intent"] == t.IMPLEMENT:
        return implementing(transport, config, parts, record, admit, who, clock)
    if parts["item"]["type"] == "issue":
        return opening(transport, config, parts, record, admit, who, clock)
    # Its creation less a Run's life, or now less `BEHIND` if earlier, is the floor of the run list's read, none where it
    # is unread (issue 1742, decision 1813); the head is read after.
    with reading("pull"):
        bottom = reread.floor(transport, home, number, clock())
    # The threads are held to what the item's Lenses recorded, read from their Runs (adapters/applied.py, issue 338).
    with reading("run_records"):
        listed = records.runs(transport, home, branch, facts_.run_files_of(controller), facts_.dispatcher_of(controller),
                              **reread.held(record), floor=bottom)
    with reading("lens_records"):
        found = applied.recorded(transport, home, listed, [number], set(config["kernel"]["required_lenses"]["model"]),
                                 config["authority"])
    opener = facts_.opener_of(controller, config["kernel"], config["apps"])
    with reading("opened_records"):
        opened = applied.opened(transport, home, listed, facts_.opener_role(config["kernel"]))
    with reading("snapshot"):
        facts, _, head = facts_.snapshot(transport, home, number, identities, who, True, clock, with_head=True,
                                         opener=opener, recorded=found[number], opened=opened)
    with reading("pull"):
        first = pull.read(transport, home, number)
    if str(first["head"]["sha"]) != head:
        raise Stop("head_moved")
    with reading("change"):
        change = pull.change(transport, first, pull.base(transport, first)["head"])
    if "sha256:" + hashlib.sha256(change).hexdigest() != admit["content_id"]:
        raise Stop("content_moved")
    role = steps.read_json(steps.ROOT, os.path.join("roles", "%s.json" % admit["role"]))
    # The head's tree at the commit the diff was read at, for the review to read (decision 0138), and the commit's tree as
    # git holds it, which the archive is held to: one export-ignore or export-subst shaped is not the commit (0142).
    try:
        tarred = head_.fetch(transport, home, head)
        tree = head_.tree(transport, home, head)
    except head_.Refused:
        raise Stop("head_unreadable") from None
    with reading("issue_texts"):
        issues = texts.issues(transport, first, who, opener, opened)
    # What the Run's own Lens said on each Finding the review is shown, by the Finding's id (issue 856).
    # A thread whose words are not its Lens's own, unedited, is listed and not shown, and so is every one where there
    # are more than the port reads: `run` asks no review that would rule on a Finding it was not shown, and ends as
    # the item's own (`findings_not_shown`), never as a read that failed. A read GitHub did not answer still stops here.
    raised = []
    with reading("finding_texts"):
        # The Kernel marks only an expired Run's thread, which shows no Finding; a later review's silence marks nothing
        # (issue 856). Where no mark can be made, an arriving `superseded` mark is still dropped.
        try:
            marked = derive.as_read(facts, listed["runs"], config["kernel"])
        except (AttributeError, KeyError, TypeError):
            if fix is not None:
                raise Stop("pull_moved") from None
            marked = unmarked(facts)
        try:
            shown = [(fid, th, role["name"]) for fid, th in apply.shown(marked, role, config["kernel"])] if fix is None \
                else fixes(marked, fix, config["kernel"])
        except (AttributeError, KeyError, TypeError):
            # A thread in a shape the Kernel's own reading does not take, one resolved by an account the port cannot
            # type among them: the item's own state, made since the Run was admitted. No Finding is listed, as before
            # a review was shown any; `apply` asks the Kernel again, which defers on such a thread and writes nothing.
            if fix is not None:
                raise Stop("pull_moved") from None
            shown = []
        for fid, thread, lens in shown if len(shown) <= texts.THREADS else ():
            try:
                said = texts.findings(transport, first, who, lens, [thread])
            except texts.NotOwn:
                continue
            if len(said) != 1:
                raise Unanswered("a thread's text was not answered as one text")
            raised.append(dict(said[0], id=shared.FINDING_TEXT + fid))
    return {"record.json": record, "run": (parts["run"] + "\n").encode(), "facts.json": facts, "diff": change,
            "texts.json": raised + issues, "role.json": role, "findings.json": [fid for fid, _, _ in shown],
            "head": (head, tarred, tree)}


def fixes(facts: dict, decision: dict, kernel: dict) -> list:
    """`[(finding id, thread id, Lens)]`: each gate a fix's Decision names, as the facts now hold it; none for a failed
    check or criterion. A gate gone, or facts it cannot read, stop `pull_moved`; a person's, `human_finding_not_built`."""
    if decision["reason"] != "findings_open":
        return []
    found, out = gate.gates(facts, kernel), []
    for ident in decision["evidence"]:
        # A person's request gates under a login a thread's id may be (2150).
        held = [g for g in found if g["id"] == ident]
        if not held:
            raise Stop("pull_moved")
        if any(g["by"]["kind"] != "lens" for g in held):
            raise Stop(NOT_BUILT["human_finding"])
        lens = held[0]["by"]["name"]
        out.append((apply.finding_id(lens, {"type": "thread", "key": ident}), ident, lens))
    return out


def issue_read(transport, config: dict, number: int, record: dict, admit: dict, who, clock, contracts=None) -> tuple:
    """`(facts, said)`: the issue's facts as the pass reads them, the admitting record the one before, and its body, both
    of the content admitted; `contracts` keeps its drafts' approved contracts from that one read."""
    home = config["controller"]["home"]["repo"]
    with reading(None, "issue_moved"):
        facts = work.facts_of(transport, config, number, clock(), clock, record, contracts=contracts)[0]
    with reading("issue_text", "issue_moved"):
        said, content = texts.issue(transport, home, number, who)
    if not facts["content_id"] == content == admit["content_id"]:
        raise Stop("content_moved")
    return facts, said


def opening(transport, config: dict, parts: dict, record: dict, admit: dict, who, clock) -> dict:
    """Each file the step writes for the contract writer's opening: the issue's facts as the pass reads them, its body,
    no diff or Finding, and where it may push, the commit admitted (decision 0226), all of the content admitted."""
    home = config["controller"]["home"]["repo"]
    facts, said = issue_read(transport, config, parts["item"]["number"], record, admit, who, clock)
    role = steps.read_json(steps.ROOT, os.path.join("roles", "%s.json" % admit["role"]))
    found = None
    if any(i.get("name") == admit["intent"] and task.PUSH in task.permitted(admit, i) for i in role["intents"]):
        sha = work.admitted_at(admit)
        try:
            found = (sha, head_.fetch(transport, home, sha), head_.tree(transport, home, sha))
        except head_.Refused:
            raise Stop("head_unreadable") from None
    return issue_files(parts, record, facts, said, role, found)


def implementing(transport, config: dict, parts: dict, record: dict, admit: dict, who, clock) -> dict:
    """The files of the author Role's implementing Run: its manifest first, its issue read as an opening's, no diff or
    Finding, and its draft's head as that one read told it. The contract is the head's own file (I-29)."""
    home, number = config["controller"]["home"]["repo"], parts["item"]["number"]
    role = steps.read_json(steps.ROOT, os.path.join("roles", "%s.json" % admit["role"]))
    kept = {}
    facts, said = issue_read(transport, config, number, record, admit, who, clock, kept)
    # The Decision's item, which `decided` held to the run-name's.
    found = work.chosen(work.drafts(facts, kept), dict(admit, item=parts["item"]), admit["role"], config)
    if found is None:
        raise Stop("issue_moved")
    sha = found[0]["sha"]
    if sha != admit["branch_head"]:
        raise Stop("head_moved")
    try:
        head = (sha, head_.fetch(transport, home, sha), head_.tree(transport, home, sha))
    except head_.Refused:
        raise Stop("head_unreadable") from None
    return issue_files(parts, record, facts, said, role, head)


def issue_files(parts: dict, record: dict, facts: dict, said: list, role: dict, head) -> dict:
    """An issue Run's files: its facts and texts, no diff or Finding, and `head`, the commit it may push on, or None."""
    return {"record.json": record, "run": (parts["run"] + "\n").encode(), "facts.json": facts, "diff": b"",
            "texts.json": said, "role.json": role, "findings.json": [], "head": head}


def step(argv: list, environ: dict, base, clock=time.time, connect=Live) -> str:
    argv = steps.given(argv, environ, steps.INPUTS, ("task",))
    if len(argv) != 4:
        raise Stop("usage: python3 -m harness.read NAME ITEM PASS OUT")
    name, item, pass_id, out = argv
    config = configuration.load(steps.ROOT, None, APP)
    parts = asked(name, item, pass_id, config["controller"]["home"]["repo"], config["kernel"].get("author_role"))
    folder = steps.new_folder(base, out)
    commit = steps.commit()     # the commit this job checked out and hands on, read before any key is
    try:
        transport, revoke = identity.from_key(config["app"], config["controller"]["home"]["repo"], wanted(config),
                                              environ.get(KEY), int(clock()), connect)
    except identity.Refused as err:
        raise Stop(str(err)) from None
    utc = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(clock())))
    try:
        found = reads(transport, config, parts, pass_id, utc, commit)
    except BaseException as err:
        # The token is revoked whatever stopped the reads, and one GitHub did not revoke is the step's one code.
        if revoke() is not True:
            raise Stop("token_not_revoked") from None
        if isinstance(err, Unanswered):
            raise Stop(shared.unread(err)) from None
        if isinstance(err, ReleaseMoved):
            # No Task: the Run's outcome alone, under its own Release, for the job's last step to carry.
            steps.write(folder, "outcome.json", {"schema": "outcome/1", "run": parts["run"], "release": err.release,
                                                 "outcome": "superseded", "reason": "release_moved"})
        raise
    if revoke() is not True:
        raise Stop("token_not_revoked")
    # The head first, so that a head not unpacked whole, or not its commit's, leaves nothing a run could take for a Task.
    # An opening that pushes nothing reads no commit, and is given none.
    if found["head"] is not None:
        sha, tarred, tree = found["head"]
        try:
            head_.unpack(tarred, sha, "head", dir_fd=folder.fd)
            head_.held("head", tree, dir_fd=folder.fd)
        except (head_.Refused, OSError):
            head_.remove("head", folder.fd)
            raise Stop("head_unreadable") from None
        except BaseException:
            head_.remove("head", folder.fd)     # whatever else stopped the head, no part of it is left for a run
            raise
    for name_ in FILES:
        steps.write(folder, name_, found[name_])
    return "read %d files%s for run %s" % (len(FILES), "" if found["head"] is None else " and the head", parts["run"])


if __name__ == "__main__":
    steps.exit_with(step, sys.argv[1:], dict(os.environ), os.getcwd())
