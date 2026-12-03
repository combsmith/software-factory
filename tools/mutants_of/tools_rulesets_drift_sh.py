"""The mutants of `tools/rulesets_drift.sh`: tools/mutants.py runs them."""

from tools.mutants_of.common import ISOLATED_1373, ISOLATED_TEST

TARGETS = ("tools/rulesets_drift.sh",)
MUTANTS = [
    # The record of `main` after issue 198's switch (decision 0191): each field back, and the four together, which
    # `tools/check_rulesets.py` lets through as a `main` that counts no approval.
    ("a scratch directory reached through a link may be inside the repo", "tools/rulesets_drift.sh",
     'real=$(cd "$dir" && pwd -P)\n', 'real=$dir\n',
     ("tests.test_tools.RulesetsDrift.test_a_scratch_directory_inside_the_repo_is_refused_however_it_is_reached",)),
    # Issue 1300: its redaction runs as a file under -I.
    ("rulesets_drift.sh runs a redaction the shell's modules can steer", "tools/rulesets_drift.sh", 'python3 -I -S "$root/tools/redact_trial.py" < "$dir/raw"', 'python3 -m tools.redact_trial < "$dir/raw"',
     ISOLATED_TEST),
    ("rulesets_drift.sh runs a redaction that reads site-packages", "tools/rulesets_drift.sh", 'python3 -I -S "$root/tools/redact_trial.py" < "$dir/raw"', 'python3 -I "$root/tools/redact_trial.py" < "$dir/raw"',
     ISOLATED_TEST),
    # Issue 1373: its other Python runs under -I and -S, and a module of the repo's as a file.
    ("rulesets_drift.sh reads its config with the shell's modules", 'tools/rulesets_drift.sh',
     'python3 -I -S -c \'import json; print(json.load(open("config/rulesets.json"))["repo"])\'', 'python3 -c \'import json; print(json.load(open("config/rulesets.json"))["repo"])\'', ISOLATED_1373),
    ('rulesets_drift.sh lists the rulesets with site-packages', 'tools/rulesets_drift.sh',
     'python3 -I -S "$root/tools/rulesets_drift.py" --ids', 'python3 -I "$root/tools/rulesets_drift.py" --ids', ISOLATED_1373),
    ('rulesets_drift.sh compares with site-packages', 'tools/rulesets_drift.sh',
     '|\n  python3 -I -S "$root/tools/rulesets_drift.py"\n', '|\n  python3 -I "$root/tools/rulesets_drift.py"\n', ISOLATED_1373),
]
