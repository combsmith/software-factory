"""The mutants of `adapters/deployments.py`: tools/mutants.py runs them."""

TARGETS = ("adapters/deployments.py",)
MUTANTS = [
    # The release workflow's step and its ports (#197, PR 2a).
    ('a Deployment of another commit counts', 'adapters/deployments.py',
     ' or body.get("sha") != commit',
     '', ('tests.test_release_step.Writes.test_a_deployment_of_next_is_recorded_with_its_status',)),
    ('a Deployment whose status failed counts', 'adapters/deployments.py',
     ' or body.get("state") != "success":',
     ':', ('tests.test_release_step.Writes.test_a_deployment_of_next_is_recorded_with_its_status',)),
    ('a Deployment to another environment counts', 'adapters/deployments.py',
     ' \\\n                or body.get("environment") != environment:',
     ':', ('tests.test_release_step.Writes.test_a_deployment_of_next_is_recorded_with_its_status',)),
    ('a status not created counts', 'adapters/deployments.py',
     '    if answer["status"] != 201 or not isinstance(body, dict)',
     '    if not isinstance(body, dict)', ('tests.test_release_step.Writes.test_a_deployment_of_next_is_recorded_with_its_status',)),
    # Muse's second-family reads of #340, #354 and #358 (decision 0080).
    ('a Deployment answered with no 201 is made', 'adapters/deployments.py',
     'answer["status"] == 201 and isinstance(body, dict)', 'isinstance(body, dict)', ('tests.test_release_step.Writes.test_a_deployment_of_next_is_recorded_with_its_status',)),
    # Argon's reads of #354 and #358, owed while it had no quota (no record; Boundaries rows on 0073 and 0076).
    ('a Deployment of id 0 is recorded', 'adapters/deployments.py',
     'if type(ident) is not int or ident < 1 or', 'if type(ident) is not int or', ('tests.test_release_step.Writes.test_a_deployment_of_next_is_recorded_with_its_status',)),
    # The review round of #397: the home's repo and branch are read as text, and an id of True is no id.
    ('a Deployment of id True is recorded', 'adapters/deployments.py',
     'if type(ident) is not int or ident < 1 or', 'if not isinstance(ident, int) or ident < 1 or', ('tests.test_release_step.Writes.test_a_deployment_of_next_is_recorded_with_its_status',)),
    # What next served, for a promotion (issue 2573, part 2).
    ('a Deployment another account made serves', 'adapters/deployments.py',
     '    ours = [d for d in made if _by(d, creator)]',
     '    ours = made', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    ('a success another account marked serves', 'adapters/deployments.py',
     'status.get("state") == "success" and _by(status, creator)',
     'status.get("state") == "success"', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    ('a status that is no success serves', 'adapters/deployments.py',
     'status.get("state") == "success" and',
     'status.get("state") != "inactive" and', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    ('a full page of Deployments is read whole', 'adapters/deployments.py',
     ' or len(found) >= MOST',
     '', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    ('a Deployment of another commit serves', 'adapters/deployments.py',
     ' and d.get("sha") == commit',
     '', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    ('the latest Deployment is the floor', 'adapters/deployments.py',
     'sorted(ours, key=lambda d: d["created_at"])',
     'sorted(ours, key=lambda d: d["created_at"], reverse=True)', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    # Served by the account's id and type, and a Deployment by Channel (issue 2573, part 3; adapters/AGENTS.md).
    ("any account's id of the type serves", 'adapters/deployments.py',
     '(made["id"], made.get("type")) == creator', 'made.get("type") == creator[1]', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    ('an id of another type serves', 'adapters/deployments.py',
     '(made["id"], made.get("type")) == creator', 'made["id"] == creator[0]', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    ('an id of True serves', 'adapters/deployments.py',
     'type(made.get("id")) is int and (made["id"]', '(made.get("id")', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    ("every Channel's Deployment is next's", 'adapters/deployments.py',
     '"required_contexts": [], "environment": environment,', '"required_contexts": [], "environment": ENVIRONMENTS["next"],',
     ('tests.test_release_step.Writes.test_a_deployment_of_next_is_recorded_with_its_status',)),
    # The reads of #2601: the caller's creator is held to an account, and the status to the Deployment's environment.
    ("a creator of id True is read", 'adapters/deployments.py',
     ' and type(creator[0]) is int and creator[0] > 0', '', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    ("a creator with no type is read", 'adapters/deployments.py',
     '\n            and isinstance(creator[1], str)):', '):', ('tests.test_release_step.Evidence.test_served_is_a_success_the_release_app_marked_on_a_deployment_of_the_commit',)),
    ("every Channel's status is next's", 'adapters/deployments.py',
     'body={"state": "success", "environment": environment}', 'body={"state": "success", "environment": ENVIRONMENTS["next"]}',
     ('tests.test_release_step.Writes.test_a_deployment_of_next_is_recorded_with_its_status',)),
]
