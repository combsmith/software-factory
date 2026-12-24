"""The mutants of `adapters/later.py`: tools/mutants.py runs them."""

TARGETS = ("adapters/later.py",)
# Issue 1675, part 3: what the later merges of a merge show of it (design section 8.7).
REVERT = ("tests.test_later.Later.test_a_revert_is_told_by_content_where_its_counts_are_swapped",)
OTHER = ("tests.test_later.Later.test_a_merge_of_other_counts_is_never_a_revert_and_its_diff_is_read_for_its_lines_alone",)
UNREAD = ("tests.test_later.Later.test_a_revert_whose_diff_never_can_be_read_is_none_under_a_false_flag",)
COUNTED = ("tests.test_later.Later.test_ms_counts_not_held_to_its_diff_tell_no_revert",)
INVERSE = ("tests.test_later.Later.test_the_inverse_is_of_the_same_files_each_side_the_others_as_sequences",)
CREATED = ("tests.test_later.Later.test_a_created_file_is_reverted_by_its_deletion",)
CHAIN = ("tests.test_later.Later.test_a_chain_break_leaves_the_lines_and_the_fix_untold_but_not_the_revert",)
UNASKED = ("tests.test_later.Later.test_a_chain_break_reads_no_diff_of_a_merge_not_swapped",)
WINDOW = ("tests.test_later.Later.test_a_later_merge_is_read_to_the_windows_end_and_the_window_once_it_closed",)
BOUND = ("tests.test_later.Later.test_more_merges_than_the_bound_are_not_whole",)
REACHED = ("tests.test_later.Later.test_a_line_is_reached_by_a_change_at_it_or_beside_it_never_by_a_move",)
ELSEWHERE = ("tests.test_later.Later.test_another_repos_issue_leaves_the_fix_untold",)
AS_OLD = ("tests.test_later.Later.test_an_issue_made_as_m_merged_is_no_fix",)
PERSON = ("tests.test_later.Later.test_a_label_an_app_or_a_reader_placed_is_no_persons",)
LATEST = ("tests.test_later.Later.test_the_labels_latest_event_stands_a_removal_first_in_a_second",)
CUT = ("tests.test_later.Later.test_a_cut_timeline_or_references_not_whole_leave_the_fix_untold",)
NO_LABEL = ("tests.test_later.Later.test_no_label_configured_measures_no_fix",)
ONCE = ("tests.test_later.Later.test_each_diff_is_read_once_for_all_its_readers",)
MUTANTS = [
    ("a revert is told by its counts alone", 'adapters/later.py',
     'None in ours.values() else inverse(ours, theirs[0])', 'None in ours.values() else True', REVERT),
    ("a revert is asked whatever its counts", 'adapters/later.py',
     'swapped = told and [f[k] for k in COUNTS]', 'swapped = told or [f[k] for k in COUNTS]', OTHER),
    ("M's counts are taken as listed", 'adapters/later.py',
     '] == [merged[k] for k in COUNTS]', '] == [merged[k] for k in COUNTS] or True', COUNTED),
    ("an empty diff is the inverse of an empty diff", 'adapters/later.py',
     'return bool(ours) and set(ours)', 'return set(ours)', INVERSE),
    ("the inverse compares added with added", 'adapters/later.py',
     'ours[p][0] == theirs[p][1] and ours[p][1] == theirs[p][0]',
     'ours[p][0] == theirs[p][0] and ours[p][1] == theirs[p][1]', INVERSE),
    ("a created file is left out of the inverse", 'adapters/later.py',
     'else f[:2] for p, f in shapes.items()}', 'else f[:2] for p, f in shapes.items() if f[2] != "created"}', CREATED),
    ("a revert's diff is read whatever asks it", 'adapters/later.py',
     'held) if swapped or mapping else None', 'held) if True else None', UNASKED),
    ("a chain break is mapped through", 'adapters/later.py',
     'if f["parent"] != chained:', 'if False:', CHAIN),
    ("a chain break costs the revert its answer", 'adapters/later.py',
     'unseen\n            complete["lines"] = complete["defect"] = False',
     'unseen\n            complete["lines"] = complete["defect"] = complete["reverted"] = False', CHAIN),
    ("a merge past the window is read", 'adapters/later.py',
     '.total_seconds() > WINDOW', '.total_seconds() > WINDOW + 1', WINDOW),
    ("an open window is read", 'adapters/later.py',
     '.total_seconds() < WINDOW:', '.total_seconds() < WINDOW - 1:', WINDOW),
    ("one more merge than the bound is read", 'adapters/later.py',
     'if len(after) > BOUND:', 'if len(after) > BOUND + 1:', BOUND),
    ("an insertion next to a line does not reach it", 'adapters/later.py',
     'hit.update({o - 1} & held)', 'hit.update(set())', REACHED),
    ("a line only moved is reached", 'adapters/later.py',
     'if put and o in held or mark == "-" and o in held:', 'if o in held:', REACHED),
    ("another repo's issue is passed over", 'adapters/later.py',
     'labels.get("totalCount") != len(names):\n            unknown = True',
     'labels.get("totalCount") != len(names):\n            unknown = False', ELSEWHERE),
    ("an issue as old as the merge is a fix", 'adapters/later.py',
     'if node["createdAt"] <= since:', 'if node["createdAt"] < since:', AS_OLD),
    ("any labelled event is a person's", 'adapters/later.py',
     'return True, gate.is_person(accounts.acted(last[2]))', 'return True, True', PERSON),
    ("a labeller below write counts", 'adapters/later.py',
     'gate.is_person(accounts.acted(last[2]))', 'accounts.acted(last[2])["kind"] == "human"', PERSON),
    ("an unlabel after is not read", 'adapters/later.py',
     'if not last[1]:', 'if False:', LATEST),
    ("a removal in the same second stands last", 'adapters/later.py',
     'key=lambda f: f[:2]', 'key=lambda f: f[0]', LATEST),
    ("a cut timeline reads as no label", 'adapters/later.py',
     'if cut:\n            unknown = True', 'if cut:\n            unknown = False', CUT),
    ("references that name a next page are whole", 'adapters/later.py',
     'if refs["pageInfo"]["hasNextPage"] or refs["totalCount"] != len(nodes):',
     'if refs["totalCount"] != len(nodes):', CUT),
    ("references counted short are whole", 'adapters/later.py',
     'if refs["pageInfo"]["hasNextPage"] or refs["totalCount"] != len(nodes):',
     'if refs["pageInfo"]["hasNextPage"]:', CUT),
    ("a label is read where none is configured", 'adapters/later.py',
     'measured = defect_label is not None', 'measured = True', NO_LABEL),
    ("a None answer leaves its flag true", 'adapters/later.py',
     'complete["reverted"] = complete["reverted"] and entry["reverted"] is not None',
     'complete["reverted"] = complete["reverted"]', UNREAD),
    ("the cache is not asked", 'adapters/later.py',
     'if (parent, sha) not in held:', 'if True:', ONCE),
]
