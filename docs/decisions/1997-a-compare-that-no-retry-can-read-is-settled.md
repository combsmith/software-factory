# 1997. A compare that no retry can read is settled

Status: accepted. 2026-12-15, the Solution Architect; issue 1676. Extends decision 1994, which stands as it is.

## Decision

| What | Decided |
|---|---|
| Settled | A compare of 300 files or more; any diff answered 406, as GitHub answers one too large; a diff naming a path the reader does not parse, such as one with a space or that git quotes. |
| Still transient | A compare whose shape is wrong or at odds with itself, and a hunk past its counts; a rename the compare does not say; a compare diverged or behind by nothing, or of a head against itself. |

`adapters/closed.py` `pushed` holds the exact form. Limits: a compare of exactly 300 files is settled though its diff might be read whole.

## Why

Under decision 1994 these faults were transient, so they skipped the date. But each lasts for two fixed heads, and an author can cause it with one push: a file named with a space, or 301 files changed. That one item then held back the date for every item until the records expired. The security read of pull request 1997 found it. Retrying was rejected, since no retry would ever read the compare.

## Boundaries

| Boundary | Check |
|---|---|
| A compare of 300 files or more maps nothing | `tests/test_adapters.py::PushedLines.test_a_compare_whose_later_head_never_descends_or_that_renames_maps_nothing`, `adapters/closed.py`; mutant: "a compare of as many files as GitHub lists is read" |
| A diff too large to serve maps nothing | `tests/test_adapters.py::PushedLines.test_a_compare_whose_later_head_never_descends_or_that_renames_maps_nothing`, `adapters/closed.py`; mutant: "a diff too large to serve skips the date" |
| A diff naming a path with a space, or one git quotes, maps nothing | `tests/test_adapters.py::PushedLines.test_a_compare_whose_later_head_never_descends_or_that_renames_maps_nothing`, `adapters/closed.py`; mutant: "a diff whose path git quotes skips the date" |
