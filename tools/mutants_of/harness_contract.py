"""The mutants of `harness/contract.py`: tools/mutants.py runs them."""

# qa-lead's pushed contract, decoded from its bytes (issues 2439, 2448); moved from `harness/push.py` (issue 2542).
QA_LEAD = ('tests.test_harness.Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list',)
CONTRACT_PY = 'harness/contract.py'
LEAF = ('tests.test_harness.Push.test_the_contracts_decode_imports_no_module_of_the_harness_or_the_adapters',)

TARGETS = (CONTRACT_PY,)
MUTANTS = [
    ("a pushed contract holding no JSON value is read", CONTRACT_PY,
     ' parse_constant=_constant,', '', QA_LEAD),
    ("a pushed contract holding no finite number is read", CONTRACT_PY,
     ' parse_float=_finite,', '', QA_LEAD),
    ("a pushed contract giving a key twice is read", CONTRACT_PY,
     ', object_pairs_hook=_pairs)', ')', QA_LEAD),
    ("a pushed contract holding a byte of no text is read", CONTRACT_PY,
     'written[1].decode("utf-8"),', 'written[1].decode("utf-8", "ignore"),', QA_LEAD),
    ("a push that writes no contract reads one", CONTRACT_PY,
     '    if written is None or len(written[1]) > CONTRACT_BYTES:', '    if len(written[1]) > CONTRACT_BYTES:', QA_LEAD),
    ("a pushed contract past its bytes is read", CONTRACT_PY,
     ' or len(written[1]) > CONTRACT_BYTES:', ':', QA_LEAD),
    ("a pushed contract at its bytes is unread", CONTRACT_PY,
     'len(written[1]) > CONTRACT_BYTES', 'len(written[1]) >= CONTRACT_BYTES', QA_LEAD),
    ("a pushed contract's number of too many digits is read", CONTRACT_PY,
     'parse_int=_whole, ', '', QA_LEAD),
    ("a pushed contract's number one digit short is unread", CONTRACT_PY,
     'len(digits.lstrip("-")) >= DIGITS', 'len(digits.lstrip("-")) >= DIGITS - 1', QA_LEAD),
    ("a pushed contract's digits are counted with its sign", CONTRACT_PY,
     'len(digits.lstrip("-")) >= DIGITS', 'len(digits) >= DIGITS', QA_LEAD),
    ("a pushed contract too deep to read raises", CONTRACT_PY,
     '    except (ValueError, RecursionError):\n        return None\n',
     '    except ValueError:\n        return None\n', QA_LEAD),
    ("the contract's decode imports apply, which imports the push", CONTRACT_PY,
     'from guards import contracted\n', 'from guards import contracted\nfrom harness import apply\n', LEAF),
    # Drifts the tests once let pass (issue 2546).
    ("the contract's decode loads apply by no import statement", CONTRACT_PY,
     'from guards import contracted\n', 'from guards import contracted\n\n__import__("harness.apply")\n', LEAF),
    ("the contract's decode loads apply when it decodes", CONTRACT_PY,
     '    written = changes["written"]', '    from harness import apply\n    written = changes["written"]', LEAF),
    ("a pushed contract past its bytes is decoded, then refused", CONTRACT_PY,
     '    if written is None or len(written[1]) > CONTRACT_BYTES:\n        return None\n',
     '    if written is None:\n        return None\n    if len(written[1]) > CONTRACT_BYTES:\n'
     '        return json.loads(written[1]) and None\n', QA_LEAD),
    ("a pushed contract's bytes are bounded a byte past 1 MiB", CONTRACT_PY,
     'CONTRACT_BYTES = 1024 * 1024\n', 'CONTRACT_BYTES = 1024 * 1024 + 1\n', QA_LEAD),
    ("a pushed contract's number of 64 digits is read", CONTRACT_PY,
     'DIGITS = 64\n', 'DIGITS = 65\n', QA_LEAD),
]
