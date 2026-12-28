"""The mutants of `schemas/controller.schema.json`: tools/mutants.py runs them."""

TARGETS = ("schemas/controller.schema.json",)
MUTANTS = [
    # Issues 328 and 329: what reconciliation left whole, or alarmed on, that it should not have.
    # Issue 887: the follow-ons of #885.
    ('a Role named hand with no account yet is allowed', 'schemas/controller.schema.json',
     '              "enum": []',
     '              "enum": [null]', ('tests.test_reconcile.Hand.test_a_hands_resolution_of_a_roles_thread_is_matched_to_the_act_the_last_pass_named',)),
    ('a Role may be named hand', 'schemas/controller.schema.json',
     '              "enum": []',
     '              "type": ["object", "null"]', ('tests.test_reconcile.Hand.test_a_hands_resolution_of_a_roles_thread_is_matched_to_the_act_the_last_pass_named',)),
    # Issue 2573: the release App's account, by an id from 1, its type and its bot's login.
    ('the Controller may name no release account', 'schemas/controller.schema.json',
     '"queue",\n        "release",\n', '"queue",\n', ('tests.test_release_step.Step.test_the_release_account_is_a_bot_by_an_id_from_1_and_its_bots_login',)),
    ('a release account of id 0 is allowed', 'schemas/controller.schema.json',
     '"minimum": 1\n            },\n            "type": {\n              "const": "Bot"\n            },\n            "login": {\n              "type": "string",\n              "pattern": "^[a-z0-9][a-z0-9-]*\\\\[bot\\\\]$"\n            }\n          }\n        },\n        "maintainer"',
     '"minimum": 0\n            },\n            "type": {\n              "const": "Bot"\n            },\n            "login": {\n              "type": "string",\n              "pattern": "^[a-z0-9][a-z0-9-]*\\\\[bot\\\\]$"\n            }\n          }\n        },\n        "maintainer"', ('tests.test_release_step.Step.test_the_release_account_is_a_bot_by_an_id_from_1_and_its_bots_login',)),
    ('a release account of any type is allowed', 'schemas/controller.schema.json',
     '"type": {\n              "const": "Bot"\n            },\n            "login": {\n              "type": "string",\n              "pattern": "^[a-z0-9][a-z0-9-]*\\\\[bot\\\\]$"\n            }\n          }\n        },\n        "maintainer"',
     '"type": {},\n            "login": {\n              "type": "string",\n              "pattern": "^[a-z0-9][a-z0-9-]*\\\\[bot\\\\]$"\n            }\n          }\n        },\n        "maintainer"', ('tests.test_release_step.Step.test_the_release_account_is_a_bot_by_an_id_from_1_and_its_bots_login',)),
]
