"""The mutants of `guards/kept.py`: tools/mutants.py runs them."""

# The tests of guards/kept.py (issue 838; FR-14; the Solution Architect's ruling of 2026-12-28).
REFUSED = ('tests.test_guards.Kept.test_a_push_that_changes_removes_or_renames_a_file_the_tree_holds_under_tests_is_refused',)
SHADOW = ('tests.test_guards.Kept.test_a_new_file_python_may_import_in_place_of_a_test_the_tree_holds_is_refused',)
PASSED = ('tests.test_guards.Kept.test_a_new_test_a_copy_of_one_and_a_change_outside_tests_are_let_through',)
SHAPE = ('tests.test_guards.Kept.test_changes_or_a_tree_in_no_shape_are_refused_under_the_codes_existing_gives',)

TARGETS = ("guards/kept.py",)
MUTANTS = [
    ("a test the tree holds may be changed or removed", 'guards/kept.py',
     '    if any(path.startswith(contracted.TESTS + "/") for path in files):\n        return ALTERED\n', '', REFUSED),
    ("any file the tree holds is read as a test", 'guards/kept.py',
     'any(path.startswith(contracted.TESTS + "/") for path in files)', 'any(files)', PASSED),
    ("a file beside tests/ whose name begins with its letters is read as a test", 'guards/kept.py',
     '    if any(path.startswith(contracted.TESTS + "/") for path in files):\n',
     '    if any(path.startswith(contracted.TESTS) for path in files):\n', PASSED),
    ("a test's folder is read in any case", 'guards/kept.py',
     '    if any(path.startswith(', '    if any(path.lower().startswith(', PASSED),
    ("a test below any folder named tests is read as one", 'guards/kept.py',
     '    if any(path.startswith(contracted.TESTS + "/") for path in files):\n',
     '    if any(("/" + path).count("/" + contracted.TESTS + "/") for path in files):\n', PASSED),
    ("a new file imported in place of a test is let through", 'guards/kept.py',
     '    return ALTERED if any(_shadows(path, tree) for path in changes["written"]) else None\n',
     '    return None\n', SHADOW),
    ("a package of a test's name is let through", 'guards/kept.py',
     'path.startswith(held[:-len(".py")] + "/") or ', '', SHADOW),
    ("a file beside a test of its name and another suffix is let through", 'guards/kept.py',
     ' or path.startswith(held[:-len(".py")] + ".")', '', SHADOW),
    ("a new test whose name begins as another's is read as its shadow", 'guards/kept.py',
     'path.startswith(held[:-len(".py")] + ".")', 'path.startswith(held[:-len(".py")])', SHADOW),
    ("a file of any suffix is a module a new file may shadow", 'guards/kept.py',
     'if held.endswith(".py") and held', 'if held', SHADOW),
    ("a module outside tests/ may be shadowed", 'guards/kept.py',
     ' and held.startswith(contracted.TESTS + "/"))', ')', SHADOW),
    ("changes or a tree in no shape are let through", 'guards/kept.py',
     '    if why is not None:\n        return why\n', '    if why is not None:\n        return None\n', SHAPE),
    ("the code is named apart from its letters", 'guards/kept.py',
     'ALTERED = "push_test_altered"', 'ALTERED = "push_test_changed"', REFUSED),
]
