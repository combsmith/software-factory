# 1484. A trial of a vendor's API records no repo, as one of its CLI does

Status: accepted. 2026-12-02, the Factory Builder; issue 1065. Extends record 0033, whose trial rules record 1416 keeps.

## Decision

A trial that asks a vendor's API and not GitHub records `repo` as null, and every request of it asks as `subscription`, exactly as a trial of a vendor's CLI does. The check is unchanged: `repo` is null exactly when every request asks as `subscription`, whatever surface of the vendor was asked.

`_askers` in `tools/check_trials.py` and `repo` in `schemas/trial.schema.json` hold the exact forms.

Limits:
- The fixture does not say whether a CLI or an API was asked; the asker's name says it in words.
- `subscription` names any credential of the vendor's, a key of a resource as well as a person's login.

## Why

Trials P-74, P-75 and P-76 asked Azure's API from the desk, ran in no repo, and recorded `repo: null` with every request as `subscription`. Record 0033 named only a vendor's CLI, so the fixtures followed a rule no record stated. A separate asker kind for an API was rejected: it would change the schema and every check of it for a difference the asker's name already records.

## Boundaries

| Boundary | Check |
|---|---|
| A fixture with a null repo asks as `subscription` alone, whether of a CLI or an API | `tests/test_tools.py::Trials.test_a_null_repo_goes_with_a_subscription_and_nothing_else`, `tools/check_trials.py`, mutant: "a fixture with no repo may ask as anyone" |
| A fixture of a repo never asks as `subscription` | `tests/test_tools.py::Trials.test_a_credential_in_a_fixture_is_caught`, `tools/check_trials.py`, mutant: "a subscription may ask in a fixture of a repo" |
