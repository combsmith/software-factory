# 2543. A pushed contract's decode lives in a leaf module, apart from the push

Status: accepted. 2026-12-25, the Solution Architect; issue 2542, pull request 2543. Extends decision 2442.

## Decision

`harness/contract.py` holds `_contract`, its parse hooks, `CONTRACT_BYTES` and `DIGITS`, moved unchanged from `harness/push.py`. It imports only `json` and `guards/`, no module of `harness/` or `adapters/`. `harness/push.py` and `harness/apply.py` call its `_contract`. Decision 2442's rows on the decode now name `harness/contract.py`.

Limits: this moves code and changes no behaviour. The decode cannot sit in `guards/`, which `tools/check_purity.py` lets import only itself, and the decode imports `json`. `tests/test_harness.py::Push.test_nothing_but_apply_calls_the_push` still holds direct imports alone; decision 0219's rule is on calling the push, and `tools/check_writes.py` holds the write.

## Why

The scorer of an opening's contract needs the same decode as the push. Importing it from `harness/push.py` breaks the rule that only `harness/apply.py` imports the push. `harness/bundle.py` was rejected: it imports `apply`, which imports the push. A copy of the decode in the scorer was rejected: two readings of one contract could differ. A transitive import rule was rejected: it would go past decision 0219.

## Boundaries

| Boundary | Check |
|---|---|
| The decode imports no module of the Harness or the adapters | `tests/test_harness.py::Push.test_the_contracts_decode_imports_no_module_of_the_harness_or_the_adapters`, `harness/contract.py`; mutant: "the contract's decode imports apply, which imports the push" |
| The decode keeps its bounds where it moved | `tests/test_harness.py::Push.test_qa_leads_push_is_held_to_its_contract_and_its_tests_beside_the_base_list`, `harness/contract.py`; mutant: "a pushed contract past its bytes is read" |
| Its call before the mint reads the pushed contract | `tests/test_apply.py::Job.test_qa_leads_bundle_of_more_than_its_contracts_new_files_is_refused_before_any_mint`, `harness/apply.py`; mutant: "qa-lead's bundle's own contract is read as none before the mint" |
