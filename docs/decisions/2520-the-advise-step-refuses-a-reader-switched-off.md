# 2520. The advise step refuses a reader switched off

Status: accepted. 2026-12-25, the Solution Architect; issue 2504, "harness: let a repo Variable switch an advisory reader off without a cut". Completes what decision 2512 owes.

## Decision

The advise step reads the readers off from the pass record that decision 2512 has the Controller write, and asks them nothing.

| What | Decided |
|---|---|
| The step | A reader the entry's `advisory_off` names is `incomplete`, `switched_off`, after `rerun` and `budget` and before `no_key`, so its key and prompt are never read |
| Fail closed | An entry with no list it can read, or a record whose `advisory_off` holds the code, switches every reader off, listed or not |
| Cost | A reader switched off is dropped before the per-Run ceiling counts; a first reader switched off never calls its fallback, `not_called` |
| Told | advice/1's reasons gain `switched_off`; the design's §4.7 names the control |

Limits:
- A record written before decision 2512 holds no list, so a Run of it asks no reader.

## Why

Decision 2512 decided the control and built the Controller's half. This builds the step's half, and fails closed where the record cannot say which readers are on.

## Boundaries

| Boundary | Check |
|---|---|
| A reader switched off is refused before anything is sent | `tests/test_advise.py::Advise.test_a_reader_switched_off_is_refused_before_anything_is_sent`, `harness/advise.py`; mutant: "a reader switched off is asked" |
| An entry with no readable list switches every reader off | `tests/test_advise.py::Advise.test_a_reader_switched_off_is_refused_before_anything_is_sent`, `harness/advise.py`; mutant: "an entry naming no readable list switches no reader off" |
| A record whose variable could not be read switches every reader off | `tests/test_advise.py::Advise.test_a_reader_switched_off_is_refused_before_anything_is_sent`, `harness/advise.py`; mutant: "a record whose off variable could not be read switches only the listed readers off" |
| A first reader switched off never calls its fallback | `tests/test_advise.py::Advise.test_a_first_reader_switched_off_never_calls_its_fallback`, `harness/advise.py`; mutant: "a reader switched off is still counted as asked" |
