# 2352. The reach head is read through the held task folder

Status: accepted. 2026-12-20, the Solution Architect, adopted by the Factory Builder; issue 2345. Extends decision 2344, lifting its limit that the selector opens the head by its path; the flag stays off until issue 2295's third part.

## Decision

| What | Decided |
|---|---|
| The selector | `harness/reach.py`'s `select` takes `at`, a folder's descriptor, and opens `head` in it, as every file below it is opened: no link followed. With none, `head` is a path, as before |
| The advise step | `harness/advise.py`'s third part asks the selector for `head` in the task folder the step holds (issue 1590), never by its path |

Limits: an absolute head ignores `at`, and only the step's literal "head" keeps the hold; the selector's own tests call it by path; a head changed in place inside the held folder is read as it is.

## Why

The step holds the task folder from its check, so a link swapped in at its path moves nothing it reads (issue 1409). Opened by its path, the head could be another tree's, and the readers shown another change's tests as what this one reaches.

## Boundaries

| Boundary | Check |
|---|---|
| The head is read in the held folder, not at its path | `harness/advise.py`, `tests/test_advise.py::Advise.test_the_third_part_reads_the_head_of_the_held_task_folder_not_a_link_put_at_its_path`; mutant: "the third part reads the head by the task folder's path" |
| The selector opens the head in the folder it is given | `harness/reach.py`, `tests/test_advise.py::Advise.test_the_third_part_reads_the_head_of_the_held_task_folder_not_a_link_put_at_its_path`; mutant: "the reach selector opens the head by its path, not in the folder held" |
