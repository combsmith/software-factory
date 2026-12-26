"""The mutants of `adapters/later.py`: tools/mutants.py runs them."""

TARGETS = ("adapters/later.py",)
# Issue 1675, part 3: what the later merges of a merge show of it (design section 8.7).
REVERT = ("tests.test_later.Later.test_a_revert_is_told_by_content_of_swapped_counts",)
OTHER = ("tests.test_later.Later.test_other_counts_are_read_for_lines_alone",)
UNREAD = ("tests.test_later.Later.test_a_revert_never_read_is_none_under_a_false_flag",)
COUNTED = ("tests.test_later.Later.test_ms_counts_off_its_diff_tell_no_revert_nor_fix",)
BLIND = ("tests.test_later.Later.test_a_binary_or_lineless_m_tells_no_revert_nor_fix",)
UNPLACED = ("tests.test_later.Later.test_an_m_whose_lines_cannot_be_placed_counts_none",)
INVERSE = ("tests.test_later.Later.test_the_inverse_swaps_each_files_sides_in_order",)
CREATED = ("tests.test_later.Later.test_a_created_file_is_reverted_by_its_deletion",)
CHAIN = ("tests.test_later.Later.test_a_chain_break_leaves_lines_and_fix_untold",)
UNASKED = ("tests.test_later.Later.test_a_chain_break_reads_no_diff_of_a_merge_not_swapped",)
WINDOW = ("tests.test_later.Later.test_the_window_is_read_to_its_end_once_closed",)
GIVEN = ("tests.test_later.Later.test_merges_out_of_order_twice_or_off_base_are_refused",)
BOUND = ("tests.test_later.Later.test_more_merges_than_the_bound_are_not_whole",)
REACHED = ("tests.test_later.Later.test_a_line_is_reached_at_or_beside_never_by_a_move",)
ELSEWHERE = ("tests.test_later.Later.test_another_repo_or_label_is_passed_over",)
AS_OLD = ("tests.test_later.Later.test_an_issue_made_as_m_merged_is_no_fix",)
PERSON = ("tests.test_later.Later.test_a_label_an_app_or_a_reader_placed_is_no_persons",)
LAST = ("tests.test_later.Later.test_the_label_is_put_at_its_last_event_in_order",)
CUT = ("tests.test_later.Later.test_lists_not_whole_leave_the_fix_untold",)
SHAPE = ("tests.test_later.Later.test_a_reference_of_a_wrong_shape_is_unanswered",)
NO_LABEL = ("tests.test_later.Later.test_no_label_configured_measures_no_fix",)
ONCE = ("tests.test_later.Later.test_each_diff_is_read_once_for_all_its_readers",)
# Issue 2480: what is read past a flag gone false.
WITHIN = ("tests.test_later.Later.test_merges_within_the_bound_are_mapped_and_measured_past_it",)
LATCH = ("tests.test_later.Later.test_a_persons_label_is_told_after_a_fix_left_untold",)
EMPTY = ("tests.test_later.Later.test_a_file_with_no_lines_left_is_passed_where_a_later_diff_cannot_place_it",)
TOLD_FALSE = ("tests.test_later.Later.test_a_fix_told_false_leaves_the_flag_whole",)
# Issue 2487: a GraphQL rate limit, told by its code alone.
RATED = ("tests.test_later.Later.test_a_rate_limited_answer_stops_the_run_as_github_unavailable",)
# Issue 2477: each merge's closing references and each issue's timeline, read once a job.
HELD = ("tests.test_later.Later.test_each_merges_references_and_each_issues_timeline_are_read_once_for_all_its_readers",)
AGAIN = ("tests.test_later.Later.test_references_or_a_timeline_not_read_whole_are_asked_again",)
REPOS = ("tests.test_later.Later.test_answers_held_for_one_repo_are_asked_again_for_another",)
# Issue 2506: what is held is read first, and held by its repo in any case.
ODD = ("tests.test_later.Later.test_references_at_odds_with_their_count_are_asked_again",)
CUT_HELD = ("tests.test_later.Later.test_a_cut_page_of_references_is_held",)
CASE = ("tests.test_later.Later.test_answers_are_held_for_a_repo_named_in_any_case",)
DIFFS = ("tests.test_later.Later.test_a_diff_held_for_one_repo_is_asked_again_for_another",)
# Issue 2515: a label event is read whole, each label's in order, before its timeline is held.
PAST = ("tests.test_later.Later.test_a_last_page_past_the_bound_is_asked_again",)
MUTANTS = [
    ("references refused keep no status", 'adapters/later.py',
     'raise Answered(answer["status"], "the closing', 'raise Unanswered("the closing', SHAPE),
    ("a revert is told by its counts alone", 'adapters/later.py',
     'or blind else inverse(ours, theirs[0])', 'or blind else True', REVERT),
    ("a revert is asked whatever its counts", 'adapters/later.py',
     'swapped = told and [f[k] for k in COUNTS]', 'swapped = told or [f[k] for k in COUNTS]', OTHER),
    ("M's counts are taken as listed", 'adapters/later.py',
     '] == [merged[k] for k in COUNTS]', '] == [merged[k] for k in COUNTS] or True', COUNTED),
    ("M's counts not its diff's still tell no revert", 'adapters/later.py',
     '"reverted": False if told else None', '"reverted": False', COUNTED),
    ("M's counts not its diff's list every merge", 'adapters/later.py',
     'if swapped and entry["reverted"] is not False', 'if entry["reverted"] is not False', COUNTED),
    ("M's counts not its diff's still measure a fix", 'adapters/later.py',
     '"defect": measured and placed and told}', '"defect": measured and placed}', COUNTED),
    ("a binary M is inverted", 'adapters/later.py',
     'None if theirs is None or blind else', 'None if theirs is None else', BLIND),
    ("an M with no lines is inverted", 'adapters/later.py',
     ' or not any(s[0] or s[1] for s in ours.values())', '', BLIND),
    ("a fix is asked while the revert is untold", 'adapters/later.py',
     'elif entry["reverted"] is None:', 'elif False:', BLIND),
    ("a revert is asked its fix", 'adapters/later.py',
     'elif not entry["reached"] or entry["reverted"] is True:', 'elif not entry["reached"]:', REVERT),
    ("M's lines unplaced are counted", 'adapters/later.py',
     ' if placed else None', '', UNPLACED),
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
    ("a merge of M's own second off the chain is read", 'adapters/later.py',
     'and f["parent"] not in seen', 'and False', GIVEN),
    ("a merge of M's own second on the chain is refused", 'adapters/later.py',
     'and f["parent"] not in seen', 'and True', GIVEN),
    ("M listed again under another number is read", 'adapters/later.py',
     'seen = merged, {merged["number"], merged["merge_commit"]}', 'seen = merged, {merged["number"]}', GIVEN),
    ("M's number listed again is read", 'adapters/later.py',
     'seen = merged, {merged["number"], merged["merge_commit"]}', 'seen = merged, {merged["merge_commit"]}', GIVEN),
    ("one more merge than the bound is read", 'adapters/later.py',
     'whole, after = len(after) <= BOUND, after[:BOUND]', 'whole, after = len(after) <= BOUND + 1, after[:BOUND + 1]',
     BOUND),
    ("an insertion does not reach the line after it", 'adapters/later.py',
     'else {o - 1, o} & held)', 'else {o - 1} & held)', REACHED),
    ("a replacement reaches its neighbours", 'adapters/later.py',
     'n + (mark == " "), mark == "-"', 'n + (mark == " "), False', REACHED),
    ("a line only moved is reached", 'adapters/later.py',
     'elif mark == "-" and o in held:', 'if o in held:', REACHED),
    ("another repo's issue is read", 'adapters/later.py',
     'if owned != repo.lower() or node["createdAt"] <= since:', 'if node["createdAt"] <= since:', ELSEWHERE),
    ("a repo's name is compared with its case", 'adapters/later.py',
     'return owned["nameWithOwner"].lower(), node["number"]', 'return owned["nameWithOwner"], node["number"]',
     ELSEWHERE),
    ("a label not carried is read from the timeline", 'adapters/later.py',
     'if label not in [n["name"] for n in node["labels"]["nodes"]]:', 'if False:', ELSEWHERE),
    ("an issue as old as the merge is a fix", 'adapters/later.py',
     'or node["createdAt"] <= since:', 'or node["createdAt"] < since:', AS_OLD),
    ("any labelled event is a person's", 'adapters/later.py',
     'return gate.is_person(accounts.acted(found[-1][1]))', 'return True', PERSON),
    ("a labeller below write counts", 'adapters/later.py',
     'gate.is_person(accounts.acted(found[-1][1]))', 'accounts.acted(found[-1][1])["kind"] == "human"', PERSON),
    ("an unlabel last is not read", 'adapters/later.py',
     ' or found[-1][1]["event"] != "labeled":', ':', LAST),
    ("events out of time order are read", 'adapters/later.py',
     'if at < last.get(name, at):', 'if False:', LAST),
    ("another label's event is the label's", 'adapters/later.py',
     'if event["label"]["name"] == label]', 'if True]', LAST),
    ("a cut timeline is read", 'adapters/later.py',
     'person = None if cut else _stands(', 'person = _stands(', CUT),
    ("references that name a next page are whole", 'adapters/later.py',
     'if refs["pageInfo"]["hasNextPage"] or refs["totalCount"] != len(nodes)', 'if refs["totalCount"] != len(nodes)', CUT),
    ("references counted short are whole", 'adapters/later.py',
     ' or refs["totalCount"] != len(nodes) or len(set(keys))', ' or len(set(keys))', CUT),
    ("an issue named twice is whole", 'adapters/later.py',
     ' or len(set(keys)) != len(keys):', ':', CUT),
    ("an issue's labels counted short are whole", 'adapters/later.py',
     'if node["labels"]["totalCount"] != len(node["labels"]["nodes"]):', 'if False:', CUT),
    ("a reference numbered 0 is read", 'adapters/later.py',
     'node["number"] >= 1', 'node["number"] >= 0', SHAPE),
    ("a label count that is no int is read", 'adapters/later.py',
     'type(labels.get("totalCount")) is int', 'True', SHAPE),
    ("a label is read where none is configured", 'adapters/later.py',
     'measured = defect_label is not None', 'measured = True', NO_LABEL),
    ("a None answer leaves its flag true", 'adapters/later.py',
     ' and entry["reverted"] is not None', '', UNREAD),
    ("the cache is not asked", 'adapters/later.py',
     'if pair not in held:', 'if True:', ONCE),
    ("past the bound the flags hold", 'adapters/later.py',
     '{k: v and whole for k, v in complete.items()}', '{k: v for k, v in complete.items()}', BOUND),
    ("past the bound no merge within it is mapped", 'adapters/later.py',
     'mapping = complete["lines"]', 'mapping = complete["lines"] and whole', WITHIN),
    ("a fix told after one left untold makes the flag whole", 'adapters/later.py',
     'complete["defect"] = complete["defect"] and entry["defect"] is not None',
     'complete["defect"] = entry["defect"] is not None', LATCH),
    ("no fix is asked once the flag is false", 'adapters/later.py',
     'elif entry["reverted"] is None:', 'elif entry["reverted"] is None or not complete["defect"]:', LATCH),
    ("a file with no lines left must be placed", 'adapters/later.py',
     'if path not in hunks or not lines:', 'if path not in hunks:', EMPTY),
    ("a 200 that is no answer keeps its status", 'adapters/later.py',
     'raise Unanswered("the closing references of %d could not be read" % number)',
     'raise Answered(answer["status"], "the closing references of %d" % number)', SHAPE),
    ("the last merge within the bound is not read", 'adapters/later.py',
     'whole, after = len(after) <= BOUND, after[:BOUND]',
     'whole, after = len(after) <= BOUND, after[:BOUND - 1]', BOUND),
    ("a 200 with errors beside its data is trusted", 'adapters/later.py',
     ' and not answer["body"].get("errors")', '', SHAPE),
    ("a fix told false makes the flag not whole", 'adapters/later.py',
     'complete["defect"] and entry["defect"] is not None',
     'complete["defect"] and entry["defect"] is True', TOLD_FALSE),
    ("a rate-limited read of the closing references is unanswered", 'adapters/later.py',
     'limited(answer, "the closing', '(answer, "the closing', RATED),
    ("a merge's closing references are asked again by each reader", 'adapters/later.py',
     'if kept in held:', 'if False:', HELD),
    ("an issue's timeline is asked again by each reader", 'adapters/later.py',
     'if listed not in held:', 'if True:', HELD),
    ("closing references not answered are held", 'adapters/later.py',
     'raise Answered(answer["status"], "the closing',
     'held[kept] = {"nodes": [], "totalCount": 0, "pageInfo": {"hasNextPage": False}}, []; '
     'raise Answered(answer["status"], "the closing', AGAIN),
    ("closing references rate-limited are held", 'adapters/later.py',
     'limited(answer, "the closing',
     'held[kept] = {"nodes": [], "totalCount": 0, "pageInfo": {"hasNextPage": False}}, []; '
     'limited(answer, "the closing', AGAIN),
    ("closing references of a wrong shape are held", 'adapters/later.py',
     'raise Unanswered("the closing references of %d could not be read"',
     'held[kept] = {"nodes": [], "totalCount": 0, "pageInfo": {"hasNextPage": False}}, []; '
     'raise Unanswered("the closing references of %d could not be read"', AGAIN),
    ("closing references are held before each is read", 'adapters/later.py',
     'read = refs, [_issue(node, repo) for node in refs["nodes"]]',
     'held[kept] = refs, []; read = refs, [_issue(node, repo) for node in refs["nodes"]]', AGAIN),
    ("a timeline not read whole is held", 'adapters/later.py',
     'raise Unanswered("the timeline of issue %d was not read whole" % issue)',
     'held[listed] = events, cut; raise Unanswered("the timeline of issue %d was not read whole" % issue)',
     AGAIN),
    ("a merge's closing references are held for each repo alike", 'adapters/later.py',
     'kept = ("references", repo.lower(), number)', 'kept = ("references", number)', REPOS),
    ("an issue's timeline is held for each repo alike", 'adapters/later.py',
     'listed = ("timeline", repo.lower(), issue)', 'listed = ("timeline", issue)', REPOS),
    ("a diff is held for each repo alike", 'adapters/later.py',
     'pair = ("diff", repo.lower(), parent, sha)', 'pair = ("diff", parent, sha)', DIFFS),
    ("a diff is held by the repo's case", 'adapters/later.py',
     'pair = ("diff", repo.lower(), parent, sha)', 'pair = ("diff", repo, parent, sha)', CASE),
    ("closing references are held by the repo's case", 'adapters/later.py',
     'kept = ("references", repo.lower(), number)', 'kept = ("references", repo, number)', CASE),
    ("a timeline is held by the repo's case", 'adapters/later.py',
     'listed = ("timeline", repo.lower(), issue)', 'listed = ("timeline", repo, issue)', CASE),
    ("closing references at odds with their count are held", 'adapters/later.py',
     'refs["totalCount"] == len(nodes)):', 'True):', ODD),
    ("closing references naming one issue twice are held", 'adapters/later.py',
     'if len(set(read[1])) == len(nodes) <= REFS and (', 'if (', ODD),
    ("a cut page of closing references is asked again", 'adapters/later.py',
     '(len(nodes) == REFS < refs["totalCount"] if more else', '(False if more else', CUT_HELD),
    ("a page of closing references cut short is held", 'adapters/later.py',
     'len(nodes) == REFS < refs["totalCount"]', 'refs["totalCount"]', ODD),
    ("a full page of closing references at its count is held", 'adapters/later.py',
     ' < refs["totalCount"] if more else', ' if more else', ODD),
    ("a label event's actor is held unread", 'adapters/later.py',
     'login, _, kind = timeline.Accounts.account(event.get("actor"))', 'login, kind = "a", "Bot"', AGAIN),
    ("a label event's App is held unread", 'adapters/later.py',
     '            timeline.via_app(event)\n', '', AGAIN),
    ("a timeline is held before its events are read", 'adapters/later.py',
     'held[listed] = (None if cut else _labels(events)), cut',
     'held[listed] = None, True; held[listed] = (None if cut else _labels(events)), cut', AGAIN),
    ("an event of no kind is passed over", 'adapters/later.py',
     'event = timeline._kind(timeline._object(event, "the timeline"))',
     'event = timeline._object(event, "the timeline"); event.setdefault("event", None)', AGAIN),
    ("a User's login GitHub never gives is held", 'adapters/later.py',
     '            if kind == "User":\n                timeline._user(login)\n', '', AGAIN),
    ("a last page of closing references past the bound is held", 'adapters/later.py',
     'if len(set(read[1])) == len(nodes) <= REFS and (', 'if len(set(read[1])) == len(nodes) and (', PAST),
]
