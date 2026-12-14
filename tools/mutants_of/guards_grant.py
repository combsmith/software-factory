"""The mutants of `guards/grant.py`: tools/mutants.py runs them."""

# The tests of guards/grant.py (issue 1901, part 2; decision 0239; the Solution Architect's ruling of 2026-12-13).
PASSES = ('tests.test_guards.Grant.test_rules_that_build_and_report_nothing_unseen_let_the_grant_stand',)
REFUSES = ('tests.test_guards.Grant.test_each_rule_the_read_cannot_see_refuses_the_grant_by_its_code',
           'tests.test_guards.Grant.test_the_first_rule_that_refuses_gives_its_code')
SCANNED = ('tests.test_guards.Grant.test_default_setup_configured_refuses_the_grant_whatever_the_rules',)
SHAPE = ('tests.test_guards.Grant.test_what_is_in_no_shape_the_port_gives_is_unreadable',)
# Part 3: a commit's reports (the Solution Architect's ruling of 2026-12-14).
REPORTED = ('tests.test_guards.Grant.test_each_report_from_outside_the_workflows_refuses_the_grant_by_its_code',
            'tests.test_guards.Grant.test_the_first_report_that_refuses_gives_its_code')
NO_RUN = ('tests.test_guards.Grant.test_a_suite_with_no_run_reports_nothing',)
REPORT_SHAPE = ('tests.test_guards.Grant.test_reports_in_no_shape_the_port_gives_are_unreadable',)

TARGETS = ("guards/grant.py",)
MUTANTS = [
    ("a required check pinned to no App is read as another App's", 'guards/grant.py',
     '            if app is None:\n                return UNPINNED\n', '', REFUSES),
    ("a required check pinned to another App is let through", 'guards/grant.py',
     '            if app != actions:\n                return OUTSIDE\n', '', REFUSES),
    ("a workflows rule is read as a rule of no known type", 'guards/grant.py',
     '        if kind == WORKFLOW:\n            return WORKFLOWS\n', '', REFUSES),
    ("default setup refuses the grant only where it is off", 'guards/grant.py',
     '    if scan == CONFIGURED:\n        return SCAN\n', '    if scan != CONFIGURED:\n        return SCAN\n', PASSES),
    ("default setup configured refuses only what a rule refuses", 'guards/grant.py',
     '    if scan == CONFIGURED:\n        return SCAN\n', '', SCANNED),
    ("a rule of a type not named inert is let through", 'guards/grant.py',
     '        if kind not in INERT + (REQUIRED, SCANNING):\n            return UNKNOWN\n', '', REFUSES),
    ("a rule's type is read in any case and beside spaces", 'guards/grant.py',
     'if kind not in INERT + (REQUIRED, SCANNING):', 'if kind.lower().strip() not in INERT + (REQUIRED, SCANNING):',
     REFUSES),
    ("a scan's word of another type is read", 'guards/grant.py',
     ' and _text(scan) and scan in SCAN_STATES', ' and scan in SCAN_STATES', SHAPE),
    ("an App's id of any type is read", 'guards/grant.py',
     '            and type(actions) is int and actions > 0):', '            and actions):', SHAPE),
    ("an App's id of zero is read", 'guards/grant.py',
     '            and type(actions) is int and actions > 0):', '            and type(actions) is int and actions >= 0):',
     SHAPE),
    ("a rule of another kind of tuple is read", 'guards/grant.py',
     'if not (type(rule) is tuple and len(rule) == len(RULE)', 'if not (isinstance(rule, tuple) and len(rule) == len(RULE)',
     SHAPE),
    ("checks on a rule that requires none are read", 'guards/grant.py',
     ' if rule[0] == REQUIRED else rule[1] == ()', ' if rule[0] == REQUIRED else True', SHAPE),
    ("a check's App of any type is read", 'guards/grant.py',
     '        and (check[1] is None or type(check[1]) is int)', '        and True', SHAPE),
    ("rules of any kind of sequence are read", 'guards/grant.py',
     'if not (type(rules) is tuple and all(_rule(rule) for rule in rules)', 'if not (all(_rule(rule) for rule in rules)',
     SHAPE),
    ("a required rule's checks of another kind of sequence are read", 'guards/grant.py',
     ' and _text(rule[0]) and type(rule[1]) is tuple):', ' and _text(rule[0])):', SHAPE),
    ("a check of another kind of tuple is read", 'guards/grant.py',
     'return type(check) is tuple and', 'return isinstance(check, tuple) and', SHAPE),
    ("an App's id of one is unreadable", 'guards/grant.py',
     'type(actions) is int and actions > 0', 'type(actions) is int and actions > 1', PASSES),
    ("a suite of an outside App with a run is let through", 'guards/grant.py',
     '    if any(runs and app not in own for app, runs in suites):\n        return SUITE\n', '', REPORTED),
    ("a suite with no run refuses the grant", 'guards/grant.py',
     'if any(runs and app not in own', 'if any(app not in own', NO_RUN),
    ("a status is let through", 'guards/grant.py',
     '    if statuses:\n        return STATUS\n', '', REPORTED),
    ("a deployment through another App is let through", 'guards/grant.py',
     'if any(app not in own for app in deployers):', 'if any(app is None for app in deployers):', REPORTED),
    ("a deployment through no App is let through", 'guards/grant.py',
     'if any(app not in own for app in deployers):', 'if any(app is not None and app not in own for app in deployers):',
     REPORTED),
    ("a suite after the first is read in any shape", 'guards/grant.py',
     'all(_suite(suite) for suite in suites)', 'all(_suite(suite) for suite in suites[:1])', REPORT_SHAPE),
    ("a deployment after the first is read in any shape", 'guards/grant.py',
     'all(app is None or _apps((app,)) for app in deployers)', 'all(app is None or _apps((app,)) for app in deployers[:1])',
     REPORT_SHAPE),
    ("the caller may admit no App", 'guards/grant.py',
     'return type(own) is tuple and bool(own) and', 'return type(own) is tuple and', REPORT_SHAPE),
    ("the caller's Apps are read from a tuple's subclass", 'guards/grant.py',
     'return type(own) is tuple and', 'return isinstance(own, tuple) and', REPORT_SHAPE),
    ("a count of statuses of any type is read", 'guards/grant.py',
     'type(statuses) is int and statuses >= 0', 'statuses is not None', REPORT_SHAPE),
]
