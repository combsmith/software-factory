# 1702. Only human criteria lacking wait for a person, under their own code

Status: accepted. 2026-12-07, ruled by the Solution Architect; issue 1698. Follows `docs/decisions/0207-a-change-that-touches-only-paths-a-person-decides-waits-under-its-own-code.md`.

## Decision

Where every acceptance criterion lacking passing evidence is of kind human, `kernel/derive.py` returns `acceptance_needs_person`, with those criteria as evidence. It is in `NEEDS_YOU_REASONS`, so the feed shows the Maintainer as next actor through its existing row, and `config/feed.json` asks a person to approve or close.

Where any reported criterion lacks a result too, the reason stays `acceptance_evidence_missing`, naming every lacking criterion, and the next actor stays the Lens. A failing criterion is still read first. Neither wait keeps a queued item in the queue.

The Decision gains no field, and the feed's table and reader do not change.

Limits: a criterion of a kind with no reporter configured waits under `acceptance_evidence_missing` for a Lens that does not exist, until it goes stale.

## Why

A pull request waiting only on a person's approval of a human criterion showed the Lens as the next actor, so nobody was told to act. The feed reads the next actor from the Decision's codes alone, so a feed-only row could not tell the human case from the reported one. The person is asked last: a missing reported result usually needs a push, which would end their approval. This mirrors 0207, which names a wait for itself only where it stands alone.

## Boundaries

| Boundary | Check |
|---|---|
| Only human criteria lacking wait for a person, needs-you, the Maintainer next | `kernel/derive.py`, `tests/test_decide.py::test_only_human_criteria_lacking_wait_for_a_person_and_a_reported_one_for_its_reporter`, mutant: "a human criterion lacking is named as evidence missing" |
| A reported criterion lacking beside a human one keeps the reporter's wait | `kernel/derive.py`, `tests/test_decide.py::test_only_human_criteria_lacking_wait_for_a_person_and_a_reported_one_for_its_reporter`, mutant: "a reported criterion lacking beside a human one calls the person" |
| The wait is shown as needing a person | `kernel/decide.py`, `tests/test_decide.py::test_only_human_criteria_lacking_wait_for_a_person_and_a_reported_one_for_its_reporter`, mutant: "a criterion waiting for a person is nobody's to see" |
| The feed asks a person to approve or close | `config/feed.json`, `tests/test_tools.py::test_every_reason_that_needs_a_person_says_what_is_asked`, mutant: "the feed asks nothing of a criterion waiting for a person" |
| A failing criterion is read before a person's wait | `kernel/derive.py`, `tests/test_decide.py::test_only_human_criteria_lacking_wait_for_a_person_and_a_reported_one_for_its_reporter`, mutant: "a criterion waiting for a person is read before a failing one" |
| A queued item waiting for a person leaves the queue | `kernel/derive.py`, `tests/test_decide.py::test_only_human_criteria_lacking_wait_for_a_person_and_a_reported_one_for_its_reporter`, mutant: "a queued item waiting for a person stays in the queue" |
