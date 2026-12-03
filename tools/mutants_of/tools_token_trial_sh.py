"""The mutants of `tools/token_trial.sh`: tools/mutants.py runs them."""

TARGETS = ("tools/token_trial.sh",)
MUTANTS = [
    # Issue 1494: tr reads bytes under the C locale.
    ("a trial drops carriage returns under the shell's locale", "tools/token_trial.sh", "LC_ALL=C tr -d '\\r'", "tr -d '\\r'",
     ("tests.test_tools.TokenTrialShell.test_carriage_returns_are_dropped_byte_by_byte",)),
    # Issue 1494: openssl's failure, which the pipe into b64url hides, makes no JWT.
    ("a trial signs a JWT with no signature", "tools/token_trial.sh", '    [ -n "$signature" ] || return 1\n', "",
     ("tests.test_tools.TokenTrialShell.test_a_jwt_is_made_only_with_its_signature",
      "tests.test_tools.ReachScript.test_a_jwt_openssl_could_not_sign_asks_nothing")),
    ("a trial signs the claims before the header", "tools/token_trial.sh", """printf '%s.%s' "$header" "$claims" | openssl""",
     """printf '%s.%s' "$claims" "$header" | openssl""", ("tests.test_tools.TokenTrialShell.test_a_jwt_is_made_only_with_its_signature",)),
    ("a trial writes a JWT in plain base64", "tools/token_trial.sh", "tr '+/' '-_' | tr -d '='", "tr -d '\\n'",
     ("tests.test_tools.TokenTrialShell.test_a_jwt_is_made_only_with_its_signature",)),
    ("a trial signs with SHA-1", "tools/token_trial.sh", "openssl dgst -sha256 -sign", "openssl dgst -sha1 -sign",
     ("tests.test_tools.TokenTrialShell.test_a_jwt_is_made_only_with_its_signature",)),
    ("a trial's JWT starts ten minutes early", "tools/token_trial.sh", "$((now - 60)) $((now + 540))", "$((now - 660)) $((now - 60))",
     ("tests.test_tools.TokenTrialShell.test_a_jwt_is_made_only_with_its_signature",)),
]
