"""The mutants of `guards/contracted.py`: tools/mutants.py runs them."""

# The tests of guards/contracted.py (issue 2433; the Solution Architect's ruling of 2026-12-23).
ALONE = ('tests.test_guards.Contracted.test_qa_leads_push_writes_its_contract_and_the_tests_it_names_alone_each_new',)
PLACED = ('tests.test_guards.Contracted.test_a_test_is_one_test_file_under_tests_where_verify_finds_it',)
SHAPE = ('tests.test_guards.Contracted.test_a_contract_issue_or_push_in_no_shape_is_refused_under_its_owners_code',)
NAMED = ('tests.test_guards.Contracted.test_the_role_it_holds_is_qa_leads_by_its_manifest',)
NAMES = ('tests.test_guards.Contracted.test_names_that_go_beyond_its_contract_are_refused_as_its_full_refusal_would',)

TARGETS = ("guards/contracted.py",)
MUTANTS = [
    ("the Role it holds is named apart from qa-lead's manifest", 'guards/contracted.py',
     'ROLE = "qa-lead"', 'ROLE = "qa_lead"', NAMED),
    ("a bool is read as an issue's number", 'guards/contracted.py',
     '    if type(issue) is not int or issue < 1 or not shaped:\n',
     '    if type(issue) is not int and type(issue) is not bool or issue < 1 or not shaped:\n', SHAPE),
    ("an issue of no number is read", 'guards/contracted.py',
     '    if type(issue) is not int or issue < 1 or not shaped:\n',
     '    if type(issue) is not int or not shaped:\n', SHAPE),
    ("changes or a tree in no shape are read", 'guards/contracted.py',
     '    there, why = push.existing(changes, tree)\n    if why is not None:\n        return why\n',
     '    there, why = push.existing(changes, tree)\n', SHAPE),
    ("a contract of no shape is a path beyond it", 'guards/contracted.py',
     '        return UNREAD\n',
     '        return BEYOND\n', SHAPE),
    ("a file the tree holds may be changed or removed", 'guards/contracted.py',
     '    if there or set(',
     '    if set(', ALONE),
    ("a contract or a test may be left out of the push", 'guards/contracted.py',
     ' set(changes["written"]) != set(',
     ' not set(changes["written"]) <= set(', ALONE),
    ("any path may be written beside the contract and its tests", 'guards/contracted.py',
     ' set(changes["written"]) != set(',
     ' not set(changes["written"]) >= set(', ALONE),
    ("the push need not write the contract", 'guards/contracted.py',
     'set([FOLDER + str(issue) + SUFFIX] + files)',
     'set(files)', ALONE),
    ("the contract it holds the push to is another issue's", 'guards/contracted.py',
     '[FOLDER + str(issue) + SUFFIX]',
     '[FOLDER + str(issue + 1) + SUFFIX]', ALONE),
    ("a test outside tests/ is pushed", 'guards/contracted.py',
     'folder == TESTS and ', '', PLACED),
    ("a test of a name not test_ is pushed", 'guards/contracted.py',
     ' stem.startswith(NAMED) and', '', PLACED),
    ("a test of no module's name is pushed", 'guards/contracted.py',
     ' all(letter in WORD for letter in stem) and', '', PLACED),
    ("a test of a suffix not .py is pushed", 'guards/contracted.py',
     ' and suffix == PYTHON', '', PLACED),
    ("the full refusal never asks what the names show", 'guards/contracted.py',
     '    why = named(issue, list(changes["written"]), changes["read"])\n',
     '    why = None\n', ALONE),
    ("names that read a file are let through before the mint", 'guards/contracted.py',
     '    if read or not all(path == own', '    if not all(path == own', NAMES),
    ("names beyond the contract and its tests are let through before the mint", 'guards/contracted.py',
     ' or not all(path == own or _located(path) for path in written)', '', NAMES),
    ("names that leave the contract out are let through before the mint", 'guards/contracted.py',
     '    return None if own in written else UNREAD\n', '    return None\n', NAMES),
    ("names in no shape are read", 'guards/contracted.py',
     ' and all(type(n) is str for n in names) for names', ' for names', NAMES),
    ("names of a list's own kind are read", 'guards/contracted.py',
     'type(names) in (list, tuple)', 'isinstance(names, (list, tuple))', NAMES),
    ("names in a string are read as its letters", 'guards/contracted.py',
     'type(names) in (list, tuple) and ', '', NAMES),
]
