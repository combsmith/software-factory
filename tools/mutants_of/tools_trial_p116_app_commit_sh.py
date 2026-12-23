"""The mutants of `tools/trial_p116_app_commit.sh`: tools/mutants.py runs them."""

TARGETS = ("tools/trial_p116_app_commit.sh",)
P116 = "tools/trial_p116_app_commit.sh"
P116_RUN = "tests.test_tools.AppCommitTrial.test_the_commit_is_made_as_make_commit_sends_it_and_the_token_is_revoked"
P116_SHAPE = "tests.test_tools.AppCommitTrial.test_a_value_read_not_of_its_shape_is_sent_on_nowhere_and_the_token_is_revoked"
P116_ARGS = "tests.test_tools.AppCommitTrial.test_a_repo_but_the_canary_and_a_branch_or_file_of_another_shape_ask_nothing"
MUTANTS = [
    # Trial P-116 (issue 2397): its own guards on what its one token writes.
    ("P-116's token reaches every repo", P116, '"{\\"repositories\\":[\\"$name\\"],', '"{', (P116_RUN,)),
    ("P-116 writes with a grant of other access", P116, '    if [ "$same" = 0 ]; then\n', '    if false; then\n',
     ("tests.test_tools.AppCommitTrial.test_a_grant_of_other_access_makes_no_call_and_the_token_is_revoked",)),
    ("P-116 takes a commit read back of another sha", P116, '    field_of "$n" sha "$commit" > /dev/null', '    true', (P116_SHAPE,)),
    ("P-116 takes a branch under refs/", P116, "|main|HEAD|refs/*|", "|main|HEAD|", (P116_ARGS,)),
    ("P-116 takes a branch git refuses", P116, 'if ! git check-ref-format --branch "$branch"', "if false", (P116_ARGS,)),
    ("P-116 takes a file under a dot", P116, '    ""|-*|/*|*/|*..*|*//*|.*|*/.*|', '    ""|-*|/*|*/|*..*|*//*|', (P116_ARGS,)),
    ("P-116 signs with an id not a number", P116, "type(number) is not int or number < 1", "number is None",
     ("tests.test_tools.AppCommitTrial.test_an_id_in_p39_not_a_number_signs_nothing",)),
]
