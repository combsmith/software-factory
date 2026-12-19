# 2226. An issue's Hold or hands-off label agrees with its timeline, or defers

Status: accepted. The Solution Architect's ruling of 2026-12-18 on issue 2199, "adapters: cross-check an issue's labels against its timeline's label events". It extends decision 0232's fourth Boundary row and record 2197's rows on the second read.

## Decision

| What | Decided | Because |
|---|---|---|
| The check | `adapters/issues.py`'s `_stood` holds each of `factory:hold` and `factory:hands-off` on the issue just where its timeline's last event for it applied it, in a timeline read whole | Two reads of the issue that agree do not show its timeline is fresh: a stale last page could drop a Hold both reads show |
| On a disagreement | Read once more as a move by record 2197's second read, held to the first read's time and label events; a disagreement then, or a Hold or hands-off seen before with no event, gives null and defers | The issue reads are never trusted over the timeline, nor the timeline over them |
| Which labels | Only those `kernel/issue.py`'s `stands` reads | A rename or a delete of another label leaves no event, so asking it would defer for nothing; one of these two renamed or deleted defers, which fails safe until a person labels again |
| Where | In the port alone, no Kernel change | Decision 0214's pattern; 0232 lets the Controller ask no other new Kernel function |

## Why

Under 0232 and 2197 an issue whose two reads agreed was told from whatever timeline lay between them. A Hold placed as the last page was served stale reached neither `label_events` nor the Kernel, and the pull request could be approved under it. This record adds the cross-check to 0232's fourth Boundary row and to 2197's second read; nothing else of either changes.

## Boundaries

| Boundary | Check |
|---|---|
| A Hold or hands-off on the issue that its timeline's last event for it did not apply is read once more, and refused if it stands | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "a Hold on an issue its timeline never applied is told" |
| A Hold or hands-off off the issue whose timeline's last event for it applied it is read once more, and refused if it stands | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "a Hold its timeline applied, off the issue, is told" |
| A label `stands` does not read is not checked against the timeline | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "a label outside the Kernel's set defers" |
| A timeline read short is not checked against the issue's labels, and is read once | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "a timeline read short is checked against the issue's labels" |
| A disagreement read again is refused if older than the first read, or if its label events do not begin with the first read's | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "a disagreement is read again as if unseen" |
| A Hold or hands-off a read before saw on the issue, off it at the read again with no event for it, is refused | `tests/test_adapters.py::test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone`, `adapters/issues.py`, mutant: "a Hold read before and gone with no event is told" |
