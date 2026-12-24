# 2456. A runner that only imports the mutants' loader stays in RUNNERS

Status: accepted. 2026-12-23, the Solution Architect; issue 2403. Amends decision 0167's row `gh or git run from Python`, on a stale entry.

## Decision

`tools/check_writes.py` refuses a RUNNERS entry only when its file neither holds a command nor imports `tools/mutants.py`. The import counts whether direct or through a module that imports the loader when imported, as the rule that sends such a file to RUNNERS reads it. No second list is kept.

Limits: a module that imports the loader only inside a function is not counted as an importer, as 0167 and issue 1176 say. An entry kept for the import still lets its file hold gh or git; a command it gains later is not flagged, as for any runner.

## Why

Once `tools/untested.py` hands its last command to its library, it holds no gh or git, yet it imports `tools/mutants.py`. The import rule then requires a RUNNERS entry, and the stale-entry rule refused that same entry, so no form of the file could pass. A second list of loaders' importers was rejected: RUNNERS already names who may import the loader.

## Boundaries

| Boundary | Check |
|---|---|
| A RUNNERS entry that holds no command but imports the loader, itself or through an importer, is kept | `tests/test_tools.py::Writes.test_a_listed_caller_that_reaches_a_new_writer_or_none_fails`, `tools/check_writes.py`; mutant: "a RUNNERS entry that only imports the mutants' loader is refused" |
