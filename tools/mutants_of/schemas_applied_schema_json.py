"""The mutants of `schemas/applied.schema.json`: tools/mutants.py runs them."""

TARGETS = ("schemas/applied.schema.json",)
MUTANTS = [
    # Issue 838: the opening Run's draft is the model's title and body alone, each bounded here by GitHub's limits.
    ('applied/1 records no opening', 'schemas/applied.schema.json',
     '              "push_commits",\n              "open_pull_request",\n              "submit_review",\n',
     '              "push_commits",\n              "submit_review",\n',
     ('tests.test_approve.Records.test_an_approval_is_an_effect_apply_records_and_no_result_may_ask_for',)),
    # Decision 0224: an advisory Result apply took is shown, and recorded with its check run's key.
    ('applied/1 records no advice shown', 'schemas/applied.schema.json',
     '              "shown",\n', '',
     ('tests.test_steps.Apply.test_apply_shows_each_advisory_result_held_as_its_own_neutral_check_run',)),
    ("applied/1 holds an advisory key in words", 'schemas/applied.schema.json',
     '"pattern": "^[A-Za-z0-9_=:-]{1,100}$"', '"pattern": "^.{1,100}$"',
     ('tests.test_steps.Apply.test_apply_shows_each_advisory_result_held_as_its_own_neutral_check_run',)),
    ("applied/1 reads no earlier Release's held advice", 'schemas/applied.schema.json',
     '              "held",\n', '', ('tests.test_steps.Apply.test_apply_shows_each_advisory_result_held_as_its_own_neutral_check_run',)),
    ('applied/1 records no advisory mint refused', 'schemas/applied.schema.json',
     '              "token_not_minted",\n', '', ('tests.test_steps.Apply.test_apply_shows_each_advisory_result_held_as_its_own_neutral_check_run',)),
    ('applied/1 records no advisory revocation unconfirmed', 'schemas/applied.schema.json',
     '"not_read_back",\n              "token_not_revoked"\n', '"not_read_back"\n', ('tests.test_steps.Apply.test_apply_shows_each_advisory_result_held_as_its_own_neutral_check_run',)),
    # Issue 1848: the three codes of apply's own for advice withheld and a failed dependency.
    ('applied/1 records no advisory Result without its digest', 'schemas/applied.schema.json',
     '              "advice_no_digest",\n', '', ('tests.test_steps.Apply.test_apply_tells_advice_withheld_and_a_failed_dependency_apart',)),
    ('applied/1 records no advisory Result not delivered', 'schemas/applied.schema.json',
     '              "advice_not_delivered",\n', '', ('tests.test_steps.Apply.test_apply_tells_advice_withheld_and_a_failed_dependency_apart',)),
    # Issue 2046: a Result delivered with its digest but past what apply reads.
    ('applied/1 records no advisory Result too large', 'schemas/applied.schema.json',
     '              "advice_too_large",\n', '', ('tests.test_steps.Apply.test_apply_records_what_it_took_of_each_advisory_result',)),
    ('applied/1 records no advisory Lens of a failed dependency', 'schemas/applied.schema.json',
     '              "dependency_failed",\n', '', ('tests.test_steps.Apply.test_apply_tells_advice_withheld_and_a_failed_dependency_apart',)),
]
