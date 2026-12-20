# 2356. An imported dotted name is charged the bytes of each prefix it builds

Status: accepted. 2026-12-20, the Solution Architect, adopted by the Factory Builder, issue 2317 (part of issue 2310). Extends decision 2313, under the token charges of issues 1725 and 1868.

## Decision

Before `ast.parse`, `harness/structure.py` charges each part of a dotted name in an import a token for each JOIN bytes of the name up to that part, each byte as WIDE_JOIN once a part is not ASCII. The charge counts against the file's tokens and the head's, as every other charge does. A file past either is refused as too many tokens, which the reach selector counts as its own bound. The review's structure text parses through the same function.

| What | Decided |
|---|---|
| Charged | Each name after a dot, from `import` or `from` to the line's NEWLINE |
| A combining mark | Python 3.9 to 3.11 end a NAME at one, as an ERRORTOKEN: a piece where the last ended goes on with its part, charged as on 3.12 |
| Not charged beyond its tokens | A dotted name in any other statement, whose parse grows with its length alone |
| JOIN | 256 bytes, so an ordinary import is charged nothing more |
| WIDE_JOIN | 8: Python then holds each character as 4 bytes and again as UTF-8, at most 8 bytes for each byte of the source |

Limits: a `from` that starts no import, as in `yield from a.b`, and a statement after `;` on an import's line are charged too, an overcharge only. The largest name admitted still grows the parse by about 133 MiB, measured on Python 3.9 and 3.12, less than other texts within FILE_TOKENS hold; a name not ASCII, about 81 MiB.

## Why

Python's parser builds each prefix of an imported dotted name as a new string, all held until the name is done. One name continued over k backslash lines then costs memory as k squared: 8,000 parts took 1,176 MiB within 48,000 tokens. Refusing a continued line was rejected, since ordinary code continues lines and other statements were measured to grow linearly.

## Boundaries

| Boundary | Check |
|---|---|
| An imported name too large is refused before `ast.parse` | `tests/test_harness.py::Structure.test_each_part_of_an_imported_dotted_name_is_charged_the_bytes_of_the_name_so_far`, `harness/structure.py`; mutant: "an imported dotted name's parts cost nothing beyond a token" |
| Each part is charged the whole name so far | `tests/test_harness.py::Structure.test_each_part_of_an_imported_dotted_name_is_charged_the_bytes_of_the_name_so_far`, `harness/structure.py`; mutant: "an imported dotted name is charged only its last part" |
| A name after `from` is charged | `tests/test_harness.py::Structure.test_each_part_of_an_imported_dotted_name_is_charged_the_bytes_of_the_name_so_far`, `harness/structure.py`; mutant: "a dotted name after from is charged nothing" |
| A dotted name outside an import is not charged | `tests/test_harness.py::Structure.test_each_part_of_an_imported_dotted_name_is_charged_the_bytes_of_the_name_so_far`, `harness/structure.py`; mutant: "every dotted name is charged as an import's" |
| The statement after an import is not charged | `tests/test_harness.py::Structure.test_each_part_of_an_imported_dotted_name_is_charged_the_bytes_of_the_name_so_far`, `harness/structure.py`; mutant: "an import charges the statements after it" |
| A name not ASCII is charged 8 bytes a byte, from its first such part on | `tests/test_harness.py::Structure.test_each_part_of_an_imported_dotted_name_is_charged_the_bytes_of_the_name_so_far`, `harness/structure.py`; mutant: "an imported name not ASCII is charged as ASCII" |
| The next name is charged as ASCII again | `tests/test_harness.py::Structure.test_each_part_of_an_imported_dotted_name_is_charged_the_bytes_of_the_name_so_far`, `harness/structure.py`; mutant: "a name after one not ASCII is charged as wide" |
| A part split at a combining mark is charged as one part | `tests/test_harness.py::Structure.test_each_part_of_an_imported_dotted_name_is_charged_the_bytes_of_the_name_so_far`, `harness/structure.py`; mutant: "a combining mark starts a new part" |
