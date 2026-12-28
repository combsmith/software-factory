"""The mutants of `adapters/results.py`: tools/mutants.py runs them."""

PASSES = ("tests.test_adapters.Results.test_a_test_criterion_passes_on_verifys_success_on_the_head",)
BINDS = ("tests.test_adapters.Results.test_a_ref_outside_the_protected_files_undefined_or_at_module_level_is_not_whole",)
LATEST = ("tests.test_adapters.Results.test_the_latest_check_of_each_check_suite_counts",)
FOREIGN = ("tests.test_adapters.Results.test_a_verify_check_of_another_app_or_workflow_is_given_for_the_kernel_to_refuse",)
PARSED = ("tests.test_adapters.Results.test_a_test_file_over_the_bound_or_that_does_not_parse_is_not_whole",)

TARGETS = ("adapters/results.py",)
# Issue 2570, decision 0025: a contract's test criteria pass on verify's success at the approved head.
MUTANTS = [
    ("a criterion of another kind passes on verify", 'adapters/results.py',
     'bound = [c["id"] for c in held["criteria"] if c["check"]["kind"] == "test"]',
     'bound = [c["id"] for c in held["criteria"] if c["check"]["kind"] != "human"]', PASSES),
    ("another check's success passes a test criterion", 'adapters/results.py',
     '        if found["name"] != REPORTER:\n            continue\n', '', PASSES),
    ("a result is given another content's id", 'adapters/results.py',
     '"content_id": content_id,', '"content_id": "sha256:" + "0" * 64,', PASSES),
    ("a test file no protected path names binds", 'adapters/results.py', 'path not in protected or ', '', BINDS),
    ("a test file outside tests binds", 'adapters/results.py', ' or path != FOLDER + name', '', BINDS),
    ("a file not named test_ binds", 'adapters/results.py',
     'module.startswith(PREFIX + "_") and ', '', BINDS),
    ("a test file in a folder below tests binds", 'adapters/results.py', 'path != FOLDER + name',
     'not path.startswith(FOLDER)', BINDS),
    ("a file no import names binds", 'adapters/results.py', ' and module.isidentifier()', '', BINDS),
    ("a method unittest never runs binds", 'adapters/results.py', 'not method.startswith(PREFIX) or ', '', BINDS),
    ("a class that is no TestCase binds", 'adapters/results.py', 'and any(_is_case(node) and ',
     'and any(isinstance(node, ast.ClassDef) and ', BINDS),
    ("a ref's class is not read", 'adapters/results.py', ' and owner in ("", node.name)', '', BINDS),
    ("a module-level test binds", 'adapters/results.py', ' for item in node.body) for node in tree.body)',
     ' for item in node.body) or isinstance(node, ast.FunctionDef) and node.name == method for node in tree.body)',
     BINDS),
    ("a failed verify passes a test criterion", 'adapters/results.py', ' if found["conclusion"] == "success"]', ']',
     ("tests.test_adapters.Results.test_a_failed_or_pending_verify_gives_no_result",)),
    ("an earlier check of a suite outweighs a later one", 'adapters/results.py',
     'found["completed_at"] >= held[0]["completed_at"]', 'found["completed_at"] <= held[0]["completed_at"]', LATEST),
    ("a check still running is not the latest of its suite", 'adapters/results.py',
     'held is None or found["completed_at"] is None or (', 'held is None or (found["completed_at"] is not None and ',
     LATEST),
    ("a check still running, read first, is weighed by its time", 'adapters/results.py',
     'held[0]["completed_at"] is not None and ', '', LATEST),
    ("each suite is not read apart", 'adapters/results.py', 'key = (found["app_id"], found.get("run_id"))',
     'key = found["name"]', LATEST),
    ("a verify check of another workflow is dropped", 'adapters/results.py', '        if found["name"] != REPORTER:\n',
     '        if found["name"] != REPORTER or found["workflow"] != ".github/workflows/verify.yml":\n', FOREIGN),
    ("a check whose App is not shown leaves the results whole", 'adapters/results.py',
     '    except Unanswered:\n        return [], False\n', '    except Unanswered:\n        return [], True\n', FOREIGN),
    ("a decorated test does not bind", 'adapters/results.py', 'isinstance(item, ast.FunctionDef) and item.name',
     'isinstance(item, ast.FunctionDef) and not item.decorator_list and item.name',
     ("tests.test_adapters.Results.test_a_skipped_test_reads_as_passing",)),
    ("a test file over the bound is parsed", 'adapters/results.py', ' or len(found[1]) > BYTES', '', PARSED),
    ("a test file that does not parse is not caught", 'adapters/results.py',
     '(SyntaxError, ValueError, RecursionError, MemoryError, SystemError, tokenize.TokenError)',
     '(RecursionError, MemoryError, SystemError, tokenize.TokenError)', PARSED),
    ("a test file whose tokens do not end is not caught", 'adapters/results.py',
     ', SystemError, tokenize.TokenError)', ', SystemError)', PARSED),
    ("a deep line is parsed", 'adapters/results.py', 'ast.parse(found[1]) if _shallow(found[1]) else None',
     'ast.parse(found[1])', PARSED),
    ("a file's tokens are counted as one line", 'adapters/results.py',
     'count = 0 if token.type == tokenize.NEWLINE else count + 1', 'count = count + 1', PARSED),
]
