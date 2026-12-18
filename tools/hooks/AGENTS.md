# tools/hooks/

The session hooks `.claude/settings.json` runs, and `make.py`, which runs a make target for them. The rules of every
tool, the hooks among them, are in `tools/AGENTS.md`; these are the hooks' own. A hook change is tried live only once it
is on the main checkout's branch: a session runs that copy, wherever it started.

| Rule | Held by |
|---|---|
| Each command in `.claude/settings.json` runs the main checkout's copy of its hook, wherever the session started | `tests/test_hooks.py::test_every_hook_runs_the_main_checkouts_copy_wherever_the_session_started` |
| The main checkout is the first `git worktree list` names; where it has no copy, the project folder's runs, and where neither has, a line says so | `tests/test_hooks.py::test_every_hook_runs_the_main_checkouts_copy_wherever_the_session_started` |
| `make checks` is not run again, after an edit or at a stop, at the state it last passed at: what `tools/walk.py` lists, the index, HEAD and origin's main | `tests/test_hooks.py::test_any_change_the_checks_could_read_runs_them_again` |
| Every gh command the hook reads, but a known read or local one, is a write made as the Maintainer | `tests/test_hooks.py::test_every_gh_command_but_a_known_read_is_a_write_made_as_the_maintainer` |
| A session's dispatch of the release workflow in the Factory's home is refused, whoever the account; one it cannot read is the release's | `tests/test_hooks.py::test_a_session_never_dispatches_the_release_workflow_whoever_it_is` |
| Of the commands the hook reads, the machine user's one write is the hand approval `_approval` reads, the whole of its command | `tests/test_hooks.py::test_the_machine_users_one_write_is_the_delegated_hand_approval_alone_in_its_command` |
| A state that reads differently after the run, or cannot be read, skips nothing | `tests/test_hooks.py::test_only_a_pass_whose_state_held_through_the_run_is_written_down`, `tests/test_hooks.py::test_a_record_or_a_state_that_cannot_be_read_skips_nothing` |
