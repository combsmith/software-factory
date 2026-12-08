# 1756. A replay may show a review the structure text, off in the committed file

Status: accepted. 2026-12-06, the Solution Architect (SA-9, SA-10); issue 1677. Extends `docs/decisions/0185-a-private-replay-may-switch-on-four-review-approaches-each-off-in-the-committed-configuration.md`.

## Decision

The review block gains a fifth switch, `structure`, true or false. The committed `config/harness.json` gives none, so it is off. It is one approach at a time, as 0185's four are.

Switched on, `answer` in `harness/run.py` adds one text to the Task a review is asked, where the change touches Python. That is where a live Run and a held-out case meet, so the text is read from the head already unpacked. The text is `harness/structure.py`'s, read from the head's Python files.

The text is the author's words. So it is kind `structure`, trust `outside`, and its source is the diff's pusher, as the diff is labelled. It has a room of its own, outside the room the other texts share. The text cuts itself at 12,000 characters and says so; past its room, or past the CLI's one argument, it is left out whole, as an `omitted` row of kind `structure`. `task/1` is unchanged.

The bar is stated before the replay. The switch is turned on only if, on the 40 development cases, the review finds at least two more expected Findings and passes no fewer clean cases. Otherwise the code stays, off.

Limits: nothing stops a committed file from turning the switch on; a pull request does that, as 0185 says. No check holds the bar either: that pull request carries its replay, and a person weighs it.

## Why

A review finds callers and tests by searching text, a turn at a time, and misses what it does not find. A new Task field was rejected: it would change `task/1`, its examples and how texts are shown, for no gain. The diff already shows how a Task carries author content. The bar is set first because the development set is already tuned on, so a smaller gain is noise.

## Boundaries

| Boundary | Check |
|---|---|
| Off by default, the review is asked as it always was | `tests/test_harness.py::test_the_committed_configuration_asks_a_review_once_as_it_always_was`, `harness/passes.py`, mutant: "the structure text is shown by default" |
| On, one more text where Python is touched, `outside`, by the diff's pusher, read from the head through no link | `tests/test_harness.py::test_the_structure_switch_shows_what_a_python_change_touches_as_the_authors_text`, `harness/run.py`, mutant: "the structure text is trusted as a Role's" |
| Past its room or the CLI's argument, it is left out and said | `tests/test_harness.py::test_the_structure_switch_shows_what_a_python_change_touches_as_the_authors_text`, `harness/run.py`, mutant: "a structure text that takes the CLI's argument past its bound is shown" |
| A switch harness/1 refuses, or two at once, is refused | `tests/test_harness.py::test_the_structure_switch_shows_what_a_python_change_touches_as_the_authors_text`, `harness/passes.py`, mutant: "a structure switch harness/1 refuses is read" |
