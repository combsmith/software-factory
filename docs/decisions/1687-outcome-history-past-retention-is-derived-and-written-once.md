# 1687. Outcome history past retention is derived and written once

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
| Held out | Events are published in full; a held-out case is chosen so that showing it tells nothing, and only its content stays private. |
| Limits | A Run expired before its file is written is `unreadable`, so the job may not stop for four weeks. That GitHub refuses a second create is assumed until issue 1686's trial. |

Design section 8.7 holds the measures; `schemas/finding-outcome.schema.json` holds a line's form.

## Why

Run artifacts expire after 90 days, and the first of the Factory's go about 2027-02-09; an escaped-defect rate cannot be rebuilt after that. CR-3 said the whole view is rebuilt from GitHub, which no history past retention can be. Replacing 0002 was rejected: only its rebuild boundary needed a scope. Files written once, keyed by the item's own date, need no read back, which an appended file would.

## Boundaries

| Boundary | Check |
|---|---|
| Facts carry no score | `tests/test_tools.py::Examples.test_the_facts_hold_no_score`, `examples/invalid/facts.carries-a-score.json`, `schemas/facts.schema.json`; mutant: "the facts may carry a score" |
| A Finding's outcome holds codes and numbers alone: no path, no person | `tests/test_tools.py::Examples.test_an_outcome_line_holds_codes_alone`, `examples/invalid/finding-outcome.carries-a-path.json`, `examples/invalid/finding-outcome.names-an-actor.json`, `schemas/finding-outcome.schema.json`; mutant: "a Finding's outcome line may carry any field" |
| An escaped defect's event names no label and marks no held-out case | `tests/test_tools.py::Examples.test_an_outcome_line_holds_codes_alone`, `examples/invalid/finding-outcome.names-the-defect-label.json`, `examples/invalid/finding-outcome.marks-a-held-out-case.json`, `schemas/finding-outcome.schema.json`; mutant: "an escaped defect's event may carry any field" |
| An outcome is a code, never words | `tests/test_tools.py::Examples.test_an_outcome_line_holds_codes_alone`, `examples/invalid/finding-outcome.outcome-in-words.json`, `schemas/finding-outcome.schema.json`; mutant: "an outcome may be any words" |
| A dated file is already there only by a 422 whose message is, whole, the one trials P-87 and P-101 recorded | `tests/test_view.py::Create.test_a_second_create_is_already_there_by_the_message_the_trials_recorded`, `adapters/view.py`; mutant: "any 422 is already there" |
| A dated file is created only by a 201 whose content's path is the path asked | `tests/test_view.py::Create.test_a_201_counts_only_at_the_path_asked`, `adapters/view.py`; mutant: "a 201 at another path is created" |
| A create names no blob, so it cannot update a file | `tests/test_view.py::Create.test_a_create_names_its_branch_path_and_content_and_no_blob`, `adapters/view.py`; mutant: "a create names a blob" |
| Nothing is sent for a path outside the view's two dated folders | `tests/test_view.py::Create.test_nothing_is_sent_for_what_is_not_in_its_form`, `adapters/view.py`; mutant: "a file outside the two dated folders is asked" |
| A dated file is sent only as `controller/days.py` made it | `tests/test_publish.py::Publish.test_a_dated_file_is_sent_only_as_days_made_it`, `controller/publish.py`; mutant: "a dated file is sent as other text than days made" |
| A date the writer refuses is sent nothing, and costs no other date its file | `tests/test_publish.py::Publish.test_a_refused_date_is_sent_nothing_and_costs_no_other_date_its_file`, `controller/publish.py`; mutant: "a refused date costs the others their files" |
| After a refused token or no answer, the rest of the run's dates wait for a later run | `tests/test_publish.py::Publish.test_after_a_refused_token_or_no_answer_the_rest_wait_for_a_later_run`, `controller/publish.py`; mutant: "the rest are sent after a refused token or no answer" |
