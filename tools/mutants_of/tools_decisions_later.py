"""The mutants of `tools/decisions_later.py`: tools/mutants.py runs them."""

from tools.mutants_of.common import NAMED_MUTANTS

IN_A_CHILD = ("tests.test_tools.Decisions.test_the_checks_read_the_mutants_in_a_child_and_never_import_them",)
READ_AGAIN = ("tests.test_tools.Decisions.test_a_change_to_a_file_of_mutants_alone_is_read_again",)
PHASED = ("tests.test_tools.Decisions.test_run_judges_the_mutants_of_data_and_later_the_rest",)

TARGETS = ("tools/decisions_later.py",)
MUTANTS = [
    # Issues 590, 1377 and 1388: the runner's list, read in a child, from the tests alone.
    ('the mutants are read once whatever the file holds', 'tools/decisions_later.py',
     'tuple((path.name, hashlib.sha256(path.read_bytes()).hexdigest()) for path in files)',
     'tuple((path.name, len(path.read_bytes())) for path in files)', NAMED_MUTANTS),
    ('two mutants may share a description', 'tools/decisions_later.py',
     '        if len({name for name, _ in read}) != len(read):\n', '        if False:\n', NAMED_MUTANTS),
    ("the runner is imported in the checks' process", 'tools/decisions_later.py',
     '        read = _listed(root)\n',
     '        from tools import mutants\n        read = [(m[0], (m[1], tuple(m[4]))) for m in mutants.MUTANTS]\n', IN_A_CHILD),
    ('the mutant child is not isolated', 'tools/decisions_later.py',
     '[sys.executable, "-I", "-S", "-B", "-X"', '[sys.executable, "-B", "-X"', READ_AGAIN),
    ("a child's exit is not read", 'tools/decisions_later.py',
     ' if done.returncode == 0 and lines else None', ' if lines else None', NAMED_MUTANTS),
    ('a child that holds no mutants is read', 'tools/decisions_later.py',
     '(isinstance(listed, list) and listed and all(', '(isinstance(listed, list) and all(', NAMED_MUTANTS),
    ("a mutant's tests are not read as text", 'tools/decisions_later.py',
     '\n            and isinstance(item[2], list) and all(isinstance(test, str) for test in item[2]))',
     '\n            and isinstance(item[2], list))', NAMED_MUTANTS),
    ('a change to a file of mutants but tools/mutants.py is not read again', 'tools/decisions_later.py',
     '[root / "tools" / "mutants.py"] + [path for path in walk.files(root, "tools/mutants_of")\n',
     '[root / "tools" / "mutants.py"] + [path for path in walk.files(root, "tools/mutants_of") if False\n',
     READ_AGAIN),
    ('later judges no row', 'tools/decisions_later.py',
     '    return check_decisions._mutants_named(root, {}, check_decisions._records(root)[0],\n',
     '    return [] and check_decisions._mutants_named(root, {}, check_decisions._records(root)[0],\n', PHASED),
]
