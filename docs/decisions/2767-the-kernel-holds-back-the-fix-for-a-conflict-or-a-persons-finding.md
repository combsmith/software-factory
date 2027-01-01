# 2767. The Kernel holds back the fix for a conflict or a person's Finding

Status: accepted. 2027-01-01, the Solution Architect and the Factory Builder; issue 2735. Extends decision 2736, meeting its first Limit. Amends 0216's rows of causes (now three) and of where the Factory's items rest, and 0221's row "The Hold" and Boundary rows.

## Decision

`kernel/decide.py` wants the author Role's `fix-findings` in `addressing` for a failed check, an open Finding or a failed criterion alone. A conflict and a person's Finding admit no Run, on the Factory's own pull request too.

| What | Decided |
|---|---|
| A person's Finding | Outcome `nothing`, attention `needs_you`: it waits for a person |
| A conflict | Outcome `nothing`, attention `failed` |
| A Run in flight | No ceiling holds the item for these two: no Run is wanted (decision 0216). A fix in flight is not applied, save a failed check's when a person's Finding arrives |
| The read step's stops | `human_finding_not_built` and `conflict_not_built` stay, for a Decision a pass read late |
| The simulator | The Factory's own item rests on a person for these two, and a person's mend resolves that person's own threads |

Limits:
- Attention `failed` never goes stale, so a conflict on the Factory's own pull request calls nobody until issue 2766. Until it clears, it also ends every brake's Hold, `run_needs_person`, `approver_is_author_or_last_pusher` and `description_edited_after_approval`, and their calls. It already did so on anyone else's pull request. Issue 2766 lands before `author_role` is named, by the Factory Builder's ruling (as decision 0216's issue 824).
  No conflict asks for a Run now, so seven rows of `lifecycle/pull_request.json` stay unreached in `tests/test_transitions.py` until issue 2723, all by `platform`. `UNREACHED`: `held` to `converged` and `adjudicating`. `HOLDS_UNREACHED`: `verifying` to `held` at `max_runs_per_item`; `verifying`, `adjudicating`, `converged` and `queued` to `held` at `max_environment_runs_per_item`.
- A person's Finding waits until the port for a person's text lands (issue 2734).

## Why

The Harness builds no fix for either reason (decision 2736), so each admission ended at the read step and spent a dispatch each pass, until the bounds held the item. A Hold with a reason of its own for a conflict was left out: no pull request the Factory opened exists yet.

## Boundaries

| Boundary | Check |
|---|---|
| A conflict admits no fix, on the Factory's own pull request too | `tests/test_decide.py::Content.test_a_conflict_admits_no_fix_until_one_is_built`, `kernel/decide.py`; mutant: "a conflict admits the author's fix" |
| A person's Finding waits for a person with no fix | `tests/test_decide.py::HumanControl.test_a_writers_request_for_changes_does_not_converge`, `kernel/decide.py`; mutant: "a person's Finding admits the author's fix" |
| The Factory's own item rests on a person for these two alone | `tests/test_simulator.py::Simulation.test_the_factorys_own_item_waits_for_a_person_on_what_no_fix_is_built_for`, `sim/world.py`; mutant: "the Factory's own item waits for a person on a failed check" |
| A person's mend resolves that person's own threads | `tests/test_simulator.py::Simulation.test_the_factorys_own_item_waits_for_a_person_on_what_no_fix_is_built_for`, `sim/world.py`; mutant: "a person's mend leaves their own thread open" |
