"""The mutants of `tests/test_hooks.py`: tools/mutants.py runs them."""

TOLD = ("tests.test_hooks.Identity.test_a_git_step_that_fails_is_told_with_what_git_printed",)

TARGETS = ("tests/test_hooks.py",)
MUTANTS = [
    # Issue 1508: a case's git step that fails is told with what git printed, so that a log names the cause.
    ("a failed git step is told by its exit status alone", "tests/test_hooks.py",
     '        return "%s git printed: %s" % (super().__str__(), "\\n".join(part for part in said if part) or "nothing")\n',
     "        return super().__str__()\n", TOLD),
    ("a failed git step is told without its command and status", "tests/test_hooks.py",
     '        return "%s git printed: %s" % (super().__str__(), "\\n".join(',
     '        return "%sgit printed: %s" % ("", "\\n".join(', TOLD),
    ("a failed git step is told without what git wrote to its output", "tests/test_hooks.py",
     " for part in (self.stderr, self.stdout)]\n", " for part in (self.stderr,)]\n", TOLD),
    ("a failed git step is told with git's output in place of its errors", "tests/test_hooks.py",
     " for part in (self.stderr, self.stdout)]\n", " for part in (self.stdout, self.stdout)]\n", TOLD),
    ("a failed git step is told with git's errors in place of its output", "tests/test_hooks.py",
     "        raise GitFailed(done.returncode, done.args, done.stdout, done.stderr)\n",
     "        raise GitFailed(done.returncode, done.args, done.stderr, done.stderr)\n", TOLD),
    ("what git printed is decoded as UTF-8 or not told", "tests/test_hooks.py",
     '        said = [part.decode(errors="replace").rstrip("\\n") for part in (self.stderr,',
     '        said = [part.decode().rstrip("\\n") for part in (self.stderr,', TOLD),
    ("what git printed is told with the newline that ends it", "tests/test_hooks.py",
     '.rstrip("\\n") for part in (self.stderr, self.stdout)]\n', ' for part in (self.stderr, self.stdout)]\n', TOLD),
    ("what git printed is told without the blanks that end it", "tests/test_hooks.py",
     '.rstrip("\\n") for part in (self.stderr, self.stdout)]\n', '.strip() for part in (self.stderr, self.stdout)]\n',
     TOLD),
    ("git's errors run into its output with no line between", "tests/test_hooks.py",
     '(super().__str__(), "\\n".join(part for part in said', '(super().__str__(), "".join(part for part in said', TOLD),
    ("a step that printed nothing is told with an empty line", "tests/test_hooks.py",
     '"\\n".join(part for part in said if part) or "nothing")', '"\\n".join(said) or "nothing")', TOLD),
    ("a step that printed nothing is told with nothing after it", "tests/test_hooks.py",
     '"\\n".join(part for part in said if part) or "nothing")', '"\\n".join(part for part in said if part))', TOLD),
    ("a step that printed to its output alone is told as printing nothing", "tests/test_hooks.py",
     '"\\n".join(part for part in said if part) or "nothing")', '"\\n".join(part for part in said if said[0]) or "nothing")',
     TOLD),
    ("a git step that fails raises nothing", "tests/test_hooks.py",
     "    if done.returncode != 0:\n        raise GitFailed(", "    if False:\n        raise GitFailed(", TOLD),
    ("a git step that fails as git does on a bad argument alone raises", "tests/test_hooks.py",
     "    if done.returncode != 0:\n        raise GitFailed(", "    if done.returncode == 128:\n        raise GitFailed(", TOLD),
    ("a git step that a signal ended passes", "tests/test_hooks.py",
     "    if done.returncode != 0:\n        raise GitFailed(", "    if done.returncode > 0:\n        raise GitFailed(", TOLD),
]
