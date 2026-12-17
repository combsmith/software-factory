# 2111. An unread Lens Run leaves unknown whether another Lens raised it

Status: accepted. 2026-12-17, the Solution Architect; issue 2063. Extends decision 1687, which stands as it is.

## Decision

| What | Decided |
|---|---|
| Unknown | A Finding's `raised_elsewhere` is null where any Run of a configured Lens on the item was not read. |
| Any Lens | An unread Run of the Finding's own Lens counts too, as does the owner's. |
| A match stands | A Finding another Lens raised at overlapping lines stays true, whatever Run is unread. |
| Told by | `found` says whether every Lens Run was read, and `at_close` is given it beside the owner's Runs. |

Design section 8.7, row "Raised by no other Lens", holds the rule; `controller/outcomes.py` holds the form. Limits: a true match read from a stale last report stays true. Only the Runs of the Lenses `closed.item` was given are told, so its caller gives `at_close` the same Lenses.

## Why

Before, only an unread Run of the owner made the field null. An unread Run of another Lens may hold the same Finding (decision 0185), so false was a guess. An unread Run of the Finding's own Lens may hold its last report, whose lines are the ones compared. Narrowing the null to other Lenses was rejected: it would keep that guess.

## Boundaries

| Boundary | Check |
|---|---|
| Any unread Lens Run leaves raised_elsewhere unknown, a match still true | `tests/test_controller.py::OutcomesAtClose.test_raised_elsewhere_is_unknown_where_any_lens_run_is_unread`, `controller/outcomes.py`; mutant: "an unread Run of another Lens leaves raised_elsewhere false" |
| `found` tells an unread Run of any Lens, its Finding's own included | `tests/test_controller.py::OutcomesFound.test_an_unread_run_of_any_lens_leaves_raised_elsewhere_unknown`, `controller/outcomes.py`; mutant: "found says every Run was read" |
