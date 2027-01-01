# 2751. A Lens's review of a fix rules on it, and its laps meet max_rounds

Status: accepted. 2027-01-01, the Solution Architect; issue 2724, pull request 2751. Extends the design's sections 4.1 and 4.3.

## Decision

A Lens's review of an answer rules on it, as an adjudication does, read from the runs alone.

| What | Decided |
|---|---|
| Whose turn | The author's, when its Lens's review succeeded after the last answer and its thread is `rejected` |
| A security thread | No review is shown one, so its ruling hands nothing back |
| The bound | `kernel/brakes.py`'s `fix_rounds` holds a fix for open Findings at `max_rounds` laps |

This amends section 4.1: `verifying → addressing` by `lens`, null in `lifecycle/pull_request.json`, is bounded by the `max_rounds` Hold at the fix's admission. It amends section 4.3: the owner's ruling may be the owner Lens's review of the new content.

Limits:
- Adjudications are counted apart on the same key (`run_ceilings`). A loop that mixes both is held at `max_rounds` fixes where the owner Role reviews each, and at no more than twice `max_rounds` laps otherwise, under `max_runs_per_item`.
- A lap is any successful review by the owner Role after the first fix, and a fix of them is any `fix-findings` after the first thread opened, whatever its reason. So fixes of a failing check or a conflict, and repeat reviews, can hold the item more than one lap early.
- A lap of a Lens that is not the owner Role is counted only by the owner Role's review of the same content.
- A fix already in progress meets no lap brake; the next Decision does.
- The Hold names the author's threads alone.
- A thread's ruling is its Lens's latest, not tied to the review after the answer, so a thread reopened between them may return on an older one; issue 2756 ties them.

## Why

`apply` refuses a review silent on a Finding it is shown, so a review leaves each thread ruled. Left with the owner, a rejected fix waited on an adjudication `pr-review` has no Intent for.

## Boundaries

| Boundary | Check |
|---|---|
| A rejected thread goes back to the author | `tests/test_decide.py::Convergence.test_a_fix_its_lenss_own_review_rejects_returns_to_the_author`, `kernel/derive.py`; mutant: "a thread its Lens's review rejected stays the owner's" |
| Only a rejected one | `tests/test_decide.py::Convergence.test_a_fix_its_lenss_own_review_rejects_returns_to_the_author`, `kernel/derive.py`; mutant: "a ruling of none hands a thread back to the author" |
| Only a review after the answer | `tests/test_decide.py::Convergence.test_a_fix_its_lenss_own_review_rejects_returns_to_the_author`, `kernel/derive.py`; mutant: "a review before the answer hands its rejected thread back" |
| Only a review after the last answer | `tests/test_decide.py::Convergence.test_a_fix_its_lenss_own_review_rejects_returns_to_the_author`, `kernel/derive.py`; mutant: "a review after the first answer hands a thread back" |
| Only its own Lens's review | `tests/test_decide.py::Convergence.test_a_fix_its_lenss_own_review_rejects_returns_to_the_author`, `kernel/derive.py`; mutant: "another Lens's review hands a thread back" |
| Only a review that succeeded | `tests/test_decide.py::Convergence.test_a_fix_its_lenss_own_review_rejects_returns_to_the_author`, `kernel/derive.py`; mutant: "a review that failed hands a thread back" |
| Never a security thread | `tests/test_decide.py::Convergence.test_a_fix_its_lenss_own_review_rejects_returns_to_the_author`, `kernel/derive.py`; mutant: "a security thread's ruling hands it back to the author" |
| The laps are held | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "the laps of a Lens's rejecting reviews are unbounded" |
| At `max_rounds`, one short admits | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "max_rounds laps admit one more fix" |
| Never at the implementing rounds' key | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "the laps are held at the implementing rounds' key" |
| A lap follows a fix | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "a review before any fix is a lap" |
| A lap is the owner Role's | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "another Lens's review is a lap" |
| A lap succeeded | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "a review that failed is a lap" |
| A lap is a review, not an adjudication | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "an adjudication is a lap" |
| Counted from the first thread | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "the laps are counted from the last thread opened" |
| A fix of them follows the first thread | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "a fix before its Finding was opened is a fix of it" |
| Only a fix for open Findings is held | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "a fix for any reason meets the laps" |
| The Kernel asks the brake | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/decide.py`; mutant: "a fix of a Lens's Findings meets no laps" |
| A thread accepted keeps its laps | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "the laps start at the oldest thread still open" |
| A spent count holds under a Pause | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/decide.py`; mutant: "spent laps defer under a Pause" |
| It counts the owner Role's reviews | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/decide.py`; mutant: "the laps are counted for the author's reviews" |
| Only a successful fix starts the laps; one that failed does not | `tests/test_decide.py::Ceilings.test_the_laps_of_a_lenss_rejecting_reviews_are_held_at_max_rounds`, `kernel/brakes.py`; mutant: "a fix that failed starts the laps" |
