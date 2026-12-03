"""The mutants of `tests/test_hooks.py`: tools/mutants.py runs them."""

TOLD = ("tests.test_hooks.Identity.test_a_git_step_that_fails_is_told_with_what_git_printed",)

TARGETS = ("tests/test_hooks.py",)
MUTANTS = [
    # Issue 1508: a case's git step that fails is told with what git printed, so that a log names the cause.
    ("a failed git step is told by its exit status alone", "tests/test_hooks.py",
     '        return "%s git printed: %s" % (super().__str__(), said)\n',
     "        return super().__str__()\n", TOLD),
    ("a failed git step is told without what git wrote to its output", "tests/test_hooks.py",
     "        said = (self.stderr + self.stdout).decode(", "        said = (self.stderr).decode(", TOLD),
    ("what git printed is told with the newline that ends it", "tests/test_hooks.py",
     '.decode(errors="replace").strip()\n', '.decode(errors="replace")\n', TOLD),
    ("a git step that fails raises nothing", "tests/test_hooks.py",
     "    if done.returncode != 0:\n        raise GitFailed(", "    if False:\n        raise GitFailed(", TOLD),
]
