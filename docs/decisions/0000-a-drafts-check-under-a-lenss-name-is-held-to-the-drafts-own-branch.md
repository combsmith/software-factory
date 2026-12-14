# 0000. A draft's check under a Lens's name is held to the draft's own branch

Status: accepted. 2026-12-14, the Solution Architect, on trial P-99. Narrows the filter the fork's row of `docs/decisions/0217-while-the-draft-the-factory-opened-fails-its-checks-the-issue-admits-another-implementing-run.md` asks for.

## Decision

`adapters/draft_checks.py` holds such a check to the draft's branch before the Kernel's reading. The Kernel is unchanged.

| What | Decided |
|---|---|
| Which checks | Only one that carries a required deterministic Lens's check name. No other is judged by its branch: the suite code scanning's default setup starts names none. |
| Another branch | A check whose suite names another branch than the draft's head ref is left out, whatever App reported it. The draft's own decides; with none listed the Lens is pending. |
| No branch | A suite that names no branch, or a branch or head ref that cannot be read, leaves `checks` null. |
| The query | `adapters/checks.py` holds a second query, its first with each suite's branch, as P-99 sent it. A caller chooses between the two and gives no text. The first stays as the trials recorded it: a fixture is never rewritten. |

Limits:

- A fork's branch of the draft's name is unproven: P-99 asked no fork, and that trial stays owed. A work branch's name has a known shape, so an outsider can choose it. Decision 0242 bounds what a round so added costs.
- A Lens is told by branch only if a `pull_request` workflow runs it. Another App's suite is one to the commit and keeps the first branch that held it.
- P-99 did not observe `verify` itself, a re-run, a renamed or deleted branch, or a running suite.

## Why

A commit's rollup lists the checks every pull request of the repo started on that commit (trial P-99). Decision 0217 admits another implementing Run while the Factory's draft fails its checks, so another pull request's failing check under a Lens's name would add an unearned round. P-99 failed the wider filter first ruled, over every check: default setup's suite names no branch, so every draft's `checks` would be null.

## Boundaries

| Boundary | Check |
|---|---|
| A check under a Lens's name on another branch is left out | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/draft_checks.py`; mutant: "another pull request's check under a Lens's name is read as the draft's" |
| One whose suite names no branch leaves `checks` null | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/draft_checks.py`; mutant: "a Lens's check whose suite names no branch is left out" |
| A branch's name is a text | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/draft_checks.py`; mutant: "a branch's name of another type is compared" |
| An empty name is no branch | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/draft_checks.py`; mutant: "a branch with an empty name is another's" |
| A check under no Lens's name is not judged by its branch | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/draft_checks.py`; mutant: "a check under no Lens's name is judged by its branch" |
| Every required Lens's checks are held to the branch | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/draft_checks.py`; mutant: "only the first Lens's checks are held to the branch" |
| A draft whose head ref cannot be read leaves `checks` null | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/draft_checks.py`; mutant: "a draft whose branch cannot be read has its checks read" |
| Each check is judged by its own node | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/draft_checks.py`; mutant: "a check with no node beside it is read past" |
| The checks are held to the branch before they are judged | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/draft_checks.py`; mutant: "a draft's checks are judged before they are held to its branch" |
| A draft's read asks the branches | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/draft_checks.py`; mutant: "a draft's checks are read with no branch asked" |
| No other read asks them | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/checks.py`; mutant: "every read of the checks asks the branches" |
| Only `True` asks them | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/checks.py`; mutant: "any word of a caller's asks the branches" |
| The second query is P-99's | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/checks.py`; mutant: "the second query asks no branch" |
| A read that asks the branches sends the second query | `tests/test_adapters.py::test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch`, `adapters/checks.py`; mutant: "a draft's read sends the first query" |
