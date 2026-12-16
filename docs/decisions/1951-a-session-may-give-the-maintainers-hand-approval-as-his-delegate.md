# 1951. A session may give the Maintainer's hand approval as his delegate

Status: accepted. He ruled 2026-12-14 (relayed), confirmed 2026-12-16: "You are handling handling [sic] PR approvals for me, proceed". Shaped by the Solution Architect. Amends 0198's "The Maintainer's own approval" and "What a session does"; 0052's Kernel rule, 0005, 0191, 0241 stand.

## Decision

| What | Decided |
|---|---|
| The delegation | A session may give 0198's hand approval for the Maintainer, as the machine user through gh. It is his act: no Run, no Effect, no Lens verdict. |
| What it covers | Only a pull request the last pass read as `model_lens_input_needs_person` at the head approved, `verify` green, no thread open. One approval a head. |
| Who approves | A session that did not write the change, once another model family's read is triaged. 0052's "can't approve your own pr" loses its human read here: a model judges the Lens's inputs. |
| What stays his | `path_needs_person`; a Release that cannot approve; a change to `tools/hooks/identity.py`, this record, the skill's section, `config/controller.json`, `config/defaults.json` or `config/hooks.json`; the sign-in. |
| The one write | A review approving one named commit in the Factory's home, the whole of its command. `_approval` in `tools/hooks/identity.py` holds the form. `gh pr review` is now a write, for every account. |
| The trace | The review's body opens with `APPROVAL_OPENS`. The Builder's log, outside this repo, holds each approval; no check reads it. |
| The credential | gh's keyring holds the login, by his own sign-in. A session never shows it, and stops on `write_unmatched`. |
| Unchanged | The Kernel counts no machine-user approval here (0052); reconciliation (0241) and rotation (0198) stand. |

Limits: the hook is a helper (0041). It reads no condition above: the session alone holds them. A write gh gives no kind still passes alone (issue 1949), and `GH_PAGER=cat gh pr review` now refuses, `identity_set_in_command`. 0198's Boundary "a session approving nothing" now excepts this case. His "proceed" kept the keyring login and the rotation rule.

## Why

Hand pull requests waited hours; he asked: "Your review and approval is equivalent to mine and is much faster." The identity hook refused the machine user every write. Passing each was rejected: 0005 gives that account the approval alone.

## Boundaries

| Boundary | Check |
|---|---|
| As the machine user, the approval of one commit of a pull request here passes | `tests/test_hooks.py::test_the_machine_users_one_write_is_the_delegated_hand_approval_alone_in_its_command`, `tools/hooks/identity.py`; mutant: "the machine user's delegated hand approval is refused" |
| The approval is the whole of its command: beside it a read, a write, a script, a redirection or a variable refuses | `tests/test_hooks.py::test_the_machine_users_one_write_is_the_delegated_hand_approval_alone_in_its_command`, `tools/hooks/identity.py`; mutant: "a write the hook gives no kind rides beside an approval as the machine user" |
| `gh pr review` is refused: it names no commit | `tests/test_hooks.py::test_an_approval_written_any_other_way_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "the machine user approves by gh pr review, which names no commit" |
| A field read from a file, or any other option, before `api` or after, refuses | `tests/test_hooks.py::test_an_approval_written_any_other_way_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "an approval's fields may be read from a file" |
| A commit not written as forty hex digits, or another event, refuses | `tests/test_hooks.py::test_an_approval_written_any_other_way_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "an approval names a commit in any spelling" |
| A body that does not open with the delegate's words refuses | `tests/test_hooks.py::test_an_approval_written_any_other_way_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "an approval's body need not open with the delegate's words" |
| A pull request of any repository but the Factory's home, or an origin that names another or cannot be read, refuses | `tests/test_hooks.py::test_an_approval_of_another_repository_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "an approval of another repository passes as the machine user" |
| A host other than github.com, in the environment, refuses | `tests/test_hooks.py::test_the_machine_users_one_write_is_the_delegated_hand_approval_alone_in_its_command`, `tools/hooks/identity.py`; mutant: "an approval goes to whichever host the environment names" |
| A word the shell would change (a variable, a substitution, a brace or a glob) refuses | `tests/test_hooks.py::test_an_approval_written_any_other_way_is_refused_as_the_machine_user`, `tools/hooks/identity.py`; mutant: "a word the shell would change is read as an approval" |
| The skill's section is held word for word | `tests/test_release.py::test_when_the_factory_cannot_approve_the_skill_leaves_the_approval_to_the_maintainers_hand_and_runs_nothing`, `.claude/skills/cut-a-release/SKILL.md`; mutant: "the skill lets a session approve a change to the delegation" |
