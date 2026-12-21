# 2371. An unanswered read logs why by a listed code

Status: accepted. 2026-12-20, the Solution Architect, issue 2370. Extends decision 2369 and answers its second limit; leaves decision 2304 as it is.

## Decision

Each `Unanswered` the second transport raises names why, one code of `WHYS` to a kind of failure, and the advise step's transport line adds `why=<code>` after `raised=Unanswered`.

| What | Decided |
|---|---|
| `redirect`, `unbuilt`, `config`, `framing`, `too_large` | The transport's own refusals: a redirect; a request or body it will not send; a host, key or wait it is not given; an answer not framed as it reads one; one past its bound |
| `timeout` | A wait run out: the deadline passed, or a timeout of the socket's, bare or wrapped by urllib |
| `cut` | A connection ended, TLS's close too, or an answer http.client could not read, bare or wrapped |
| `broken` | Any other fault the transport did not raise itself |
| Where a code is set | At each raise site in `adapters/azure.py`, every one, and kept through the transport's own raise where listed whole; never its cause or its sentence |
| `Unreached` | Names no code: decision 2304 defines it whole |
| On the line | Shown where it is text and listed whole; else `unnamed` |
| Who reads it | The log alone: no Result, fallback or ledger |

## Why

Run 50699928300 failed a reader on the Responses API at 448 seconds, partway through polling, and its log said `raised=Unanswered`, which covers a timeout, a cut answer and a refusal alike. A code tells a slow host from a broken answer, and a closed list keeps outside text out, as decision 2369 holds.

Limits:
- `timeout` cannot tell the reader's own seconds from a wait its turn shortened.
- `cut` holds every answer http.client could not read, a malformed one too, not only one ended early.
- `broken` is mixed; a Run it leaves a question open in splits it by class.
- An `Unanswered` made outside the file shows `unnamed` unless it names a listed code as exact text.

## Boundaries

| Boundary | Check |
|---|---|
| Every raise site names a listed code | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_an_unanswered_request_names_why_by_a_listed_code_alone`; mutant: "a raise site names no why" |
| Each raise site names its kind's code | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_an_unanswered_request_names_why_by_a_listed_code_alone`; mutant: "a refused key is named broken" |
| Each raise site, driven by an input it refuses, hands its kind's code | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_each_refusal_names_its_kinds_code_where_it_is_raised`; mutant: "two refusals of a frame swap places" |
| A copied code is kept only where listed whole | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_a_refusal_raised_again_keeps_its_code_only_where_it_is_listed_whole`; mutant: "an unlisted code is copied through the transport's raise" |
| A refusal's code survives the transport's raise | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_an_unanswered_request_names_why_by_a_listed_code_alone`; mutant: "a refusal loses its why through the transport's raise" |
| The raise carries the code it read | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_an_unanswered_request_names_why_by_a_listed_code_alone`; mutant: "the transport's raise drops the code" |
| A passed deadline is `timeout` | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_an_unanswered_request_names_why_by_a_listed_code_alone`; mutant: "a deadline passed is named broken" |
| A socket's timeout is `timeout` | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_an_unanswered_request_names_why_by_a_listed_code_alone`; mutant: "a timeout is named broken" |
| A connection ended is `cut` | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_an_unanswered_request_names_why_by_a_listed_code_alone`; mutant: "a cut connection is named broken" |
| A TLS connection closed is `cut` | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_an_unanswered_request_names_why_by_a_listed_code_alone`; mutant: "a TLS connection closed is named broken" |
| A fault urllib wrapped is named by what it wraps | `adapters/azure.py`, `tests/test_advisory.py::Transport.test_an_unanswered_request_names_why_by_a_listed_code_alone`; mutant: "a fault urllib wrapped is named by urllib's class alone" |
| A code the line does not list is `unnamed` | `harness/advise.py`, `tests/test_advise.py::Advise.test_an_unanswered_read_logs_why_by_a_code_the_transport_lists_whole`; mutant: "a why the line does not list is shown" |
| A code is known only whole | `harness/advise.py`, `tests/test_advise.py::Advise.test_an_unanswered_read_logs_why_by_a_code_the_transport_lists_whole`; mutant: "a why is known by its start" |
| A code of a kind of text is `unnamed` | `harness/advise.py`, `tests/test_advise.py::Advise.test_an_unanswered_read_logs_why_by_a_code_the_transport_lists_whole`; mutant: "a why of a kind of text is shown" |
| `Unreached` shows no code | `harness/advise.py`, `tests/test_advise.py::Advise.test_an_unanswered_read_logs_why_by_a_code_the_transport_lists_whole`; mutant: "Unreached shows a why" |
| An `Unanswered` logs its code | `harness/advise.py`, `tests/test_advise.py::Advise.test_an_unanswered_read_logs_why_by_a_code_the_transport_lists_whole`; mutant: "an Unanswered's why is left out" |
