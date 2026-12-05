# 1601. A pull request's body is held to 350 words

Status: accepted. 2026-12-05, the Solution Architect; issue 1600. Extends `docs/decisions/0246-a-pull-requests-body-keeps-the-templates-shape.md`.

## Decision

`tools/pr_title.py` refuses a body of more than `BODY_WORDS`, 350 words, with `body_too_long`, printing the counts only. A word is counted as record 1166 counts one. Everything but HTML comments, ended as a renderer ends them, is counted: headings, fenced code, the protected-edit line and any `<details>` block, since the squash message takes them all.

It is held where 0246's shape is, by the commits job from the base, on a pull request opened from `WORDS_CUTOVER`, by its `created_at`. That moment comes after this record merges, so no body approved before the cap is caught; a later merge moves it. The desk's `--body FILE` prints the count.

Limits: a comment's marks are found anywhere, a fence's too. `harness/draft.py` holds a draft's shape, not its words, until the Harness opens drafts. Words are counted, not clarity.

## Why

The last 60 merged bodies ran a median of 557 words; only 5 were at or under 350. Every reader and every later agent pays for them. A cutover on open pull requests was rejected: an approved body edited to fit is held until a person approves again (record 0140).

## Boundaries

| Boundary | Check |
|---|---|
| A body of 350 words passes and one of 351 refuses, saying only its counts | `tools/pr_title.py`, `tests/test_tools.py::test_a_body_is_held_to_its_words_from_its_cutover`, mutant: "a body at the most refuses" |
| A comment's words are not counted, across lines or left open, nor a run with no letter or digit; a fence and a details block are | `tools/pr_title.py`, `tests/test_tools.py::test_a_body_is_held_to_its_words_from_its_cutover`, mutant: "a comment's words are counted" |
| One opened a second before the cutover is not held to its words, one opened at it is, on both events | `tools/pr_title.py`, `tests/test_tools.py::test_a_body_is_held_to_its_words_from_its_cutover`, mutant: "a body opened at its words' cutover is not held" |
| The desk's command refuses a long body and prints its count | `tools/pr_title.py`, `tests/test_tools.py::test_the_desk_checks_a_bodys_file`, mutant: "the desk does not hold a body to its words" |
