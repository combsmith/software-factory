# 2030. The closed-list trial records the Factory's own repo

Status: accepted. 2026-12-16, the Solution Architect, the Maintainer taking the ruling; issue 2025. Amends decision 0113's row "Which trials may", as decision 0173 did; nothing else changes.

## Decision

| What | Decided |
|---|---|
| Which trials may | `TRIALS_OF_THE_FACTORY` in `tools/check_trials.py` names P-30, P-63 and P-103 alone. |
| P-103 | A read-only walk of this repo's closed pull requests past the 1,000th, through the Maintainer's login. `trials/P-103.json` holds it. |
| Held as before | Every rule for a fixture of the canary holds P-103's, with this repo in the canary's place. |

Limits: each walk's node asks `number` alone, so the fixture fits one review; past the 1,000th node, only the port's own check at run time holds the order. The five walks not kept whole are stated on the trial's page.

## Why

Issue 2025 raises the closed list's bound past 1,000 nodes only if GitHub serves them, and asks a trial first. The canary holds fewer than 100 closed pull requests (P-102), so only this repo can show it. A slice by updated time was the fallback had the list stopped at 1,000.

## Boundaries

| Boundary | Check |
|---|---|
| P-103 recorded on this repo holds, and recorded on the canary is refused | `tests/test_tools.py::Trials.test_the_closed_list_trial_records_the_factorys_own_repo`, `tools/check_trials.py`; mutant: "the closed-list trial is no trial of the Factory" |
