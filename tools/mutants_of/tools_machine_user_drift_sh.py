"""The mutants of `tools/machine_user_drift.sh`: tools/mutants.py runs them."""

from tools.mutants_of.common import ISOLATED_1373, ISOLATED_TEST

TARGETS = ("tools/machine_user_drift.sh",)
MUTANTS = [
    # Issue 89: the machine user's role, held to the configuration and compared with GitHub by hand.
    ('an answer is kept unredacted', 'tools/machine_user_drift.sh',
     '(cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$dir/raw" >> "$dir/answers") 2> /dev/null ||', 'cat "$dir/raw" >> "$dir/answers" ||', ('tests.test_tools.Apps.test_the_machine_users_script_keeps_each_answer_redacted_and_compares_them',)),
    ('the script leaves its scratch directory', 'tools/machine_user_drift.sh',
     'trap \'rm -rf "$dir"\' EXIT\n', '', ('tests.test_tools.Apps.test_the_machine_users_script_keeps_each_answer_redacted_and_compares_them',)),
    ("the machine user's script may scratch inside the repo", 'tools/machine_user_drift.sh',
     'case "$real/" in "$root"/*) echo "the scratch directory $real is inside the repo; set TMPDIR elsewhere" >&2; exit 2;; esac\n', '', ('tests.test_tools.Apps.test_the_machine_users_script_refuses_a_scratch_directory_inside_the_repo',)),
    ('a scratch directory reached through a link may be inside the repo here', 'tools/machine_user_drift.sh',
     'real=$(cd "$dir" && pwd -P)\n', 'real=$dir\n', ('tests.test_tools.Apps.test_the_machine_users_script_refuses_a_scratch_directory_inside_the_repo',)),
    # Issue 1300: its redaction runs as a file under -I.
    ("machine_user_drift.sh runs a redaction the shell's modules can steer", "tools/machine_user_drift.sh", 'python3 -I -S "$root/tools/redact_trial.py" < "$dir/raw"', 'python3 -m tools.redact_trial < "$dir/raw"',
     ISOLATED_TEST),
    ("machine_user_drift.sh runs a redaction that reads site-packages", "tools/machine_user_drift.sh", 'python3 -I -S "$root/tools/redact_trial.py" < "$dir/raw"', 'python3 -I "$root/tools/redact_trial.py" < "$dir/raw"',
     ISOLATED_TEST),
    # Issue 1373: its other Python runs under -I and -S, and a module of the repo's as a file.
    ('machine_user_drift.sh lists its reads by a module the shell can steer', 'tools/machine_user_drift.sh',
     'python3 -I -S "$root/tools/machine_user_drift.py" --reads', 'python3 -m tools.machine_user_drift --reads', ISOLATED_1373),
    ('machine_user_drift.sh compares by a module the shell can steer', 'tools/machine_user_drift.sh',
     'python3 -I -S "$root/tools/machine_user_drift.py" < "$dir/answers"', 'python3 -m tools.machine_user_drift < "$dir/answers"', ISOLATED_1373),
]
