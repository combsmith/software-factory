# 1824. An edit of the status sends the pass's time as its completed time

Status: accepted. 2026-12-09, the Solution Architect's ruling on issue 890, from trial P-91. Amends decision 0118's rows "Its conclusion" and "Read back"; its other rows stand.

## Decision

`write_status` in `adapters/effects.py` holds the exact form; `controller_permits` holds the token's two shapes.

| What | Decided |
|---|---|
| Its conclusion and its fields | Always `completed` and `neutral`. An edit also sends `completed_at`, the pass's `now`; a create sends none. The Controller's token sends no other field, and `completed_at` only on an edit, only in the form of `pass/1`'s `now`. |
| Read back | As 0118 and 1123 have it, and on an edit the answer's `completed_at` equal to the one sent. Anything else is `failed`, `not_read_back`. |
| The time's source | `record["now"]`. Neither the port nor the Kernel reads a clock. The key hashes the Decision alone, so time alone writes nothing. |
| What is not sent | `started_at`, ever; any time on a create, or on a status already there. |

Limits: P-91's writer was `github-actions`, not the Factory's App; if the App's answer drops or changes the time alone, the edit fails `not_read_back` once and the next pass finds it there. A pass's `now` before the run's `started_at` is taken and reads as ended before it began; that needs a clock off by more than the gap between two passes.

## Why

A person reading a pull request saw a status written at 18:17Z dated by a pass two hours earlier, because an edit that names no time keeps GitHub's first stamp. Trial P-91 showed an edit that sends `completed_at` moves it, read back to the second. A create sending the pass's time was rejected: GitHub takes it and the run reads as ending before it started.

## Boundaries

| Boundary | Check |
|---|---|
| An edit sends the pass's time and a create sends none; a later pass with the same Decision writes nothing | `tests/test_effects.py::Status.test_an_edit_of_the_status_sends_the_passs_time_and_a_create_sends_none`, `adapters/effects.py`; mutant: "an edit of the status keeps the run's own completed time" |
| An edit whose completed time is not read back as sent fails and says so | `tests/test_effects.py::Status.test_what_is_not_read_back_fails_and_says_so`, `adapters/effects.py`; mutant: "the status's completed time is not read back" |
| The token refuses an edit without a time in the pass's form, and a create with one | `tests/test_effects.py::Status.test_the_status_neither_passes_nor_fails`, `adapters/effects.py`; mutant: "the status's edit shape takes any completed time" |
| It is sent and answered as P-91 recorded | `tests/test_effects.py::Status.test_the_status_reads_p91s_answers_as_they_stand`, `adapters/effects.py`; mutant: "an edit of the status sends no completed time" |
