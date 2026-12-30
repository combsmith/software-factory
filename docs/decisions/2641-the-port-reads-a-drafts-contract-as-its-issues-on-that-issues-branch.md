# 2641. The port reads a draft's contract as its issue's, on that issue's branch

Status: accepted. 2026-12-28, the Solution Architect; I-29's port half, issue 2631. Extends decision 2632.

## Decision

`adapters/draft_contract.py` fills each linked draft's `contract`; `adapters/linked.py` asks it beside the draft's checks.

| What | Decided |
|---|---|
| Whose contract | The issue being read: its `factory:contract` label and timeline, then `adapters/contract.py` at the draft's head. |
| Which draft | Only one whose head `kernel/issue.py`'s `draft_head` holds to that issue's work branch (decision 0217). Else nothing is read. |
| When | Only where its checks came out `failing`. The check runs read for them are used again, never read twice. |
| The word | `kernel/derive.py`'s `contract_reading` on the draft's reviews, content and contract, mapped as decision 2632's Limits say. |
| Short or cut | A read not whole, cut at its bound or refused leaves `contract` null, so the Kernel defers. |

Limits:
- The pull request side binds the contract through its closing references and opening Run; this side does not, so it may say `approved` where that side defers. Decision 0242 bounds the rounds; the pull request side judges again before the queue.
- Decision 2632's limit "no port fills `contract` yet" no longer holds. The rule stays dormant while no author Role is named.
- Issue 2635 owes the simulator's invariant: no implementing admission on a contract not approved.
- A read costs the issue's label and timeline again, the base, the reviews and their commits' compares, and, where asked, the diff and the contract's files, within decision 0234's bounds.
- The draft's author is held to the agent class, not to the opening App, as decision 0217 holds its checks.

## Why

Decision 2632 left the port half to build, so every implementing round deferred. Binding the contract as the pull request facts do would read every opening Run's record at each issue read. The issue's own read needs none, and decision 0217 already holds the draft to that issue. A disagreement's cost is bounded, not removed.

## Boundaries

| Boundary | Check |
|---|---|
| The draft's contract is told in the Kernel's words; any other reading, or a review unread, is null | `tests/test_adapters.py::DraftContract.test_the_drafts_contract_is_told_in_the_kernels_own_words`, `adapters/draft_contract.py`; mutant: "a reading with no word is not approved" |
| The contract read is the issue's own at the draft's head, with no diff where none is asked | `tests/test_adapters.py::DraftContract.test_the_contract_read_is_the_issues_own_at_the_drafts_head`, `adapters/draft_contract.py`; mutant: "the contract is read at the base's head" |
| A draft of another issue reads nothing; a read not whole, cut or refused tells nothing | `tests/test_adapters.py::DraftContract.test_a_draft_of_another_issue_or_a_read_not_whole_tells_no_contract`, `adapters/draft_contract.py`; mutant: "a draft on another issue's branch has its contract read" |
| Only a draft whose checks fail has its contract read, with those checks' runs | `tests/test_adapters.py::DraftContract.test_only_a_failing_or_passing_drafts_contract_is_read`, `adapters/linked.py`; mutant: "a draft's contract is read whatever its checks" |
