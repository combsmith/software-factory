"""The settings port's reads of a repo's settings, decision 0239's grant of `push_commits` (issue 1901)."""
from __future__ import annotations

import base64
import copy
import json
import pathlib
import re
import unittest
import unittest.mock

from adapters import github, settings
from controller import configuration
from tests.support import pending

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "owner/widgets"
OTHER = "owner/gadgets"
TOKEN = "/repos/%s/actions/permissions/workflow" % REPO
SCAN = "/repos/%s/code-scanning/default-setup" % REPO
RULES = "/repos/%s/rules/branches/main?per_page=100" % REPO
LISTED = "/repos/%s/rulesets?includes_parents=true&per_page=100" % REPO
PROTECTION = "/repos/%s/branches/main/protection" % REPO
# A next page named in the other forms a link header allows (issue 2099): among other relations, unquoted, spaced,
# beside a quoted bracket, or on a later link.
NEXTS = ('<https://api.github.com/repositories/1/x?page=2>; rel="next last"',
         '<https://api.github.com/repositories/1/x?page=2>; rel="last next"',
         '<https://api.github.com/repositories/1/x?page=2>; rel=next',
         '<https://api.github.com/repositories/1/x?page=2>;REL = Next',
         '<https://api.github.com/repositories/1/x?page=2>; title="<"; rel="next"; note=">"',
         '<https://api.github.com/repositories/1/x?page=2>; title="a, <"; rel="next"; note=">"',
         '<https://docs.github.com/en/rest>; rel="deprecation"; type="text/html", '
         '<https://api.github.com/repositories/1/x?page=2>; rel="next"')
SHA = "a" * 40
OTHER_SHA = "b" * 40
SUITES = "/repos/%s/commits/%s/check-suites?per_page=100" % (REPO, SHA)
STATUSES = "/repos/%s/commits/%s/status?per_page=100" % (REPO, SHA)
DEPLOYMENTS = "/repos/%s/deployments?sha=%s&per_page=100" % (REPO, SHA)
RUNS = "/repos/%s/actions/runs?head_sha=%s&per_page=100" % (REPO, SHA)
# A permission and its level as a trial's `as` names them, after its last word `permissions`: `metadata: read`, say.
PERMISSION = re.compile(r"([a-z_]+): (read|write)")


class Word(str):
    """A word that is a `str` but not exactly one."""


class Row(dict):
    """An object that is a `dict` but not exactly one."""


class Equal:
    """A value that says it equals anything."""

    def __eq__(self, other):
        return True

    __hash__ = object.__hash__


class Answers:
    """A transport that answers each path with one status and body, records what it was asked, and raises for the rest."""

    def __init__(self, status=200, body=None, path=None):
        self.status, self.body, self.path, self.asked, self.headers = status, body, path, [], {}

    def send(self, req):
        self.asked.append((req["method"], req["path"]))
        if req["path"] != self.path:
            raise github.Unanswered("not this path")
        return {"status": self.status, "headers": dict(self.headers), "body": copy.deepcopy(self.body)}


class Paths:
    """A transport that answers each path it is given with its `(status, body)`, records what it was asked, and raises
    for the rest."""

    def __init__(self, answers: dict):
        self.answers, self.asked = answers, []

    def send(self, req):
        self.asked.append((req["method"], req["path"]))
        if req["path"] not in self.answers:
            raise github.Unanswered("not this path")
        status, body = self.answers[req["path"]]
        return {"status": status, "headers": {}, "body": copy.deepcopy(body)}


class Recorded(github.Replay):
    """A trial's exchanges replayed by `github.Replay`, each once, in order, method and Accept matched; it keeps what
    was asked."""

    def __init__(self, trial: str):
        self.exchanges = json.loads((ROOT / "trials" / (trial + ".json")).read_text())["exchanges"]
        super().__init__(self.exchanges)
        self.asked = []

    def send(self, req):
        self.asked.append((req["method"], req["path"]))
        return super().send(req)


def page_of(at: int) -> str:
    """The path of page `at` of commit `SHA`'s runs: the first is asked with no page named."""
    return RUNS if at == 1 else RUNS + "&page=%d" % at


class Pages:
    """Answers each page of `total` runs, a hundred a page, each its own workflow, a next link before the last;
    `change[page]` changes that page's body, or is `None` for no answer, a status, or `"next"` for a next link."""

    def __init__(self, total: int, change=None):
        self.total, self.change, self.asked = total, change or {}, []

    def send(self, req):
        self.asked.append((req["method"], req["path"]))
        at = next((at for at in range(1, 12) if page_of(at) == req["path"]), None)
        change = self.change.get(at, {})
        if at is None or change is None:
            raise github.Unanswered("not this path")
        rows = [run(path=".github/workflows/%d.yml" % n, ident=n + 1) for n in range((at - 1) * 100, min(at * 100, self.total))]
        body = {"total_count": self.total, "workflow_runs": rows}
        if callable(change):
            change(body)
        last = at * 100 >= self.total
        link = '<https://api.github.com/x?page=%d>; rel="next"' % (at + 1) if not last or change == "next" else ""
        return {"status": change if type(change) is int else 200, "headers": {"link": link} if link else {}, "body": body}


def holds_only(who, minted: set) -> bool:
    """Whether a trial's `as` is an App's or a workflow's token whose name ends `permissions ` and then exactly the
    permissions `minted`, `(permission, level)` pairs joined by `, `; a name not parsed whole is no such token."""
    name = who.get("name") if type(who) is dict and who.get("kind") in ("app", "workflow") else None
    if type(name) is not str or "permissions " not in name:
        return False
    before, after = name.rsplit("permissions ", 1)
    if PERMISSION.search(before):   # a permission named before the last `permissions ` is one more
        return False
    named = [PERMISSION.fullmatch(part) for part in after.split(", ")]
    return all(named) and len(named) == len(minted) and {m.groups() for m in named} == minted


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


def ruleset(target="branch", enforcement="active", source="Repository") -> dict:
    """A ruleset as GitHub lists one: no rule and no condition, as this repo's list answered on 2026-12-14."""
    return {"id": 9, "name": "a ruleset", "target": target, "source_type": source,
            "source": REPO if source == "Repository" else REPO.split("/")[0], "enforcement": enforcement, "node_id": "RRS_x", "_links": {}, "created_at": "2026-12-14T00:00:00Z",
            "updated_at": "2026-12-14T00:00:00Z"}


def recorded(trial: str, part: str) -> dict:
    """The first exchange of trial `trial` whose call holds `part`."""
    found = json.loads((ROOT / "trials" / (trial + ".json")).read_text())["exchanges"]
    return next(e for e in found if part in e["request"]["call"])


def suite(app=15368, runs=1, sha=SHA) -> dict:
    """A check suite as GitHub documents one, its App's id `app`."""
    return {"id": 9, "head_branch": "main", "head_sha": sha, "status": "completed", "latest_check_runs_count": runs,
            "app": {"id": app, "slug": "an-app"}}


def suites(*listed) -> dict:
    return {"total_count": len(listed), "check_suites": list(listed)}


def statuses(*contexts, sha=SHA) -> dict:
    return {"state": "success" if contexts else "pending", "sha": sha, "total_count": len(contexts),
            "statuses": [{"context": context, "state": "success"} for context in contexts]}


def deployment(app=None, sha=SHA) -> dict:
    """A deployment as GitHub documents one, made through App `app`, or through none."""
    return {"id": 9, "sha": sha, "ref": "main", "environment": "production",
            "performed_via_github_app": None if app is None else {"id": app, "slug": "an-app"}}


IDS = iter(range(1, 10 ** 9))   # each run's own id


def run(event="push", path=".github/workflows/ci.yml", sha=SHA, ident=None, branch="main", home=REPO) -> dict:
    """An Actions run as GitHub lists one, with the fields P-35 kept and the branch P-111 and P-115 kept."""
    return {"id": next(IDS) if ident is None else ident, "name": "ci", "path": path, "event": event, "head_branch": branch,
            "head_sha": sha, "status": "completed", "conclusion": "success", "check_suite_id": 8,
            "head_repository": {"id": 9, "full_name": home}}


def runs(*listed) -> dict:
    return {"total_count": len(listed), "workflow_runs": list(listed)}


def recorded_runs() -> dict:
    """P-35's first read of a commit's runs, a dynamic run of code scanning's among them."""
    return recorded("P-35", "/actions/runs?head_sha=")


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
        rules = recorded_rules()
        keys = [tuple(sorted(rule.get("parameters", {}))) for rule in rules]
        self.assertEqual(got, ((("deletion", (), (), ()), ("non_fast_forward", (), (), ()), ("pull_request", (), keys[2], ()),
                                ("merge_queue", (), keys[3], ()),
                                ("required_status_checks", (("p2-queue-check", None),), keys[4], ()),
                                ("required_status_checks", (("verify", 15368),), ("required_status_checks",), ())), None))
        self.assertIn("required_reviewers", keys[2])
        # Two tools out of alphabetical order, read in GitHub's order.
        scanned = {"type": "code_scanning", "parameters": {"code_scanning_tools": [
            {"tool": "Semgrep"}, {"tool": "CodeQL", "security_alerts_threshold": "all", "alerts_threshold": "errors"}], "x": True}}
        body = [{"type": "workflows", "parameters": {"workflows": [{"path": ".github/workflows/x.yml", "repository_id": 7}]}},
                {"type": "required_status_checks", "parameters": {"required_status_checks": []}}, scanned,
                {"type": "Deletion"}, {"type": "required_status_checks", "parameters": {"required_status_checks": [
                    {"context": "verify", "integration_id": 15368}, {"context": "ci/outside", "integration_id": 7}]}},
                {"type": "pull_request", "parameters": {"z": 1, "automatic_copilot_code_review_enabled": False}},
                {"type": "code_scanning", "parameters": {"code_scanning_tools": []}}]
        path = "/repos/%s/rules/branches/release%%2Fv1.2?per_page=100" % OTHER
        asked = Answers(body=body, path=path)
        self.assertEqual(settings.branch_rules(asked, OTHER, "release/v1.2"),
                         ((("workflows", (), ("workflows",), ()), ("required_status_checks", (), ("required_status_checks",), ()),
                           ("code_scanning", (), ("code_scanning_tools", "x"), ("Semgrep", "CodeQL")), ("Deletion", (), (), ()),
                           ("required_status_checks", (("verify", 15368), ("ci/outside", 7)), ("required_status_checks",), ()),
                           ("pull_request", (), ("automatic_copilot_code_review_enabled", "z"), ()),
                           ("code_scanning", (), ("code_scanning_tools",), ())), None))
        self.assertEqual(asked.asked, [("GET", path)])
        self.assertEqual(settings.branch_rules(Answers(body=[], path=RULES), REPO, "main"), ((), None))
        # A parameter's name is read with its case: the grant refuses one no record names (issue 2070).
        queued = [{"type": "merge_queue", "parameters": {"merge_method": "SQUASH", "Merge_method": "MERGE"}}]
        self.assertEqual(settings.branch_rules(Answers(body=queued, path=RULES), REPO, "main"),
                         ((("merge_queue", (), ("Merge_method", "merge_method"), ()),), None))

    def test_branch_rules_not_read_whole_are_unreadable(self):
        def required(*checks):
            return [{"type": "required_status_checks", "parameters": {"required_status_checks": list(checks)}}]

        def scanning(*tools):
            return [{"type": "code_scanning", "parameters": {"code_scanning_tools": list(tools)}}]
        for status, body in ((206, []), (403, []), (404, {"message": "Not Found"}), (200, {}), (200, None),
                             (200, [{"type": "deletion"}] * 100), (200, [{"type": "deletion"}] * 101), (200, ["deletion"]), (200, [{}]), (200, [{"type": ""}]),
                             (200, [{"type": None}]), (200, [{"type": Word("deletion")}]), (200, [{"type": Equal()}]),
                             (200, [{"type": "required_status_checks"}]),
                             (200, [{"type": "required_status_checks", "parameters": []}]),
                             (200, [{"type": "required_status_checks", "parameters": {}}]),
                             (200, [{"type": "required_status_checks", "parameters": {"required_status_checks": {}}}]),
                             (200, required("verify")), (200, required({})), (200, required({"context": ""})),
                             (200, required({"context": Word("verify")})), (200, required({"context": 7})),
                             (200, required({"context": "verify", "integration_id": "15368"})),
                             (200, required({"context": "verify", "integration_id": True})),
                             (200, required({"context": "verify", "integration_id": 1.5})),
                             (200, required({"context": "verify", "integration_id": 15368}, {"integration_id": 15368})),
                             # A rule's parameters not an object, or a name no text; a scanning rule's tools unlisted.
                             (200, [{"type": "deletion", "parameters": None}]), (200, [{"type": "pull_request", "parameters": []}]),
                             (200, [{"type": "pull_request"}]), (200, [{"type": "merge_queue"}]),
                             (200, [{"type": "merge_queue", "parameters": {"": 1}}]),
                             (200, [{"type": "merge_queue", "parameters": {Word("x"): 1}}]),
                             (200, [{"type": "merge_queue", "parameters": {7: 1}}]),
                             (200, [{"type": "merge_queue", "parameters": {"x": 1, "": 2}}]),
                             (200, [{"type": "merge_queue", "parameters": {"": 1, "x": 2}}]),
                             (200, [{"type": "code_scanning"}]), (200, [{"type": "code_scanning", "parameters": {}}]),
                             (200, [{"type": "code_scanning", "parameters": {"code_scanning_tools": {}}}]),
                             (200, scanning("CodeQL")), (200, scanning({})), (200, scanning({"tool": ""})),
                             (200, scanning({"tool": 7})), (200, scanning({"tool": Word("CodeQL")})),
                             (200, scanning({"tool": "CodeQL"}, {"tool": None})), (200, scanning({"tool": None}, {"tool": "CodeQL"}))):
            got = settings.branch_rules(Answers(status, body, RULES), REPO, "main")
            self.assertEqual(got, (None, "branch_rules_unreadable"), (status, body))
        self.assertEqual(settings.branch_rules(Answers(body=[{"type": "deletion"}] * 99, path=RULES), REPO, "main"),
                         ((("deletion", (), (), ()),) * 99, None))
        more = Answers(body=[{"type": "deletion"}], path=RULES)
        more.headers = {"link": '<https://api.github.com/repositories/1/rules/branches/main?page=2>; rel="next"'}
        self.assertEqual(settings.branch_rules(more, REPO, "main"), (None, "branch_rules_unreadable"))
        for link in ('<https://api.github.com/repositories/1/rules/branches/main?page=2>; rel="NEXT"',
                     '<https://api.github.com/repositories/1/rules/branches/main?page=2>; rel="next", '
                     '<https://api.github.com/repositories/1/rules/branches/main?page=5>; rel="last"') + NEXTS:
            more = Answers(body=[], path=RULES)
            more.headers = {"link": link}
            self.assertEqual(settings.branch_rules(more, REPO, "main"), (None, "branch_rules_unreadable"), link)
        last = Answers(body=[{"type": "deletion"}], path=RULES)
        last.headers = {"link": '<https://api.github.com/repositories/1/rules/branches/main?page=1>; rel="prev"'}
        self.assertEqual(settings.branch_rules(last, REPO, "main"), ((("deletion", (), (), ()),), None))
        named = Answers(body=[{"type": "deletion"}], path=RULES.replace("/main?", "/next?"))
        named.headers = {"link": '<https://api.github.com/repositories/1/rules/branches/next?page=1>; rel="prev"'}
        self.assertEqual(settings.branch_rules(named, REPO, "next"), ((("deletion", (), (), ()),), None))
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


class Rulesets(unittest.TestCase):
    def test_a_repos_rulesets_are_read_with_each_target_and_enforcement(self):
        body = [ruleset(), ruleset("tag"), ruleset(enforcement="evaluate", source="Organization"),
                ruleset(enforcement="disabled"), ruleset("push", "Active")]
        asked = Answers(body=body, path=LISTED)
        self.assertEqual(settings.rulesets(asked, REPO), ((("branch", "active"), ("tag", "active"), ("branch", "evaluate"),
                                                          ("branch", "disabled"), ("push", "Active")), None))
        self.assertEqual(asked.asked, [("GET", LISTED)])
        self.assertEqual(settings.rulesets(Answers(body=[], path=LISTED), REPO), ((), None))
        path = LISTED.replace(REPO, OTHER)
        self.assertEqual(settings.rulesets(Answers(body=[ruleset("tag")], path=path), OTHER), ((("tag", "active"),), None))

    def test_rulesets_not_read_whole_are_unreadable(self):
        for status, body in ((206, []), (201, []), (403, []), (404, {"message": "Not Found"}), (200, {}), (200, None),
                             (200, (ruleset(),)), (200, [ruleset()] * 100), (200, [ruleset()] * 101), (200, ["branch"]),
                             (200, [["branch", "active"]]), (200, [{}]), (200, [{"target": "branch"}]),
                             (200, [{"enforcement": "active"}]), (200, [ruleset(""), ]), (200, [ruleset(None)]),
                             (200, [ruleset(enforcement="")]), (200, [ruleset(enforcement=None)]),
                             (200, [ruleset(enforcement=True)]), (200, [ruleset(Word("branch"))]),
                             (200, [ruleset(enforcement=Word("active"))]), (200, [ruleset(Equal())]),
                             (200, [ruleset(enforcement=Equal())]), (200, [ruleset(), ruleset(enforcement=7)])):
            got = settings.rulesets(Answers(status, body, LISTED), REPO)
            self.assertEqual(got, (None, "rulesets_unreadable"), (status, body))
        self.assertEqual(settings.rulesets(Answers(body=[ruleset()] * 99, path=LISTED), REPO),
                         ((("branch", "active"),) * 99, None))
        for link in ('<https://api.github.com/repositories/1/rulesets?page=2>; rel="Next"',) + NEXTS:
            more = Answers(body=[ruleset()], path=LISTED)
            more.headers = {"link": link}
            self.assertEqual(settings.rulesets(more, REPO), (None, "rulesets_unreadable"), link)
        last = Answers(body=[ruleset()], path=LISTED)
        last.headers = {"link": '<https://api.github.com/repositories/1/rulesets?page=1&next=1>; rel="prev"'}
        self.assertEqual(settings.rulesets(last, REPO), ((("branch", "active"),), None))
        asked = Answers(path="/elsewhere")
        self.assertEqual(settings.rulesets(asked, REPO), (None, "rulesets_unreadable"))
        self.assertEqual(len(asked.asked), 1)

    def test_the_push_grant_asks_the_rulesets_and_refuses_on_the_guards_code(self):
        # Decision 0239's ruleset rows, wired by the record that replaces decision 2196 (issue 1967).
        from guards import grant
        from harness import push_loop
        from tests.test_harness import granting
        listed, a = settings.rulesets, "a" * 40
        for status, body, headers, code in (
                (200, [ruleset(), ruleset(enforcement="evaluate", source="Organization")], {}, grant.EVALUATED),
                (200, [ruleset("tag", "evaluate"), ruleset(enforcement="disabled")], {}, None),
                (200, [ruleset("push")], {}, grant.RULESET),
                (403, {"message": "Resource not accessible by integration"}, {}, settings.RULESETS_UNREADABLE),
                (200, [ruleset(enforcement="evaluate")] * 100, {}, settings.RULESETS_UNREADABLE),
                (200, [ruleset(enforcement="evaluate")], {"link": NEXTS[0]}, settings.RULESETS_UNREADABLE)):
            asked, sent = [], Answers(status, body, LISTED)
            sent.headers = headers
            with granting(asked), unittest.mock.patch.object(settings, "rulesets", listed):
                self.assertEqual(push_loop.granted(sent, REPO, "main", "work", (a,)), code, (status, body))
            self.assertEqual(sent.asked, [("GET", LISTED)])
            self.assertEqual(len(asked), 1 if code else 12, (status, body))

    def test_a_repo_that_names_no_repo_is_never_asked_for_its_rulesets(self):
        for repo in (None, "", "owner", "owner/..", "owner/.", "owner/widgets/x", "owner/widgets?x=1", Word(REPO), [REPO]):
            asked = Answers(body=[], path=LISTED)
            self.assertEqual(settings.rulesets(asked, repo), (None, "rulesets_unreadable"), repo)
            self.assertEqual(asked.asked, [])


class ProtectedChecks(unittest.TestCase):
    """Classic protection's required checks, read with `administration: read` (decision 0239, issue 1929)."""

    def test_classic_protections_required_checks_are_read_by_the_port(self):
        def protection(*checks, contexts=None):
            listed = [context for context, _ in checks] if contexts is None else contexts
            required = {"strict": True, "contexts": listed, "checks": [{"context": c, "app_id": a} for c, a in checks]}
            return {"required_status_checks": required, "enforce_admins": {"enabled": True}}
        for body, checks in ((protection(("verify", 15368), ("ci/outside", 7)), (("verify", 15368), ("ci/outside", 7))),
                             # Any App, or any status, may meet a check of app_id -1 or null: it is pinned to none.
                             (protection(("ci", -1), ("lint", None)), (("ci", None), ("lint", None))),
                             (protection(), ()), ({"required_status_checks": None}, ()), ({}, ())):
            asked = Answers(body=body, path=PROTECTION)
            self.assertEqual(settings.protected_checks(asked, REPO, "main"), (checks, None), body)
            self.assertEqual(asked.asked, [("GET", PROTECTION)])
        path = "/repos/%s/branches/release%%2Fv1.2/protection" % OTHER
        got = settings.protected_checks(Answers(body=protection(("v", 1)), path=path), OTHER, "release/v1.2")
        self.assertEqual(got, ((("v", 1),), None))
        # A branch with no protection has none; a missing branch says so by its own code.
        unprotected = Answers(404, {"message": "Branch not protected"}, PROTECTION)
        self.assertEqual(settings.protected_checks(unprotected, REPO, "main"), ((), None))
        missing = Answers(404, {"message": "Branch not found"}, PROTECTION)
        self.assertEqual(settings.protected_checks(missing, REPO, "main"), (None, "branch_protection_branch_missing"))

    def test_classic_protection_not_read_whole_is_unreadable(self):
        def required(*checks, **more):
            return {"required_status_checks": dict({"checks": list(checks), "contexts": []}, **more)}
        for status, body in ((403, {"message": "Resource not accessible by integration"}), (404, {"message": "Not Found"}),
                             (404, {"message": Word("Branch not protected")}), (404, {"message": "branch not protected"}),
                             (404, None), (206, {}), (200, None), (200, []), (200, {"required_status_checks": []}),
                             (200, required(checks=None)), (200, {"required_status_checks": {"checks": {}}}),
                             # Each of the two lists is GitHub's to give: one missing is not read as empty.
                             (200, {"required_status_checks": {"checks": [{"context": "ci", "app_id": 9}]}}),
                             (200, {"required_status_checks": {"contexts": []}}), (200, {"required_status_checks": {"strict": True}}),
                             (200, required(contexts={})), (200, required("ci")), (200, required({})),
                             (200, required({"context": "ci"})), (200, required({"context": "", "app_id": 7})),
                             (200, required({"context": 7, "app_id": 7})), (200, required({"context": Word("ci"), "app_id": 7})),
                             (200, required({"context": "ci", "app_id": 0})), (200, required({"context": "ci", "app_id": -2})),
                             (200, required({"context": "ci", "app_id": True})), (200, required({"context": "ci", "app_id": "7"})),
                             (200, required({"context": "ci", "app_id": 1.5})),
                             (200, required({"context": "ci", "app_id": 7}, {"context": "x", "app_id": 0})),
                             # A context listed but in no check, which may be any App's or a status.
                             (200, required(contexts=["ci"])), (200, required({"context": "ci", "app_id": 7}, contexts=["ci", "x"])),
                             (200, required({"context": "ci", "app_id": 7}, contexts=[Word("ci")])),
                             (200, required({"context": "ci", "app_id": 7}, contexts=[None]))):
            got = settings.protected_checks(Answers(status, body, PROTECTION), REPO, "main")
            self.assertEqual(got, (None, "branch_protection_unreadable"), (status, body))
        asked = Answers(path="/elsewhere")
        self.assertEqual(settings.protected_checks(asked, REPO, "main"), (None, "branch_protection_unreadable"))
        self.assertEqual(len(asked.asked), 1)

    def test_a_repo_or_branch_that_names_none_is_never_asked_for_its_protection(self):
        for repo, branch in ((None, "main"), ("owner", "main"), ("owner/..", "main"), (REPO, None), (REPO, ""),
                             (REPO, ".."), (REPO, "a/../b"), (REPO, "/main"), (REPO, "main.lock"), (REPO, Word("main"))):
            asked = Answers(body={}, path=PROTECTION)
            self.assertEqual(settings.protected_checks(asked, repo, branch), (None, "branch_protection_unreadable"), branch)
            self.assertEqual(asked.asked, [])


PATTERNS = "/graphql"


def rules(*nodes, more=False):
    """A GraphQL answer of classic protection's rules, each node `(pattern, checks[, requires[, deploys]])` with checks
    `(context, app id)`; a rule requires its checks and no deployments unless told otherwise."""
    full = [node + (None, None, True, False)[len(node):] for node in nodes]
    listed = [{"pattern": pattern, "requiresStatusChecks": requires, "requiresDeployments": deploys,
               "requiredStatusChecks": None if checks is None
               else [{"context": c, "app": None if a is None else {"databaseId": a}} for c, a in checks]}
              for pattern, checks, requires, deploys in full]
    return {"data": {"repository": {"branchProtectionRules": {"pageInfo": {"hasNextPage": more}, "nodes": listed}}}}


class PatternChecks(unittest.TestCase):
    """The checks and deployments of each classic rule whose pattern may match a branch (record 2255)."""

    def test_each_pattern_that_may_match_the_branch_brings_its_checks(self):
        for body, checks in ((rules(), ()), (rules(("main", (("ci", 7),))), ()),
                             (rules(("factory/x", (("ci", 7),))), (("ci", 7),)), (rules(("Factory/X", (("ci", 7),))), (("ci", 7),)),
                             (rules(("factory/*", (("ci", 7),)), ("main", (("x", 9),))), (("ci", 7),)),
                             # Any pattern of more than a branch's characters may match: GitHub's matching is not redone.
                             (rules(("release/*", (("a", None),)), ("**", (("b", 15368),)), ("f?ctory/x", ())), (("a", None), ("b", 15368))),
                             (rules(("[f]actory/x", None, False)), ()),
                             # A rule whose required checks are turned off brings none, though its list is kept.
                             (rules(("factory/*", (("ci", 7),), False), ("factory/x", (("cd", 9),))), (("cd", 9),))):
            asked = Answers(body=body, path=PATTERNS)
            self.assertEqual(settings.pattern_checks(asked, REPO, "factory/x"), ((checks, False), None), body)
            self.assertEqual(asked.asked, [("POST", PATTERNS)])
        # A rule that may match the branch and requires deployments says so; one that cannot match does not.
        for body, deploys in ((rules(("main", (), True, True)), False), (rules(("factory/*", (), False, True)), True),
                              (rules(("main", (), True, True), ("Factory/X", (("ci", 7),), True, True)), True)):
            asked = Answers(body=body, path=PATTERNS)
            self.assertEqual(settings.pattern_checks(asked, REPO, "factory/x")[0][1], deploys, body)
            self.assertEqual(asked.asked, [("POST", PATTERNS)])

    def test_rules_not_read_whole_are_unreadable(self):
        whole = rules(("factory/*", (("ci", 7),)))
        node = whole["data"]["repository"]["branchProtectionRules"]["nodes"][0]
        for status, body in ((403, whole), (200, None), (200, dict(whole, errors=[{}])), (200, {"data": None}),
                             (200, {"data": {"repository": None}}), (200, {"data": {"repository": {}}}),
                             (200, rules(("factory/*", ()), more=True)), (200, rules(*[("p%d" % n, ()) for n in range(100)])),
                             (200, {"data": {"repository": {"branchProtectionRules": {"nodes": []}}}}),
                             (200, {"data": {"repository": {"branchProtectionRules": {"pageInfo": {"hasNextPage": None}, "nodes": []}}}}),
                             (200, {"data": {"repository": {"branchProtectionRules": {"pageInfo": {"hasNextPage": False}}}}}),
                             (200, rules(("", ()))), (200, rules((None, ()))), (200, rules((Word("main"), ()))),
                             (200, rules(("main", (("", 7),)))), (200, rules(("main", ((None, 7),)))),
                             (200, rules(("main", (("ci", 0),)))), (200, rules(("main", (("ci", True),)))),
                             (200, rules(("main", (("ci", "7"),)))), (200, rules(("main", (), None))),
                             (200, rules(("main", (), 1))), (200, rules(("main", (), "true"))),
                             (200, rules(("main", (), True, None))), (200, rules(("main", (), True, 0))),
                             # A rule that requires checks but gives no list of them may require any (record 2255).
                             (200, rules(("factory/*", None))), (200, rules(("main", None, None)))):
            got = settings.pattern_checks(Answers(status, body, PATTERNS), REPO, "factory/x")
            self.assertEqual(got, (None, "branch_protection_unreadable"), (status, body))
        for broken in ({}, {"requiresStatusChecks": False}, {"requiredStatusChecks": {}}, None, {"requiredStatusChecks": [None]},
                       {"requiredStatusChecks": [{"context": "ci", "app": {}}]}, {"requiredStatusChecks": [{"context": "ci"}]},
                       {"requiresStatusChecks": None, "requiredStatusChecks": []}, {"requiresDeployments": None}):
            body = copy.deepcopy(whole)
            broken = None if broken is None else dict({"pattern": "main", "requiresStatusChecks": True,
                                                       "requiresDeployments": False}, **broken)
            body["data"]["repository"]["branchProtectionRules"]["nodes"] = [node, broken]
            got = settings.pattern_checks(Answers(200, body, PATTERNS), REPO, "factory/x")
            self.assertEqual(got, (None, "branch_protection_unreadable"), broken)
        asked = Answers(path="/elsewhere")
        self.assertEqual(settings.pattern_checks(asked, REPO, "factory/x"), (None, "branch_protection_unreadable"))
        for repo, branch in ((None, "x"), ("owner", "x"), (REPO, ".."), (REPO, None), (REPO, "a*")):
            asked = Answers(body=whole, path=PATTERNS)
            self.assertEqual(settings.pattern_checks(asked, repo, branch), (None, "branch_protection_unreadable"), branch)
            self.assertEqual(asked.asked, [])


class CheckSuites(unittest.TestCase):
    def test_a_commits_check_suites_are_read_with_each_app_and_its_count_of_runs(self):
        asked = Answers(body=suites(suite(), suite(12526, 2), suite(1, 0)), path=SUITES)
        self.assertEqual(settings.check_suites(asked, REPO, SHA), (((15368, 1), (12526, 2), (1, 0)), None))
        self.assertEqual(asked.asked, [("GET", SUITES)])
        self.assertEqual(settings.check_suites(Answers(body=suites(), path=SUITES), REPO, SHA), ((), None))
        listed = [suite(app) for app in range(1, 100)]
        self.assertEqual(len(settings.check_suites(Answers(body=suites(*listed), path=SUITES), REPO, SHA)[0]), 99)

    def test_check_suites_not_read_whole_are_unreadable(self):
        for status, body in ((403, suites()), (404, {"message": "Not Found"}), (200, []), (200, None),
                             (200, {"check_suites": []}), (200, {"total_count": 0}), (200, {"total_count": 1, "check_suites": []}),
                             (200, {"total_count": 0, "check_suites": [suite()]}), (200, {"total_count": True, "check_suites": [suite()]}),
                             (200, {"total_count": 0, "check_suites": {}}), (200, suites(*[suite(app) for app in range(1, 101)])),
                             (200, suites(None)), (200, suites(dict(suite(), app=None))), (200, suites(dict(suite(), app=15368))),
                             (200, suites(suite(0))), (200, suites(suite(True))), (200, suites(suite("15368"))),
                             (200, suites(suite(15368.0))), (200, suites(suite(runs=-1))), (200, suites(suite(runs=None))),
                             (200, suites(suite(runs=True))), (200, suites(suite(sha=OTHER_SHA))),
                             (200, suites(suite(sha=SHA.upper()))), (200, suites(dict(suite(), head_sha=None))),
                             (200, suites(*[suite(app) for app in range(1, 102)])), (200, suites(suite(), suite(runs=False)))):
            got = settings.check_suites(Answers(status, body, SUITES), REPO, SHA)
            self.assertEqual(got, (None, "check_suites_unreadable"), (status, body))
        for sha in (Word(SHA), Equal()):
            listed = Answers(body=suites(suite()), path=SUITES)
            listed.body["check_suites"][0]["head_sha"] = sha
            self.assertEqual(settings.check_suites(listed, REPO, SHA), (None, "check_suites_unreadable"), sha)

    def test_the_canarys_check_suites_read_as_p42_recorded_them(self):
        exchange = recorded("P-42", "/check-suites?per_page=100")
        repo, sha = "/".join(exchange["request"]["call"].split("/")[2:4]), exchange["request"]["call"].split("/")[5]
        got, code = settings.check_suites(github.Replay([exchange]), repo, sha)
        self.assertEqual((len(got), code, got[0], got[-1]), (13, None, (1236702, 0), (57789, 1)))


class CommitStatuses(unittest.TestCase):
    def test_a_commits_statuses_are_counted(self):
        for contexts in ((), ("ci/circleci",), ("a", "b", "c")):
            asked = Answers(body=statuses(*contexts), path=STATUSES)
            self.assertEqual(settings.status_count(asked, REPO, SHA), (len(contexts), None))
            self.assertEqual(asked.asked, [("GET", STATUSES)])
        many = statuses(*["c%d" % n for n in range(99)])
        self.assertEqual(settings.status_count(Answers(body=many, path=STATUSES), REPO, SHA), (99, None))

    def test_statuses_not_read_whole_are_unreadable(self):
        for status, body in ((403, statuses()), (404, {"message": "Not Found"}), (200, []), (200, None),
                             (200, statuses(sha=OTHER_SHA)), (200, dict(statuses(), sha=None)), (200, dict(statuses(), sha=Equal())),
                             (200, dict(statuses(), sha=Word(SHA))), (200, dict(statuses("a"), total_count=0)),
                             (200, dict(statuses(), statuses=None)), (200, dict(statuses("a"), statuses=["a"])),
                             (200, statuses(*["c%d" % n for n in range(100)])), (200, statuses(*["c%d" % n for n in range(101)])),
                             (200, dict(statuses("a"), total_count=True)), (200, dict(statuses("a", "b"), statuses=[{}, "b"])),
                             (200, dict(statuses(), state="failure")), (200, dict(statuses(), state=None))):
            got = settings.status_count(Answers(status, body, STATUSES), REPO, SHA)
            self.assertEqual(got, (None, "commit_statuses_unreadable"), (status, body))

    def test_the_canarys_statuses_read_as_p42_recorded_them(self):
        # P-42 read them with GitHub's default page; the answer is the same at a page of 100.
        exchange = recorded("P-42", "/status,")
        repo, sha = "/".join(exchange["request"]["call"].split("/")[2:4]), exchange["request"]["call"].split("/")[5][:40]
        asked = Answers(body=exchange["response"]["body"], path="/repos/%s/commits/%s/status?per_page=100" % (repo, sha))
        self.assertEqual(settings.status_count(asked, repo, sha), (0, None))


class Deployers(unittest.TestCase):
    def test_a_commits_deployments_are_read_with_the_app_each_was_made_through(self):
        asked = Answers(body=[deployment(), deployment(15368), deployment(1)], path=DEPLOYMENTS)
        self.assertEqual(settings.deployers(asked, REPO, SHA), ((None, 15368, 1), None))
        self.assertEqual(asked.asked, [("GET", DEPLOYMENTS)])
        self.assertEqual(settings.deployers(Answers(body=[], path=DEPLOYMENTS), REPO, SHA), ((), None))
        listed = [deployment() for _ in range(99)]
        self.assertEqual(len(settings.deployers(Answers(body=listed, path=DEPLOYMENTS), REPO, SHA)[0]), 99)

    def test_deployments_not_read_whole_are_unreadable(self):
        no_field = deployment()
        del no_field["performed_via_github_app"]
        for status, body in ((403, []), (404, {"message": "Not Found"}), (200, {}), (200, None),
                             (200, [deployment() for _ in range(100)]), (200, [None]), (200, [deployment(sha=OTHER_SHA)]),
                             (200, [dict(deployment(), sha=Word(SHA))]), (200, [dict(deployment(), sha=Equal())]),
                             (200, [no_field]), (200, [dict(deployment(), performed_via_github_app={})]),
                             (200, [dict(deployment(), performed_via_github_app=15368)]), (200, [deployment(0)]),
                             (200, [deployment(True)]), (200, [deployment("15368")]), (200, [deployment(), deployment(-1)]),
                             (200, [deployment() for _ in range(101)])):
            got = settings.deployers(Answers(status, body, DEPLOYMENTS), REPO, SHA)
            self.assertEqual(got, (None, "deployments_unreadable"), (status, body))

    def test_a_deployment_reads_as_p30_recorded_it(self):
        # P-30 listed one environment's deployments; each names its commit, and here the one asked is that commit.
        exchange = recorded("P-30", "/deployments?")
        listed, repo = exchange["response"]["body"], "/".join(exchange["request"]["call"].split("/")[2:4])
        sha = listed[0]["sha"]
        asked = Answers(body=listed, path="/repos/%s/deployments?sha=%s&per_page=100" % (repo, sha))
        self.assertEqual(settings.deployers(asked, repo, sha), ((None,), None))


class WorkflowRuns(unittest.TestCase):
    def test_a_commits_actions_runs_are_read_with_each_event_path_and_branch(self):
        # Issue 2256: each run's own branch, a pull request's ref or none among them, as GitHub names it.
        dynamic = run("dynamic", "dynamic/github-code-scanning/codeql", branch="refs/pull/7/head")
        asked = Answers(body=runs(run(), dynamic, run("pull_request", ".github/workflows/ci.yml@main", branch=None),
                                  run(branch="work")), path=RUNS)
        self.assertEqual(settings.workflow_runs(asked, REPO, SHA), (
            (("push", ".github/workflows/ci.yml", "main", REPO),
             ("dynamic", "dynamic/github-code-scanning/codeql", "refs/pull/7/head", REPO),
             ("pull_request", ".github/workflows/ci.yml@main", None, REPO), ("push", ".github/workflows/ci.yml", "work", REPO)),
            None))
        self.assertEqual(asked.asked, [("GET", RUNS)])
        self.assertEqual(settings.workflow_runs(Answers(body=runs(), path=RUNS), REPO, SHA), ((), None))
        # Issue 2464: each run's head repository by its full name, or none where GitHub gives no repository or no name.
        fork = dict(run(home="someone/widgets"), head_branch="refs/pull/7/head")
        asked = Answers(body=runs(fork, dict(run(), head_repository=None), dict(run(), head_repository={"id": 9}),
                                  run()), path=RUNS)
        for listed in asked.body["workflow_runs"][3:]:
            del listed["head_repository"]
        self.assertEqual(settings.workflow_runs(asked, REPO, SHA), (
            (("push", ".github/workflows/ci.yml", "refs/pull/7/head", "someone/widgets"),
             ("push", ".github/workflows/ci.yml", "main", None), ("push", ".github/workflows/ci.yml", "main", None),
             ("push", ".github/workflows/ci.yml", "main", None)), None))
        # Issue 2522: a head repository of a null name, beside runs that name the repo, is none.
        asked = Answers(body=runs(run(), run(home=None), run()), path=RUNS)
        self.assertEqual(settings.workflow_runs(asked, REPO, SHA), (
            (("push", ".github/workflows/ci.yml", "main", REPO), ("push", ".github/workflows/ci.yml", "main", None),
             ("push", ".github/workflows/ci.yml", "main", REPO)), None))
        # A full page that holds its count is whole: no next page is asked.
        for many in (99, 100):
            asked = Answers(body=runs(*[run() for _ in range(many)]), path=RUNS)
            self.assertEqual(len(settings.workflow_runs(asked, REPO, SHA)[0]), many)
            self.assertEqual(asked.asked, [("GET", RUNS)])

    def test_a_commits_actions_runs_are_read_on_every_page_while_one_count_stands(self):
        # Issue 2257: each page is read, to GitHub's thousand.
        for total in (101, 200, 250, 999):
            pages = Pages(total)
            got = settings.workflow_runs(pages, REPO, SHA)
            self.assertEqual(got, (tuple(("push", ".github/workflows/%d.yml" % at, "main", REPO) for at in range(total)), None),
                             total)
            self.assertEqual(pages.asked, [("GET", page_of(at)) for at in range(1, -(-total // 100) + 1)], total)

    def test_a_commits_actions_runs_are_read_on_both_pages_as_p115_recorded_them(self):
        # Issue 2281: P-115's commit of 101 runs, read in the canary on two pages; the last names its first, and no next.
        # P-115 kept no head repository, so each reads as none (issue 2464).
        pages = Recorded("P-115")
        asked = pages.exchanges[0]["request"]["call"].split(" ")[1]   # the second page is it and `&page=2`
        repo, sha = "/".join(asked.split("/")[2:4]), asked.split("head_sha=")[1].split("&")[0]
        workflow = ".github/workflows/p115-runs.yml"
        self.assertEqual(settings.workflow_runs(pages, repo, sha),
                         ((("workflow_dispatch", workflow, "trial/p-115", None),) * 100 + (("push", workflow, "trial/p-115", None),),
                          None))
        self.assertEqual(pages.asked, [("GET", asked), ("GET", asked + "&page=2")])

    def test_actions_runs_not_read_whole_on_every_page_are_unreadable(self):
        for total, change, asked in (
                (1000, {}, 1), (1001, {}, 1),
                # A run made or gone between pages moves the count.
                (250, {2: lambda body: body.update(total_count=251)}, 2),
                (250, {3: lambda body: body.update(total_count=249)}, 3),
                # A page short of a hundred before the last, or the last short of the count, or past it.
                (250, {2: lambda body: body["workflow_runs"].pop()}, 2),
                (250, {3: lambda body: body["workflow_runs"].pop()}, 3),
                (250, {3: lambda body: body["workflow_runs"].append(run())}, 3),
                (250, {2: lambda body: body.update(total_count="250")}, 2),
                (250, {2: lambda body: body.update(workflow_runs=None)}, 2),
                (250, {2: None}, 2), (250, {3: 403}, 3),
                # The last page names a page after it.
                (250, {3: "next"}, 3), (200, {2: "next"}, 2),
                # Pages that shift between reads name a run twice: page 2 repeats page 1's last.
                (250, {2: lambda body: body["workflow_runs"][0].update(id=100)}, 3)):
            pages = Pages(total, change)
            self.assertEqual(settings.workflow_runs(pages, REPO, SHA), (None, "workflow_runs_unreadable"), (total, change))
            self.assertEqual(len(pages.asked), asked, (total, change))

    def test_actions_runs_not_read_whole_are_unreadable(self):
        for status, body in ((403, runs()), (404, {"message": "Not Found"}), (206, runs(run())), (200, []), (200, None),
                             (200, {"workflow_runs": []}), (200, {"total_count": 0}), (200, {"total_count": 1, "workflow_runs": []}),
                             (200, {"total_count": 0, "workflow_runs": [run()]}), (200, {"total_count": True, "workflow_runs": [run()]}),
                             (200, {"total_count": 0, "workflow_runs": {}}),
                             (200, runs(*[run() for _ in range(101)])), (200, runs(None)), (200, runs("push")),
                             (200, runs(run(event=None))), (200, runs(run(event=""))), (200, runs(run(event=1))),
                             (200, runs(run(path=None))), (200, runs(run(path=""))), (200, runs(run(path=[".github"]))),
                             (200, runs(run(), run(path=Word(".github/workflows/ci.yml")))),
                             (200, runs(run(event=Equal()))), (200, runs(run(sha=OTHER_SHA))), (200, runs(run(sha=SHA.upper()))),
                             (200, runs(run(sha=None))), (200, runs(run(sha=Word(SHA)))), (200, runs(run(sha=Equal()))),
                             (200, runs(run(event=Word("push")))), (200, runs(Row(run()))),
                             (200, runs(run(ident=1), dict(run(sha=OTHER_SHA), id=10))), (200, runs(run(ident=3), run(ident=3))),
                             (200, runs(run(ident=0))), (200, runs(run(ident=True))), (200, runs(run(ident="9"))),
                             (200, runs(dict(run(), id=None))), (200, runs(run(branch=""))), (200, runs(run(branch=7))),
                             (200, runs(run(branch=Word("main")))), (200, runs(run(branch=["main"]))),
                             (200, runs(run(branch=True))), (200, runs(run(), run(branch={"name": "main"}))),
                             # Issue 2464: a head repository or its name of another type, or an empty name.
                             (200, runs(dict(run(), head_repository=REPO))), (200, runs(dict(run(), head_repository=7))),
                             (200, runs(dict(run(), head_repository=Row({"full_name": REPO})))), (200, runs(run(home=""))),
                             (200, runs(run(), run(home=7))), (200, runs(run(home=Word(REPO))))):
            got = settings.workflow_runs(Answers(status, body, RUNS), REPO, SHA)
            self.assertEqual(got, (None, "workflow_runs_unreadable"), (status, body))
        for removed in ("event", "path", "head_sha"):
            listed = runs(run())
            del listed["workflow_runs"][0][removed]
            self.assertEqual(settings.workflow_runs(Answers(body=listed, path=RUNS), REPO, SHA),
                             (None, "workflow_runs_unreadable"), removed)

    def test_actions_runs_that_name_a_next_page_are_unreadable(self):
        for link in NEXTS:
            asked = Answers(body=runs(run()), path=RUNS)
            asked.headers = {"link": link}
            self.assertEqual(settings.workflow_runs(asked, REPO, SHA), (None, "workflow_runs_unreadable"), link)
        # A link that names a branch `next` in its target alone names no next page.
        asked = Answers(body=runs(run()), path=RUNS)
        asked.headers = {"link": '<https://api.github.com/repos/owner/widgets/branches/next>; rel="last"'}
        self.assertEqual(settings.workflow_runs(asked, REPO, SHA), ((("push", ".github/workflows/ci.yml", "main", REPO),), None))

    def test_an_actions_run_no_seen_workflow_made_is_read_by_the_port(self):
        # Decision 0239: an Actions run of no workflow the read saw, code scanning's dynamic run as P-35 recorded it,
        # is read with its event and path (issue 1930); the grant refuses it, as `Grant` shows.
        exchange = recorded_runs()
        call = exchange["request"]["call"].split(" ")[1]
        repo, sha = "/".join(call.split("/")[2:4]), call.split("head_sha=")[1][:40]
        asked = Answers(body=exchange["response"]["body"],
                        path="/repos/%s/actions/runs?head_sha=%s&per_page=100" % (repo, sha))
        got, code = settings.workflow_runs(asked, repo, sha)
        # P-35 kept no run's branch or head repository, so each reads as none, as a null one does.
        self.assertEqual((len(got), code, got[0]), (5, None, ("pull_request", ".github/workflows/p36-sarif.yml", None, None)))
        self.assertIn(("dynamic", "dynamic/github-code-scanning/codeql", None, None), got)


class CommitReports(unittest.TestCase):
    def test_a_repo_or_commit_that_names_none_is_never_asked_for_its_reports(self):
        reads = ((settings.check_suites, "check_suites_unreadable"), (settings.status_count, "commit_statuses_unreadable"),
                 (settings.deployers, "deployments_unreadable"), (settings.workflow_runs, "workflow_runs_unreadable"))
        for repo, sha in ((None, SHA), ("owner", SHA), ("owner/..", SHA), (REPO, None), (REPO, "a" * 7), (REPO, "a" * 41),
                          (REPO, SHA.upper()), (REPO, "g" * 40), (REPO, Word(SHA)), (REPO, SHA + "\n"), (REPO, "main")):
            for read, code in reads:
                asked = Answers(body=[], path=None)
                self.assertEqual(read(asked, repo, sha), (None, code), (read, repo, sha))
                self.assertEqual(asked.asked, [], (read, repo, sha))

    def test_a_report_never_answered_is_unreadable(self):
        for read, code in ((settings.check_suites, "check_suites_unreadable"),
                           (settings.status_count, "commit_statuses_unreadable"), (settings.deployers, "deployments_unreadable"),
                           (settings.workflow_runs, "workflow_runs_unreadable")):
            asked = Answers(body=[], path=None)
            self.assertEqual(read(asked, REPO, SHA), (None, code), read)
            self.assertEqual(len(asked.asked), 1, read)


class Grant(unittest.TestCase):
    def test_the_push_grant_asks_each_commits_actions_runs_and_its_workflows_after_its_reports(self):
        # Decision 0239's first row (issue 1930): a commit's runs are judged against the workflows read at it, and no
        # run beside an Actions suite that ran is unreadable, as the two reads disagree.
        from guards import grant
        from harness import push_loop
        folder = "/repos/%s/contents/.github/workflows?ref=%s" % (REPO, SHA)
        ci = "/repos/%s/contents/.github/workflows/ci.yml?ref=%s" % (REPO, SHA)
        text = "on: push\n"
        listing = [{"name": "ci.yml", "path": ".github/workflows/ci.yml", "type": "file"}]
        held = {"type": "file", "path": ".github/workflows/ci.yml", "size": len(text), "encoding": "base64",
                "content": base64.b64encode(text.encode()).decode()}
        work = RULES.replace("/main?", "/work?")
        # Each branch's classic patterns are read after its protection (record 2255).
        reports = [("GET", path) for path in (SCAN, LISTED, RULES, PROTECTION)] + [("POST", PATTERNS)] \
            + [("GET", path) for path in (work, PROTECTION.replace("/main/", "/work/"))] + [("POST", PATTERNS)] \
            + [("GET", path) for path in (SUITES, STATUSES, DEPLOYMENTS)]
        for ran, listed, code, asked in (
                (runs(run()), listing, None, [RUNS, folder, ci]),
                (runs(run(path=".github/workflows/made.yml")), listing, grant.RUN, [RUNS, folder, ci]),
                # Issue 2256: code scanning's dynamic run passes on the base the grant is asked of, and on no other branch.
                (runs(run("dynamic", "dynamic/github-code-scanning/codeql")), listing, None, [RUNS, folder, ci]),
                (runs(run("dynamic", "dynamic/github-code-scanning/codeql", branch="work")), listing, grant.RUN,
                 [RUNS, folder, ci]),
                (runs(run("dynamic", "dynamic/github-code-scanning/codeql", branch="refs/pull/7/head")), listing, grant.RUN,
                 [RUNS, folder, ci]),
                (runs(run("dynamic", "dynamic/dependabot/dependabot-updates")), listing, grant.RUN, [RUNS, folder, ci]),
                (runs(), listing, grant.UNREADABLE, [RUNS, folder, ci]),
                (None, listing, "workflow_runs_unreadable", [RUNS]),
                (runs(run()), None, "workflows_unreadable", [RUNS, folder]),
                # No run still reads the workflows, and fails closed where they cannot be read: no folder among them.
                (runs(), None, "workflows_unreadable", [RUNS, folder])):
            answers = Paths({SCAN: (200, {"state": "not-configured"}), LISTED: (200, []), RULES: (200, []), work: (200, []),
                             PROTECTION: (404, {"message": "Branch not protected"}),
                             PROTECTION.replace("/main/", "/work/"): (404, {"message": "Branch not found"}),
                             SUITES: (200, suites(suite())),
                             STATUSES: (200, statuses()), DEPLOYMENTS: (200, []), ci: (200, held), PATTERNS: (200, rules())})
            if ran is not None:
                answers.answers[RUNS] = (200, ran)
            if listed is not None:
                answers.answers[folder] = (200, listed)
            self.assertEqual(push_loop.granted(answers, REPO, "main", "work", (SHA,)), code, ran)
            self.assertEqual(answers.asked, reports + [("GET", path) for path in asked], ran)

    def test_a_commits_actions_suites_that_ran_number_its_runs_as_p111_recorded_them(self):
        # Decision 2292 (issue 2258): each Actions suite that ran holds one run, re-runs included, so more such suites
        # than runs is a run the read missed. The count agrees at each P-111 read; one run fewer is unreadable.
        from guards import grant
        found = json.loads((ROOT / "trials" / "P-111.json").read_text())["exchanges"]
        reads = [e for e in found if "/check-suites?" in e["request"]["call"] or "/actions/runs?" in e["request"]["call"]]
        judged = []
        for listed, ran in zip(reads[::2], reads[1::2]):
            call = listed["request"]["call"].split(" ")[1]
            repo, sha = "/".join(call.split("/")[2:4]), call.split("/")[5]
            got, why = settings.check_suites(github.Replay([listed]), repo, sha)
            runs, gone = settings.workflow_runs(github.Replay([ran]), repo, sha)
            seen = tuple(sorted({path for _, path, _, _ in runs if path.startswith(".github/")}))
            ours = sum(1 for app, count in got if app == 15368 and count)
            judged.append((why, gone, ours, len(runs), grant.ran(runs, seen, got, 15368, "main", repo)))
            self.assertEqual(grant.ran(runs[1:], seen, got, 15368, "main", repo), grant.UNREADABLE, sha)
        # The default head's Dependabot run refuses even on `main` (issue 2256).
        self.assertEqual(judged, [(None, None, 3, 3, None)] * 3 + [(None, None, 3, 3, grant.RUN)])

class Waiting(unittest.TestCase):
    """Rules that wait on reads not built yet, each expected to fail until its part lands. A stub can pass each, so the
    part that builds a rule rewrites its test to drive the rule, never only takes `@pending` off."""

    @pending
    def test_this_repos_default_token_reads_as_a_trial_recorded_it(self):
        # Decision 0001, its default token clause; the required check and the environments' secrets need tests too.
        home = json.loads((ROOT / "config" / "controller.json").read_text())["home"]["repo"]
        found = [e for path in sorted((ROOT / "trials").glob("P-*.json"))
                 for e in json.loads(path.read_text()).get("exchanges", [])
                 if str((e.get("request") or {}).get("call", "")).startswith("GET " + TOKEN.replace(REPO, home))]
        self.assertEqual([settings.token_default(github.Replay([e]), home) for e in found[:1]], [("read", None)])

    @pending
    def test_the_canarys_branch_rules_read_as_a_trial_recorded_them(self):
        # Decision 0239: the envelope of `branch_rules` is GitHub's documented one until a trial records it.
        found = [e for path in sorted((ROOT / "trials").glob("P-*.json"))
                 for e in json.loads(path.read_text()).get("exchanges", [])
                 if str((e.get("request") or {}).get("call", "")).startswith("GET /repos/%s/rules/branches/main" % canary())]
        self.assertEqual([settings.branch_rules(github.Replay([e]), canary(), "main")[1] for e in found[:1]], [None])

    @pending
    def test_an_evaluate_mode_ruleset_is_listed_as_a_trial_recorded_it(self):
        # Decision 2455's limit: whether the list names a ruleset in evaluate mode to a token holding only the grant's
        # need for it is untested until trial P-110 records it (issue 2454); no other trial's list is taken.
        need = json.loads((ROOT / "config" / "apps.json").read_text())["needs"]["read:grant.rules"]
        trial = ROOT / "trials" / "P-110.json"
        found = [e for e in (json.loads(trial.read_text()).get("exchanges", []) if trial.exists() else [])
                 if str((e.get("request") or {}).get("call", "")).startswith("GET /repos/%s/rulesets?" % canary())
                 and holds_only((e.get("request") or {}).get("as"), {(need["permission"], need["level"])})]
        self.assertIn(("branch", "evaluate"), [pair for e in found[:1]
                                               for pair in settings.rulesets(github.Replay([e]), canary())[0] or ()])

    @pending
    def test_an_installed_app_that_builds_the_branches_is_read_by_the_port(self):
        # Decision 0239: an App installed on the repo that builds its branches, which needs a ruling of its own.
        self.assertTrue(hasattr(settings, "installed_apps"))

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
