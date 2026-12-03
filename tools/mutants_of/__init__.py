"""The mutants of every file outside kernel/, and of each file of the Kernel moved here, one file to a target:
tools/mutants.py runs them, after its ISSUE.

A file here is named for its target, as `named` names it, and holds TARGETS, the paths its mutants break, and MUTANTS.
tools/mutants.py finds each by the walk, in the order of the names, so no list names one. The mutants of a file under
kernel/ stay in tools/mutants.py until they move here, a file at a time (issue 1388). Each mutant of a path in a file's TARGETS is in that file and no other
(tests/test_tools.py::Mutants::test_each_file_of_mutants_is_loaded_and_holds_its_targets_alone), and `misfiled` holds
that a file's TARGETS are exactly what its mutants break and that no two targets share a name. What two or more files
use is in common.py.
"""

import re


def named(target: str) -> str:
    """The name of the file here that holds the mutants of `target`: the path in lower case, its .py dropped, and every
    run of other marks an underscore, `adapters/pull.py` as `adapters_pull`; led by one where it starts with a digit."""
    name = re.sub(r"[^0-9a-z]+", "_", re.sub(r"\.py$", "", target.lower())).strip("_")
    return "_" + name if name[:1].isdigit() else name


# The names no target may be given: common, which the loader passes over; each name this package binds, which loading a
# file of that name would replace; and none. `named` never gives `__init__`, whose underscores it strips.
RESERVED = ("common", "re", "named", "misfiled", "")


def misfiled(files: dict) -> list:
    """Why the files of mutants `files`, each name to its (TARGETS, MUTANTS), cannot each be found from its targets, or
    [] where all can (issue 1113): a file is named for one of its targets, and they are exactly the paths its mutants
    break; no target is given a name RESERVED holds; and no two targets, in one file or two, share a name."""
    problems, names = [], {}
    for name, (targets, mutants) in sorted(files.items()):
        if name not in [named(target) for target in targets]:
            problems.append("%s: is named for none of its targets" % name)
        broken = {mutant[1] for mutant in mutants}
        for target in sorted(set(targets) - broken):
            problems.append("%s: names %s, which none of its mutants breaks" % (name, target))
        for target in sorted(broken - set(targets)):
            problems.append("%s: breaks %s, which its TARGETS do not name" % (name, target))
        for target in targets:
            called = named(target)
            if called in RESERVED:
                problems.append("%s: %s is named %r, which no file of mutants may be" % (name, target, called))
            if called in names:
                problems.append("%s: %s is named %s, as %s of %s is" % ((name, target, called) + names[called]))
            names[called] = (target, name)
    return problems
