# 2776. A ruling on an author's answer waits for a person

Status: accepted. 2027-01-01, the Solution Architect and the Factory Builder; issue 2771. Extends 2767. Amends 0216 on adjudication, and 0003's row on a spent count.

## Decision

Where an open thread's turn is its owner's, `kernel/` admits no Run and calls a person.

| What | Decided |
|---|---|
| The reading | `adjudicating`, `adjudication_needs_person`, `nothing`, `needs_you`; the evidence names the threads. It replaces `proposals_await_owner`; a stored Decision with that code is still valid |
| What is asked | `config/feed.json`: resolve the thread, or close |
| A push | Not offered. It ends the wait on a functional thread, which the next review rules on, never on a security one, which no review is shown |
| Whose pull request | Anyone's. Without a successful fix Run it stays the author's turn |
| `resolve_due` | Unchanged |
| The simulator | The Factory's own item rests on a person here. A quiet world that does so merges or holds after one resolution |

Limits:
- The ruling Run's rounds in `kernel/brakes.py` stay, unreached. The laps of rejecting reviews still meet `max_rounds`, once no Run is in flight.
- While a Run is in flight the item reads as `working`, whatever count is spent: nothing new is admitted, and the call comes when it ends.
- Another thread that waits on a person, a stuck security thread among them, is named once these are resolved.
- A ruling Run's Result is refused as `not_admitted` when applied; declaring the Intent must restore its admission.
- `adjudicating` to `held` by `factory` at `max_environment_runs_per_item` joins `HOLDS_UNREACHED`.

## Why

The Kernel admitted `adjudicate-findings`, which no Role declares, so each pass would spend a dispatch on a Run that ends at the read step, until a bound held the item. Declaring the Intent needs a rubric, an eval set and a prompt first. Handing the thread back to the author was left out: nobody judged the answer.

## Boundaries

| Boundary | Check |
|---|---|
| The owner's turn admits no Run, at any count and under a Pause | `tests/test_decide.py::Convergence.test_the_owners_turn_calls_a_person_and_admits_no_run`, `kernel/decide.py`; mutant: "the owner's turn admits a ruling Run" |
| It calls a person | `tests/test_decide.py::Convergence.test_the_owners_turn_calls_a_person_and_admits_no_run`, `kernel/decide.py`; mutant: "the owner's turn calls nobody" |
| It names its threads | `tests/test_decide.py::Convergence.test_the_owners_turn_calls_a_person_and_admits_no_run`, `kernel/derive.py`; mutant: "the owner's turn names no thread" |
| A queued item leaves the queue for it | `tests/test_decide.py::Convergence.test_the_owners_turn_calls_a_person_and_admits_no_run`, `kernel/terms.py`; mutant: "a thread that waits for a ruling is no open gate on a queued item" |
| A person is asked to resolve the thread or close | `tests/test_tools.py::Examples.test_every_reason_that_needs_a_person_says_what_is_asked`, `config/feed.json`; mutant: "the feed asks nothing of a thread that waits for a ruling" |
| The simulated item rests on a person for this State and reason together | `tests/test_simulator.py::Simulation.test_the_factorys_own_item_waits_for_a_person_on_what_no_fix_is_built_for`, `sim/world.py`; mutant: "the Factory's own item waits for a person wherever it is adjudicating" |
