# 2240. A thread a person opened gives one unscored line

Status: accepted. 2026-12-19, the Solution Architect; issue 2062. Extends decisions 2208 and 2189, and cites 1994, 2013 and 0005.

## Decision

| What | Decided |
|---|---|
| The line | Each thread a person opened (decision 2208) that no read Run records gives one Finding of the Lens, kind and category `human`, its id `finding_id("human", surface)`. |
| Its fields | Severity, criterion, Run, location, `raised_elsewhere` and the later code are null; its outcome is `not_scored` (decision 1994). |
| Its content | The content its opening commit was read for (decision 2189), the head's thread taking `final`. |
| A none content | The line is `unreadable`, its `content_id` null; a null content under any other outcome, or on a Lens's Finding, is refused. |
| No line | A thread a read Run records is that Run's line alone; a thread a Lens opened that no Run recorded, or one of no opener, gives none. |
| No credit | A person's line never makes another Finding's `raised_elsewhere` true. |

`controller/outcomes.py` `found` holds the form. This closes decision 2208's limit waiting on issue 2062 and decides what decision 2189's none writes. Limits: no place read gives no person's line; past decision 2189's bound, every person's line is unreadable. With a Run unread, a Lens's thread whose opening comment was deleted may read as a person's (P-108); it is counted, never credited. No line holds a login, as no place does (decision 0005). A third party's Finding is still waiting on issue 2062.

## Why

A person's thread is the work a Lens missed or a person added; counting it, unscored, shows that work without judging one person (design 8.7, decision 1994). Its opening content places it against the item's content as a Lens's Finding is placed (decision 2013).

## Boundaries

| Boundary | Check |
|---|---|
| A person's thread no Run records gives one not_scored line on its opening content | `tests/test_controller.py::OutcomesFound.test_a_thread_a_person_opened_that_no_run_records_gives_one_unscored_line_on_its_opening_content`, `controller/outcomes.py`; mutant: "a person's line is not on its opening content" |
| A Run's own thread gives no second line | `tests/test_controller.py::OutcomesFound.test_a_thread_a_person_opened_that_no_run_records_gives_one_unscored_line_on_its_opening_content`, `controller/outcomes.py`; mutant: "a Run's own thread gives a person's line too" |
| A Lens's thread no Run records gives none | `tests/test_controller.py::OutcomesFound.test_a_thread_a_person_opened_that_no_run_records_gives_one_unscored_line_on_its_opening_content`, `controller/outcomes.py`; mutant: "a Lens's thread no Run records gives a person's line" |
| A thread of no opener gives none | `tests/test_controller.py::OutcomesFound.test_a_thread_a_person_opened_that_no_run_records_gives_one_unscored_line_on_its_opening_content`, `controller/outcomes.py`; mutant: "a thread of no opener gives a person's line" |
| No place read gives no person's line | `tests/test_controller.py::OutcomesFound.test_a_thread_a_person_opened_that_no_run_records_gives_one_unscored_line_on_its_opening_content`, `controller/outcomes.py`; mutant: "no place read gives a person's line or fails" |
| A none content is unreadable, its content null | `tests/test_controller.py::OutcomesFound.test_a_thread_a_person_opened_that_no_run_records_gives_one_unscored_line_on_its_opening_content`, `controller/outcomes.py`; mutant: "a person's line of no content is not scored" |
| A null content under any other outcome is refused | `tests/test_controller.py::OutcomesFound.test_a_finding_of_no_content_is_refused_any_outcome_but_unreadable`, `controller/outcomes.py`; mutant: "a Finding of no content may be given an outcome" |
| A person's line makes no raised_elsewhere true | `tests/test_controller.py::OutcomesAtClose.test_raised_elsewhere_is_another_lens_at_overlapping_lines_on_one_content`, `controller/outcomes.py`; mutant: "a person is another Lens" |
| A Lens's Finding of null content is refused | `tests/test_controller.py::OutcomesFound.test_a_finding_of_no_content_is_refused_any_outcome_but_unreadable`, `controller/outcomes.py`; mutant: "a Lens's Finding may be given no content" |
| No content read gives every person's line no content | `tests/test_controller.py::OutcomesFound.test_a_thread_a_person_opened_that_no_run_records_gives_one_unscored_line_on_its_opening_content`, `controller/outcomes.py`; mutant: "no content read fails a person's line" |
