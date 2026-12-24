# 0000. Five more files join the hubs

Status: accepted. 2026-12-24, the Solution Architect, under the Maintainer's pre-approval of 2026-11-08; issue 2277, its part B. Amends decision 2341's row `The hubs` under its row `Joining`.

## Decision

| What | Decided | Because |
|---|---|---|
| The hubs | 2353's eight, and `adapters/advice.py`, `adapters/azure.py`, `guards/contracted.py`, `harness/bundle.py` and `tools/check_examples.py` | Each ended in a 600 s ERROR on the full reach, on CI's week and at the desk, which 2341's `Joining` row admits |
| Its named set | 2341's; no mutant is added | No kill is lost |
| The shares | At the desk, on 2354, 2371, 2377, 2450 and 2452: kills 58, then 58; ERRORs 7, then 0; UNCHECKED 2, then 9. Each pull request's run took 43 to 256 s | The "before" of 2354 and 2371 is CI's; the desk ran the reach in parts for them and gave the same |
| The hunk at `adapters/azure.py` 481 | On a7c5f4a9c, its revert failed only the mutant-texts check in the whole reach, so CI's ERROR hid a survivor, not a kill | That check fails on any revert of text a mutant quotes, and `make checks` runs it anyway |
| Not here | `tools/untested_verdict.py`: at the desk its reach ends in no ERROR (440 to 501 s), and as a hub it loses 8 kills on 2424, 2432 and 2451. `tools/check_writes.py`'s named set, 20 tests, takes 333 s alone; 2456's whole run took 611 s, and its hunk ended narrowed | 2353's bar is that no kill is lost; CI's ERRORs there stand under 2341's `Limits` |
| Limits | 2341's and 2353's. A hub's hunk under a mutant's text is no longer killed by the mutant-texts check; it is narrowed unless a test of its behaviour is named. The reach cut into parts of 100 methods gave CI's old result, and dealt in turn gave fewer kills | The desk is not CI; one part of `tests.test_tools` ran 641 s alone |

## Why

On CI's first week of 2341, 29 hunks on 9 of 51 pull requests ended in a 600 s ERROR, so they said nothing. Parts of the reach were tried first, as 2341's `Limits` asked, and did not help: the reach of one hunk took over 1,000 s.

## Boundaries

| Boundary | Check |
|---|---|
| Each hub is a file | `tests/test_untested.py::test_each_hub_is_a_file`, `tools/untested.py`; mutant: "a hub that is no file is listed" |
