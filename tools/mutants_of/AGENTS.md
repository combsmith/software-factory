# tools/mutants_of/

The mutants of every file, the Kernel's among them, one file to a target. `tools/mutants.py` runs them all.
A file with none yet gets a file of its own here.
A file here is named for its target by `area_named` in `tools/mutants.py`: the path in lower case, a .py dropped, other extensions kept,
and each run of characters but letters and digits an underscore. The mutants of `adapters/pull.py` are in adapters_pull.py.
It holds `TARGETS`, the paths its mutants break, and `MUTANTS`. One entry of a list may make mutants of several paths, as a loop over scripts does:
those paths share one file, named for one of them, whose `TARGETS` names them all.
`tools/mutants.py` finds each file here by the walk, in the order of the names, so a new one is in no list, and reads it as data, never importing it. What two or more files use goes in common.py.

| Rule | Held by |
|---|---|
| A mutant of a path a file here names in `TARGETS` is in that file and in no other, and the file is named for one of them; each file is found and loaded | `tests/test_tools.py::test_each_file_of_mutants_is_loaded_and_holds_its_targets_alone` |
| Every mutant's text is found once in its target, or `make checks` fails on the pull request | `tools/check_decisions.py`, `tests/test_tools.py::test_every_mutant_finds_its_text_once_in_its_target` |
| A mutant of a Python target parses and reads no name bound nowhere in it, builtins and module names aside, or a test fails on the pull request | `tests/test_tools.py::test_a_mutant_that_reads_a_name_its_target_binds_nowhere_or_does_not_parse_is_refused` |
| A file here may name gh or git as text only in a top-level assignment, and only while it imports no module, and imports only from files here that import none either | `tools/check_writes.py` |
| A file here is reported, but protected where its target, which a Role may not push, runs pushable code or is the gate; those import nothing | `tests/test_apply.py::Push.test_the_checks_that_hold_a_trust_boundary_are_on_the_repos_own_list` |
| The mutants of a protected Role manifest are protected too (record 2422) | `tests/test_apply.py::Push.test_the_checks_that_hold_a_trust_boundary_are_on_the_repos_own_list` |
