# 9999. The reach selector walks a head within what a head holds

Status: accepted. 2026-12-20, the Solution Architect, adopted by the Factory Builder; issue 2349 (issue 2327, row 2). Extends decision 2313.

## Decision

| What | Decided |
|---|---|
| A folder | Opened once, from its parent by its one name through no link, so the walk costs one open a folder |
| The bound | Each name listed is charged to harness/head.py's MEMBERS, as head.py counts a folder a member; a folder PARTS deep holding a name is past what head.py writes |
| Past it | The walk stops, the files found are kept, and the reader is told "files not named: head bounds" |

Limits: one stray deep folder stops the rest of the walk. harness/reach.py imports head.py's two bounds, so a change to them moves the walk's.

## Why

The walk reopened each folder from the root, part by part, and nothing bounded it: a head of 20,000 folders 100 deep, within head.py's bounds, took 17 seconds. Now it is under one.

## Boundaries

| Boundary | Check |
|---|---|
| Each folder is opened once | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector opens each folder of its walk from the head's root" |
| Each name listed is charged | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector charges no name its walk lists" |
| A head of MEMBERS names is walked whole, one more stops it | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector walks one name past the members a head holds" |
| A folder PARTS deep holding a name stops the walk | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector walks a folder deeper than a head holds" |
| No folder is opened past the bound | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector walks on past its bound" |
| A walk stopped is told | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector tells no walk stopped" |
