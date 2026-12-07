# 0000. Outcome history past retention is derived and written once

Status: accepted. 2026-12-07, the Solution Architect, on the Maintainer's rulings of 2026-12-06 and 2026-12-07; issue 1674. Extends decision 0002, which stands as it is.

## Decision

| What | Decided |
|---|---|
| Rebuild | 0002's view rebuilt from GitHub is the view of open items, inside the 90 days GitHub keeps run records. |
| Outcome history | What became of each Finding, past retention, is derived history: it cannot be rebuilt, and no decision reads it. |
| Write once | Two dated files a day in the control room, each created once without naming a blob and never updated; the later one 61 days after. |
| Whole reads | A date is written only when every read for it was whole; otherwise it is tried again later. |
| Read nothing back | The writer reads nothing from the control room, so 0002's "writes and never reads" holds whole. |
| Scores | No score is a Kernel input; a score changes the required Lenses or a rubric only by a pull request. |
| Held out | An escaped defect made a held-out case goes to the private set; no outcome field marks one. |
| Limits | A Run expired before its file is written is `unreadable`, so the job may not stop for four weeks. That GitHub refuses a second create is assumed until issue 1686's trial. |

Design section 8.7 holds the measures; `schemas/finding-outcome.schema.json` holds a line's form.

## Why

Run artifacts expire after 90 days, and the first of the Factory's go about 2027-02-09; an escaped-defect rate cannot be rebuilt after that. CR-3 said the whole view is rebuilt from GitHub, which no history past retention can be. Replacing 0002 was rejected: only its rebuild boundary needed a scope. Files written once, keyed by the item's own date, need no read back, which an appended file would.

## Boundaries

| Boundary | Check |
|---|---|
| No decision reads an outcome or a score: facts have no field for one | `tests/test_tools.py::Examples.test_the_facts_hold_no_score`, `examples/invalid/facts.carries-a-score.json`, `schemas/facts.schema.json`; mutant: "the facts may carry a score" |
| A Finding's outcome holds codes and numbers alone: no path, no person | `tests/test_tools.py::Examples.test_an_outcome_line_holds_codes_alone`, `examples/invalid/finding-outcome.carries-a-path.json`, `examples/invalid/finding-outcome.names-an-actor.json`, `schemas/finding-outcome.schema.json`; mutant: "a Finding's outcome line may carry any field" |
| An escaped defect's event names no label and marks no held-out case | `tests/test_tools.py::Examples.test_an_outcome_line_holds_codes_alone`, `examples/invalid/finding-outcome.names-the-defect-label.json`, `examples/invalid/finding-outcome.marks-a-held-out-case.json`, `schemas/finding-outcome.schema.json`; mutant: "an escaped defect's event may carry any field" |
| An outcome is a code, never words | `tests/test_tools.py::Examples.test_an_outcome_line_holds_codes_alone`, `examples/invalid/finding-outcome.outcome-in-words.json`, `schemas/finding-outcome.schema.json`; mutant: "an outcome may be any words" |
