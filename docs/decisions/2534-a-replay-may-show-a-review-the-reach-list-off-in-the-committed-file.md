# 2534. A replay may show a review the reach list, off in the committed file

Status: accepted. 2026-12-25, the Solution Architect, issue 2310. Amends decision 0185's switch row and extends decision 1756: a sixth switch.

## Decision

The review block gains a sixth switch, `reach`, true or false. The committed `config/harness.json` gives none, so it is off. It is one approach at a time, as 0185's four and 1756's are.

Switched on, `answer` in `harness/run.py` adds one text to the Task a review is asked: decision 2313's list of what the change reaches, by pointer alone, read from the head already unpacked. The Role opens each entry with its read tools.

The text is kind `reach`, trust `outside`, by the diff's pusher, as the diff is labelled. Its room is what the CLI's one argument leaves. The selector drops an entry past it whole and names it, so the Task is never too large. With no room for a word, or any fault in making the list, the Task is asked as it was.

Only with the text, the review is told, after its instructions, to read each listed entry before it judges PR-3 or PR-6, to judge neither met while one is unread, and never to guess a dropped one. The words are `REACH_FIRST` in `harness/run.py`.

One stderr line counts each list: `harness.run: reach given= dropped=`. Nothing else reads it.

Limits: nothing enforces the reads, as with `read_head`; a replay measures whether the list moves recall. Turning it on takes its own pull request and a full replay, as 0185 says. No check holds that a Run's log is kept.

## Why

The review finds tests and mutants by searching, a turn at a time, and misses what it does not find. Pointers cost little room and leave the reading to the Role, which holds the read tools (decision 0138). Bodies were rejected for the review: the head is there to read. Taking the argument's remaining room keeps issue 2295's ruling, never too large, in this step.

## Boundaries

| Boundary | Check |
|---|---|
| Off by default, the review is asked as it always was | `tests/test_harness.py::test_the_committed_configuration_asks_a_review_once_as_it_always_was`, `harness/passes.py`, mutant: "the reach list is shown by default" |
| On, one text more, by pointer, `outside`, by the diff's pusher | `tests/test_harness.py::test_the_reach_switch_lists_what_the_change_reaches_by_pointer_as_the_authors_text`, `harness/run.py`, mutant: "the reach list names the Role, not the pusher" |
| Its room is what the argument leaves; an entry past it is dropped and named | `tests/test_harness.py::test_the_reach_switch_lists_what_the_change_reaches_by_pointer_as_the_authors_text`, `harness/run.py`, mutant: "the reach list's room is one more than the argument leaves" |
| With no room or a fault, the Task is asked as it was | `tests/test_harness.py::test_the_reach_switch_lists_what_the_change_reaches_by_pointer_as_the_authors_text`, `harness/run.py`, mutant: "a fault in the reach selector fails the Run" |
| The words come only with the text | `tests/test_harness.py::test_the_reach_switch_lists_what_the_change_reaches_by_pointer_as_the_authors_text`, `harness/run.py`, mutant: "an empty reach list is shown with its words" |
| A switch harness/1 refuses, or two at once, is refused | `tests/test_harness.py::test_each_switch_asks_as_its_approach_says`, `harness/passes.py`, mutant: "a reach switch harness/1 refuses is read" |
