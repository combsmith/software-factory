# 2230. The outcome job hands its read on and tells each date not written

Status: accepted. 2026-12-19, the Solution Architect; issue 2004. Extends decisions 1687, 2033 and 2171, which stand as they are; narrows 2171's limit on the job's entry to what still waits on issue 1686.

## Decision

| What | Decided |
|---|---|
| The handoff | `derived` of `controller/outcome_job.py` hands what `controller/outcome_reads.py` read on as one `outcome-handoff/1`: each date read whole with its lines, and each date skipped with its one code. What fails the schema is refused there. |
| The person | A date `past_bound` on its day 76 to 89, in `ready`'s measure, is told `past_bound_expiring`: `controller/days.py` `expiring`. |
| The handing | `handed` gives `publish` the handoff's stage, moment and whole dates. One outside its schema, naming a date twice or no date, with a date not due, or made after the publisher's clock, is refused whole, textless. |
| The writer | `controller/publish.py` stays the view's one writer: the join sends nothing. |
| What is told | `told` checks the handoff again, then gives `DATE code` for each date not written, oldest first: the read's code, `refused` where `days.files` refused the date, or the port's code. A file created or already there tells nothing. |

Limits: the job's entry, its mints, its two workflows and the view App's need wait on issue 1686, the Maintainer's control room and App; until then no code is printed and `past_bound_expiring` calls no one. `refused` is one code for any line `days.files` refuses. The reads and the write are owed their tokens in `tests/test_token_needs.py`. Only the `close` stage is handed. Age is not refused: files are written once.

## Why

The read and the write run under different tokens (decision 1687), so what passes between them is a message, and a message has a schema (decision 0004). A handoff checked again where it is used carries no fault's text into a file or line. One writer leaves `tools/check_writes.py` as it is. Before day 76 a later walk can still read a date past the bound; from day 76 a person is called while its Runs stand (decision 2033).

## Boundaries

| Boundary | Check |
|---|---|
| A date past the bound in its last days calls a person | `tests/test_outcome_job.py::OutcomeJob.test_a_date_past_the_bound_calls_a_person_from_its_seventy_sixth_day`, `controller/outcome_job.py`; mutant: "a date past the bound in its last days calls no person" |
| It does so from its 76th day to the horizon | `tests/test_outcome_job.py::OutcomeJob.test_a_date_past_the_bound_calls_a_person_from_its_seventy_sixth_day`, `controller/days.py`; mutant: "a date past the bound calls a person from its seventy-fifth day" |
| Each date not written tells one code, a file written none | `tests/test_outcome_job.py::OutcomeJob.test_each_date_not_written_tells_one_code_and_a_file_written_none`, `controller/outcome_job.py`; mutant: "a file created or already there tells a code" |
| A refused date tells its own code | `tests/test_outcome_job.py::OutcomeJob.test_a_refused_date_tells_its_own_code`, `controller/outcome_job.py`; mutant: "a refused date tells nothing" |
| A handoff naming an impossible date sends nothing | `tests/test_outcome_job.py::OutcomeJob.test_a_handoff_outside_its_schema_or_naming_a_date_twice_sends_nothing`, `controller/outcome_job.py`; mutant: "a handoff naming no date is handed on" |
| What is told is checked again | `tests/test_outcome_job.py::OutcomeJob.test_a_handoff_outside_its_schema_or_naming_a_date_twice_sends_nothing`, `controller/outcome_job.py`; mutant: "what is told is read outside its schema" |
| A handoff outside its schema sends nothing | `tests/test_outcome_job.py::OutcomeJob.test_a_handoff_outside_its_schema_or_naming_a_date_twice_sends_nothing`, `controller/outcome_job.py`; mutant: "a handoff outside its schema is handed on" |
| A handoff with a date not due, or made later than it is handed, sends nothing | `tests/test_outcome_job.py::OutcomeJob.test_the_files_are_sent_at_the_reads_moment_and_stage`, `controller/outcome_job.py`; mutant: "a handoff with a date not due at its moment is handed on" |
| The files are sent at the read's moment and stage | `tests/test_outcome_job.py::OutcomeJob.test_the_files_are_sent_at_the_reads_moment_and_stage`, `controller/outcome_job.py`; mutant: "the files are sent at another moment than the read's" |
