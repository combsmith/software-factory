"""The mutants of `tools/reached.py`: tools/mutants.py runs them."""

ALL = ("tests.test_tools.MutantSelection.test_a_change_to_the_runner_the_selection_or_the_merge_group_reaches_every_mutant",)
REACH = ("tests.test_tools.MutantSelection.test_a_target_is_reached_through_its_imports_and_its_own_file_of_mutants",)
DATA = ("tests.test_tools.MutantSelection.test_a_data_file_is_reached_by_its_mutants_or_reaches_every_one_where_a_test_may_read_it",)
IMPORTS = ("tests.test_tools.MutantSelection.test_imports_are_read_absolute_relative_and_from_a_package",)
READ = ("tests.test_tools.MutantSelection.test_the_change_is_read_from_the_merge_group_or_every_mutant_runs",)
PRINTED = ("tests.test_tools.MutantSelection.test_a_merge_group_prints_the_selection_and_still_runs_every_mutant_of_its_shard",)

TARGETS = ("tools/reached.py",)
MUTANTS = [
    # Issue 1583: a change to the runner, the selection or the merge group reaches every mutant.
    ("a change to the selection reaches only the mutants it reaches", "tools/reached.py",
     'RUN_ALL = frozenset(("tools/mutants.py", "tools/reached.py", ', 'RUN_ALL = frozenset(("tools/mutants.py", ', ALL),
    ("a change to the merge group's workflow reaches only the mutants it reaches", "tools/reached.py",
     '"tools/verify.py", ".github/workflows/verify.yml",', '"tools/verify.py",', ALL),
    ("a change to how shards are dealt reaches only the mutants it reaches", "tools/reached.py",
     '                     "tools/mutants_of/weights.json", ', "                     ", ALL),
    ("a change to a helper of the tests reaches only the mutants it reaches", "tools/reached.py",
     'path.endswith(".py") and not path.rsplit("/", 1)[-1].startswith("test_"):',
     'path.endswith(".py") and False:', ALL),
    # A mutant is reached through its target's imports, the test modules it names, and its own file's imports.
    ("a target's imports do not reach its mutants", "tools/reached.py",
     "    paths = set(_closure(graph, target, memo) if target.endswith(\".py\") else (target,))\n",
     "    paths = {target}\n", REACH),
    ("a test module a mutant names does not reach it", "tools/reached.py",
     "        paths |= set([found for found in modules if found][:1])\n", "        paths |= set()\n", REACH),
    ("a test module's imports reach the mutants that name it", "tools/reached.py",
     "        paths |= set([found for found in modules if found][:1])\n",
     "        paths |= set().union(*(_closure(graph, found, memo) for found in modules if found))\n", REACH),
    ("a mutant's own file of mutants does not reach it", "tools/reached.py",
     "    return frozenset(paths | _closure(graph, owner, memo))\n", "    return frozenset(paths)\n", REACH),
    ("an import is read one level only", "tools/reached.py",
     "                if next_ not in seen:\n                    seen.add(next_)\n                    todo.append(next_)\n",
     "                seen.add(next_)\n", REACH),
    # A data file no mutant targets reaches every mutant under the folders a test may read.
    ("a data file no mutant targets reaches none, wherever it is", "tools/reached.py",
     '        if not path.endswith(".py") and path not in targets and path.startswith(WIDE):\n',
     "        if False:\n", DATA),
    ("a data file a mutant targets reaches every mutant", "tools/reached.py",
     ' and path not in targets and path.startswith(WIDE):\n', " and path.startswith(WIDE):\n", DATA),
    ("a data file under tests reaches none", "tools/reached.py",
     'WIDE = ("config/", "schemas/", "examples/", "trials/", "tests/")', 'WIDE = ("config/", "schemas/", "examples/", "trials/")',
     DATA),
    # Imports, absolute, relative and from a package.
    ("a relative import is read from the top of the tree", "tools/reached.py",
     "            if node.level:\n", "            if False:\n", IMPORTS),
    ("a relative import of two levels is read as of one", "tools/reached.py",
     "package[:len(package) - node.level + 1]", "package", IMPORTS),
    ("a name imported from a package is not read as its module", "tools/reached.py",
     '            names = [base] + [base + "." + alias.name if base else alias.name for alias in node.names]\n',
     "            names = [base]\n", IMPORTS),
    ("a package's own file is not read as imported", "tools/reached.py",
     "for at in range(1, len(parts) + 1)) if f}", "for at in range(len(parts), len(parts) + 1)) if f}", IMPORTS),
    ("a file that is not Python is read for imports", "tools/reached.py",
     '    paths = [path for path in walk.files(root) if path.suffix == ".py"]\n',
     "    paths = list(walk.files(root))\n", IMPORTS),
    # The change is read from the merge group's payload, or every mutant runs.
    ("a base or head that is not a commit's id is read", "tools/reached.py",
     "    if not all(isinstance(sha, str) and SHA.fullmatch(sha) for sha in (base, head)):\n", "    if False:\n", READ),
    ("a shallow clone's change is read", "tools/reached.py",
     '    if status or said.strip() != "false":\n', "    if status:\n", READ),
    ("a base that is not the head's ancestor is read", "tools/reached.py",
     '    if run(root, "merge-base", "--is-ancestor", base, head)[0]:\n', "    if False:\n", READ),
    ("a diff git could not give is read as no change", "tools/reached.py",
     "    if status:\n        return None, \"diff_unreadable\"\n", "    if False:\n        return None, \"diff_unreadable\"\n",
     READ),
    ("a payload with no merge group is read", "tools/reached.py",
     '    except (KeyError, TypeError, OSError, ValueError):\n        return None, "payload_unreadable"\n',
     '    except (KeyError, OSError, ValueError):\n        return None, "payload_unreadable"\n', READ),
    ("a tree that cannot be parsed is read as no change", "tools/reached.py",
     "    except (SyntaxError, OSError, UnicodeDecodeError) as err:\n", "    except OSError as err:\n", READ),
    ("a shard's count is of every mutant", "tools/reached.py",
     "sum(mutant in reached for mutant in shard)", "len(reached)", PRINTED),
]
