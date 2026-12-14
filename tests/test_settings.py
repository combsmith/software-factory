"""The settings port's reads of a repo's settings, decision 0239's grant of `push_commits` (issue 1901)."""
from __future__ import annotations

import copy
import json
import pathlib
import unittest

from adapters import github, settings
from controller import configuration
from harness import push_loop
from tests.support import pending

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "owner/widgets"
OTHER = "owner/gadgets"
TOKEN = "/repos/%s/actions/permissions/workflow" % REPO
SCAN = "/repos/%s/code-scanning/default-setup" % REPO
RULES = "/repos/%s/rules/branches/main?per_page=100" % REPO


class Word(str):
    """A word that is a `str` but not exactly one."""


class Equal:
    """A value that says it equals anything."""

    def __eq__(self, other):
        return True

    __hash__ = object.__hash__


class Answers:
    """A transport that answers each path with one status and body, records what it was asked, and raises for the rest."""

    def __init__(self, status=200, body=None, path=None):
        self.status, self.body, self.path, self.asked = status, body, path, []

    def send(self, req):
        self.asked.append((req["method"], req["path"]))
        if req["path"] != self.path:
            raise github.Unanswered("not this path")
        return {"status": self.status, "headers": {}, "body": copy.deepcopy(self.body)}


def recorded_ruleset() -> dict:
    found = json.loads((ROOT / "trials" / "P-57.json").read_text())["exchanges"]
    return next(e for e in found if "/rulesets/" in e["request"]["call"])


def canary() -> str:
    """The repo P-57's trial read its ruleset of."""
    return "/".join(recorded_ruleset()["request"]["call"].split(" ")[1].split("/")[2:4])


def recorded_rules() -> list:
    """The rules of the canary's ruleset as P-57 read them, as GitHub lists a branch's rules, with a pinned check."""
    rules = recorded_ruleset()["response"]["body"]["rules"]
    source = {"ruleset_source_type": "Repository", "ruleset_source": canary(), "ruleset_id": 25328026}
    pinned = {"type": "required_status_checks", "parameters": {"required_status_checks": [
        {"context": "verify", "integration_id": 15368}]}}
    return [dict(rule, **source) for rule in rules + [pinned]]


def recorded_scan_setup() -> dict:
    found = json.loads((ROOT / "trials" / "P-36.json").read_text())["exchanges"]
    return next(e for e in found if e["request"]["call"].endswith("/code-scanning/default-setup"))


class TokenDefault(unittest.TestCase):
    def test_the_default_token_permission_is_read_or_write_alone(self):
        for word in ("read", "write"):
            got = settings.token_default(Answers(body={"default_workflow_permissions": word,
                                                       "can_approve_pull_request_reviews": False}, path=TOKEN), REPO)
            self.assertEqual(got, (word, None))
        asked = Answers(body={"default_workflow_permissions": "write"}, path=TOKEN.replace(REPO, OTHER))
        self.assertEqual(settings.token_default(asked, OTHER), ("write", None))
        self.assertEqual(asked.asked, [("GET", TOKEN.replace(REPO, OTHER))])

    def test_a_default_token_permission_not_read_whole_is_unreadable(self):
        for status, body in ((200, {"default_workflow_permissions": "Write"}), (200, {"default_workflow_permissions": ""}),
                             (200, {"default_workflow_permissions": ["write"]}), (200, {}), (200, None),
                             (200, [{"default_workflow_permissions": "read"}]), (200, "read"),
                             (200, {"default_workflow_permissions": Word("read")}),
                             (200, {"default_workflow_permissions": Equal()}), (206, {"default_workflow_permissions": "read"}),
                             (403, {"default_workflow_permissions": "read"}), (404, {"message": "Not Found"})):
            got = settings.token_default(Answers(status, body, TOKEN), REPO)
            self.assertEqual(got, (None, "token_default_unreadable"), (status, body))
        self.assertEqual(settings.token_default(Answers(path="/elsewhere"), REPO), (None, "token_default_unreadable"))

    def test_a_repo_that_names_no_repo_is_never_asked(self):
        for repo in (None, "", "owner", "owner/..", "o/r/x", "owner/name?x=1", ["o/r"]):
            asked = Answers(body={"default_workflow_permissions": "read"}, path=TOKEN)
            self.assertEqual(settings.token_default(asked, repo), (None, "token_default_unreadable"), repo)
            self.assertEqual(asked.asked, [])


class ScanSetup(unittest.TestCase):
    def test_code_scannings_default_setup_is_read_as_p36_recorded_it(self):
        recorded = recorded_scan_setup()
        asked = "/".join(recorded["request"]["call"].split(" ")[1].split("/")[2:4])
        self.assertEqual(settings.scan_setup(github.Replay([recorded]), asked), ("configured", None))
        got = settings.scan_setup(Answers(body={"state": "not-configured", "languages": []}, path=SCAN), REPO)
        self.assertEqual(got, ("not-configured", None))
        asked = Answers(body={"state": "configured"}, path=SCAN.replace(REPO, OTHER))
        self.assertEqual(settings.scan_setup(asked, OTHER), ("configured", None))
        self.assertEqual(asked.asked, [("GET", SCAN.replace(REPO, OTHER))])

    def test_a_default_setup_not_read_whole_is_unreadable(self):
        for status, body in ((200, {"state": "Configured"}), (200, {"state": "on"}), (200, {"state": None}), (200, {}),
                             (200, ["configured"]), (200, {"state": Word("configured")}), (200, {"state": Equal()}),
                             (201, {"state": "configured"}), (403, {"state": "configured"}), (404, {"message": "Not Found"})):
            got = settings.scan_setup(Answers(status, body, SCAN), REPO)
            self.assertEqual(got, (None, "code_scanning_unreadable"), (status, body))
        self.assertEqual(settings.scan_setup(Answers(path="/elsewhere"), REPO), (None, "code_scanning_unreadable"))

    def test_a_repo_that_names_no_repo_is_never_asked_for_its_setup(self):
        for repo in (None, "owner", "owner/.", 7):
            asked = Answers(body={"state": "configured"}, path=SCAN)
            self.assertEqual(settings.scan_setup(asked, repo), (None, "code_scanning_unreadable"), repo)
            self.assertEqual(asked.asked, [])


class BranchRules(unittest.TestCase):
    def test_a_branchs_rules_are_read_in_githubs_order_with_each_checks_app(self):
        got = settings.branch_rules(Answers(body=recorded_rules(), path=RULES), REPO, "main")
        self.assertEqual(got, ((("deletion", ()), ("non_fast_forward", ()), ("pull_request", ()), ("merge_queue", ()),
                                ("required_status_checks", (("p2-queue-check", None),)),
                                ("required_status_checks", (("verify", 15368),))), None))
        body = [{"type": "workflows", "parameters": {"workflows": [{"path": ".github/workflows/x.yml", "repository_id": 7}]}},
                {"type": "required_status_checks", "parameters": {"required_status_checks": []}}, {"type": "code_scanning"},
                {"type": "Deletion"}, {"type": "required_status_checks", "parameters": {"required_status_checks": [
                    {"context": "verify", "integration_id": 15368}, {"context": "ci/outside", "integration_id": 7}]}}]
        path = "/repos/%s/rules/branches/release%%2Fv1.2?per_page=100" % OTHER
        asked = Answers(body=body, path=path)
        self.assertEqual(settings.branch_rules(asked, OTHER, "release/v1.2"),
                         ((("workflows", ()), ("required_status_checks", ()), ("code_scanning", ()), ("Deletion", ()),
                           ("required_status_checks", (("verify", 15368), ("ci/outside", 7)))), None))
        self.assertEqual(asked.asked, [("GET", path)])
        self.assertEqual(settings.branch_rules(Answers(body=[], path=RULES), REPO, "main"), ((), None))

    def test_branch_rules_not_read_whole_are_unreadable(self):
        def required(*checks):
            return [{"type": "required_status_checks", "parameters": {"required_status_checks": list(checks)}}]
        for status, body in ((206, []), (403, []), (404, {"message": "Not Found"}), (200, {}), (200, None),
                             (200, [{"type": "deletion"}] * 100), (200, [{"type": "deletion"}] * 101), (200, ["deletion"]), (200, [{}]), (200, [{"type": ""}]),
                             (200, [{"type": None}]), (200, [{"type": Word("deletion")}]), (200, [{"type": Equal()}]),
                             (200, [{"type": "required_status_checks"}]),
                             (200, [{"type": "required_status_checks", "parameters": []}]),
                             (200, [{"type": "required_status_checks", "parameters": {"required_status_checks": {}}}]),
                             (200, required("verify")), (200, required({})), (200, required({"context": ""})),
                             (200, required({"context": Word("verify")})), (200, required({"context": 7})),
                             (200, required({"context": "verify", "integration_id": "15368"})),
                             (200, required({"context": "verify", "integration_id": True})),
                             (200, required({"context": "verify", "integration_id": 1.5})),
                             (200, required({"context": "verify", "integration_id": 15368}, {"integration_id": 15368}))):
            got = settings.branch_rules(Answers(status, body, RULES), REPO, "main")
            self.assertEqual(got, (None, "branch_rules_unreadable"), (status, body))
        self.assertEqual(settings.branch_rules(Answers(body=[{"type": "deletion"}] * 99, path=RULES), REPO, "main"),
                         ((("deletion", ()),) * 99, None))
        self.assertEqual(settings.branch_rules(Answers(path="/elsewhere"), REPO, "main"), (None, "branch_rules_unreadable"))

    def test_a_repo_or_branch_that_names_none_is_never_asked_for_its_rules(self):
        for repo, branch in ((None, "main"), ("owner", "main"), ("owner/..", "main"), (REPO, None), (REPO, ""),
                             (REPO, "."), (REPO, ".."), (REPO, "a/../b"), (REPO, "a/./b"), (REPO, "a..b"), (REPO, "/main"),
                             (REPO, "main/"), (REPO, "a//b"), (REPO, "main?x=1"), (REPO, "ma in"), (REPO, "main#x"),
                             (REPO, "%2e%2e"), (REPO, Word("main")), (REPO, ["main"]), (REPO, "a" * 256), (REPO, "topic.lock"),
                             (REPO, "a.lock/b")):
            asked = Answers(body=[], path=RULES)
            self.assertEqual(settings.branch_rules(asked, repo, branch), (None, "branch_rules_unreadable"), (repo, branch))
            self.assertEqual(asked.asked, [])
        asked = Answers(body=[], path="/repos/%s/rules/branches/%s?per_page=100" % (REPO, "a" * 255))
        self.assertEqual(settings.branch_rules(asked, REPO, "a" * 255), ((), None))


class Waiting(unittest.TestCase):
    """Rules that wait on reads not built yet, each expected to fail until its part lands. A stub can pass each, so the
    part that builds a rule rewrites its test to drive the rule, never only takes `@pending` off."""

    @pending
    def test_the_push_grant_is_a_check_the_push_loop_asks(self):
        # Decision 0239: the grant's reads, those here and parts 2-3's, asked before each push, opening and mark ready.
        self.assertIn("grant", push_loop.ORDER)

    @pending
    def test_this_repos_default_token_reads_as_a_trial_recorded_it(self):
        # Decision 0001, its default token clause; the required check and the environments' secrets need tests too.
        home = json.loads((ROOT / "config" / "controller.json").read_text())["home"]["repo"]
        found = [e for path in sorted((ROOT / "trials").glob("P-*.json"))
                 for e in json.loads(path.read_text()).get("exchanges", [])
                 if str((e.get("request") or {}).get("call", "")).startswith("GET " + TOKEN.replace(REPO, home))]
        self.assertEqual([settings.token_default(github.Replay([e]), home) for e in found[:1]], [("read", None)])

    @pending
    def test_classic_protections_required_checks_are_read_by_the_port(self):
        # Decision 0239: a required check of classic branch protection, read with `administration: read` (part 4).
        self.assertTrue(hasattr(settings, "protected_checks"))

    @pending
    def test_the_canarys_branch_rules_read_as_a_trial_recorded_them(self):
        # Decision 0239: the envelope of `branch_rules` is GitHub's documented one until a trial records it.
        found = [e for path in sorted((ROOT / "trials").glob("P-*.json"))
                 for e in json.loads(path.read_text()).get("exchanges", [])
                 if str((e.get("request") or {}).get("call", "")).startswith("GET /repos/%s/rules/branches/main" % canary())]
        self.assertEqual([settings.branch_rules(github.Replay([e]), canary(), "main")[1] for e in found[:1]], [None])

    @pending
    def test_an_environments_branch_policy_is_read_by_the_port(self):
        # Decision 0005: a Work item's branch cannot reach a Factory secret, read from each environment's policy.
        self.assertTrue(hasattr(settings, "branch_policies"))

    @pending
    def test_the_controller_reads_the_list_at_the_base_branchs_head(self):
        # Decisions 0020, 0046 and 0052: the list is the base branch's, read at its head once a pass, not the
        # Controller's own checkout.
        self.assertTrue(hasattr(configuration, "listed_at_base"))

if __name__ == "__main__":
    unittest.main()
