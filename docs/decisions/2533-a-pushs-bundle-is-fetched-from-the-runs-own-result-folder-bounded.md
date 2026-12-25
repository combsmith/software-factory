# 2533. A push's bundle is fetched from the Run's own result folder, bounded

Status: accepted. 2026-12-25, the Solution Architect's split of issue 838's issue Run, part one; issue 838, pull request 2533. Extends decisions 0188 and 0219.

## Decision

`harness/bundle.py`'s `fetched_from(base, folder)` builds the fetch that issue 838's box "The hand-over" asks for. It reads the bundle `run` handed over from the folder `apply` downloaded the Run's own result artifact into.

| What | Decided |
|---|---|
| Where | The file `bundle.patch` in that folder, read only for the artifact `result`, the one `run` hands the bundle over in |
| How much | At most `LARGEST` and one byte, never raising on more, so an over-long bundle stays the Role's `bundle_too_large`, never `bundle_digest_differs` or `bundle_unfetched` (issue 2448) |
| How | Through no link, folder or other file: `harness/steps.py`'s `bounded`, the read that takes the Result's own file |
| Whose fault | Another artifact, or no regular file where the bundle should be, is `bundle_not_handed_over`, the Role's: no item can pause the Factory through what its Run hands over |
| No result folder | No folder to read, none, not a folder or a link in its place, is the download's: the Factory's `bundle_unfetched` |
| No folder | `fetch_bundle`, the fetch given no folder, still fetches nothing, the Factory's `bundle_unfetched` |

Limits:
- No step passes `fetched_from` yet. `harness/apply_step.py` wires it, with an issue's apply, in a later part of issue 838. Until then decision 2408's lock of `fetch_bundle` raising still holds.
- A read of the file itself that fails, in a folder that is there, is the Role's: the steps' bounded read does not tell it from no file.
- A folder removed or replaced between the check and the read is charged to the Role; only the apply job's own filesystem can change it then (security read, 552da599e).
- The digest stays the caller's to hold: `held` and `apply` take the bytes only by it, as decision 0188 says.

## Why

Decision 0188 left the fetch empty until issue 314 chose the run job's shape. Decision 0219 chose shape C, in which `run` writes the patch beside the Result in one artifact. So the bundle is in that artifact's folder, and nowhere else.

## Boundaries

| Boundary | Check |
|---|---|
| It is read at most to the bound and one byte | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "the bundle is read at the bound alone" |
| Past the bound and one byte nothing more is read | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "the bundle is read whole, past the bound" |
| Only the artifact `run` hands the bundle over in is read | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "an artifact not the result's is read as the bundle" |
| No file where the bundle should be is the Role's, never empty bytes | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "a bundle not found is read as empty" |
| No file where the bundle should be is never the Factory's | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "a bundle not found is the Factory's" |
| A link in the bundle's place is not followed | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "a bundle is read through a link" |
| No result folder to read is the Factory's, never the Role's | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "no result folder is the Role's" |
| A link in the result folder's place is not followed | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "a link for the result folder is followed" |
| It is read whole at the bound | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "the bundle is read short of the bound" |
| Only the folder given is read | `tests/test_apply.py::Bundle.test_the_bundle_is_fetched_from_the_runs_own_result_folder_and_bounded`, `harness/bundle.py`; mutant: "the bundle is read from the result folder, whatever folder is given" |
| The fetch given no folder fetches nothing, the Factory's | `tests/test_apply.py::Bundle.test_a_bundle_is_taken_only_by_its_digest_and_read_from_itself`, `harness/bundle.py`; mutant: "the fetch with no folder fetches" |
