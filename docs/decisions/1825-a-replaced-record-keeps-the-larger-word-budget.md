# 1825. A replaced record keeps the larger word budget

Status: accepted. 2026-12-09, the Solution Architect's ruling on issue 1780. Extends record 1166.

## Decision

A record whose Status's first paragraph opens "Status: replaced by `" is held to 450 words of Decision and Why. That is the budget of a record that replaces others, whatever the record had when it was accepted. `_budget` in `tools/check_context.py` reads it with the pattern that already frees a replaced record from naming who ruled. Every other part of the budget holds for it as before: the Status, the rows, the cells and the Boundary rows.

Limits: a record accepted under 300 words could hold 450 once replaced. Its Decision and Why are frozen by `tools/check_decisions.py`, which also refuses a new record whose Status says "replaced by". In an export, where that check is skipped, the 450 cap still holds.

## Why

A replacing record over 300 words could never itself be replaced: once its Status said "replaced by", the check held it to 300. Record 1814 met it first, and record 1239 would next. A chain of replacements is the normal life of a rule. Extending 1814 rather than replacing it was rejected: one rule would need two records. Shortening 1814 was rejected: a record is never edited. A flat 450 keeps the check reading one file and no history; a cap rather than an exemption fails closed where the freeze cannot run.

## Boundaries

| Boundary | Check |
|---|---|
| A replaced record passes at 450 words and is refused at 451 | `tests/test_tools.py::Context.test_a_replaced_record_keeps_the_larger_budget`, `tools/check_context.py`; mutant: "a replaced record has the smaller budget" |
| "Replaced" without "by", later in the first paragraph, or in a second paragraph keeps 300 | `tests/test_tools.py::Context.test_a_replaced_record_keeps_the_larger_budget`, `tools/check_context.py`; mutant: "a Status that says replaced anywhere has the larger budget" |
