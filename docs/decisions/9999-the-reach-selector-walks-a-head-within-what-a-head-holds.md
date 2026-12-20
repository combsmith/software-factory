# 9999. The reach selector walks a head within what a head holds

Status: accepted. 2026-12-20, the Solution Architect, adopted by the Factory Builder; issue 2349 (issue 2327, row 2). Extends decision 2313.

## Decision

| What | Decided |
|---|---|
| A folder | Opened once, from its parent by its one name through no link, so the walk costs one open a folder |
| The bound | Each name listed is charged to harness/head.py's MEMBERS, as head.py counts a folder; a folder PARTS deep holding a name, or a file past FILES, is past it |
| The order | Each folder's names are walked as their paths sort, so the first FILES files are those kept |
| Past it | The walk stops; the files found are kept, and the reader is told "files not named: head bounds", as where a file or folder fails to open but as gone |
| A link raced in | A link put in a folder's place since it was listed opens as no folder, so it is skipped and never followed |
| The reads | Sorted, each file opened from a stack of its folders kept to the parts it shares with the file before, so each folder is opened once; the stack is closed before the files of mutants are opened, on every exit |

Limits: one stray deep folder stops the rest of the walk. A head holds MEMBERS - 1 names past its top folder, which takes a member, so the walk's bound is one looser than head.py's. harness/reach.py imports head.py's two bounds, so a change to them moves the walk's. The walk, the stack and the files of mutants are never open together: at most the root, PARTS folders and the one scandir holds, 130 descriptors, are open at once, as measured on a head 127 folders deep.

## Why

The walk and the reads reopened each folder from the root: 20,000 folders 100 deep, within head.py's bounds, took 17 seconds to walk, and 5,000 files 126 folders deep 13 seconds to read. Each now takes under one.

## Boundaries

| Boundary | Check |
|---|---|
| Each folder is opened once | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector opens each folder of its walk from the head's root" |
| Each name listed is charged | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector charges no name its walk lists" |
| MEMBERS names are walked whole; one more stops the walk | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector walks one name past the members a head holds" |
| A folder PARTS deep holding a name stops the walk | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector walks a folder deeper than a head holds" |
| No folder is opened past the bound | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector walks on past its bound" |
| A walk stopped is told | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector tells no walk stopped" |
| The walk goes in the order paths sort | `tests/test_harness.py::Reach.test_the_walk_keeps_the_first_files_as_their_paths_sort_and_tells_the_rest`, `harness/reach.py`; mutant: "the reach selector walks the last folder first" |
| A folder sorts as its paths do, "a-b/" before "a/" | `tests/test_harness.py::Reach.test_the_walk_keeps_the_first_files_as_their_paths_sort_and_tells_the_rest`, `harness/reach.py`; mutant: "the reach selector walks a folder in the order of its name, not of its paths" |
| The first FILES files are kept, no more | `tests/test_harness.py::Reach.test_the_walk_keeps_the_first_files_as_their_paths_sort_and_tells_the_rest`, `harness/reach.py`; mutant: "the reach selector keeps a file past FILES found" |
| A walk stopped at FILES is told | `tests/test_harness.py::Reach.test_the_walk_keeps_the_first_files_as_their_paths_sort_and_tells_the_rest`, `harness/reach.py`; mutant: "the reach selector tells no walk stopped at FILES found" |
| A name no folder now is skipped | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector takes a name that is no folder now as a folder it cannot open" |
| A file or folder the reads cannot open, but as gone, is told | `tests/test_harness.py::Reach.test_a_file_or_folder_the_reads_cannot_open_is_told_and_its_folders_closed`, `harness/reach.py`; mutant: "the reach selector tells no file or folder its reads cannot open" |
| A folder that fails to open, but as gone, stops the walk | `tests/test_harness.py::Reach.test_the_walk_opens_each_folder_once_and_stops_past_what_a_head_holds`, `harness/reach.py`; mutant: "the reach selector takes a folder it cannot open, out of descriptors, as gone" |
| The reads open each folder once | `tests/test_harness.py::Reach.test_the_reads_open_each_folder_once_and_close_it_on_a_deep_head`, `harness/reach.py`; mutant: "the reach selector opens the folders of each file it reads from the head's root" |
| The reads' folders are closed | `tests/test_harness.py::Reach.test_the_reads_open_each_folder_once_and_close_it_on_a_deep_head`, `harness/reach.py`; mutant: "the reach selector leaves the folders of its reads open" |
