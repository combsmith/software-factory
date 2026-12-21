# 2369. A transport failure logs its last ask and its fault in codes alone

Status: accepted. 2026-12-20, the Solution Architect, issue 2366. Extends decision 2354; amends by row its "A read that did not end, or a fault in the line": such a read has no usage line, and a transport failure has its own.

## Decision

For each read whose Result is `transport`, the advise step logs `harness.advise: <lens> transport <words>`.

| What | Decided |
|---|---|
| `act=` | The last of `create`, `read` and `chat` sent, never a `cancel`; else `absent` |
| `status=` | The answer's HTTP status, a whole number from 100 to 599; else `not_count`, or `absent` where none came |
| `state=` | A response's state, on the Responses API alone, where `STATES` lists it; else `unnamed`, or `absent` |
| `code=` | The first of the error's `code`, `status` and `type` that `FAULTS` lists, read as `_fault` reads one; else `unnamed` where one was a string, or `absent` |
| `raised=` | Where nothing came back: `Unreached`, `Unanswered`, a class of Python's own, else `other` |
| When it is built | Before the answer is read into a Result, so a fault in the read loses no line |
| Where it goes | The step's stderr alone, as decision 2354's line |
| A fault in the line | The Result stands; the line keeps what was built |

## Why

Run 50699928300 failed two readers with `transport`, and its log could not tell an outage from a refusal. The other failed reasons each name their cause; `transport` is what names none. As decision 2354 holds for names, a code is shown only if the code lists it whole, so no outside text reaches the log: a host's message, a body or a header is never read.

Limits:
- The lists are closed: a code or state not listed shows as `unnamed` until it is added here and in the code.
- `Unanswered` is one class for a timeout, a cut-short answer and a framing refusal; a closed code on it is a follow-on.
- Google's and Bedrock's fault shapes are untried; a cancel's or a delete's outcome is not shown.
- The log is read through the Maintainer's login; no check holds that a Run's log is kept.

## Boundaries

| Boundary | Check |
|---|---|
| A code the line does not list is `unnamed` | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_a_faults_line_shows_its_status_state_and_a_listed_code_alone`; mutant: "a code the line does not list is shown" |
| A code is known only whole | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_a_faults_line_shows_its_status_state_and_a_listed_code_alone`; mutant: "a code is known by its start" |
| A code that is no string is not read | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_a_faults_line_shows_its_status_state_and_a_listed_code_alone`; mutant: "a code that is no string is read" |
| A status out of range is `not_count` | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_a_faults_line_shows_its_status_state_and_a_listed_code_alone`; mutant: "a status past 599 is shown" |
| A state not listed is `unnamed` | `adapters/advice.py`, `tests/test_advisory.py::Parser.test_a_faults_line_shows_its_status_state_and_a_listed_code_alone`; mutant: "a state the line does not list is shown" |
| Only a `transport` Result logs the line | `harness/advise.py`, `tests/test_advise.py::Advise.test_a_transport_failure_logs_its_last_ask_its_fault_and_what_raised_in_codes_alone`; mutant: "any failure logs a transport line" |
| The act is the last ask or poll, never a cancel | `harness/advise.py`, `tests/test_advise.py::Advise.test_a_transport_failure_logs_its_last_ask_its_fault_and_what_raised_in_codes_alone`; mutant: "a cancel is the act" |
| A class not ours or Python's is `other` | `harness/advise.py`, `tests/test_advise.py::Advise.test_a_transport_failure_logs_its_last_ask_its_fault_and_what_raised_in_codes_alone`; mutant: "a class of no one's is named" |
| The answer's words survive a fault in the read | `harness/advise.py`, `tests/test_advise.py::Advise.test_a_transport_failure_logs_its_last_ask_its_fault_and_what_raised_in_codes_alone`; mutant: "an answer's fault is not logged" |
| A fault in the line leaves the Result as it was | `harness/advise.py`, `tests/test_advise.py::Advise.test_a_transport_failure_logs_its_last_ask_its_fault_and_what_raised_in_codes_alone`; mutant: "a fault in the transport line loses the Result" |
