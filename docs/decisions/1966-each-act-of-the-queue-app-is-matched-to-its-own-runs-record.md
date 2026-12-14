# 1966. Each act of the queue App is matched to its own Run's record

Status: accepted. 2026-12-14, the Solution Architect ruled; issue 381. Changes decision 0086's row "Reconciliation" and 0061's rows "What it is matched to" and "Which records are trusted"; builds reconciliation's part of 0128, 0130 and 0134.

## Decision

| What | Decided |
|---|---|
| The three acts | An enqueue, a dequeue and a resolution seen as the queue App's are each matched to the `applied/1` Effect of that type its own Run recorded, never to a write of the pass. |
| A resolution | Matched by the thread's id, the key the queue step records. |
| An enqueue or a dequeue | Its event has no key, so each is matched by its item: one seen for each a Run on that item recorded `applied`. The counts are carried in `reconciled`. |
| The item | Told by the records port beside the record, from the Run as listed, never from the artifact. A Run with no readable item credits nothing. |
| Which records vouch | Only a Run of a queue Intent vouches for that Intent's own Effect; any other Run's record of one is dropped at the port. |
| Any other identity | The Controller's App has no dequeue to match; any of the three by another identity alarms, whatever was recorded. |

Built: reconciliation's matching here, and the port's rows, "The item" and "Which records vouch", in pull request 1969. Naming `accounts.queue` is still not built. Limits: only an `applied` enqueue or dequeue credits its item, so one recorded `not_read_back`, or one whose Run lost its record and whose retry found it done (`already_applied`), alarms (0130); a second Run that itself writes the same act on one item leaves a spare credit; and no trial yet shows which account a `removed_from_merge_queue` event names, owed before the account is named.

## Why

Each queue act became a Run with its own record (0128, 0130), so a queue App's write matched to the pass's record would alarm for ever once the account is named. A record another job uploads must not cover the queue App's write (0061).

## Boundaries

| Boundary | Check |
|---|---|
| A resolution of the queue App's is matched by its thread to its Run's record; any other identity's alarms | `tests/test_reconcile.py::Matching.test_a_resolution_is_the_queue_apps_matched_to_the_act_the_pass_recorded`, `controller/reconcile.py`; mutant: "a pass's write matches the queue App's resolution" |
| An enqueue or a dequeue is matched by its item, one for each landed; no item, no credit | `tests/test_reconcile.py::Matching.test_an_enqueue_or_a_dequeue_is_the_queue_apps_matched_by_its_item_to_what_its_run_recorded`, `controller/reconcile.py`; mutant: "a Run's Effect is counted on any Run's item" |
| The port tells each Run's item, and drops a queue act's record from any Run but that Intent's own | `tests/test_adapters.py::EffectsRecorded.test_each_run_in_the_window_is_read_once_and_only_a_listed_one`, `adapters/applied.py`; mutant: "any Run's record vouches for a queue act" |
| The Runs' items reach reconciliation from the port | `tests/test_controller.py::Entry.test_the_writes_seen_and_the_recorded_effects_are_timed_by_what_they_read`, `controller/__main__.py`; mutant: "the Runs' items do not reach reconciliation" |
