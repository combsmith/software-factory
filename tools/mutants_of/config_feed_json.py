"""The mutants of `config/feed.json`: tools/mutants.py runs them."""

TARGETS = ("config/feed.json",)
MUTANTS = [
    # Issue 838: a Run that ended on a person's code holds its item, and a person is asked what attempts_exhausted asks.
    ("a person is asked another question of a Run that ended person", "config/feed.json",
     '"reason": "run_needs_person",\n      "question": "allowance_spent",\n      "choices": [\n        "renew_allowance",\n        "close"\n',
     '"reason": "run_needs_person",\n      "question": "allowance_spent",\n      "choices": [\n        "close"\n',
     ("tests.test_decide.Ceilings.test_a_run_that_ended_person_holds_the_item_and_calls_a_person_and_spends_no_attempt",)),
    # Issue 757: a Role's Run that ended environment or never started is counted apart from the Run ceiling.
    ("a person at the bound apart is asked another question", "config/feed.json",
     '"reason": "environment_ceiling",\n      "question": "allowance_spent",\n      "choices": [\n        "renew_allowance",\n        "close"\n',
     '"reason": "environment_ceiling",\n      "question": "allowance_spent",\n      "choices": [\n        "close"\n', ("tests.test_decide.Ceilings.test_a_run_that_spent_no_model_is_counted_apart_from_the_run_ceiling",)),
    # A change to a path only a person decides waits under its own code (issue 746, decision 0207).
    ('the feed asks nothing of a change to a person-only path', 'config/feed.json',
     '    {\n      "reason": "path_needs_person",\n      "question": "a_path_needs_you",\n      "choices": [\n        "approve",\n        "close"\n      ]\n    },\n',
     '',
     ('tests.test_tools.Examples.test_every_reason_that_needs_a_person_says_what_is_asked',)),
    ("the feed asks of a person-only path what it asks of a model Lens's input", 'config/feed.json',
     '      "question": "a_path_needs_you",\n',
     '      "question": "a_lens_input_needs_you",\n',
     ('tests.test_decide.TheFactorysOwnRules.test_a_change_to_a_path_only_a_person_decides_waits_for_a_person',)),
    ('the feed offers a person no approval of a change to a person-only path', 'config/feed.json',
     '      "question": "a_path_needs_you",\n      "choices": [\n        "approve",\n',
     '      "question": "a_path_needs_you",\n      "choices": [\n',
     ('tests.test_decide.TheFactorysOwnRules.test_a_change_to_a_path_only_a_person_decides_waits_for_a_person',)),
    # Issue 1698: a criterion only a person passes waits for a person, who is asked to approve or close.
    ('the feed asks nothing of a criterion waiting for a person', 'config/feed.json',
     '    {\n      "reason": "acceptance_needs_person",\n      "question": "a_criterion_needs_you",\n      "choices": [\n        "approve",\n        "close"\n      ]\n    },\n',
     '',
     ('tests.test_tools.Examples.test_every_reason_that_needs_a_person_says_what_is_asked',)),
    ("the feed asks of a criterion waiting for a person what it asks of a person-only path", 'config/feed.json',
     '      "question": "a_criterion_needs_you",\n', '      "question": "a_path_needs_you",\n',
     ("tests.test_decide.Acceptance.test_only_human_criteria_lacking_wait_for_a_person_and_a_reported_one_for_its_reporter",)),
    # Issue 1699: a criterion no Lens may report holds for a person, who names a reporter or approves another contract.
    ("the feed asks of a criterion with no reporter what it asks of one waiting for a person", 'config/feed.json',
     '      "question": "a_criterion_has_no_reporter",\n', '      "question": "a_criterion_needs_you",\n',
     ("tests.test_decide.Acceptance.test_a_criterion_no_lens_may_report_is_a_hold",)),
    # Issue 2078: a security thread the queue App resolved asks a person to resolve it again.
    ('the feed asks nothing of a security thread the queue App resolved', 'config/feed.json',
     '    {\n      "reason": "security_thread_needs_person",\n      "question": "a_person_is_asked",\n      "choices": [\n        "resolve_thread",\n        "close"\n      ]\n    },\n',
     '',
     ('tests.test_tools.Examples.test_every_reason_that_needs_a_person_says_what_is_asked',)),
    ("a person is offered no way to resolve again a security thread the queue App resolved", 'config/feed.json',
     '"reason": "security_thread_needs_person",\n      "question": "a_person_is_asked",\n      "choices": [\n        "resolve_thread",\n        "close"\n',
     '"reason": "security_thread_needs_person",\n      "question": "a_person_is_asked",\n      "choices": [\n        "close"\n',
     ("tests.test_decide.OnlyAPersonEnds.test_a_security_thread_the_queue_app_resolved_waits_on_a_person_who_resolves_it_again",)),
    # Issue 2771: the ruling on an author's answer asks a person to resolve the thread or close.
    ("the feed asks nothing of a thread that waits for a ruling", 'config/feed.json',
     '    {\n      "reason": "adjudication_needs_person",\n      "question": "a_person_is_asked",\n      "choices": [\n        "resolve_thread",\n        "close"\n      ]\n    },\n',
     '',
     ('tests.test_tools.Examples.test_every_reason_that_needs_a_person_says_what_is_asked',)),
    ("a person is offered no way to resolve a thread that waits for a ruling", 'config/feed.json',
     '"reason": "adjudication_needs_person",\n      "question": "a_person_is_asked",\n      "choices": [\n        "resolve_thread",\n        "close"\n',
     '"reason": "adjudication_needs_person",\n      "question": "a_person_is_asked",\n      "choices": [\n        "close"\n',
     ("tests.test_decide.Convergence.test_the_owners_turn_calls_a_person_and_admits_no_run",)),
    # Issue 2766: a conflict on a pull request the Factory opened asks a person to resolve it or close.
    ('the feed asks nothing of a conflict', 'config/feed.json',
     '    {\n      "reason": "conflict",\n      "question": "conflict_needs_you",\n      "choices": [\n        "fix_the_source",\n        "close"\n      ]\n    },\n',
     '',
     ('tests.test_tools.Examples.test_every_reason_that_needs_a_person_says_what_is_asked',)),
    ("a person is offered no way to resolve a conflict", 'config/feed.json',
     '"question": "conflict_needs_you",\n      "choices": [\n        "fix_the_source",\n',
     '"question": "conflict_needs_you",\n      "choices": [\n',
     ("tests.test_decide.Content.test_a_conflict_calls_a_person_only_on_a_pull_request_the_factory_opened",)),
]
