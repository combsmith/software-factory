"""The mutants of `release/cutover.py`: tools/mutants.py runs them."""

RULES = 'tests.test_release.Cutover.test_each_rule_refuses_with_its_own_code'
UNREADABLE = 'tests.test_release.Cutover.test_a_cutover_that_cannot_be_read_is_refused'
ROWS = 'tests.test_release.Cutover.test_a_cutover_adds_one_row_on_stable_and_a_rollback_takes_it_out'
TARGETS = ("release/cutover.py",)
MUTANTS = [
    # The cutover's rules (issue 2573, Done when 2).
    ('a family is cut over to next', 'release/cutover.py',
     '    if step["channel"] != "stable" or step["channel"] not in rings["channels"]:',
     '    if step["channel"] not in rings["channels"]:', (RULES,)),
    ('a ring file with no stable is cut over to it', 'release/cutover.py',
     '    if step["channel"] != "stable" or step["channel"] not in rings["channels"]:',
     '    if step["channel"] != "stable":', (RULES,)),
    ('a family another line serves is cut over again', 'release/cutover.py',
     '    if any(_same(served, step) for served in serves):',
     '    if any(_same(served, step) and served["channel"] == "stable" for served in serves):', (RULES,)),
    ('a repo in another case is another repo', 'release/cutover.py',
     '    return row["repo"].casefold() == step["repo"].casefold() and row["family"] == step["family"]',
     '    return row["repo"] == step["repo"] and row["family"] == step["family"]', (RULES, ROWS)),
    ('a family with no eval set is cut over', 'release/cutover.py',
     '    if facts.get("eval_set") is not True:',
     '    if facts.get("eval_set") is False:', (RULES,)),
    ('a pause not confirmed cuts over', 'release/cutover.py',
     '    if facts.get("paused") is not True:',
     '    if facts.get("paused") is False:', (RULES,)),
    ("a rollback takes out next's own row", 'release/cutover.py',
     '        kept = [dict(served) for served in serves if not (_same(served, step) and served["channel"] == "stable")]',
     '        kept = [dict(served) for served in serves if not _same(served, step)]', (RULES,)),
    ('a rollback of a family never cut over passes', 'release/cutover.py',
     '        return (kept, None) if len(kept) < len(serves) else (None, NOT_CUT_OVER)',
     '        return kept, None', (RULES,)),
    ('a cutover takes out a row', 'release/cutover.py',
     '    return [dict(served) for served in serves] + [row], None',
     '    return [dict(served) for served in serves[1:]] + [row], None', (ROWS,)),
    ('a row with an empty field is read', 'release/cutover.py',
     '    return isinstance(value, str) and bool(value)',
     '    return isinstance(value, str)', (UNREADABLE,)),
    ('a ring file of no Channels is read', 'release/cutover.py',
     '    if not isinstance(serves, list) or not isinstance(rings.get("channels"), dict):',
     '    if not isinstance(serves, list):', (UNREADABLE,)),
    ('a step of another command is cut over', 'release/cutover.py',
     '    if serves is None or not isinstance(step, dict) or step.get("command") not in COMMANDS \\',
     '    if serves is None or not isinstance(step, dict) \\', (UNREADABLE,)),
]
