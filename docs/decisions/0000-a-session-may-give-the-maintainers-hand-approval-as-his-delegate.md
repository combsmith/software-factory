# 0000. A session may give the Maintainer's hand approval as his delegate

Status: accepted. The Maintainer's ruling of 2026-12-14, as the Factory Builder relayed it, shaped by the Solution Architect. It amends 0198's rows "The Maintainer's own approval" and "What a session does"; 0005, 0052, 0191 and 0241 stand.

## Decision

| What | Decided |
|---|---|
| The delegation | A session may give 0198's hand approval for the Maintainer, as the machine user through gh. It is his act by a delegate, outside the Factory: no Run, no Effect, no Lens verdict. |
| What it covers | Only a pull request the last pass read as `model_lens_input_needs_person` at the head approved, with `verify` green and no thread open. One approval a head. |
| Who approves | A session that did not write the change, once another model family's read of that head is triaged. 0052's "can't approve your own pr" loses its human read here: a model judges the Lens's inputs. |
| What stays his | `path_needs_person`; a Release that cannot approve, its Pause and rollback; a change to `tools/hooks/identity.py`, this record, the skill's section, `config/defaults.json` or `config/hooks.json`; the sign-in; the token's rotation. |
| The one write | An approving review of one named commit, alone in its command. `_approval` in `tools/hooks/identity.py` holds the form, and the hook refuses any other write as the machine user. |
| The trace | The review's body opens with `APPROVAL_OPENS`, which his own approvals never carry. The Builder's log, outside this repo, holds each approval; no check reads it. |
| The credential | The login is in gh's keyring by his own sign-in. A session never shows it or sets it in the environment, and stops on `write_unmatched`. |
| Unchanged | The Kernel counts no machine-user approval of these paths (0052), and reconciliation reads this one as before (0241). Rotation on any alert stands; no session rotates (0198). |

Limits: the hook reads words and is a helper (0041); the ruleset and the reconciliation enforce. It cannot tell which pull request waits for a person, or who wrote it. Still his to rule: a token that only approves here in place of the keyring login, and whether an alert matched to a delegate's approval asks for rotation.

## Why

Hand pull requests waited hours on one person, and he asked the session to approve for him: "Your review and approval is equivalent to mine and is much faster." The identity hook refused every write as the machine user. A pass for every such write was rejected, since 0005 gives that account the approval and nothing else. A second model Lens would restore an independent judge (0052).

## Boundaries

| Boundary | Check |
|---|---|
| As the machine user, the approval of one commit of a pull request here passes | `tests/test_hooks.py::test_the_machine_users_one_write_is_the_delegated_hand_approval_alone_in_its_command`, `tools/hooks/identity.py`; mutant: "the machine user's delegated hand approval is refused" |
| Beside any other write the command is refused whole, as with a token in the environment | `tests/test_hooks.py::test_the_machine_users_one_write_is_the_delegated_hand_approval_alone_in_its_command`, `tools/hooks/identity.py`; mutant: "the machine user makes any write that stands after an approval" |
| `gh pr review` is refused: it names no commit | `tests/test_hooks.py::test_an_approval_written_any_other_way_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "the machine user approves by gh pr review, which names no commit" |
| A field read from a file, or any other option, refuses | `tests/test_hooks.py::test_an_approval_written_any_other_way_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "an approval's fields may be read from a file" |
| A commit not written as forty hex digits, or another event, refuses | `tests/test_hooks.py::test_an_approval_written_any_other_way_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "an approval names a commit in any spelling" |
| A body that does not open with the delegate's words refuses | `tests/test_hooks.py::test_an_approval_written_any_other_way_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "an approval's body need not open with the delegate's words" |
| Another repository's pull request, or an origin that cannot be read, refuses | `tests/test_hooks.py::test_an_approval_of_another_repository_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "an approval of another repository passes as the machine user" |
| The skill's section is held word for word | `tests/test_release.py::test_when_the_factory_cannot_approve_the_skill_leaves_the_approval_to_the_maintainers_hand_and_runs_nothing`, `.claude/skills/cut-a-release/SKILL.md`; mutant: "the skill lets a session approve a change to the delegation" |
