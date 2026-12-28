# 2599. A merge the queue makes after the queue App's enqueue is no write of its

Status: accepted. 2026-12-27, the Solution Architect ruled; issue 381. Amends decision 1966's row "The three acts" and 0061's row "What it is matched to". Rests on trial P-121.

## Decision

`adapters/seen.py` leaves the queue's own part of a merge out of the queue App's writes. Reconciliation is unchanged.

| What | Decided |
|---|---|
| The merge | A `merged` by the queue account is no write when the last enqueue or dequeue before it, by anyone, is the queue account's enqueue. |
| Its close | That merge covers the first `closed` after it alone, where the queue account made it. |
| Order | Told by the timeline's list order, never by its times. |
| Before the window | An enqueue older than the window, on a page read, still stands. An unread page gives no credit. |
| An Override | The merge is still read as merged, for an Override. |
| Anything else | Any other merge or close by the queue account is its write, and alarms. |
| No queue account | While `accounts.queue` is unset, nothing changes. |

Limits:
- P-121 recorded one merge, and kept its four queue events alone: others the queue's merge makes, a branch's deletion among them, were not read.
- A close listed before its merge alarms.
- An enqueue on a page not read alarms.
- A direct merge after the App's enqueue is not told apart from the queue's, nor is one listed before an ejection in the same second. Main's ruleset requires the queue and lets no one bypass it (`config/rulesets.json`).

## Why

P-121 found that GitHub names the enqueuer on the queue's merge and close. So naming `accounts.queue` as built would alarm on every merge the queue App's enqueue lands. The merge and close are the queue's part, as a conversion's lock is the platform's. Matching them in `controller/reconcile.py` was rejected: no Run records a merge, and an enqueue's credit would be spent twice.

## Boundaries

| Boundary | Check |
|---|---|
| The queue's merge and its close after the App's enqueue are no writes | `tests/test_adapters.py::QueueMerge.test_a_merge_and_its_close_by_the_queue_app_after_its_own_enqueue_are_no_writes_as_P_121_recorded`, `adapters/seen.py`; mutant: "one second's events are read in reverse list order" |
| A removal since the enqueue, or no enqueue, leaves the merge a write | `tests/test_adapters.py::QueueMerge.test_a_merge_by_the_queue_app_with_a_removal_since_its_enqueue_or_no_enqueue_is_its_write`, `adapters/seen.py`; mutant: "a removal does not end an enqueue" |
| A close with no merge before it is a write | `tests/test_adapters.py::QueueMerge.test_a_close_by_the_queue_app_with_no_merge_before_it_is_its_write`, `adapters/seen.py`; mutant: "any close by the queue App is left out" |
| Another identity's close after the queue's merge is its write | `tests/test_adapters.py::QueueMerge.test_a_close_by_another_identity_after_the_queues_merge_is_its_write`, `adapters/seen.py`; mutant: "a merge left out covers a close by anyone" |
| The merge left out is still read for an Override | `tests/test_adapters.py::QueueMerge.test_a_merge_the_queue_made_is_still_read_for_an_override`, `adapters/seen.py`; mutant: "a merge left out is not read as merged" |
| An enqueue before the window stands | `tests/test_adapters.py::QueueMerge.test_an_enqueue_before_the_window_on_a_page_read_still_stands`, `adapters/seen.py`; mutant: "an enqueue before the window stands for nothing" |
| An enqueue on a first page left unread gives its merge no credit | `tests/test_adapters.py::QueueMerge.test_an_enqueue_on_a_first_page_left_unread_gives_its_merge_no_credit`, `adapters/seen.py`; mutant: "an enqueue on a first page not joined is kept" |
| With no queue account, the queue App's events are no writes | `tests/test_adapters.py::QueueMerge.test_with_no_queue_account_the_queue_apps_events_are_no_writes`, `adapters/seen.py`; mutant: "an unset queue account is the queue App's" |
| A merge or close of the queue App's that is seen matches nothing | `tests/test_reconcile.py::Matching.test_a_merge_or_a_close_by_the_queue_app_that_is_seen_is_unmatched`, `controller/reconcile.py`; mutant: "the queue App's merge matches its enqueue" |
