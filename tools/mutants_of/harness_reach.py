"""The mutants of `harness/reach.py`: tools/mutants.py runs them."""

# What of the head a change reaches (issue 2310; issue 2295, part 1).
SELECTED = ('tests.test_harness.Reach.test_the_tests_mutants_and_checks_naming_a_changed_path_or_name_are_selected_in_a_fixed_order',)
READ = ('tests.test_harness.Reach.test_a_diff_is_read_for_each_path_it_changes_and_the_heads_lines_it_touches',)
LINK = ('tests.test_harness.Reach.test_a_link_or_a_file_outside_the_head_is_never_read',)
ROOM = ('tests.test_harness.Reach.test_an_entry_over_the_room_is_dropped_whole_and_named',)
BOUNDS = ('tests.test_harness.Reach.test_a_file_is_read_only_within_its_bounds',)
REACH_PY = 'harness/reach.py'

TARGETS = (REACH_PY,)
MUTANTS = [
    ("a mutant entry of a touched target is not selected", REACH_PY,
     '            if target not in paths:\n', '            if True:\n', SELECTED),
    ("a test class a touched target's mutant names is not selected", REACH_PY,
     'named.get((path, node.name)) or ', '', SELECTED),
    ("a test class reading a changed name of a module it does not import is selected", REACH_PY,
     '        if name in read and names[name] & imported:\n', '        if name in read:\n', SELECTED),
    ("a string naming a changed path is not matched", REACH_PY,
     '        if any(path in string for string in strings):\n', '        if False:\n', SELECTED),
    ("the checks are not read", REACH_PY,
     ' + mutants + _checks(root, paths)\n', ' + mutants\n', SELECTED),
    ("the entries are named in the order they were found", REACH_PY,
     'for entry in sorted(found, key=lambda e: (KINDS.index(e["kind"]), e["path"], e["start"])):',
     'for entry in found:', SELECTED),
    ("a name common.py binds is not read", REACH_PY,
     '            bound.update({alias.name: common.get(alias.name) for alias in node.names if alias.asname is None})\n',
     '            pass\n', SELECTED),
    ("the pointers' form carries the bodies", REACH_PY,
     '        if not bodies:\n            del entry["body"]\n', '', SELECTED),
    ("a removed line touches nothing", REACH_PY,
     '            old -= 1\n            found[path].add(line)\n', '            old -= 1\n', SELECTED + READ),
    ("a deleted file is no changed path", REACH_PY,
     '        elif row.startswith("+++ /dev/null") and base is not None:\n            path = base\n', '', READ),
    ("a path with a control character is a changed path", REACH_PY,
     'elif row.startswith("+++ b/") and name.isprintable():', 'elif row.startswith("+++ b/"):', READ),
    ("a link in the head is followed", REACH_PY,
     'FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK\n', 'FILE = os.O_RDONLY | os.O_NONBLOCK\n', LINK),
    ("a name that steps up out of the head is read", REACH_PY,
     '    if not parts or any(part in ("", ".", "..") for part in parts):\n', '    if not parts:\n', LINK),
    ("an entry over the room is kept", REACH_PY,
     '        if task.carried(shown(entry)) <= room:\n', '        if True:\n', ROOM),
    ("an entry that fills the room exactly is dropped", REACH_PY,
     '        if task.carried(shown(entry)) <= room:\n', '        if task.carried(shown(entry)) < room:\n', ROOM),
    ("the room never fills as entries are kept", REACH_PY,
     '            room -= task.carried(shown(entry))\n', '', ROOM),
    ("a dropped entry is not named", REACH_PY,
     '            dropped.append({key: entry[key] for key in ("path", "start", "end", "kind", "matched")})\n',
     '            pass\n', ROOM),
    ("a dropped entry carries its body", REACH_PY,
     'dropped.append({key: entry[key] for key in ("path", "start", "end", "kind", "matched")})',
     'dropped.append(entry)', ROOM),
    ("the text of what a change reaches is a Role's", REACH_PY,
     '"trust": "outside"', '"trust": "role"', ROOM),
    ("what a file of mutants builds is unbounded", REACH_PY,
     '        return left + right if built[0] <= BUILT else None\n', '        return left + right\n', BOUNDS),
    ("a file past its bytes is read", REACH_PY,
     '        while size <= SOURCE:\n', '        while True:\n', BOUNDS),
]
