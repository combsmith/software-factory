"""The readiness port's reads of a Consumer repo, the facts `controller/consumers.py` compares (issue 401)."""
from __future__ import annotations

import base64
import copy
import json
import unittest

from adapters import github, readiness
from controller import consumers
from tests.support import ROOT

ENTRY = json.loads((ROOT / "examples" / "consumer.json").read_text(encoding="utf-8"))
REPO, SHA = ENTRY["repo"], "a" * 40
OWNER, ADVISORY, OWN = "@combsmith/org-leads", ["factory/advisory/astra"], ["combsmith-sf-pr-review"]
SETUP, TEST = ENTRY["verify"]["setup"], ENTRY["verify"]["test"]
RULES = "/repos/%s/rules/branches/main?per_page=100" % REPO
TOKEN = "/repos/%s/actions/permissions/workflow" % REPO
OWNERS = "# The machine user owns every path.\n*  @combsmith/org-leads\t\r\n\ndocs/ @combsmith/org-leads\n"
REVIEW = dict(consumers.REVIEW_RULE, required_reviewers=[], allowed_merge_methods=["squash"])
# The facts of the parts still to come, as a ready repo has them.
LATER = {"reviewers": {name: True for name in ENTRY["reviewers"]}, "fork_approval": "first_time_contributors",
         "secret_scanning": "enabled", "push_protection": "enabled",
         "environments": {"pages": {"policy": {"custom_branch_policies": True, "protected_branches": False},
                                    "branches": [["main", "branch"]], "can_admins_bypass": False}},
         "apps": [], "coderabbit_auto_approvals": None}


def at(path: str) -> str:
    return "/repos/%s/contents/%s?ref=%s" % (REPO, path, SHA)


def a_file(path: str, text: str = "#!/bin/sh\n") -> tuple:
    data = text.encode("utf-8")
    return 200, {"type": "file", "path": path, "size": len(data), "encoding": "base64",
                 "content": base64.b64encode(data).decode("ascii")}


ABSENT = (404, {"message": "Not Found"})


def answers(**change) -> dict:
    """A ready repo's answers, by path; `change` sets or, with None, drops one by its name here."""
    paths = {
        "repo": ("/repos/%s" % REPO, (200, {"default_branch": "main"})),
        "ref": ("/repos/%s/git/ref/heads/main" % REPO,
                (200, {"ref": "refs/heads/main", "object": {"type": "commit", "sha": SHA}})),
        "token": (TOKEN, (200, {"default_workflow_permissions": "read"})),
        "setup": (at(SETUP), a_file(SETUP)), "test": (at(TEST), a_file(TEST)),
        "github_owners": (at(".github/CODEOWNERS"), a_file(".github/CODEOWNERS", OWNERS)),
        "rules": (RULES, (200, [
            {"type": "pull_request", "parameters": REVIEW},
            {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "verify"}]}},
            {"type": "code_scanning", "parameters": {"code_scanning_tools": [{"tool": "CodeQL"}]}},
            {"type": "deletion"}])),
    }
    for name, answer in change.items():
        paths[name] = (paths[name][0] if name in paths else at(name), answer)
    return {path: answer for path, answer in paths.values() if answer is not None}


class Paths:
    """A transport that answers each path it is given with its `(status, body)`, keeps what it was asked, and raises
    for the rest."""

    def __init__(self, answers: dict, headers=None):
        self.answers, self.asked, self.headers = answers, [], headers or {}

    def send(self, req):
        self.asked.append(req["path"])
        if req["method"] != "GET" or req["path"] not in self.answers:
            raise github.Unanswered("not this path")
        status, body = self.answers[req["path"]]
        return {"status": status, "headers": dict(self.headers), "body": copy.deepcopy(body)}


def read(**change) -> dict:
    return readiness.read(Paths(answers(**change)), ENTRY)


class Read(unittest.TestCase):
    def test_a_ready_repos_facts_are_read_as_the_comparison_takes_them(self):
        facts = read()
        self.assertEqual(facts, {
            "default_branch": "main", "scripts": {SETUP: True, TEST: True},
            "code_owners": [["*", [OWNER]], ["docs/", [OWNER]]], "workflow_token": "read",
            "review_rule": REVIEW, "required_checks": ["verify", "CodeQL"]})
        self.assertEqual(consumers.missing(ENTRY, dict(LATER, **facts), OWNER, ADVISORY, OWN), [])

    def test_every_file_is_read_at_the_default_branchs_head(self):
        transport = Paths(answers())
        readiness.read(transport, ENTRY)
        files = [path for path in transport.asked if "/contents/" in path]
        self.assertEqual(files, [at(SETUP), at(TEST), at(".github/CODEOWNERS")])

    def test_a_repo_that_names_none_is_never_asked(self):
        for repo in ("widgets", "owner/..", "owner/a b", None):
            transport = Paths(answers())
            self.assertEqual(readiness.read(transport, dict(ENTRY, repo=repo)), dict.fromkeys(readiness.FACTS), repo)
            self.assertEqual(transport.asked, [], repo)

    def test_a_default_branch_not_read_leaves_each_fact_on_it_unread(self):
        for change in ({"repo": (500, {})}, {"ref": None}, {"repo": (200, {"default_branch": ""})}):
            facts = read(**change)
            self.assertEqual(facts, dict(dict.fromkeys(readiness.FACTS), workflow_token="read"), change)
            self.assertEqual(consumers.missing(ENTRY, dict(LATER, **facts), OWNER, ADVISORY, OWN),
                             ["code_owners_unread", "environments_unread", "required_checks_unread",
                              "review_rule_unread", "scripts_unread"], change)

    def test_a_branch_no_rule_may_name_is_never_asked_for_its_rules(self):
        branch = "a..b"
        paths = answers(repo=(200, {"default_branch": branch}))
        paths["/repos/%s/git/ref/heads/%s" % (REPO, branch)] = (200, {"ref": "refs/heads/" + branch,
                                                                      "object": {"type": "commit", "sha": SHA}})
        transport = Paths(paths)
        facts = readiness.read(transport, ENTRY)
        self.assertEqual((facts["default_branch"], facts["review_rule"], facts["required_checks"]), (branch, None, None))
        self.assertFalse([path for path in transport.asked if "/rules/" in path])

    def test_a_workflow_token_not_read_is_unread(self):
        self.assertEqual(read(token=(403, {}))["workflow_token"], None)
        self.assertEqual(read(token=(200, {"default_workflow_permissions": "write"}))["workflow_token"], "write")


class Scripts(unittest.TestCase):
    def test_a_script_github_says_is_absent_is_missing(self):
        self.assertEqual(read(setup=ABSENT)["scripts"], {SETUP: False, TEST: True})
        self.assertEqual(consumers.missing(ENTRY, dict(LATER, **read(test=ABSENT)), OWNER, ADVISORY, OWN),
                         ["test_script_missing"])

    def test_a_script_not_read_as_one_file_is_unread(self):
        listed = (200, [a_file(SETUP + "/x")[1]])
        for answer in (None, (500, {}), (203, a_file(SETUP)[1]), (404, {"message": "Bad credentials"}), (404, []), listed,
                       (200, dict(a_file(SETUP)[1], type="symlink")), (200, dict(a_file(SETUP)[1], path=TEST)),
                       (200, dict(a_file(SETUP)[1], type=None)), (200, [])):
            self.assertIsNone(read(setup=answer)["scripts"], answer)

    def test_a_script_named_by_no_file_path_is_never_asked(self):
        for path in ("../setup.sh", "scripts/./setup.sh", "a b", "", None):
            transport = Paths(answers())
            entry = dict(ENTRY, verify=dict(ENTRY["verify"], setup=path))
            self.assertIsNone(readiness.read(transport, entry)["scripts"], path)
            self.assertEqual([asked for asked in transport.asked if "/contents/" in asked], [at(".github/CODEOWNERS")], path)


class CodeOwners(unittest.TestCase):
    def test_the_first_code_owners_file_github_finds_is_read(self):
        found = read(github_owners=ABSENT, CODEOWNERS=a_file("CODEOWNERS", "* @someone\n"),
                     **{"docs/CODEOWNERS": a_file("docs/CODEOWNERS", OWNERS)})
        self.assertEqual(found["code_owners"], [["*", ["@someone"]]])
        self.assertEqual(read(github_owners=ABSENT, CODEOWNERS=ABSENT,
                              **{"docs/CODEOWNERS": a_file("docs/CODEOWNERS", "* @a @b\n")})["code_owners"],
                         [["*", ["@a", "@b"]]])

    def test_no_code_owners_file_is_no_owner(self):
        facts = read(github_owners=ABSENT, CODEOWNERS=ABSENT, **{"docs/CODEOWNERS": ABSENT})
        self.assertEqual(facts["code_owners"], [])
        self.assertEqual(consumers.missing(ENTRY, dict(LATER, **facts), OWNER, ADVISORY, OWN),
                         ["machine_user_not_code_owner"])

    def test_a_pattern_without_an_owner_is_read_as_owned_by_none(self):
        self.assertEqual(read(github_owners=a_file(".github/CODEOWNERS", "* @a\nsrc/ \n"))["code_owners"],
                         [["*", ["@a"]], ["src/", []]])

    def test_a_code_owners_file_not_read_whole_is_unread_never_the_next(self):
        whole = a_file(".github/CODEOWNERS", OWNERS)[1]
        for answer in ((500, {}), (200, dict(whole, size=whole["size"] + 1)), (200, dict(whole, encoding="none")),
                       (200, dict(whole, content="not base64!")), (200, dict(whole, content=None)),
                       (200, dict(whole, size="1")), a_file(".github/CODEOWNERS", "a\\ b @a\n"),
                       (200, dict(whole, content=base64.b64encode(b"\xff").decode(), size=1)),
                       a_file(".github/CODEOWNERS", "#x\x85* @combsmith/org-leads\n"),
                       a_file(".github/CODEOWNERS", "*\u3000@combsmith/org-leads\n"),
                       a_file(".github/CODEOWNERS", "* @combsmith/org-leads # all of it\n")):
            self.assertIsNone(read(github_owners=answer, CODEOWNERS=a_file("CODEOWNERS", OWNERS))["code_owners"],
                              answer)


class ReviewRule(unittest.TestCase):
    def rules(self, *rules, headers=None) -> dict:
        return readiness.read(Paths(answers(rules=(200, list(rules))), headers), ENTRY)

    def test_the_review_rules_parameters_are_read_as_github_gives_them(self):
        self.assertEqual(self.rules({"type": "deletion"})["review_rule"], {})
        self.assertEqual(self.rules({"type": "pull_request", "parameters": {"required_approving_review_count": 2}})
                         ["review_rule"], {"required_approving_review_count": 2})

    def test_a_review_rule_not_read_whole_or_given_twice_is_unread(self):
        one = {"type": "pull_request", "parameters": REVIEW}
        for rules in ((one, one), (one, {"type": ""}), ({"type": "pull_request"},),
                      ({"type": "pull_request", "parameters": []},),
                      ({"type": "pull_request", "parameters": {1: True}},), ("pull_request",),
                      [{"type": "deletion"}] * 99 + [one]):
            self.assertIsNone(self.rules(*rules)["review_rule"], rules)
        self.assertIsNone(self.rules(one, headers={"link": '<https://api.github.com/x?page=2>; rel="next"'})
                          ["review_rule"])
        for answer in ((500, [one]), (200, {"type": "pull_request"}), None):
            self.assertIsNone(read(rules=answer)["review_rule"], answer)


class RequiredChecks(unittest.TestCase):
    def test_each_required_check_and_scanning_tool_is_named(self):
        rules = (200, [{"type": "pull_request", "parameters": REVIEW},
                       {"type": "required_status_checks", "parameters": {"required_status_checks": [
                           {"context": "verify"}, {"context": "factory/advisory/astra", "integration_id": 9}]}},
                       {"type": "code_scanning", "parameters": {"code_scanning_tools": [{"tool": "CodeQL"}]}}])
        facts = read(rules=rules)
        self.assertEqual(facts["required_checks"], ["verify", "factory/advisory/astra", "CodeQL"])
        self.assertEqual(consumers.missing(ENTRY, dict(LATER, **facts), OWNER, ADVISORY, OWN), ["ruleset_names_advisory"])

    def test_required_checks_not_read_whole_are_unread(self):
        for answer in ((500, []), (200, [{"type": "required_status_checks", "parameters": {}}]), None):
            self.assertIsNone(read(rules=answer)["required_checks"], answer)


if __name__ == "__main__":
    unittest.main()
