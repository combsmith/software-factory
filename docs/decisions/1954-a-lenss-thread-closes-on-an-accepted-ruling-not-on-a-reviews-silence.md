# 1954. A Lens's thread closes on an accepted ruling, not on a review's silence

Status: accepted. Replaces `docs/decisions/0212-a-push-past-a-lenss-review-asks-it-again-while-its-thread-gates-and-a-thread-its-later-review-dropped-is-the-kernels-to-resolve.md`. 2026-12-14, the Solution Architect, issue 856 step 3, under the Factory Builder's ruling of 2026-11-14.

## Decision

| What | Decided |
|---|---|
| Silence | `kernel/derive.py` reads nothing from the port's word `dropped`. A thread its Lens's later review says nothing of stays as it was: one that gates still gates, and is the author's. |
| What closes a Lens's thread | A person's resolution, or the queue App's on that Lens's accepted ruling (decision 0086), or on an expired Run's thread once its Lens reviewed again (decision 0125). |
| A push that leaves the diff as it was | While a required model Lens's own thread gates and stands, a push after that Lens's last review of this content began asks it again. That review is shown a Finding of a category its Lens owns, never security's (decision 0227). |
| A security Finding | Its thread is never the Kernel's to resolve, whatever ruling the facts carry. |
| What does not close it | A resolution by the Lens's own App, the machine user, the author's App, another Lens's App or a stranger. |
| The hand, in slice 1 | Until the queue App exists a session may resolve a Lens's thread as the Maintainer's account only where the current head's check says `resolve_due` and names it, never an expired Run's, and comments naming the pass and thread (decision 0223). |
| The merge | Main's ruleset requires every thread resolved, so such a pull request converges once the thread is resolved (decision 0089). |

Limits: `facts/1`, `adapters/applied.py` and the simulator's world still say `dropped`, and the Kernel still refuses a word that is no yes or no; a later change takes the word out. Until this record's row for the world is added, `sim/world.py` still allows the queue App's act on a thread said dropped, which the Kernel no longer asks. Whether a review rules `accepted` rightly is measured by no placed eval case yet (issue 886). An open thread a review before decision 0227 left unruled gates until a push asks its Lens again or a person resolves it. A Finding no review is shown (decision 0227) ends at a person alone. A recorded thread whose Runs are all superseded is not counted missing, so one deleted after a later review goes unseen.

## Why

A thread that closed when one more review did not raise its Finding again was released by a sample, and a merge of the base bought that sample. Since decision 0227 a re-review is shown each open Finding of its Lens and must rule on it, so a ruling exists to wait for. No live thread was resolved on a drop by the queue App, which is not built, so no transition rule is needed. Rejected: taking the word out of the port, the schema and the world in this change, which is past a pull request's size.

## Boundaries

| Boundary | Check |
|---|---|
| A thread said dropped, with a push after it and its Lens's review after the push, is the author's; its accepted ruling alone makes it the Kernel's to resolve | `tests/test_decide.py::test_a_later_reviews_silence_closes_no_thread`, `kernel/derive.py`, mutant: "a thread its Lens's later review said nothing of is the Kernel's to resolve" |
| The act names only a Lens's open thread its Lens accepted, or an expired Run's; never a security Finding's, and never with a person's gate open | `tests/test_decide.py::test_resolve_thread_never_names_a_thread_still_raised_or_unreadable`, `kernel/derive.py`, mutant: "a security Finding's thread its Lens accepted is the Kernel's to resolve" |
| The queue App's resolution of a security Finding's thread closes nothing, whatever its ruling; a person's closes it | `tests/test_decide.py::test_a_security_findings_thread_the_queue_app_resolved_stays_open`, `kernel/gate.py`, mutant: "the queue App's resolution of a security Finding's thread closes it" |
| A required Lens's thread the queue App resolved whose category cannot be read defers, but an expired Run's | `tests/test_decide.py::test_a_security_findings_thread_the_queue_app_resolved_stays_open`, `kernel/derive.py`, mutant: "the category of a thread the queue App resolved is not read" |
| An expired Run's thread the queue App resolved is read without its category (decision 0125) | `tests/test_decide.py::test_an_expired_runs_open_thread_asks_its_review_and_is_resolved_after_it`, `kernel/derive.py`, mutant: "an expired Run's thread the queue App resolved is unreadable" |
| The queue App's resolution of a security Finding's thread closes nothing at any severity, informational too | `tests/test_decide.py::test_a_security_findings_thread_the_queue_app_resolved_stays_open`, `kernel/gate.py`, mutant: "an informational security Finding's thread the queue App resolved closes" |
| A security Finding's thread the queue App resolved whose severity cannot be read defers | `tests/test_decide.py::test_a_security_findings_thread_the_queue_app_resolved_stays_open`, `kernel/derive.py`, mutant: "the severity of a security thread the queue App resolved is not read" |
| A security Finding's thread the queue App resolved is no Role's turn; once no other gate is, the item waits on a person to resolve it again | `tests/test_decide.py::test_a_security_thread_the_queue_app_resolved_waits_on_a_person_who_resolves_it_again`, `kernel/derive.py`, mutant: "a security thread the queue App resolved is the author's turn" |
| Two threads with one id, or a thread whose id is no string, defer as unreadable, each id named once (issue 2150) | `tests/test_decide.py::test_two_threads_with_one_id_defer_as_unreadable`, `kernel/derive.py`, mutant: "two threads that share an id are read" |
| A push past a Lens's review asks it again while its thread gates and still stands | `tests/test_decide.py::test_a_push_after_a_lenss_review_while_its_thread_gates_asks_that_review_again`, `kernel/derive.py`, mutant: "a push past a review asks none while its thread gates" |
| The world breaks where the queue App resolves a thread on no accepted ruling, and no seed does | `tests/test_simulator.py::test_the_queue_app_resolves_no_thread_a_later_review_said_nothing_of`, `tests/test_simulator.py::test_the_seeds_push_a_head_that_leaves_the_diff_as_it_was_and_ask_a_lens_again`, `sim/world.py`, mutant: "the queue App's act resolves a thread on no accepted ruling" |
| The port writes no word of a later review's silence on a thread it still reads (issue 1970) | `tests/test_adapters.py::test_a_thread_a_later_review_of_its_lens_no_longer_records_keeps_its_finding`, `adapters/applied.py`, mutant: "a thread a later review superseded is said dropped" |
| `facts/1` refuses a word of a later review's silence on a thread, in any form (issue 1970) | `tests/test_tools.py::test_a_thread_says_nothing_of_a_later_reviews_silence`, `examples/invalid/facts.a-thread-says-dropped.json`, `schemas/facts.schema.json`, mutant: "a thread may say dropped" |
