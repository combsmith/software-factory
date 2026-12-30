"""The mutants of `adapters/ready.py`: tools/mutants.py runs them."""

NARROWED = ("tests.test_ready.Port.test_the_authors_token_reads_the_draft_and_marks_only_the_node_it_read",)
READ = ("tests.test_ready.Port.test_the_draft_is_read_whole_from_this_repo_or_is_the_environments",)
BACK = ("tests.test_ready.Port.test_a_mark_ready_is_applied_only_as_github_reads_it_back_at_the_head",)

TARGETS = ("adapters/ready.py",)
MUTANTS = [
    # Decision 2646: the token writes only the node its own read of the draft answered with.
    ("a mark ready is sent before the draft is read", "adapters/ready.py",
     ' and self._node is not None:', ":", NARROWED),
    ("another pull request's node is taken from its read", "adapters/ready.py",
     '            if read.get("number") == self._item["number"] and', "            if", NARROWED),
    ("a node of no pull request's shape is taken from its read", "adapters/ready.py",
     '                    and NODE.fullmatch(read["node_id"]) is not None:', "                    :", NARROWED),
    ("any node is sent to GitHub's GraphQL", "adapters/ready.py",
     '"query": READY, "variables": {"id": self._node}} and', '"query": READY, "variables": body.get("variables")} and',
     NARROWED),
    ("a draft read back is always a draft", "adapters/ready.py",
     '"draft": body["draft"], "fault": None', '"draft": True, "fault": None', READ),
    ("any document is sent to GitHub's GraphQL", "adapters/ready.py",
     '                "query": READY, "variables": {"id": self._node}}', '                "query": body.get("query"), "variables": {"id": self._node}}',
     NARROWED),
    # The draft read whole, from this repo.
    ("a fork's draft is read as this repo's", "adapters/ready.py",
     ' or home.get("full_name") != item["repo"] \\', " \\", READ),
    ("a draft flag in no shape is read", "adapters/ready.py",
     '            or type(body.get("draft")) is not bool:', "            or False:", READ),
    ("a head on no work branch is read", "adapters/ready.py",
     '            or BRANCH.fullmatch(head["ref"]) is None', '            or not head["ref"]', READ),
    ("a merged draft is read as open", "adapters/ready.py",
     '"open": body["state"] == "open" and not body["merged"]', '"open": body["state"] == "open"', READ),
    # Applied only as GitHub reads it back.
    ("a mark ready still a draft is applied", "adapters/ready.py",
     ' and back.get("isDraft") is False \\', " \\", BACK),
    ("a mark ready at another head is applied", "adapters/ready.py",
     '        if back["headRefOid"] == head:', "        if True:", BACK),
    ("a mark ready at another head is the environment's", "adapters/ready.py",
     '        return {"state": "failed", "key": None, "fault": "superseded", "reason": "head_moved"}',
     '        return {"state": "failed", "key": None, "fault": "environment", "reason": "not_read_back"}', BACK),
    ("a head in no shape is read back as moved", "adapters/ready.py",
     ' and SHA.fullmatch(back["headRefOid"]) is not None:', ":", BACK),
    ("an answer with no body is the item's refusal", "adapters/ready.py",
     '    if body is None:\n        return {"state": "failed", "key": None, "fault": "environment"',
     '    if body is None:\n        return {"state": "failed", "key": None, "fault": "item"', BACK),
    ("a rate limit is read as no answer read back", "adapters/ready.py",
     " or status == 429 or", " or", BACK),
    ("a rate limit's code is the item's refusal", "adapters/ready.py",
     "    if LIMITED in codes:", "    if False:", BACK),
    ("a refused token's code is the item's refusal", "adapters/ready.py",
     '    if "FORBIDDEN" in codes:', "    if False:", BACK),
    ("a refused token is no refusal", "adapters/ready.py",
     "    if status in REFUSED:", "    if False:", BACK),
    ("an answer with errors is GitHub unavailable", "adapters/ready.py",
     '        return {"state": "failed", "key": None, "fault": "item", "reason": "ready_refused"}',
     '        return {"state": "failed", "key": None, "fault": "environment", "reason": "github_unavailable"}', BACK),
]
