"""The mutants of `tools/token_trial.sh`: tools/mutants.py runs them."""

TARGETS = ("tools/token_trial.sh",)
MUTANTS = [
    # Issue 1494: tr reads bytes under the C locale.
    ("a trial drops carriage returns under the shell's locale", "tools/token_trial.sh", "LC_ALL=C tr -d '\\r'", "tr -d '\\r'",
     ("tests.test_tools.TokenTrialShell.test_carriage_returns_are_dropped_byte_by_byte",)),
]
