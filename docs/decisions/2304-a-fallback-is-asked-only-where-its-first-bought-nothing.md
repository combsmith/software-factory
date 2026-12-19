# 2304. A fallback is asked only where its first bought nothing

Status: accepted. 2026-12-19, the Solution Architect, issue 2287. Extends decision 2294; amends by row 2294's Called on and Time.

## Decision

A first reader calls its fallback only where none of its asks can have been billed.

| What | Decided |
|---|---|
| Called on | 2294's reasons, `transport`, `timed_out`, or `rate_limited` at its second ask, and each ask of the first either written to no host or a 429 that billed nothing. |
| Not reached | The transport raises `Unreached` only where the host was not found, connected to or verified, before any byte of the request was written. Every other failure stays `Unanswered`. |
| Kept beside the Result | Each ask's mark is kept in the step's own `sent`, not in `advice/1`: no schema changes, and `asks` and the cost ledger count as before. |
| A key's shape | A key the transport would refuse before sending is `no_key`, never `transport`. |
| Turns | A first's turn, and each before it in its own lane, leaves its fallback's share. |

## Why

A 5xx, a 200 that failed, a read cut short or a response cancelled may each have been billed. Asking the fallback then would spend a second credit while the first may still bill, which 2294's Why refuses. A connection refused is the outage 2294 is for, and the class says it, never a sentence.

Tradeoffs: a host that is up but failing gets no fallback. A 429 followed by an ask not reached calls it, since neither billed. An unreached ask still counts at its worst case, which errs toward the ceiling.

## Boundaries

| Boundary | Check |
|---|---|
| A first that may have bought anything does not call its fallback | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a fallback is called whatever its first bought" |
| An ask that was written and not answered is no ask not reached | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "an ask that may have billed bought nothing" |
| An ask not reached is marked so | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "an ask not reached is not marked so" |
| A read not reached is not marked as an ask | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a read not reached is marked as an ask not reached" |
| A 429 that billed nothing is marked so | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a 429 that billed nothing is not marked so" |
| A 429 that billed is not | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a 429 marked as billing nothing whether or not it billed" |
| Each turn before a first in its lane leaves the fallback's share | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "only a first's own turn leaves its fallback's share" |
| A key the transport would refuse unsent is `no_key` | `tests/test_advise.py::Advise.test_a_fallback_is_asked_only_where_its_first_reader_was_not_reached_in_time`, `harness/advise.py`; mutant: "a key the transport refuses unsent is a key" |
| A connection that fails is `Unreached` | `tests/test_advisory.py::Transport.test_only_a_request_none_of_whose_bytes_was_written_is_unreached`, `adapters/azure.py`; mutant: "a connection that fails is not Unreached" |
| `Unreached` survives the transport's own raise | `tests/test_advisory.py::Transport.test_only_a_request_none_of_whose_bytes_was_written_is_unreached`, `adapters/azure.py`; mutant: "a refusal loses Unreached through the transport's raise" |
| A request written and not answered is not `Unreached` | `tests/test_advisory.py::Transport.test_only_a_request_none_of_whose_bytes_was_written_is_unreached`, `adapters/azure.py`; mutant: "a request written and not answered is Unreached" |
