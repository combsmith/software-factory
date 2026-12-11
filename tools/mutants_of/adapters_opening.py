"""The mutants of `adapters/opening.py`: tools/mutants.py runs them."""

# The opening port's tests (issue 838, decision 0238).
OPENING_BOUNDS = ('tests.test_adapters.Opening.test_a_drafts_text_is_held_to_githubs_bounds_in_bytes_of_utf_8',)
OPENING_TOKEN = ('tests.test_adapters.Opening.test_a_roles_token_opens_one_draft_from_its_branch_to_its_base_and_reads_it_alone',)
OPENING_ONCE = ('tests.test_adapters.Opening.test_a_draft_is_opened_once_and_claimed_only_when_read_back_by_its_number',)
OPENING_RECOVERED = ('tests.test_adapters.Opening.test_a_draft_its_app_already_opened_from_the_branch_is_recovered_and_none_is_opened',)
OPENING_BACK = ('tests.test_adapters.Opening.test_an_opening_not_read_back_whole_claims_nothing_and_says_why',)
OPENING_KIND = ('tests.test_adapters.Opening.test_a_listed_pull_request_that_says_not_whether_a_person_or_an_app_opened_it_posts_nothing',)
OPENING_NUMBER = ('tests.test_adapters.Opening.test_an_opening_not_read_back_whole_claims_nothing_and_says_why',
                  'tests.test_adapters.Opening.test_a_draft_its_app_already_opened_from_the_branch_is_recovered_and_none_is_opened')
CLOSING_TOKEN = ('tests.test_adapters.Opening.test_a_roles_token_closes_one_pull_request_by_its_number_and_reads_it_alone',)
CLOSING = ('tests.test_adapters.Opening.test_a_draft_left_sent_is_closed_only_when_its_own_and_claimed_only_when_read_back_closed',)
OPENING_TOLD = ('tests.test_adapters.Opening.test_an_opening_told_wrongly_sends_nothing',)
OPENING_PY = 'adapters/opening.py'

TARGETS = (OPENING_PY,)
MUTANTS = [
    # The opening port (issue 838, decision 0238): its text held to GitHub's bounds in bytes, one draft from the work
    # branch to the base through the Role's narrowed token, recovered, and claimed only as read back by its number.
    ("a title's bound is counted in characters", OPENING_PY, 'len(title.encode("utf-8")) > TITLE_MOST', 'len(title) > TITLE_MOST', OPENING_BOUNDS),
    ("a body's bound is counted in characters", OPENING_PY, 'len(body.encode("utf-8")) > BODY_MOST', 'len(body) > BODY_MOST', OPENING_BOUNDS),
    ("a title may be one byte over its bound", OPENING_PY, 'len(title.encode("utf-8")) > TITLE_MOST', 'len(title.encode("utf-8")) > TITLE_MOST + 1', OPENING_BOUNDS),
    ("a body may be one byte over its bound", OPENING_PY, 'len(body.encode("utf-8")) > BODY_MOST', 'len(body.encode("utf-8")) > BODY_MOST + 1', OPENING_BOUNDS),
    ("a lone surrogate is text", OPENING_PY, r'not any("\ud800" <= c <= "\udfff" for c in value)', 'True', OPENING_BOUNDS),
    ("text of another kind is text", OPENING_PY, 'return type(value) is str', 'return isinstance(value, str)', OPENING_BOUNDS),
    ("a draft may be opened ready", OPENING_PY, ' and sent["draft"] is True', '', OPENING_TOKEN),
    ("a draft may be opened from another branch", OPENING_PY, 'sent["head"] == branch and ', '', OPENING_TOKEN),
    ("a draft may be opened to another base", OPENING_PY, ' and sent["base"] == base', '', OPENING_TOKEN),
    ("a draft of other text than was held may be sent", OPENING_PY, ' and (sent["title"], sent["body"]) == text', '', OPENING_TOKEN),
    ("a list with a next page is read whole", OPENING_PY, ' or _more(answer) \\\n', ' \\\n', OPENING_BACK),
    ("a list entry that says nothing of its author is passed over", OPENING_PY, '            or not all(_readable(p) for p in listed):', '            or False:', OPENING_BACK),
    ("a list entry whose author is neither a person nor an App is read", OPENING_PY, ' and user.get("type") in ("User", "Bot") \\\n', ' \\\n', OPENING_KIND),
    ("a list entry a person opened is passed over", OPENING_PY, 'user.get("type") in ("User", "Bot")', 'user.get("type") in ("Bot",)', OPENING_KIND),
    ("a draft read back at another head is claimed", OPENING_PY, '            and back["head"].get("sha") == commit', '            and True', OPENING_RECOVERED + OPENING_BACK),
    ("a 403 after the draft was taken is a refusal", OPENING_PY, 'return _back("sent", posted[0]) if posted else', 'return', OPENING_BACK),
    ("a 201 with no body is a refused write", OPENING_PY, '            made = made if isinstance(made, dict) else {}', '            pass', OPENING_BACK),
    ("a draft may name more than its title, body, branches and draft", OPENING_PY, 'set(sent) == {"title", "body", "head", "base", "draft"}', 'set(sent) >= {"title", "body", "head", "base", "draft"}', OPENING_TOKEN),
    ("a draft past GitHub's bounds is permitted", OPENING_PY, 'if not _told(repo, branch, base) or refusal(title, body) is not None:\n        return {}, []', 'if not _told(repo, branch, base):\n        return {}, []', OPENING_TOKEN),
    ("a pull request's read may name more after its number", OPENING_PY, '+ NUMBER.pattern)', '+ NUMBER.pattern + ".*")', OPENING_TOKEN),
    ("a pull request's number may lead with 0", OPENING_PY, 'NUMBER = re.compile(r"[1-9][0-9]{0,18}")', 'NUMBER = re.compile(r"[0-9][0-9]{0,18}")', OPENING_TOKEN),
    ("a base of two dots is a branch", OPENING_PY, ' and ".." not in base', '', OPENING_TOKEN),
    ("a base ending in .lock is a branch", OPENING_PY, '"/", ".", ".lock"', '"/", "."', OPENING_TOKEN),
    ("a repo named .. opens a draft", OPENING_PY, ' and repo.split("/")[1] not in (".", "..")', '', OPENING_TOKEN),
    ("the pull requests from the branch are listed open alone", OPENING_PY, '&state=all&', '&state=open&', OPENING_ONCE),
    ("a pull request anyone opened is the App's", OPENING_PY, 'isinstance(user, dict) and user.get("login") == login', 'isinstance(user, dict)', OPENING_RECOVERED),
    ("a pull request from another branch is the App's", OPENING_PY, ' and head.get("ref") == branch \\', ' \\', OPENING_RECOVERED),
    ("a pull request from another repo's branch is the App's", OPENING_PY, '\n        and isinstance(head.get("repo"), dict) and head["repo"].get("full_name") == repo\n', '\n', OPENING_BACK),
    ("an opening already made is made again", OPENING_PY, 'state, made = ("already_applied", mine[0]) if mine else ("applied", None)', 'state, made = ("applied", None)', OPENING_RECOVERED),
    ("two openings from the branch are one", OPENING_PY, 'if len(mine) > 1:', 'if len(mine) > 2:', OPENING_BACK),
    ("a draft a person closed is recovered", OPENING_PY, 'if mine and mine[0].get("state") != "open":', 'if False:', OPENING_BACK),
    ("a draft read back closed is claimed", OPENING_PY, ' and back.get("state") == "open"\n', '\n', OPENING_BACK),
    ("a read-back of another number is the opening", OPENING_PY, ' and back["number"] == number', '', OPENING_BACK),
    ("a person's pull request of the App's login is the App's", OPENING_PY, ' and user.get("type") == "Bot"', '', OPENING_BACK),
    ("a transport's odd error escapes the opening", OPENING_PY, 'except (Unanswered, OSError, TypeError, ValueError, KeyError, AttributeError):', 'except (Unanswered, OSError):', OPENING_BACK),
    ("a list of 100 pull requests is read whole", OPENING_PY, 'len(listed) >= LISTED', 'len(listed) > LISTED', OPENING_BACK),
    ("an opening is claimed without its read-back", OPENING_PY, 'if not (_ours(back, repo, branch, login)', 'if False and (_ours(back, repo, branch, login)', OPENING_BACK),
    ("a read-back to another base is the opening", OPENING_PY, ' and base_read.get("ref") == base', '', OPENING_BACK),
    ("a new opening read back ready is claimed", OPENING_PY, '(state == "already_applied" or back.get("draft") is True)', 'True', OPENING_BACK),
    ("a 403 does not end the opening refused", OPENING_PY, 'in (401, 403)', 'in (401,)', OPENING_BACK),
    ("an opening told wrongly is sent", OPENING_PY, 'if not _told(repo, branch, base) or refusal(title, body) is not None or type(login) is not str or not login \\\n            or type(commit) is not str or SHA.fullmatch(commit) is None:', 'if False:', OPENING_TOLD),
    # The close (issue 838, decision 0238): a draft `write` left sent carries its number, and is closed only when the
    # App's own from the branch, through a token narrowed to its read and its one edit to closed, and read back.
    ("a draft left sent carries no number", OPENING_PY, 'return _back("sent", number if posted else None)', 'return _back("sent")', OPENING_NUMBER),
    ("a draft recovered, not posted, carries its number", OPENING_PY, 'return _back("sent", number if posted else None)', 'return _back("sent", number)', OPENING_RECOVERED),
    ("a draft refused its read-back carries no number", OPENING_PY, '            posted.append(_number(made.get("number")))', '            posted.append(None)', OPENING_NUMBER),
    ("a number of 0 is a pull request's", OPENING_PY, 'and 0 < value < 10 ** 19 else None', 'and value < 10 ** 19 else None', OPENING_NUMBER + CLOSING_TOKEN),
    ("a number of any size is a pull request's", OPENING_PY, 'and 0 < value < 10 ** 19 else None', 'and 0 < value else None', CLOSING_TOKEN),
    ("a close may edit more than the state", OPENING_PY, "return sent == {\"state\": \"closed\"}", "return isinstance(sent, dict) and sent.get(\"state\") == \"closed\"", CLOSING_TOKEN),
    ("a close may be told any branch", OPENING_PY, 'if not _from(repo, branch) or _number(number) is None:\n        return {}, []', 'if _number(number) is None:\n        return {}, []', CLOSING_TOKEN),
    ("a close told wrongly is sent", OPENING_PY, 'if not _from(repo, branch) or _number(number) is None or type(login) is not str or not login:', 'if False:', CLOSING_TOKEN),
    ("a pull request another opened is closed", OPENING_PY, 'if not (_ours(pull, repo, branch, login) and _number(pull.get("number")) == number', 'if not (_number(pull.get("number")) == number', CLOSING),
    ("a pull request of another number is closed", OPENING_PY, ' and _number(pull.get("number")) == number\n', '\n', CLOSING),
    ("a pull request numbered as no int is closed", OPENING_PY, '_number(pull.get("number")) == number', 'pull.get("number") == number', CLOSING),
    ("a pull request marked ready is closed", OPENING_PY, 'pull.get("draft") is True and ', '', CLOSING),
    ("a merged pull request is read as closed", OPENING_PY, ' and pull.get("merged") is False', '', CLOSING),
    ("a pull request neither open nor closed is closed", OPENING_PY, ' and pull.get("state") in ("open", "closed")', '', CLOSING),
    ("a closed pull request is closed again", OPENING_PY, 'if pull["state"] == "closed":', 'if False:', CLOSING),
    ("an edit GitHub did not take is claimed", OPENING_PY, 'if answer is None or answer.get("status") != 200:', 'if False:', CLOSING),
    ("an edit taken with no body is a refusal", OPENING_PY, 'if answer is None or answer.get("status") != 200:', 'if _body(answer, 200) is None:', CLOSING),
    ("a 403 after the edit was taken is a refusal", OPENING_PY, '"sent" if patched else "refused"', '"refused"', CLOSING),
    ("a close is claimed without its read-back", OPENING_PY, 'shut.get("state") == "closed"):', 'True):', CLOSING),
    ("a close read back on another is claimed", OPENING_PY, 'if not (_ours(shut, repo, branch, login) and _number(shut.get("number")) == number\n', 'if not (_number(shut.get("number")) == number\n', CLOSING),
    ("a close read back of another number is claimed", OPENING_PY, ' and _number(shut.get("number")) == number\n', '\n', CLOSING),
    ("a close read back numbered as no int is claimed", OPENING_PY, '_number(shut.get("number")) == number', 'shut.get("number") == number', CLOSING),
]
