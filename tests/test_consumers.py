"""What a Consumer repo is missing against its entry (`controller/consumers.py`; design section 3.12, decisions 0092 and
0224)."""
from __future__ import annotations

import json
import unittest

from controller import consumers
from tests.support import ROOT
from tools.jsonschema_lite import validate

SCHEMA = json.loads((ROOT / "schemas" / "view-consumers.schema.json").read_text(encoding="utf-8"))
ENTRY = json.loads((ROOT / "examples" / "consumer.json").read_text(encoding="utf-8"))
OWNER, ADVISORY, OWN = "@combsmith/org-leads", ["factory/advisory/astra"], ["combsmith-sf-pr-review"]


PAGES = {"policy": {"custom_branch_policies": True, "protected_branches": False}, "branches": [["main", "branch"]],
         "can_admins_bypass": False}


def ready(**change) -> dict:
    facts = {
        "scripts": {"scripts/factory-setup.sh": True, "scripts/factory-test.sh": True},
        "review_rule": dict(consumers.REVIEW_RULE, required_reviewers=[]),
        "required_checks": ["verify", "CodeQL"],
        "code_owners": [["*", [OWNER]], ["docs/", [OWNER]]],
        "reviewers": {name: True for name in ENTRY["reviewers"]},
        "fork_approval": "first_time_contributors",
        "workflow_token": "read",
        "secret_scanning": "enabled",
        "push_protection": "enabled",
        "default_branch": "main",
        "environments": {"pages": PAGES},
        "apps": [{"slug": "coderabbitai", "permissions": dict(consumers.GRANTS["coderabbitai"])},
                 {"slug": "combsmith-sf-pr-review", "permissions": {"security_events": "write"}}],
        "coderabbit_auto_approvals": False,
    }
    facts.update(change)
    return facts


def missing(facts) -> list:
    return consumers.missing(ENTRY, facts, OWNER, ADVISORY, OWN)


class Ready(unittest.TestCase):
    def test_a_repo_with_every_setting_is_missing_nothing(self):
        self.assertEqual(missing(ready()), [])
        self.assertEqual(missing(ready(fork_approval="all_external_contributors", environments={})), [])
        self.assertEqual(missing(ready(code_owners=[["*", [OWNER.upper()]]])), [])

    def test_each_setting_missing_is_named_by_its_own_code(self):
        rule = consumers.REVIEW_RULE
        cases = {
            "setup_script_missing": [ready(scripts={"scripts/factory-setup.sh": False, "scripts/factory-test.sh": True})],
            "test_script_missing": [ready(scripts={"scripts/factory-setup.sh": True, "scripts/factory-test.sh": False})],
            "review_rule_unmatched": [ready(review_rule={}), ready(review_rule=dict(rule, required_approving_review_count=2)),
                                      ready(review_rule=dict(rule, required_approving_review_count=True)),
                                      ready(review_rule=dict(rule, require_code_owner_review=False)),
                                      ready(review_rule=dict(rule, require_last_push_approval=False)),
                                      ready(review_rule=dict(rule, dismiss_stale_reviews_on_push=False)),
                                      ready(review_rule=dict(rule, require_extra_approval_for_unattributed_changes=True)),
                                      ready(review_rule=dict(rule, required_reviewers=[{"reviewer": {"id": 1}}]))],
            "ruleset_names_advisory": [ready(required_checks=["verify", " Factory/Advisory/Astra "])],
            "machine_user_not_code_owner": [ready(code_owners=[["docs/", [OWNER]]]), ready(code_owners=[]),
                                            ready(code_owners=[["*", [OWNER, "@someone"]]]),
                                            ready(code_owners=[["*", [OWNER]], ["src/", []]])],
            "reviewer_unconfigured": [ready(reviewers=dict(ready()["reviewers"], cubic=False))],
            "fork_runs_unapproved": [ready(fork_approval="first_time_contributors_new_to_github")],
            "workflow_token_writes": [ready(workflow_token="write")],
            "secret_scanning_off": [ready(secret_scanning="disabled")],
            "push_protection_off": [ready(push_protection="disabled")],
            "environment_unrestricted": [ready(environments={"pages": dict(PAGES, **change)}) for change in (
                {"policy": None, "branches": []}, {"can_admins_bypass": True}, {"branches": [["main", "tag"]]},
                {"policy": {"custom_branch_policies": False, "protected_branches": True}, "branches": []},
                {"branches": [["main", "branch"], ["dev", "branch"]]})],
            "app_writes_security_events": [ready(apps=[{"slug": "sonarqubecloud",
                                                        "permissions": dict(consumers.GRANTS["sonarqubecloud"])}])],
            "reviewer_grant_changed": [ready(apps=[{"slug": "scanner", "permissions": {}}])],
            "coderabbit_approves_on_resolve": [ready(coderabbit_auto_approvals=True)],
        }
        for code, facts in cases.items():
            self.assertIn(code, consumers.CODES)
            for each in facts:
                self.assertEqual(missing(each), [code], code)

    def test_a_repo_without_coderabbit_needs_no_file_of_it(self):
        apps = [{"slug": "cubic-dev-ai", "permissions": dict(consumers.GRANTS["cubic-dev-ai"])}]
        self.assertEqual(missing(ready(apps=apps, coderabbit_auto_approvals=None)), [])
        self.assertEqual(missing(ready(apps=apps, coderabbit_auto_approvals="yes")), [])

    def test_every_missing_code_is_given_in_sorted_order(self):
        found = missing(ready(workflow_token="write", secret_scanning="disabled", push_protection="disabled"))
        self.assertEqual(found, ["push_protection_off", "secret_scanning_off", "workflow_token_writes"])


class Grants(unittest.TestCase):
    def test_the_recorded_grants_are_the_installations_p39_read_outside_the_factorys_apps(self):
        trial = json.loads((ROOT / "trials" / "P-39.grants.json").read_text(encoding="utf-8"))
        listed = [one for one in trial["exchanges"] if one["request"]["call"] == "GET /orgs/combsmith/installations"]
        self.assertEqual(len(listed), 1)
        read = {one["app_slug"]: one["permissions"] for one in listed[0]["response"]["body"]["installations"]
                if not one["app_slug"].startswith("combsmith-sf-")}
        self.assertEqual(consumers.GRANTS, read)

    def test_an_app_with_its_recorded_grant_adds_no_code(self):
        for slug, grant in consumers.GRANTS.items():
            found = missing(ready(apps=[{"slug": slug, "permissions": dict(grant)}]))
            self.assertNotIn("reviewer_grant_changed", found, slug)

    def test_a_permission_added_removed_raised_or_lowered_changes_the_grant(self):
        grant = consumers.GRANTS["coderabbitai"]
        removed = {key: level for key, level in grant.items() if key != "checks"}
        for permissions in (dict(grant, administration="read"), removed, dict(grant, actions="write"),
                            dict(grant, contents="read"), {}):
            apps = [{"slug": "coderabbitai", "permissions": permissions}]
            self.assertEqual(missing(ready(apps=apps)), ["reviewer_grant_changed"], permissions)

    def test_an_app_with_no_recorded_grant_changes_it(self):
        for slug in ("scanner", "CodeRabbitAI"):
            apps = ready()["apps"] + [{"slug": slug, "permissions": dict(consumers.GRANTS["coderabbitai"])}]
            self.assertEqual(missing(ready(apps=apps)), ["reviewer_grant_changed"], slug)

    def test_the_factorys_own_apps_are_never_held_to_the_record(self):
        apps = ready()["apps"] + [{"slug": "combsmith-sf-pr-review", "permissions": {"administration": "write"}}]
        self.assertEqual(missing(ready(apps=apps)), [])
        self.assertEqual(missing(ready(apps=[])), [])


class Unread(unittest.TestCase):
    def test_a_fact_absent_or_of_another_shape_is_named_unread_and_never_ready(self):
        cases = {
            "scripts_unread": [{"scripts/factory-setup.sh": True}, {"scripts/factory-setup.sh": 1,
                                                                    "scripts/factory-test.sh": True}, []],
            "review_rule_unread": [None, []] + [dict(consumers.REVIEW_RULE, required_reviewers=value)
                                                for value in (0, False, "", None, {})],
            "required_checks_unread": [None, "verify", [None]],
            "code_owners_unread": [None, [["*"]], [["*", OWNER]], [[None, [OWNER]]], [["*", [None]]], ["*"]],
            "reviewers_unread": [{"coderabbit": True}, dict(ready()["reviewers"], cubic=None), []],
            "fork_approval_unread": [None, "always", 1],
            "workflow_token_unread": [None, "Read"],
            "secret_scanning_unread": [None, True],
            "push_protection_unread": [None, "on"],
            "environments_unread": [None, [], {"pages": None}, {"pages": {"branches": [], "can_admins_bypass": False}},
                                    {"pages": {"policy": None}}] + [{"pages": dict(PAGES, **change)} for change in (
                {"policy": {"custom_branch_policies": 1, "protected_branches": 0}}, {"policy": {}},
                {"policy": "main"}, {"can_admins_bypass": None})],
            "apps_unread": [None, {}, [{"slug": "cubic"}], [{"permissions": {}}], ["cubic"],
                            [{"slug": "scanner", "permissions": {"security_events": ["write"]}}]],
        }
        keys = {"scripts_unread": "scripts", "review_rule_unread": "review_rule", "code_owners_unread": "code_owners",
                "required_checks_unread": "required_checks", "reviewers_unread": "reviewers",
                "environments_unread": "environments", "apps_unread": "apps"}
        for code, values in cases.items():
            self.assertIn(code, consumers.CODES)
            key = keys.get(code, code[:-len("_unread")])
            for value in values:
                facts = ready(**{key: value})
                self.assertEqual(missing(facts), [code], (code, value))
                del facts[key]
                self.assertEqual(missing(facts), [code], (code, "absent"))

    def test_an_unread_default_branch_leaves_the_environments_unread(self):
        for branch in (None, "", 1):
            self.assertEqual(missing(ready(default_branch=branch)), ["environments_unread"])

    def test_apps_unread_are_held_to_the_coderabbit_file_as_if_it_were_installed(self):
        self.assertEqual(missing(ready(apps=None)), ["apps_unread"])
        self.assertEqual(missing(ready(apps=None, coderabbit_auto_approvals=True)),
                         ["apps_unread", "coderabbit_approves_on_resolve"])

    def test_a_coderabbit_setting_unread_is_named_unread(self):
        facts = ready()
        del facts["coderabbit_auto_approvals"]
        self.assertEqual(missing(facts), ["coderabbit_config_unread"])
        for value in ("false", None, 0):
            self.assertEqual(missing(ready(coderabbit_auto_approvals=value)), ["coderabbit_config_unread"], value)

    def test_facts_that_are_no_mapping_are_missing_every_fact(self):
        found = missing(None)
        self.assertNotIn("review_rule_unmatched", found)
        self.assertEqual(len(found), 12)
        self.assertTrue(all(code.endswith("_unread") for code in found))
        self.assertTrue(set(found) <= consumers.CODES)


class Table(unittest.TestCase):
    def test_the_table_holds_each_repo_by_name_with_its_ring_and_sorted_codes(self):
        late, early = dict(ENTRY, repo="Combsmith/zeta", ring="stable"), dict(ENTRY, repo="combsmith/alpha")
        table = consumers.view("p_02KB8Q", "factory/v1.2.3",
                               [(late, ["workflow_token_writes", "apps_unread", "apps_unread"]), (early, [])])
        self.assertEqual(table, {"schema": "view-consumers/1", "pass": "p_02KB8Q", "release": "factory/v1.2.3",
                                 "consumers": [{"repo": "combsmith/alpha", "ring": "next", "missing": []},
                                               {"repo": "Combsmith/zeta", "ring": "stable",
                                                "missing": ["apps_unread", "workflow_token_writes"]}]})
        self.assertEqual(validate(table, SCHEMA), [])

    def test_a_repo_given_twice_in_any_case_is_refused(self):
        with self.assertRaises(ValueError):
            consumers.view("p_02KB8Q", "factory/v1.2.3",
                           [(dict(ENTRY, repo="Combsmith/x"), []), (dict(ENTRY, repo="combsmith/x"), [])])

    def test_the_tables_codes_are_the_comparisons_codes(self):
        self.assertEqual(set(SCHEMA["properties"]["consumers"]["items"]["properties"]["missing"]["items"]["enum"]),
                         consumers.CODES)

    def test_a_table_of_every_code_unread_validates(self):
        table = consumers.view("p_01JA7P", "factory/v0.3.1", [(ENTRY, missing(None))])
        self.assertEqual(validate(table, SCHEMA), [])


if __name__ == "__main__":
    unittest.main()
