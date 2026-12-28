"""`harness/work.py`: an issue's Run's item read again, and the work an opening is given (issue 838)."""
from __future__ import annotations

import contextlib
import copy
import unittest
import unittest.mock

from adapters import github
from harness import apply, work
from tests import support
from tests.support import pending
from tests import test_controller as tc
from tests.test_apply import READER, a_work
from tests.test_steps import HOME, RECORD, RELEASE, ROOT

SHA, BASE, BRANCH = "d" * 40, "e" * 40, "factory-work/issue-838-2"
ISSUE = {"repo": HOME, "type": "issue", "number": 838}
OPENING = {"run": "r_01JA7W", "item": dict(ISSUE), "role": "qa-lead", "intent": "open-pull-request",
           "base_head": BASE}


def config() -> dict:
    from controller import configuration
    return dict(configuration.load(ROOT, RELEASE, "pr-review"), app={"name": "combsmith-sf-qa-lead"})


def issue_facts(**over) -> dict:
    return dict({"item": dict(ISSUE), "branch_head": SHA, "complete": {"branch": True}}, **over)


class Read(unittest.TestCase):
    def read(self, record=RECORD, made=None, told=None, fail=None, listed=None, call=None):
        """`work.issue` through stand-ins, and what each was asked: `fail` names the one that raises, and what."""
        asked = {}
        listed = tc.listed([]) if listed is None else listed

        def standin(name, answer):
            def call(*a, **k):
                asked.setdefault(name, []).append((a, k))
                if fail is not None and fail[0] == name:
                    raise fail[1]
                return copy.deepcopy(answer)
            return call
        made = {"number": 838, "created_at": "2026-10-10T00:00:00Z"} if made is None else made
        told = (issue_facts(), "t", BRANCH) if told is None else told
        with contextlib.ExitStack() as stack:
            for target, name, answer in ((work.issues_, "own", made), (work.issues_, "told", told),
                                         (work.issues_, "default_head", BASE), (work.records, "runs", listed),
                                         (work.pause_, "read", {"org": None, "repos": {HOME: None}})):
                stack.enter_context(unittest.mock.patch.object(target, name, standin(name, answer)))
            got = (call or work.issue)("t", config(), 838, support.NOW, lambda: support.NOW, record=record)
        return got, asked

    def test_the_issue_is_read_again_as_the_pass_reads_it(self):
        (facts, runs, context, told), asked = self.read()
        self.assertEqual((facts, runs, context["paused"]), (issue_facts(), [], False))
        self.assertEqual(told, {"branch": BRANCH, "branch_head": SHA, "runs": tc.listed([])})
        # The Runs on this issue alone, and the facts as the pass reads them: the admitting record the one before.
        _, kwargs = asked["runs"][0]
        self.assertEqual((kwargs["on"], kwargs["began"]), ({"repo": HOME, "type": "issue", "number": 838}, {}))
        # The outcomes the admitting pass read are kept, not read again (`harness/reread.held`).
        self.assertEqual((kwargs["kept"], kwargs["engines"]), tuple(work.reread.held(RECORD).values()))
        (a, k), = asked["told"]
        self.assertEqual(a[:3], ("t", HOME, 838))
        # Its accounts are the pass's own reader's: the reserved names and the Role Apps (issue 901).
        identities, who, _ = work.entry.reader("t", config())
        self.assertEqual((k["identities"], a[3].apps, a[3].reserved, a[3].roles, a[3].factory),
                         (identities, who.apps, who.reserved, who.roles, who.factory))
        self.assertTrue(who.roles and who.apps)
        conf = config()
        own = conf["controller"]["accounts"]["controller"]
        self.assertEqual((k["earlier"], k["base_head"], k["runs"], k["role"], k["opener"], k["controller"]),
                         ([RECORD], BASE, tc.listed([]), work.facts_.opener_role(conf["kernel"]),
                          work.facts_.opener_of(conf["controller"], conf["kernel"], conf["apps"]),
                          (own["id"], own["type"]) if own else None))
        # With no pass record, the spans have none before, and the Kernel defers on them.
        self.assertIsNone(self.read(record=None)[1]["told"][0][1]["earlier"])
        self.assertIsNone(self.read(record=dict(RECORD, schema="act/1"))[1]["told"][0][1]["earlier"])

    def test_the_readers_step_reads_the_facts_alone(self):  # issue 838
        # The reader's step takes the facts, as `issue` reads them, and reads no Pause: its App is granted none.
        got, asked = self.read(call=work.facts_of)
        self.assertEqual(got, (issue_facts(), tc.listed([]), BRANCH))
        self.assertNotIn("read", asked)
        self.assertEqual(asked["told"][0][1]["earlier"], [RECORD])
        self.assertEqual(self.read(told=(issue_facts(branch_head=None), "t", None), call=work.facts_of)[0][2], None)

    def test_no_branch_told_tells_no_work(self):
        self.assertIsNone(self.read(told=(issue_facts(branch_head=None), "t", None))[0][3])
        self.assertEqual(self.read(told=(issue_facts(branch_head=None), "t", BRANCH))[0][3]["branch_head"], None)

    def test_the_issues_own_creation_is_the_floor(self):  # issue 1742
        floor = lambda made, record=RECORD: self.read(record, made)[1]["runs"][0][1]["floor"]
        self.assertEqual(floor({"number": 838, "created_at": "2026-07-01T00:00:00Z"}), "2026-05-27T00:00:00Z")
        self.assertEqual(floor({"number": 838, "created_at": "2026-10-10T00:00:00Z"}), "2026-08-27T13:00:00Z")
        self.assertIsNone(floor({"number": 838}))
        record = copy.deepcopy(RECORD)
        record["context"]["unidentified_runs"] = [{"run": "123", "created_at": "2026-06-01T00:00:00Z",
                                                   "status": "completed"}]
        self.assertEqual(floor({"number": 838, "created_at": "2026-10-10T00:00:00Z"}, record), "2026-06-01T00:00:00Z")
        for seen in (None, [None]):
            record["context"]["unidentified_runs"] = seen
            self.assertIsNone(floor({"number": 838, "created_at": "2026-10-10T00:00:00Z"}, record), seen)
        _, asked = self.read(fail=("own", github.Unanswered("no")))
        self.assertIsNone(asked["runs"][0][1]["floor"])

    def test_each_read_that_fails_is_named_by_its_stage(self):  # decision 0187
        for name, err, stage in (("own", KeyError("x"), "issue"), ("runs", github.Unanswered("no"), "run_records"),
                                 ("told", github.Unanswered("no"), "issue_facts"),
                                 ("default_head", KeyError("x"), "issue_facts"), ("read", github.Unanswered("no"), "pause")):
            with self.assertRaises(type(err)) as raised:
                self.read(fail=(name, err))
            self.assertEqual(getattr(raised.exception, "stage", None), stage, name)
        # The Controller's tracking issue is a read not answered, the Factory's.
        with self.assertRaises(github.Unanswered) as raised:
            self.read(fail=("told", work.issues_.Tracking("tracking")))
        self.assertEqual(raised.exception.stage, "issue_facts")
        # An App the issues name that is the queue's or a Lens's refuses the issue, as it does the pass's.
        with unittest.mock.patch.object(work.entry, "reader", lambda t, c: ({}, None, True)):
            with self.assertRaises(github.Unanswered) as raised:
                self.read()
        self.assertEqual(raised.exception.stage, "issue_facts")
        # A run list not read is the run list's.
        with self.assertRaises(github.Unanswered) as raised:
            self.read(listed={"runs": "x"})
        self.assertEqual(raised.exception.stage, "run_records")


class Work(unittest.TestCase):
    TOLD = {"branch": BRANCH, "branch_head": SHA, "runs": tc.listed([])}

    def test_the_push_lands_on_the_admitted_commit(self):  # decision 0226
        self.assertEqual(work.admitted_at(dict(OPENING, branch_head=SHA)), SHA)
        self.assertEqual(work.admitted_at(OPENING), BASE)
        for admit in ({}, {"branch_head": None, "base_head": "B" * 40}, {"branch_head": "d" * 39}):
            self.assertIsNone(work.admitted_at(admit), admit)

    def test_an_opening_is_given_the_branch_its_one_read_told(self):  # decision 1208
        given = work.work(self.TOLD, OPENING, {"name": "qa-lead"}, config(), READER)
        self.assertEqual(given, {"reader": READER, "branch": BRANCH, "branch_head": SHA,
                                 "login": "combsmith-sf-qa-lead[bot]", "judged": None, "runs": tc.listed([])})
        self.assertEqual(set(given), set(apply.WORK))
        self.assertEqual(set(given), set(a_work(b"")) - {"fetch"})
        self.assertTrue(apply._given(given, ISSUE))

    @pending
    def test_an_implementing_run_is_given_the_contract_a_person_approved(self):  # decision 0025, I-30
        # Not built: an implementing Run's work (stories S8 and S9) names the approved contract its push may not touch.
        admit = dict(OPENING, role="dev-lead", intent="implement", pull_request=9)
        given = work.work(self.TOLD, admit, {"name": "dev-lead"}, dict(config(), app={"name": "combsmith-sf-dev-lead"}),
                          READER)
        self.assertIsNotNone(given["judged"])

    def test_anything_but_the_contract_writers_opening_is_given_no_work(self):
        for told, admit, role, conf in ((None, OPENING, "qa-lead", config()),
                                        (self.TOLD, dict(OPENING, pull_request=9), "qa-lead", config()),
                                        (self.TOLD, OPENING, "dev-lead", config()),
                                        (self.TOLD, dict(OPENING, role="dev-lead"), "dev-lead", config()),
                                        (self.TOLD, dict(OPENING, role="dev-lead"), "qa-lead", config()),
                                        (self.TOLD, dict(OPENING, item=dict(ISSUE, type="pull_request")), "qa-lead",
                                         config()),
                                        (self.TOLD, OPENING, "qa-lead", dict(config(), app={"name": ""})),
                                        (self.TOLD, OPENING, "qa-lead", dict(config(), app=None))):
            self.assertIsNone(work.work(told, admit, {"name": role}, conf, READER), (told, admit, role))


if __name__ == "__main__":
    unittest.main()
