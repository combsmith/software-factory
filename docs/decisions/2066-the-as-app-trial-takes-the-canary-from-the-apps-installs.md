# 2066. The as-app trial takes the canary from the Apps' installs

Status: accepted. 2026-12-17, the Solution Architect; issue 1991. Holds decision 0113's canary in `tools/trial_as_app.sh`; nothing else changes.

## Decision

| What | Decided |
|---|---|
| The source | The canary is the one repo beyond the Factory's own that `config/apps.json` installs an App on, read under the script's own root. |
| One or none | More than one such repo, or none, refuses every REPO, the canary too, before the key is used. |
| Later | When the data gives the trial-author App an entry of its own, the script reads that entry's installs instead. |

Limits: the trial-author App has no entry of its own, so the other Apps' installs stand in for its own until it has.

## Why

The trial-author App is not in `config/apps.json`, so its grant alone would let a mistyped REPO through. `trials/AGENTS.md` lets only a document, a fixture and the Apps' installs name the canary, so a script reads it as the other trials do, from the installs. Taking one repo of several would guess.

## Boundaries

| Boundary | Check |
|---|---|
| Any repo but the canary is refused, the canary taken by the root and not the working directory | `tests/test_tools.py::AppThreads.test_any_repo_but_the_canary_is_refused_before_the_key_is_used`, `tools/trial_as_app.sh`; mutant: "the App's trial finds the canary by the working directory" |
| Installs on two repos beyond the Factory's own, or none, refuse even the canary | `tests/test_tools.py::AppThreads.test_apps_installed_on_more_than_one_repo_or_none_beyond_the_factory_refuse_even_the_canary`, `tools/trial_as_app.sh`; mutant: "the App's trial takes the first of several repos the Apps are installed on" |
| REPO is neither in the lookup's arguments nor in its environment, though the caller exported a repo | `tests/test_tools.py::AppThreads.test_any_repo_but_the_canary_is_refused_before_the_key_is_used`, `tools/trial_as_app.sh`; mutant: "the App's trial hands an exported repo, REPO in it, to each child" |
| Every App's installs are read, the last App's too | `tests/test_tools.py::AppThreads.test_apps_installed_on_more_than_one_repo_or_none_beyond_the_factory_refuse_even_the_canary`, `tools/trial_as_app.sh`; mutant: "the App's trial skips the last App's installs" |
| Each App's installs are read whole, not its first beyond the Factory's alone | `tests/test_tools.py::AppThreads.test_apps_installed_on_more_than_one_repo_or_none_beyond_the_factory_refuse_even_the_canary`, `tools/trial_as_app.sh`; mutant: "the App's trial takes the first of each App's installs beyond the Factory's own" |
