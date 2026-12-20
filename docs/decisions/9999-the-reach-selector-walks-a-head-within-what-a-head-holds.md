# 9999. The reach selector walks a head within what a head holds

Status: accepted. 2026-12-20, the Solution Architect, adopted by the Factory Builder; issue 2349 (issue 2327, row 2). Extends decision 2313.

## Decision

| What | Decided |
|---|---|
| A folder | Opened once, from its parent by its one name through no link, so the walk costs one open a folder |
| The bound | Each name listed is charged to harness/head.py's MEMBERS, as head.py counts a folder a member; a folder PARTS deep holding a name is past what head.py writes |
| Past it | The walk stops, the files found are kept, and the reader is told "files not named: head bounds"; so too where a folder fails to open but as gone, out of descriptors, say |
| The reads | Sorted, each file opened from a stack of its folders kept to the parts it shares with the file before, so each folder is opened once; `select` closes the stack on every exit |

Limits: one stray deep folder stops the rest of the walk. A head holds MEMBERS - 1 names past its top folder, which takes a member, so the walk's bound is one looser than head.py's. harness/reach.py imports head.py's two bounds, so a change to them moves the walk's. The walk and the stack are never open together: at most PARTS folders and the root, about 130 descriptors, are open at once.

## Why

The walk and the reads reopened each folder from the root, part by part, and nothing bounded the walk: a head of 20,000 folders 100 deep, within head.py's bounds, took 17 seconds to walk, and 5,000 files 126 folders deep 13 seconds to read. Each now takes under one.

## Boundaries

| Boundary | Check |
|---|---|
| Each folder is opened once | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector opens each folder of its walk from the head's root" |
| Each name listed is charged | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector charges no name its walk lists" |
| MEMBERS names are walked whole; one more stops the walk | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector walks one name past the members a head holds" |
| A folder PARTS deep holding a name stops the walk | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector walks a folder deeper than a head holds" |
| No folder is opened past the bound | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector walks on past its bound" |
| A walk stopped is told | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector tells no walk stopped" |
| The last folder is walked first | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector walks the first folder first" |
| The walk stops once past FILES found | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector stops its walk at FILES found, not past them" |
| A folder that fails to open, but as gone, stops the walk | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector takes a folder it cannot open, out of descriptors, as gone" |
| The reads open each folder once | `tests/test_harness.py::Reach.test_the_reads_open_each_folder_once_and_close_it_on_a_deep_head`, `harness/reach.py`; mutant: "the reach selector opens the folders of each file it reads from the head's root" |
| The reads' folders are closed | `tests/test_harness.py::Reach.test_the_reads_open_each_folder_once_and_close_it_on_a_deep_head`, `harness/reach.py`; mutant: "the reach selector leaves the folders of its reads open" |
