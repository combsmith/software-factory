"""The mutants of `tools/mutants_of/__init__.py`: tools/mutants.py runs them."""

TARGETS = ("tools/mutants_of/__init__.py",)
MUTANTS = [
    # Issue 1101: each file of mutants is named for a target.
    ("a file of mutants is named with its target's .py", 'tools/mutants_of/__init__.py',
     're.sub(r"\\.py$", "", target.lower())', 'target.lower()', ('tests.test_tools.Mutants.test_each_file_of_mutants_is_loaded_and_holds_its_targets_alone',)),
    ("a file of mutants is named with its target's leading marks", 'tools/mutants_of/__init__.py',
     'target.lower())).strip("_")', 'target.lower()))', ('tests.test_tools.Mutants.test_each_file_of_mutants_is_loaded_and_holds_its_targets_alone',)),
    ("a file of mutants may be named as no module can be", 'tools/mutants_of/__init__.py',
     '    return "_" + name if name[:1].isdigit() else name\n', '    return name\n', ('tests.test_tools.Mutants.test_each_file_of_mutants_is_loaded_and_holds_its_targets_alone',)),
    # Issue 1113: a file's TARGETS are exactly what its mutants break, and no two targets share a name.
    ("a file may name a target none of its mutants breaks", 'tools/mutants_of/__init__.py',
     '        for target in sorted(set(targets) - broken):\n', '        for target in []:\n', ('tests.test_tools.Mutants.test_a_file_of_mutants_targets_exactly_what_its_mutants_break_and_no_two_targets_share_a_name',)),
    ("a file may break a path its TARGETS do not name", 'tools/mutants_of/__init__.py',
     '        for target in sorted(broken - set(targets)):\n', '        for target in []:\n', ('tests.test_tools.Mutants.test_a_file_of_mutants_targets_exactly_what_its_mutants_break_and_no_two_targets_share_a_name',)),
    ("a target may be named as a file the loader passes over", 'tools/mutants_of/__init__.py',
     '            if called in RESERVED:\n', '            if False:\n', ('tests.test_tools.Mutants.test_a_file_of_mutants_targets_exactly_what_its_mutants_break_and_no_two_targets_share_a_name',)),
    ("two targets may share a name", 'tools/mutants_of/__init__.py',
     '            if called in names:\n', '            if False:\n', ('tests.test_tools.Mutants.test_a_file_of_mutants_targets_exactly_what_its_mutants_break_and_no_two_targets_share_a_name',)),
    ("a file may be named for none of its targets", 'tools/mutants_of/__init__.py',
     '        if name not in [named(target) for target in targets]:\n', '        if False:\n', ('tests.test_tools.Mutants.test_a_file_of_mutants_targets_exactly_what_its_mutants_break_and_no_two_targets_share_a_name',)),
    ("the files of mutants are judged in the order given", 'tools/mutants_of/__init__.py',
     '    for name, (targets, mutants) in sorted(files.items()):\n', '    for name, (targets, mutants) in files.items():\n', ('tests.test_tools.Mutants.test_a_file_of_mutants_targets_exactly_what_its_mutants_break_and_no_two_targets_share_a_name',)),
]
