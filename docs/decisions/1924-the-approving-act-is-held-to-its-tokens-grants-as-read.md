# 1924. The approving act is held to its token's grants as read

Status: accepted. 2026-12-14, the Solution Architect ruled; issue 1018. Amends decision 0184's "What it leaves out" row: the approving act is now held, to its token's grants.

## Decision

| What | Decided |
|---|---|
| The record | `config/machine-user.json`'s `token` holds the grants the org owner read in the browser on 2026-12-14, and how they are read again at rotation. Issues read was granted later that day, as he reported. The schema refuses a write beyond pull requests. |
| The hold | Each request the approving act can reach is held to those grants, each at its level, as 0184 holds each minted token. |
| The gap | Two grants the act's reads take, actions and checks read, are owed, not ruled: eight of its requests need them. A new gap fails the test, and so does an owed one that is closed. |
| The reach | The token reaches every repo the machine user can reach; 0055 and design 4.9 say this repo alone. It is recorded as read, not approved, held as owed. Issue 1018 holds the choice: narrow it, or amend 0055. |

`config/credential-ages.json` keeps dates only (0101). Limits: whether the token gains the owed grants, and what the act does for a private Consumer, are undecided.

## Why

No file said what the approving token may do, so a read added to the act was checked against nothing. The API answers 404 to a user's login, so the grants were read in the browser. Widening the token, or narrowing its reach, is the Maintainer's call, so the gap is recorded and held exactly.

## Boundaries

| Boundary | Check |
|---|---|
| Each request the act reaches is held to its token's grants, with the gap and the reach owed exactly | `tests/test_token_needs.py::TokenNeeds.test_the_approving_act_is_held_to_its_tokens_grants`, `config/machine-user.json`; mutant: "the approving token holds only a read of pull requests" |
| The grants were read after the token's last rotation | `tests/test_token_needs.py::TokenNeeds.test_the_tokens_grants_were_read_after_its_last_rotation`, `config/machine-user.json`; mutant: "the approving token's grants were read before its last rotation" |
| The token's schema refuses a write beyond pull requests, an organization one among them | `tests/test_tools.py::Apps.test_what_the_machine_user_may_never_hold_has_a_counter_example`, `schemas/machine-user.schema.json`; mutant: "the approving token may write any repository permission" |
