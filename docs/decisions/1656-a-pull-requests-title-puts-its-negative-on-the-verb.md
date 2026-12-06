# 1656. A pull request's title puts its negative on the verb

Status: accepted. 2026-12-06, on the Maintainer's ask about how a title states a limit, ruled by the Factory Builder; issue 1654. Extends `docs/decisions/0244-a-pull-requests-title-names-its-area-a-plain-change-and-its-issue.md`.

## Decision

`tools/pr_title.py` refuses, with `title_hidden_negative` and characters only, a title whose phrase puts no, nothing, none, nobody or nowhere right after its first verb, or right after a preposition, in any case. After "let" or "make", the next word is read as the verb. "no-op", a word that only starts with "no", and a preposition after a hyphen are not read. One negative is said once. The patterns and the prepositions are in that file.

It is held where 0244's rule is, on a pull request opened from `NEGATIVE_CUTOVER`, by its `created_at`, a moment after this record merges; a later merge moves it. The desk's command holds it always.

Limits: two negatives in one phrase, "no one" read as a subject, and a garden path are the reviewers' to judge. A negative after the first verb's object ("read lists, then no more") passes. "make sure no" is refused though it can read fine. Idioms such as "at no cost", "by no means" and "in no time" are refused on purpose: each reads plainer rewritten.

## Why

A title such as "read the task files through no link" says "do" and then cancels it, so the reader parses an action and undoes it. Of 300 titles since 0244's cutover, nine had this shape and all read better rewritten; none of the other 291 is refused. A double-negative pattern was tried and dropped: it refused clear titles such as "a row with no author kind".

## Boundaries

| Boundary | Check |
|---|---|
| Each negative word right after the first verb refuses, the verb after "let" or "make" included | `tools/pr_title.py`, `tests/test_tools.py::test_a_title_keeps_its_negative_on_the_verb_from_its_cutover`, mutant: "the verb after let is not read" |
| A negative right after each preposition refuses; one after a word ending in one does not | `tools/pr_title.py`, `tests/test_tools.py::test_a_title_keeps_its_negative_on_the_verb_from_its_cutover`, mutant: "a word ending in a preposition is one" |
| "no-op" and a word that only starts with "no" pass | `tools/pr_title.py`, `tests/test_tools.py::test_a_title_keeps_its_negative_on_the_verb_from_its_cutover`, mutant: "a no-op is a negative" |
| One opened a second before the cutover is not held, one opened at it is; the desk holds it always | `tools/pr_title.py`, `tests/test_tools.py::test_a_title_keeps_its_negative_on_the_verb_from_its_cutover`, mutant: "a title opened at the negative's cutover is not held" |
