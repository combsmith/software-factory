"""The mutants of `adapters/releases.py`: tools/mutants.py runs them."""

TARGETS = ("adapters/releases.py",)
PAGED = ("tests.test_release_step.Notes.test_the_subjects_are_read_whole_from_every_page_or_not_at_all",)
MADE = ("tests.test_release_step.Notes.test_a_release_counts_as_published_only_as_made_on_its_tag",)
MUTANTS = [
    # Issue 2658: a cut's subjects, read whole through the comparison of its tags, and its Release published on its tag.
    ('a history behind is read as ahead', 'adapters/releases.py', ' or body.get("behind_by") != 0', '', PAGED),
    ('a diverged history is read', 'adapters/releases.py', ' body.get("status") != "ahead"', ' False', PAGED),
    ('a count that changed between pages is read', 'adapters/releases.py',
     '        if total is not None and body["total_commits"] != total:\n            return None\n', '', PAGED),
    ('a message that is not text is read', 'adapters/releases.py', 'if not isinstance(message, str) or not', 'if not', PAGED),
    ('a commit given twice is read', 'adapters/releases.py', ' or item["sha"] in seen:', ':', PAGED),
    ('a commit with no sha is read', 'adapters/releases.py', ' or not isinstance(item.get("sha"), str) or', ' or', PAGED),
    ('a count of true is a count of one', 'adapters/releases.py', 'type(body.get("total_commits")) is not int',
     'not isinstance(body.get("total_commits"), int)', PAGED),
    ('a subject keeps a Windows line end', 'adapters/releases.py', '[0].rstrip("\\r")', '[0]', PAGED),
    ('only the first page is read', 'adapters/releases.py',
     '        if len(found) >= total or not body["commits"]:\n            break\n', '        break\n', PAGED),
    ('a history short of its count is read', 'adapters/releases.py',
     '    return found if total and len(found) == total else None\n', '    return found if total else None\n', PAGED),
    ('no history is notes of nothing', 'adapters/releases.py',
     '    return found if total and len(found) == total else None\n',
     '    return found if len(found) == total else None\n', PAGED),
    ('pages are read without end', 'adapters/releases.py', 'PAGES = 5 ', 'PAGES = 99 ', PAGED),
    ('a history past five pages is read to the fifth', 'adapters/releases.py',
     '        if total > MOST * PAGES:\n            return None      #', '        if False:\n            return None      #', PAGED),
    ('a history of five whole pages is refused', 'adapters/releases.py', 'if total > MOST * PAGES:', 'if total >= MOST * PAGES:', PAGED),
    ("a Release on another tag counts", 'adapters/releases.py', ' or found.get("tag_name") != tag', '', MADE),
    ("a draft counts as published", 'adapters/releases.py', ' or found.get("draft") is not False', '', MADE),
    ("a pre-release counts as published", 'adapters/releases.py', ' \\\n            or found.get("prerelease") is not False', '', MADE),
    ("an id of true is an id", 'adapters/releases.py', 'type(ident) is not int', 'not isinstance(ident, int)', MADE),
    ("a refused Release counts", 'adapters/releases.py', 'answer["status"] == 201 and ', '', MADE),
    ("a Release names the default branch", 'adapters/releases.py', '"target_commitish": commit, ', '', MADE),
]
