# 0000. A binary diff at odds with its counts is read twice before it settles

Status: accepted. 2026-12-17, the Solution Architect; issue 2097. Extends decision 2013, which stands as it is.

## Decision

| What | Decided |
|---|---|
| The order | A diff's counts are checked before its binary files. |
| Settled none | An uncut binary diff at odds with its counts, read twice alike. |
| Still transient | The same diff, its second read whole or other. |

`adapters/closed.py` `_final` holds the exact form. Limits: a second read that is whole cannot be alike with an at-odds first, so it skips the date; the next run's first read, whole and uncut, then settles none by decision 2013's binary rule. Such a pull request costs one diff read more, within 2013's bound of four.

## Why

Decision 2013 settles a binary file no files row names, and keeps a diff at odds once, then other, transient. A diff that was both settled on one read, because `_final` checked the binary file first: the date lost its final for good on a flaky first serve. That order was an accident of the code, not a ruling, so the counts rule now runs first.

## Boundaries

| Boundary | Check |
|---|---|
| A binary file no row names, at odds with its counts, is read twice | `tests/test_adapters.py::EndedOn.test_a_binary_file_no_row_names_at_odds_with_its_counts_is_read_twice`, `adapters/closed.py`; mutant: "a binary diff at odds with its counts is settled on one read" |
