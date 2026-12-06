# 1624. A pull request's What changed is flat and short

Status: accepted. 2026-12-06, on the Maintainer's ask that What changed read plainly, ruled by the Factory Builder; issue 1621. Extends `docs/decisions/1601-a-pull-requests-body-is-held-to-350-words.md`.

## Decision

`tools/pr_title.py` refuses, with `what_changed_too_long` and counts only, a What changed of more than `CHANGED_BULLETS`, 4, bullets, a bullet of more than `CHANGED_WORDS`, 35, words, or any nested bullet. A bullet runs from its marker to a blank line; its words are counted as 1601 counts them, words in backticks too, its marker not. A list item indented two columns or more is nested. Comments, thematic breaks and the template's empty items are not bullets.

It is held where 1601's cap is, on a pull request opened from `CHANGED_CUTOVER`, by its `created_at`, a moment after this record merges; a later merge moves it. The desk's `--body FILE` holds it always.

Limits: a paragraph that is not a bullet is not capped here, only by the body's 350 words. Nesting is read by indent, not by CommonMark's columns, so an indented code block reads as nested. A fence is read as lines, one word each, and a bullet that opens one is not counted. The check assumes good faith (as 0215's syntax marks do), so a crafted body passes it: a no-break space after the marker, a marker with its text on the next line, an indented paragraph after a blank line, or bullets in a blockquote or a details block. Whether a bullet leads with its effect is the reviewers' to judge. `harness/draft.py` holds a draft's shape, not this cap.

## Why

The eleven bodies merged before this record gave What changed 4 to 9 bullets of 40 to 150 words: file-first, catalogues of edge cases, nested clauses. The Maintainer found it still convoluted on 12-06. A few short flat bullets make a reader say each change once, as an effect.

## Boundaries

| Boundary | Check |
|---|---|
| Four bullets pass and five refuse, saying only the count | `tools/pr_title.py`, `tests/test_tools.py::test_what_changed_is_flat_and_short_from_its_cutover`, mutant: "the most bullets refuse" |
| A bullet of 35 words passes and one of 36 refuses, backticked words and lines up to a blank one counted | `tools/pr_title.py`, `tests/test_tools.py::test_what_changed_is_flat_and_short_from_its_cutover`, mutant: "a bullet of the most words refuses" |
| A bullet indented two columns or a tab is refused as nested; one column is not | `tools/pr_title.py`, `tests/test_tools.py::test_what_changed_is_flat_and_short_from_its_cutover`, mutant: "a bullet two columns in is flat" |
| A wrapped line that starts with a number such as 1624 runs on, not nested; a thematic break ends a bullet | `tools/pr_title.py`, `tests/test_tools.py::test_what_changed_is_flat_and_short_from_its_cutover`, mutant: "a numbered line always starts a bullet" |
| One opened a second before the cutover is not held, one opened at it is | `tools/pr_title.py`, `tests/test_tools.py::test_what_changed_is_flat_and_short_from_its_cutover`, mutant: "a body opened at the cap's cutover is not held" |
