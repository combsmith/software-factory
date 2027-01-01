"""`harness/work.py`: an issue's Run's item read again, and the work an opening is given (issue 838)."""
from __future__ import annotations

import contextlib
import copy
import unittest
import unittest.mock

from adapters import github
from harness import apply, work
from tests import support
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
    return dict({"item": dict(ISSUE), "branch_head": SHA, "linked": [], "complete": {"branch": True}}, **over)


class Read(unittest.TestCase):
    def read(self, record=RECORD, made=None, told=None, fail=None, listed=None, call=None, kept=None):
        """`work.issue` through stand-ins, and what each was asked: `fail` names the one that raises, and what; the
        issues port keeps `kept` as the approved contracts it read."""
        asked = {}
        listed = tc.listed([]) if listed is None else listed

        def standin(name, answer):
            def call(*a, **k):
                asked.setdefault(name, []).append((a, k))
                if fail is not None and fail[0] == name:
                    raise fail[1]
                if name == "told" and kept:
                    k["contracts"].update(kept)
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
        self.assertEqual(told, {"branch": BRANCH, "branch_head": SHA, "runs": tc.listed([]), "drafts": {}})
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

    def test_each_drafts_head_word_and_approved_contract_come_from_the_one_read(self):  # I-29
        head = {"sha": BASE, "ref": "factory-work/issue-838-1"}
        linked = [{"number": 9, "head": head, "contract": "approved"}, {"number": 7, "head": None},
                  {"number": 5}, {"number": 4, "head": head, "contract": "none"}]
        judged = ({"schema": "acceptance/1"}, "acceptance/838.json")
        # The port keeps the approved contract in the dict `issue` handed it, outside the facts.
        (_, _, _, told), asked = self.read(told=(issue_facts(linked=linked), "t", BRANCH), kept={9: judged})
        (_, k), = asked["told"]
        self.assertEqual(k["contracts"], {9: judged})
        self.assertEqual(told["drafts"], {9: {"head": head, "contract": "approved", "judged": judged},
                                          7: {"head": None, "contract": None, "judged": None},
                                          4: {"head": head, "contract": "none", "judged": None}})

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

    def implementing(self, draft=None, **over):
        """`work.work` of dev-lead's implementing Run on draft 9, its contract approved as the one read kept it."""
        draft = dict(self.DRAFT, **over) if draft is None else draft
        told = dict(self.TOLD, drafts={9: draft})
        conf = dict(config(), app={"name": "combsmith-sf-dev-lead"})
        conf["kernel"] = dict(conf["kernel"], author_role="dev-lead")
        return work.work(told, self.IMPLEMENTING, {"name": "dev-lead"}, conf, READER), told, conf

    CRITERION = {"id": "AC-1", "statement": "A draft is given its contract.", "priority": "P0",
                 "check": {"kind": "test", "ref": "tests/acceptance/test_work.py::test_given"}}
    DRAFT = {"head": {"sha": BASE, "ref": "factory-work/issue-838-1"}, "contract": "approved",
             "judged": ({"schema": "acceptance/1", "item": dict(ISSUE), "criteria": [CRITERION],
                         "protected_paths": ["acceptance/838.json", "tests/acceptance/test_work.py"]},
                        "acceptance/838.json")}
    IMPLEMENTING = dict(OPENING, role="dev-lead", intent="implement", pull_request=9, branch_head=BASE)

    def test_an_implementing_run_is_given_the_contract_a_person_approved(self):  # decision 0025, I-29
        given, told, conf = self.implementing()
        self.assertEqual(given, {"reader": READER, "branch": "factory-work/issue-838-1", "branch_head": BASE,
                                 "login": "combsmith-sf-dev-lead[bot]", "judged": self.DRAFT["judged"],
                                 "runs": tc.listed([])})
        self.assertTrue(apply._given(given, ISSUE))
        # An issue that asks no contract holds the push to none but the base's list.
        self.assertIsNone(self.implementing(contract="none", judged=None)[0]["judged"])
        # The word and the contract disagree, or the contract is not the admitted issue's own: no work.
        contract, at = self.DRAFT["judged"]
        for over in ({"contract": "none"}, {"judged": None}, {"judged": (contract,)}, {"judged": [contract, at]},
                     {"judged": (contract, "acceptance/839.json")}, {"judged": (contract, "838.json")},
                     {"judged": (dict(contract, item=dict(ISSUE, number=839)), at)}, {"judged": ([], at)},
                     {"judged": (dict(contract, item=None), at)}):
            self.assertIsNone(self.implementing(**over)[0], over)
        # Any other word, or a draft not told on the issue's work branch, is no work.
        for over in ({"contract": "changed"}, {"contract": "not_approved"}, {"contract": None},
                     {"contract": "changed", "judged": None}, {"head": None},
                     {"head": {"sha": BASE, "ref": "factory-work/issue-839-1"}}, {"head": {"sha": "B" * 40,
                                                                                         "ref": BRANCH}}):
            self.assertIsNone(self.implementing(**over)[0], over)
        _, told, conf = self.implementing()
        for drafts in ({}, {8: self.DRAFT}, None, {9: None}):
            self.assertIsNone(work.work(dict(told, drafts=drafts), self.IMPLEMENTING, {"name": "dev-lead"}, conf,
                                        READER), drafts)
        # Only the author Role the Kernel names implements, never the contract writer, and only for `implement`.
        unnamed = dict(conf, kernel=dict(conf["kernel"], author_role=None))
        for admit, role, conf_ in ((self.IMPLEMENTING, "dev-lead", unnamed),
                                   (dict(self.IMPLEMENTING, role="qa-lead"), "qa-lead",
                                    dict(conf, kernel=dict(conf["kernel"], author_role="qa-lead"))),
                                   (dict(self.IMPLEMENTING, intent="open-pull-request"), "dev-lead", conf),
                                   (dict(self.IMPLEMENTING, pull_request=[9]), "dev-lead", conf),
                                   (dict(self.IMPLEMENTING, pull_request=9.0), "dev-lead", conf),
                                   (self.IMPLEMENTING, "dev-lead", dict(conf, app={"name": ""})),
                                   (self.IMPLEMENTING, "dev-lead", dict(conf, app=None))):
            self.assertIsNone(work.work(told, admit, {"name": role}, conf_, READER), (admit["role"], role))

    def test_an_implementing_run_is_given_the_draft_it_was_admitted_on(self):  # I-29
        other = {"head": {"sha": SHA, "ref": "factory-work/issue-838-3"}, "contract": "approved",
                 "judged": (dict(self.DRAFT["judged"][0], criteria=[dict(self.CRITERION, id="AC-2")],
                                 protected_paths=["acceptance/838.json"]), "acceptance/838.json")}
        _, told, conf = self.implementing()
        told = dict(told, drafts={4: other, 9: self.DRAFT})
        for number, draft in ((9, self.DRAFT), (4, other)):
            admit = dict(self.IMPLEMENTING, pull_request=number, branch_head=draft["head"]["sha"])
            given = work.work(told, admit, {"name": "dev-lead"}, conf, READER)
            self.assertEqual((given["branch"], given["branch_head"], given["judged"]),
                             (draft["head"]["ref"], draft["head"]["sha"], draft["judged"]), number)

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
        # A Role with no name, admitted for none, is refused, never raised on.
        nameless = {k: v for k, v in OPENING.items() if k != "role"}
        for admit in (nameless, dict(nameless, pull_request=9)):
            self.assertIsNone(work.work(self.TOLD, admit, {}, config(), READER), admit)


class Fixing(unittest.TestCase):
    BRANCH = "factory-work/issue-838-3"
    ITEM = {"repo": HOME, "type": "pull_request", "number": 9}
    FIX = {"run": "r_01JA7X", "item": dict(ITEM), "role": "dev-lead", "intent": "fix-findings"}
    TOLD = {"branch": BRANCH, "branch_head": SHA, "runs": tc.listed([]), "judged": Work.DRAFT["judged"], "number": 9}
    FACTS = {"opened_for": 838, "acceptance": {"approved": "sha256:" + "a" * 64, "head": "sha256:" + "a" * 64},
             "complete": {"acceptance": True}}

    def fixing(self, told=None, facts=None, admit=None, role="dev-lead", **conf):
        """`work.fixing` of dev-lead's fix Run on pull request 9, which the Factory opened for issue 838."""
        conf_ = dict(config(), **dict({"app": {"name": "combsmith-sf-dev-lead"}}, **conf))
        conf_["kernel"] = dict(conf_["kernel"], author_role="dev-lead")
        told = dict(self.TOLD if told is None else told, facts=self.FACTS if facts is None else facts)
        return work.fixing(told, self.FIX if admit is None else admit, {"name": role}, conf_, READER)

    def test_a_fix_is_given_its_pull_requests_branch_and_the_contract_a_person_approved(self):  # issue 2572
        given = self.fixing()
        self.assertEqual(given, {"reader": READER, "branch": self.BRANCH, "branch_head": SHA,
                                 "login": "combsmith-sf-dev-lead[bot]", "judged": Work.DRAFT["judged"],
                                 "runs": tc.listed([])})
        self.assertTrue(apply._given(given, self.ITEM))
        # An issue that asks no contract holds the push to none but the base's list.
        self.assertIsNone(self.fixing(dict(self.TOLD, judged=None), dict(self.FACTS, acceptance=None))["judged"])
        # The facts and the contract kept disagree, or the contract is not the issue's own: no work.
        contract, at = Work.DRAFT["judged"]
        for told, facts in ((dict(self.TOLD, judged=None), self.FACTS),
                            (self.TOLD, dict(self.FACTS, acceptance=None)),
                            (dict(self.TOLD, judged=None), dict(self.FACTS, acceptance=None, complete={})),
                            (dict(self.TOLD, judged=None),
                             dict(self.FACTS, acceptance=None, complete={"acceptance": False})),
                            (self.TOLD, dict(self.FACTS, acceptance=dict(self.FACTS["acceptance"], approved=None))),
                            (self.TOLD, dict(self.FACTS, acceptance="approved")),
                            (dict(self.TOLD, judged=(contract, "acceptance/839.json")), self.FACTS),
                            (dict(self.TOLD, judged=(dict(contract, item=dict(ISSUE, number=839)), at)), self.FACTS),
                            (dict(self.TOLD, judged=(dict(contract, item=dict(ISSUE, number=839)),
                                                     "acceptance/839.json")), self.FACTS),
                            (dict(self.TOLD, judged=[contract, at]), self.FACTS)):
            self.assertIsNone(self.fixing(told, facts), (told["judged"], facts["acceptance"], facts["complete"]))

    def test_a_fix_is_given_only_the_work_branch_of_the_issue_its_pull_request_was_opened_for(self):  # issue 2572
        for told, facts in ((dict(self.TOLD, branch="factory-work/issue-839-1"), self.FACTS),
                            (dict(self.TOLD, branch="feature/838"), self.FACTS),
                            (dict(self.TOLD, branch=None), self.FACTS),
                            (self.TOLD, dict(self.FACTS, opened_for=None)),
                            (self.TOLD, dict(self.FACTS, opened_for="838")),
                            (dict(self.TOLD, judged=None), dict(self.FACTS, opened_for="838", acceptance=None)),
                            (self.TOLD, dict(self.FACTS, opened_for=839)),
                            (dict(self.TOLD, branch_head=None), self.FACTS),
                            (dict(self.TOLD, branch_head="d" * 39), self.FACTS),
                            (dict(self.TOLD, number=10), self.FACTS),
                            ({k: v for k, v in self.TOLD.items() if k != "number"}, self.FACTS)):
            self.assertIsNone(self.fixing(told, facts), (told["branch"], told["branch_head"], facts["opened_for"],
                                                         told.get("number")))

    def test_only_the_author_roles_fix_on_a_pull_request_is_given_work(self):  # issue 2572
        for admit, role, conf in ((self.FIX, "qa-lead", {}), (self.FIX, "pr-review", {}),
                                  (dict(self.FIX, role="qa-lead"), "dev-lead", {}),
                                  (dict(self.FIX, intent="implement"), "dev-lead", {}),
                                  (dict(self.FIX, intent="review-change"), "dev-lead", {}),
                                  (dict(self.FIX, item=dict(ISSUE)), "dev-lead", {}),
                                  ({k: v for k, v in self.FIX.items() if k != "item"}, "dev-lead", {}),
                                  (self.FIX, "dev-lead", {"app": {"name": ""}}),
                                  (self.FIX, "dev-lead", {"app": None})):
            self.assertIsNone(self.fixing(admit=admit, role=role, **conf), (admit, role, conf))
        conf = dict(config(), app={"name": "combsmith-sf-dev-lead"})
        conf["kernel"] = dict(conf["kernel"], author_role="dev-lead")
        # What the one read did not tell, or told with no facts, is no work.
        for told in (["x"], None, self.TOLD, dict(self.TOLD, facts=None), dict(self.TOLD, facts=["x"])):
            self.assertIsNone(work.fixing(told, self.FIX, {"name": "dev-lead"}, conf, READER), told)
        self.assertIsNotNone(work.fixing(dict(self.TOLD, facts=self.FACTS), self.FIX, {"name": "dev-lead"}, conf,
                                         READER))
        conf = dict(config(), app={"name": "combsmith-sf-qa-lead"})
        # Neither a Kernel that names no author Role nor the contract writer named the author fixes.
        for author in (None, "qa-lead"):
            conf["kernel"] = dict(conf["kernel"], author_role=author)
            role = author or "dev-lead"
            self.assertIsNone(work.fixing(dict(self.TOLD, facts=self.FACTS), dict(self.FIX, role=role),
                                          {"name": role}, conf, READER), author)
        self.assertIsNone(work.fixing(dict(self.TOLD, facts=self.FACTS), dict(self.FIX, role=None), {}, conf, READER))
        # Nor does a Kernel whose author Role is named blank, whatever the Role's own name.
        conf["kernel"] = dict(conf["kernel"], author_role="")
        self.assertIsNone(work.fixing(dict(self.TOLD, facts=self.FACTS), dict(self.FIX, role=""), {"name": ""}, conf,
                                      READER))

if __name__ == "__main__":
    unittest.main()
