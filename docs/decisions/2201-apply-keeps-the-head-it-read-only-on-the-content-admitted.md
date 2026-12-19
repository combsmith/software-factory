# 2201. Apply keeps the head it read only on the content admitted

Status: accepted. 2026-12-18, the Solution Architect; issue 2064. Writes the field decision 2153 reads.

## Decision

| What | Decided |
|---|---|
| The head kept | `applied/1`'s `head` is the head apply's read of the item gave, the commit the facts it checks were read at. |
| Where it is kept | On each record whose read found the content its Run was admitted on, written or refused, and only as a full commit. |
| Where it is absent | A Result unread, read before the item is; content that moved, by the facts or by the diff's bytes; a content id unread; a head that is no full commit. |
| Its trust | The record's word alone, as decision 2153 takes it: apply does not check it against GitHub. |

`harness/apply.py` `job` holds the exact form. Limits: it is cut at least one Release after the reader of decision 2153, which refuses a record with the field before that. A refused Result keeps the head too, by design: what decides is whether the content read again is the one admitted, not the outcome.

## Why

Most later Runs land no check run, so their heads are never read and their outcomes never told. Apply already reads the head before it acts; keeping it costs no read. Only a head read on the content admitted carries the change the Run was shown, though it may be a later commit of the same diff.

## Boundaries

| Boundary | Check |
|---|---|
| A record whose read found the content admitted keeps the head read | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a record keeps no head read" |
| Content the facts say moved keeps no head | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a record keeps the head read on content that moved" |
| A diff read as other bytes keeps no head | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a record keeps the head read where the diff read other bytes" |
| A head longer than a commit is not kept | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a record keeps a head with a character past a commit" |
| A head of capitals is not kept | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a record keeps a head of capitals" |
| A head one character short is not kept | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a record keeps a head one character short" |
| A head of letters past hex is not kept | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a record keeps a head of letters past hex" |
| The head kept is its one read's, taken before any Effect | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a record keeps the head of a later read" |
| An Effect that moves the content read leaves the head kept | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a record keeps the head as its content stands after the Effects" |
| A head of digits alone is kept | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a record keeps no head of digits alone" |
| A Result read reads the item once | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "the item is read twice for a Result read" |
| A Result unread never reads the item | `tests/test_apply.py::Job.test_a_record_keeps_the_head_read_only_on_the_content_admitted`, `harness/apply.py`; mutant: "a Result unread reads the item" |
