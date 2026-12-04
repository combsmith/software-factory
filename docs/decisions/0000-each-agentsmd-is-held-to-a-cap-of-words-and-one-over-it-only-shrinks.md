# 0000. Each AGENTS.md is held to a cap of words, and one over it only shrinks

Status: accepted. 2026-12-04, the Solution Architect; issue 1553. Extends `docs/decisions/0013-context-is-part-of-the-product.md`.

## Decision

`tools/check_context.py` holds the root AGENTS.md to 800 words and a directory's to 400, counted as a record's budget counts them. The 60 and 40 line limits and the width of 260 stay.

A file over its cap when the cap came in is listed in `SHRINKING` with its count then as its own ceiling. It may shrink, never grow past that count. Once within the cap it must leave the list, so that it cannot grow back. The harness's two files leave it only by a hand pull request.

Limits: a listed file may grow back to its listed count after a trim that leaves it over the cap. A listed path with no file is not caught. Words are counted, not clarity.

## Why

Ten directory files sat at the 40-line limit with lines near 260 characters, so the line limit no longer bounded them: 13 were over 400 words, the longest 953. An agent reads them on every task in that directory. Trimming all 13 first was rejected, since each trim is its own review; a ceiling per file stops the growth now and lets trims follow one at a time.

## Boundaries

| Boundary | Check |
|---|---|
| A directory's AGENTS.md of 401 words is refused and one of 400 passes; a pipe is no word | `tools/check_context.py`, `tests/test_tools.py::test_an_agents_file_is_held_to_its_words_and_a_listed_one_only_shrinks`, mutant: "an AGENTS.md at its cap of words refuses" |
| The root AGENTS.md passes at 800 words and is refused at 801 | `tools/check_context.py`, `tests/test_tools.py::test_an_agents_file_is_held_to_its_words_and_a_listed_one_only_shrinks`, mutant: "the root AGENTS.md is held to a directory's cap" |
| A listed file passes at its listed count and is refused one word past it | `tools/check_context.py`, `tests/test_tools.py::test_an_agents_file_is_held_to_its_words_and_a_listed_one_only_shrinks`, mutant: "a listed AGENTS.md is held to the cap, not its count" |
| A listed file at or under the cap is refused until it leaves the list | `tools/check_context.py`, `tests/test_tools.py::test_an_agents_file_is_held_to_its_words_and_a_listed_one_only_shrinks`, mutant: "a listed AGENTS.md at its cap stays listed" |
