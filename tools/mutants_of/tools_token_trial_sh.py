"""The mutants of `tools/token_trial.sh`: tools/mutants.py runs them."""

TARGETS = ("tools/token_trial.sh",)
HEAD = ("tests.test_tools.ReachScript.test_a_head_ends_where_the_next_line_is_no_head",)
MUTANTS = [
    # Issue 1494: a head follows a blank line only after an interim answer, whose status is no answer's; a status is three
    # whole digits, read past a carriage return.
    ("a trial reads a head in the body", "tools/token_trial.sh", '$0 == "" { if (found !~ /^1/) exit; head = 1 }', '$0 == "" { head = 1 }', HEAD),
    ("a trial takes an interim status as the answer's", "tools/token_trial.sh", 'print (found ~ /^1/ ? "" : found)', "print found", HEAD),
    ("a trial reads on past a line that is no head", "tools/token_trial.sh", "( |$)/) exit; found", "( |$)/) next; found", HEAD),
    ("a trial reads a head's carriage return as part of it", "tools/token_trial.sh", '{ sub(/\\r$/, "") } ', "", HEAD),
    ("a trial keeps a status that is not three digits", "tools/token_trial.sh", "[0-9][0-9][0-9]( |$)/)", "[0-9]+/)", HEAD),
    ("a trial keeps a status that runs on past three digits", "tools/token_trial.sh", "[0-9][0-9][0-9]( |$)/)", "[0-9][0-9][0-9]/)", HEAD),
    ("a trial keeps a status whose middle is no digit", "tools/token_trial.sh", "[0-9][0-9][0-9]( |$)/)", "[0-9].[0-9]( |$)/)", HEAD),
    ("a trial keeps a status whose first is no digit", "tools/token_trial.sh", "[0-9][0-9][0-9]( |$)/)", ".[0-9][0-9]( |$)/)", HEAD),
    ("a trial keeps a status whose last is no digit", "tools/token_trial.sh", "[0-9][0-9][0-9]( |$)/)", "[0-9][0-9].( |$)/)", HEAD),
    ("a trial reads a head with no version", "tools/token_trial.sh", "HTTP\\/[0-9][0-9.]* ", "HTTP\\/[0-9.]* ", HEAD),
    ("a trial reads a status line inside a line", "tools/token_trial.sh", "(!/^HTTP", "(!/HTTP", HEAD),
    ("a trial takes a final status with a 1 in it as interim", "tools/token_trial.sh", "if (found !~ /^1/) exit", "if (found !~ /1/) exit", HEAD),
    ("a trial reads a version with letters in it", "tools/token_trial.sh", "HTTP\\/[0-9][0-9.]* ", "HTTP\\/[0-9].* ", HEAD),
    ("a trial reads heads under the shell's locale", "tools/token_trial.sh", "    LC_ALL=C awk '", "    awk '",
     ("tests.test_tools.TokenTrialShell.test_a_status_is_read_byte_by_byte",)),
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
