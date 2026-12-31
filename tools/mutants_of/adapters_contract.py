"""The mutants of `adapters/contract.py`: tools/mutants.py runs them."""

NEWEST = ("tests.test_adapters.ApprovedContract.test_the_contract_is_read_at_the_newest_approval_a_person_gave_that_stands",)
DIGEST = ("tests.test_adapters.ApprovedContract.test_a_digest_covers_the_contract_and_every_path_it_protects",)
SHORT = ("tests.test_adapters.ApprovedContract.test_a_contract_that_cannot_be_read_whole_is_not_whole",)
MANY = ("tests.test_adapters.ApprovedContract.test_a_protected_path_that_names_more_than_one_file_is_not_whole",)
BINDS = ("tests.test_adapters.Results.test_a_ref_outside_the_protected_files_undefined_or_at_module_level_is_not_whole",)
UNBOUND = ("tests.test_adapters.Results.test_no_result_is_read_where_the_head_differs_from_the_approved_contract_or_none_is_approved",)

TARGETS = ("adapters/contract.py",)
# Issue 2570, decision 0025: the contract a person approved, its digest over what it protects, and its criteria.
MUTANTS = [
    ("the approved contract is read at the oldest approving review", 'adapters/contract.py',
     'key=lambda rv: rv["submitted_at"] or "")', 'key=lambda rv: rv["submitted_at"] or "", reverse=True)', NEWEST),
    ("a machine user's approval approves the contract", 'adapters/contract.py',
     '        if gate.is_person(review["by"]) and (', '        if (', NEWEST),
    ("a person's dismissal leaves the contract's approval standing", 'adapters/contract.py',
     ' and not gate.is_person(review["dismissed_by"])', '', NEWEST),
    ("with no approval the contract at the head is read", 'adapters/contract.py',
     ' if review is not None else ABSENT', ' if review is not None else _entry(transport, repo, at, head)',
     ("tests.test_adapters.ApprovedContract.test_with_no_approval_or_no_contract_at_it_the_approved_contract_is_null",)),
    ("a protected file's change leaves the digest", 'adapters/contract.py',
     '        pairs.append([path, None if found == ABSENT else found[0]])\n', '        pairs.append([path, None])\n',
     DIGEST),
    ("the head's digest is read at the approved commit", 'adapters/contract.py',
     'at_head = _digest(transport, repo, paths, head, False, entries)', 'at_head = _digest(transport, repo, paths, review["commit"], False, entries)',
     DIGEST),
    ("a contract deleted at the head leaves a digest", 'adapters/contract.py',
     '        if found == ABSENT and path == paths[0]:\n            return None\n', '', DIGEST),
    ("a criterion of a kind no Lens reports is left out", 'adapters/contract.py',
     'for c in held["criteria"]]}', 'for c in held["criteria"] if c["check"]["kind"] in ("test", "human")]}',
     ("tests.test_adapters.ApprovedContract.test_the_criteria_are_the_approved_contracts_by_id_and_kind",)),
    ("a contract of another item is read", 'adapters/contract.py',
     ' \\\n            or held["item"] != {"repo": repo, "type": "issue", "number": issue}:', ':', SHORT),
    ("a contract out of its schema is read", 'adapters/contract.py',
     ' or validate(held, SCHEMA, schemas={"hooks": HOOKS})', '', SHORT),
    ("a criterion's id twice is read", 'adapters/contract.py',
     '    if len(set(ids)) != len(ids):\n        raise _Short()\n', '', SHORT),
    ("a protected path absent at the approved commit is read", 'adapters/contract.py',
     '        if found == ABSENT and approved:\n            raise _Short()\n', '', SHORT),
    ("a protected path of another case is read as its file", 'adapters/contract.py',
     '\\\n            or body.get("path") != path ', '', SHORT),
    ("a glob protected path is read as one file", 'adapters/contract.py', '"*" in path or ', '', MANY),
    ("a folder protected path is read as one file", 'adapters/contract.py', ' or path.endswith("/")', '', MANY),
    ("more paths than the bound are read for a digest", 'adapters/contract.py', ' or len(paths) > MOST', '', MANY),
    # Issue 2570: results are bound only at the approved head, from the files read there and check runs read whole.
    ("a result is read where the head's digest differs from the approved one", 'adapters/contract.py',
     ' and at_head == approved:', ':', UNBOUND),
    ("a contract with no test criterion reads its check runs", 'adapters/contract.py', ' and tested and ', ' and ', UNBOUND),
    ("check runs not read whole give results", 'adapters/contract.py', 'if not (whole and ran[1] is True):',
     'if not whole:', UNBOUND),
    ("a ref that does not bind leaves the contract whole", 'adapters/contract.py',
     'if not (whole and ran[1] is True):', 'if not (ran[1] is True):', BINDS),
    ("the head's files are not kept for the results", 'adapters/contract.py',
     '        if entries is not None:\n            entries[path] = found\n', '',
     UNBOUND),
    # Issue 2571: a whole read keeps the contract a person approved, at its commit, for an implementing Run's push.
    ("a contract is kept from a read not whole", 'adapters/contract.py',
     '    paths, entries = _paths(held, at), {}\n',
     '    paths, entries = _paths(held, at), {}\n    if contracts is not None:\n        contracts["approved"] = (held, at)\n',
     ("tests.test_adapters.ApprovedContract.test_a_whole_read_keeps_the_contract_a_person_approved_at_its_commit",)),
    ("a whole read keeps no contract", 'adapters/contract.py', '        contracts["approved"] = (held, at)\n    return',
     '        pass\n    return', ("tests.test_adapters.ApprovedContract.test_a_whole_read_keeps_the_contract_a_person_approved_at_its_commit",)),
    ("the port keeps into nothing", 'adapters/contract.py', '_read(transport, repo, issue, reviews, head, ran, contracts)',
     '_read(transport, repo, issue, reviews, head, ran)', ("tests.test_adapters.ApprovedContract.test_a_whole_read_keeps_the_contract_a_person_approved_at_its_commit",)),
]
