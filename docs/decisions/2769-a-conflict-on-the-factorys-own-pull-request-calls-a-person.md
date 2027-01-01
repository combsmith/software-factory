# 2769. A conflict on the Factory's own pull request calls a person

Status: accepted. 2027-01-01, the Solution Architect and the Factory Builder; issue 2766. Extends decision 2767, meeting its first Limit and amending its row "A conflict".

## Decision

`kernel/decide.py` gives a conflict attention `needs_you` on a pull request the Factory opened for an issue. It gives `failed` on any other, as before. The State, the reason and the outcome do not change, and no Run is admitted.

| What | Decided |
|---|---|
| A Hold the conflict ends | The call stays, for the conflict in place of the Hold |
| A person's Finding beside it | The conflict is read first and calls the person |
| A Run in flight | Attention `working`, and the call comes when the Run ends |
| A queued pull request | Still taken out of the queue, whoever opened it: `addressing`, `conflict`, `act`, `dequeue`. The Factory's own calls at once |
| What is asked | `config/feed.json`: resolve the conflict, or close |

Limits:
- The Hold's own reason is not shown until the conflict clears. It is then read again if it still applies: a base that moves renews no count, but a comment or force-push by a person with write access does.
- A pull request whose `opened_for` names no issue reads as not the Factory's.

## Why

A conflict ended each of the Holds decision 2767 names, and the call for a person with it. The Factory's own pull request has no author who would see the conflict. A fix for it waits on issue 2723. A Hold with a reason of its own was left out, as decision 2767 left it out.

## Boundaries

| Boundary | Check |
|---|---|
| A conflict calls a person on the Factory's own pull request: at rest, where each Hold stood, and beside a person's Finding | `tests/test_decide.py::Content.test_a_conflict_calls_a_person_only_on_a_pull_request_the_factory_opened`, `kernel/decide.py`; mutant: "a conflict on the Factory's own pull request calls nobody" |
| A conflict on a person's or a builder's pull request still reads `failed` | `tests/test_decide.py::Content.test_a_conflict_calls_a_person_only_on_a_pull_request_the_factory_opened`, `kernel/decide.py`; mutant: "a conflict on anyone's pull request calls a person" |
| A person is asked to resolve the conflict or close | `tests/test_tools.py::Examples.test_every_reason_that_needs_a_person_says_what_is_asked`, `config/feed.json`; mutant: "the feed asks nothing of a conflict" |
