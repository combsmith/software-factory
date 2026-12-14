"""The mutants of `tools/token_trial.sh`: tools/mutants.py runs them."""

TARGETS = ("tools/token_trial.sh",)
HEAD = ("tests.test_tools.ReachScript.test_a_head_ends_where_the_next_line_is_no_head",)
ASKED = ("tests.test_tools.TokenTrialShell.test_a_mints_answer_is_kept_beside_what_was_asked_and_fails_when_they_differ",)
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
    # Issue 1028: what a mint answered is kept beside what was asked, and any difference fails.
    ("a trial takes a token of other access than it asked", "tools/token_trial.sh", "sys.exit(0 if answered == asked else 1)", "sys.exit(0)", ASKED),
    ("a trial takes the permissions asked as the ones answered", "tools/token_trial.sh", '"permissions": answer.get("permissions"),',
     '"permissions": json.loads(sys.argv[2]),', ASKED),
    ("a trial takes a token of every repo", "tools/token_trial.sh", '"repository_selection": answer.get("repository_selection"),',
     '"repository_selection": "selected",', ASKED),
    ("a trial reads the first repo answered alone", "tools/token_trial.sh", 'for r in repos] if', 'for r in repos[:1]] if', ASKED),
    ("a trial takes the repo asked as the ones answered", "tools/token_trial.sh", 'isinstance(repos, list) else None}', 'isinstance(repos, str) else [sys.argv[3]]}', ASKED),
    ("a trial fails on an answer that is no object", "tools/token_trial.sh", "answer = answer if isinstance(answer, dict) else {}\n", "", ASKED),
    ("a trial fails on a repo answered that is no object", "tools/token_trial.sh", 'if isinstance(r, dict) else None for r', 'for r', ASKED),
    ("a trial fails on repos answered that are no list", "tools/token_trial.sh", " if isinstance(repos, list) else None}", "}", ASKED),
    ("a trial asks a token of every repo", "tools/token_trial.sh", '"repository_selection": "selected", "repositories": [sys.argv[3]]}',
     '"repository_selection": "all", "repositories": [sys.argv[3]]}', ASKED),
]
