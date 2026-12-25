# 9999. The advise step's off guard holds where keys and fallbacks differ

Status: accepted. 2026-12-25, the Solution Architect's ruling of issue 2504, held by two more Boundary rows; issue 2524. Extends decision 2520.

## Decision

Two cases now hold decision 2520's guard, with no change to `harness/advise.py`.

| What | Decided |
|---|---|
| The prompt gate | A prompt is built only where one reader is both on and holds a key: one reader off with a key and another on without one builds none |
| The fallback | A fallback switched off is asked nothing, even where its first reader's Result calls it |

Limits:
- Each case holds one weaker guard by its mutant, not every form a guard could take.

## Why

An advisory read of pull request 2520 found two weaker guards that its tests still passed. One checked "some reader is on" apart from "some reader has a key". The other dropped the off check on the path where the first reader calls its fallback. Record 2520 is not edited once merged, so this record names the two rows.

## Boundaries

| Boundary | Check |
|---|---|
| One reader off with a key and one on without a key build no prompt | `tests/test_advise.py::Advise.test_a_reader_switched_off_is_refused_before_anything_is_sent`, `harness/advise.py`; mutant: "a prompt is built where one reader is on and another has a key" |
| A fallback switched off is asked nothing where its first's Result calls it | `tests/test_advise.py::Advise.test_a_first_reader_switched_off_never_calls_its_fallback`, `harness/advise.py`; mutant: "a fallback switched off is asked where its first's Result calls it" |
