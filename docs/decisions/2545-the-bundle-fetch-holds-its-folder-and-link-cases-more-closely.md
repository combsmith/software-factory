# 2545. The bundle fetch holds its folder and link cases more closely

Status: accepted. 2026-12-26, the Solution Architect's ruling on an advisory read of pull request 2533; issue 2537. Extends decision 2533.

## Decision

Three cases, three mutants and a fourth mutant changed now hold decision 2533's fetch, with no change to `harness/bundle.py`.

| What | Decided |
|---|---|
| A link inside the folder | A `bundle.patch` that is a symbolic link to another patch in the same result folder is not followed: `bundle_not_handed_over` |
| The fetch given no folder | `fetch_bundle` fetches nothing, even where it runs beside a result folder that holds a bundle |
| A second folder | The folder given is read for its own bytes, even where the result folder beside it holds a bundle |
| A mutant's name | "a bundle not found is read as empty" now passes empty bytes on, as its name says |

Limits:
- A read that fails after the folder check is charged to the Role. A base or result folder replaced by another real folder that holds a patch of the digest the bundle names is not detected. The bytes are still taken only by their digest, and only the apply job's own filesystem can make that swap.
- Each case holds one weaker fetch by its mutant, not every form a fetch could take.

## Why

An advisory read of pull request 2533 found fetches weaker than `fetched_from` that its tests still passed. One followed a link that stays inside the folder; one read a result folder from where it runs; one read the result folder once the folder given held a file. Record 2533 is not edited once merged, so this record states its folder-swap Limit and names the rows.

## Boundaries

| Boundary | Check |
|---|---|
| A link to a patch inside the result folder is not followed | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "a link to a patch inside the result folder is followed" |
| The fetch given no folder reads no result folder where it runs | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "the fetch with no folder reads the result folder where it runs" |
| A second folder's own bytes are read, never the result folder's | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "the bundle is read from the result folder once the folder given holds one" |
