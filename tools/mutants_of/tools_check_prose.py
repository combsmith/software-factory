"""The mutants of `tools/check_prose.py`: tools/mutants.py runs them."""

CAPS = ("tests.test_tools.Prose.test_each_block_is_held_to_its_own_cap_of_words",)
GROWN = ("tests.test_tools.Prose.test_a_file_over_its_caps_may_not_grow_past_its_excess_at_the_base",)
READ = ("tests.test_tools.Prose.test_a_link_is_not_read_and_a_file_that_is_not_python_is_refused",)
BASE = ("tests.test_tools.Prose.test_a_base_that_cannot_be_read_is_refused_and_an_export_is_not_compared",)

TARGETS = ("tools/check_prose.py",)
MUTANTS = [
    ("a comment block of any length passes", "tools/check_prose.py",
     "over + [n - COMMENT_WORDS for n in blocks])", "over)", CAPS + GROWN),
    ("a function's docstring of any length passes", "tools/check_prose.py",
     "if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]", "if False]", CAPS + GROWN),
    ("a module's docstring of any length passes", "tools/check_prose.py",
     'over = [_words(ast.get_docstring(tree, clean=False) or "") - MODULE_WORDS]', "over = []", CAPS),
    ("a function takes the module's cap", "tools/check_prose.py", "- DOCSTRING_WORDS for node", "- MODULE_WORDS for node",
     CAPS),
    ("an async function's docstring passes", "tools/check_prose.py", "(ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)",
     "(ast.FunctionDef, ast.ClassDef)", CAPS),
    ("a comment block of 41 words passes", "tools/check_prose.py", "COMMENT_WORDS = 40", "COMMENT_WORDS = 41", CAPS),
    ("a function's docstring of 41 words passes", "tools/check_prose.py", "DOCSTRING_WORDS = 40", "DOCSTRING_WORDS = 41",
     CAPS),
    ("a module's docstring of 151 words passes", "tools/check_prose.py", "MODULE_WORDS = 150", "MODULE_WORDS = 151", CAPS),
    ("two comment blocks apart are one", "tools/check_prose.py", "if token.start[0] != last + 1 or not blocks:",
     "if not blocks:", CAPS),
    ("a comment after code is counted", "tools/check_prose.py",
     "tokenize.COMMENT and not token.line[:token.start[1]].strip():", "tokenize.COMMENT:", CAPS),
    ("the base's excess is ignored", "tools/check_prose.py", "then = _then(root, ids.get(rel)) if now else 0", "then = 0",
     GROWN),
    ("a new file takes a ceiling", "tools/check_prose.py", "        return 0\n    try:", "        return 99\n    try:", GROWN),
    ("the tests are not read", "tools/check_prose.py", "rel.startswith(DATA)", 'rel.startswith(DATA + ("tests/",))',
     GROWN),
    ("the files of mutants are read", "tools/check_prose.py", 'DATA = ("tools/mutants.py", "tools/mutants_of/")',
     'DATA = ("tools/mutants.py",)', GROWN),
    ("a linked file is read", "tools/check_prose.py", ' or path.is_symlink() or', " or", READ),
    ("a file that is not Python passes", "tools/check_prose.py",
     '            problems.append("%s cannot be read as Python, so its comments and docstrings cannot be counted" % rel)',
     "            pass", READ),
    ("a base that cannot be read passes", "tools/check_prose.py", "        return [\"the comments and docstrings cannot",
     "        return 0 * [\"the comments and docstrings cannot", BASE),
    ("an export is compared", "tools/check_prose.py", "return _grown(root, at) if at else []", "return _grown(root, at)",
     BASE),
]
