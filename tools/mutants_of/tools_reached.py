"""The mutants of `tools/reached.py`: tools/mutants.py runs them."""

ALL = ("tests.test_tools.MutantSelection."
           "test_a_change_to_the_runner_the_selection_or_the_merge_group_reaches_every_mutant",)
REACH = ("tests.test_tools.MutantSelection."
           "test_a_target_is_reached_through_its_imports_and_its_own_file_of_mutants",)
DATA = ("tests.test_tools.MutantSelection."
           "test_a_file_that_is_not_python_reaches_every_mutant_but_in_docs_skills_notes_and_tools_files_of_mutants",)
BY_NAME = ("tests.test_tools.MutantSelection."
           "test_a_file_outside_tests_that_loads_by_name_reaches_every_mutant_until_the_table_names_it",)
IMPORTS = ("tests.test_tools.MutantSelection."
           "test_imports_are_read_absolute_relative_and_from_a_package",)
READ = ("tests.test_tools.MutantSelection."
           "test_the_change_is_read_from_the_merge_group_or_every_mutant_runs",)
GIT = ("tests.test_tools.MutantSelection."
           "test_the_change_is_read_from_git_itself_with_each_path_as_git_wrote_it",)
SCRIPT = ("tests.test_tools.MutantSelection."
          "test_a_script_under_tools_reaches_only_its_own_mutants_while_the_file_that_targets_it_is_unchanged",)
RUNS = ("tests.test_tools.MutantSelection."
        "test_text_run_as_code_and_the_builtins_table_load_by_name",)

TARGETS = ("tools/reached.py",)
MUTANTS = [
    # Issue 1583: a change to the runner, the selection, what both import or the merge group reaches every mutant.
    ("a change to the selection reaches only the mutants it reaches", "tools/reached.py",
     'RUN_ALL = frozenset(("tools/mutants.py", "tools/reached.py", ', 'RUN_ALL = frozenset(("tools/mutants.py", ', ALL),
    ("a change to the walk both import reaches only the mutants it reaches", "tools/reached.py",
     '"tools/reached.py", "tools/walk.py", ', '"tools/reached.py", ', ALL),
    ("a change to the reader of the files of mutants reaches only the mutants it reaches", "tools/reached.py",
     '                     "tools/check_decisions.py", "tools/check_context.py",\n', "", ALL),
    ("a change to the merge group's workflow reaches only the mutants it reaches", "tools/reached.py",
     '"tools/verify.py", ".github/workflows/verify.yml", ', '"tools/verify.py", ', ALL),
    ("a change to the daily full run's workflow reaches only the mutants it reaches", "tools/reached.py",
     '".github/workflows/verify.yml", ".github/workflows/mutants-all.yml",', '".github/workflows/verify.yml",', ALL),
    ("a change to how shards are dealt reaches only the mutants it reaches", "tools/reached.py",
     '"tools/mutants_of/common.py", "tools/mutants_of/weights.json",', '"tools/mutants_of/common.py",', ALL),
    ("a change to a helper of the tests reaches only the mutants it reaches", "tools/reached.py",
     '         and not path.rsplit("/", 1)[-1].startswith("test_")),', "         and False),", ALL),
    ("a code is of the first path, not of the first rule", "tools/reached.py",
     "    for code, applies in rules:\n        for path in sorted(changed):\n            if applies(path):\n",
     "    for path in sorted(changed):\n        for code, applies in rules:\n            if applies(path):\n", ALL),
    ("a named test is read as its package", "tools/reached.py",
     "        paths |= set([found for found in modules if found][:1])",
     "        paths |= set([found for found in modules if found][-1:])", REACH),
    ("a Python file the head does not hold reaches only the mutants it reaches", "tools/reached.py",
     '("python_not_graphed", lambda path: path.endswith(".py") and path not in graph)',
     '("python_not_graphed", lambda path: False)', ALL),
    # A mutant is reached through its target's imports and packages, the test modules it names, and its own file.
    ("a target's imports do not reach its mutants", "tools/reached.py",
     "    paths = set(_closure(graph, target, memo) if target.endswith(\".py\") else (target,))\n",
     "    paths = {target}\n", REACH),
    ("a target's package does not reach its mutants", "tools/reached.py",
     '            paths |= _closure(graph, "/".join(folders[:at]) + "/__init__.py", memo)', "            pass", REACH),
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
    # A file that is not Python reaches every mutant, but in NARROW and a tools/ file a mutant targets or defines it.
    ("a file that is not Python reaches only the mutants it reaches", "tools/reached.py",
     '("data_changed", lambda path: not path.endswith(".py") and not path.startswith(NARROW)',
     '("data_changed", lambda path: False and not path.startswith(NARROW)', DATA),
    ("a file of docs/ reaches every mutant", "tools/reached.py", 'NARROW = ("docs/", ".claude/skills/")',
     'NARROW = (".claude/skills/",)', DATA),
    ("a skill reaches every mutant", "tools/reached.py", 'NARROW = ("docs/", ".claude/skills/")', 'NARROW = ("docs/",)',
     DATA),
    ("a directory's notes reach every mutant", "tools/reached.py",
     '         and path.rsplit("/", 1)[-1] not in NARROW_NAMES and', "         and", DATA),
    ("a file under tools/ a mutant targets reaches every mutant", "tools/reached.py",
     ' and not (path.startswith("tools/") and path in owned)))', " and True))", DATA),
    ("a file a mutant targets reaches only its mutants wherever it is", "tools/reached.py",
     ' and not (path.startswith("tools/") and path in owned)))', " and path not in owned))", DATA),
    ("a changed path prints as it is", "tools/reached.py",
     '                return None, "%s:%r" % (code, path)\n', '                return None, "%s:%s" % (code, path)\n', DATA),
    # A file outside tests/ that loads by name reaches every mutant until BY_NAME names it and its edges.
    ("a file that loads by name reaches only the mutants it reaches", "tools/reached.py",
     "        if LOADS in graph[path] and not path.startswith(\"tests/\") and path not in BY_NAME:",
     "        if False:", BY_NAME),
    ("a test module that loads by name reaches every mutant", "tools/reached.py",
     ' and not path.startswith("tests/") and path not in BY_NAME:', " and path not in BY_NAME:", BY_NAME),
    ("a loader module is not read as a load by name", "tools/reached.py",
     "            if parts[0] in LOADERS:\n", "            if False:\n", BY_NAME),
    ("__import__ is not read as a load by name", "tools/reached.py",
     '            found.add(LOADS)\n        if isinstance(node, ast.Import):', "            pass\n        if isinstance(node, "
     "ast.Import):", BY_NAME),
    # Issue 1623: text run as code and the builtins' table load by name; a script's claim is the base's.
    ("text run as code is not read as a load by name", "tools/reached.py",
     'BY_NAME_ALONE = frozenset(("exec", "eval", "compile", ', 'BY_NAME_ALONE = frozenset((', RUNS),
    ("the builtins' table by its name is not read as a load by name", "tools/reached.py",
     '"compile", "__import__", "__builtins__"))', '"compile", "__import__"))', RUNS),
    ("the builtins' table as an attribute is not read as a load by name", "tools/reached.py",
     'node.attr in ("__import__", "__builtins__"):', 'node.attr in ("__import__",):', RUNS),
    ("__import__ as an attribute is not read as a load by name", "tools/reached.py",
     'node.attr in ("__import__", "__builtins__"):', 'node.attr in ("__builtins__",):', RUNS),
    ("a name bound, not read, is read as a load by name", "tools/reached.py",
     "node.id in BY_NAME_ALONE and isinstance(node.ctx, ast.Load)", "node.id in BY_NAME_ALONE", RUNS),
    ("a method named as text run as code is read as a load by name", "tools/reached.py",
     'node.attr in ("__import__", "__builtins__"):', "node.attr in BY_NAME_ALONE:", RUNS),
    ("a push's own claim on a script under tools/ stands", "tools/reached.py",
     " for owner, mutants in groups if owner not in changed\n", " for owner, mutants in groups\n", SCRIPT),
    ("a changed file of mutants is not its own", "tools/reached.py",
     "    owned = {owner for owner, _ in groups} | {", "    owned = {", DATA),
    ("the edges BY_NAME names are not in the graph", "tools/reached.py",
     "            found[rel] |= {other for other in files if other.startswith(folders)}\n", "            pass\n", BY_NAME),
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
    ("a module is found before a package of its name", "tools/reached.py",
     '    for found in (path + "/__init__.py", path + ".py"):', '    for found in (path + ".py", path + "/__init__.py"):',
     IMPORTS),
    ("a file that is not Python is read for imports", "tools/reached.py",
     '    paths = [path for path in walk.files(root) if path.suffix == ".py"]\n',
     "    paths = list(walk.files(root))\n", IMPORTS),
    # The change is read from the merge group's payload and the head's checkout, or every mutant runs.
    ("a base or head that is not a commit's id is read", "tools/reached.py",
     "    if not all(isinstance(sha, str) and SHA.fullmatch(sha) for sha in (base, head)):\n", "    if False:\n", READ),
    ("a shallow clone's change is read", "tools/reached.py",
     '    if status or said.strip() != "false":\n', "    if status:\n", READ),
    ("a checkout that is not the head is read", "tools/reached.py",
     "    if status or said.strip() != head:", "    if status:", READ),
    ("a base that is not the head's ancestor is read", "tools/reached.py",
     '    if run(root, "merge-base", "--is-ancestor", base, head)[0]:\n', "    if False:\n", READ),
    ("the diff is read from the head to itself", "tools/reached.py",
     '"--name-only", "-z", base, head)', '"--name-only", "-z", head, head)', READ),
    ("a diff git could not give is read as no change", "tools/reached.py",
     "    if status:\n        return None, \"diff_unreadable\"\n", "    if False:\n        return None, \"diff_unreadable\"\n",
     READ),
    ("a payload with no merge group is read", "tools/reached.py",
     '    except (KeyError, TypeError, OSError, ValueError):\n        return None, "payload_unreadable"\n',
     '    except (KeyError, OSError, ValueError):\n        return None, "payload_unreadable"\n', READ),
    ("git is run for any verb", "tools/reached.py", "    if args[:1] not in [(verb,) for verb in READS]:\n",
     "    if False:\n", READ),
    ("a tree that cannot be parsed is read as no change", "tools/reached.py",
     "    except (SyntaxError, OSError, UnicodeDecodeError) as err:\n", "    except OSError as err:\n", READ),
    ("git's paths are read with their line ends translated", "tools/reached.py",
     '    return done.returncode, done.stdout.decode("utf-8", "surrogateescape")',
     '    return done.returncode, done.stdout.decode("utf-8", "surrogateescape").replace("\\r", "\\n")', GIT),
    ("a change the selection reads is not applied", "tools/reached.py",
     "        return chosen(paths, groups, graph(root))\n", "        return None, why\n", READ),
]
