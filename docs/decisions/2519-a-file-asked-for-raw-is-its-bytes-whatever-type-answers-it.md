# 2519. A file asked for raw is its bytes whatever type answers it

Status: accepted. 2026-12-25, the Solution Architect and the Factory Builder; issue 2510. Amends decision 0044's "What the transport sends", for an answer asked with the raw type alone.

## Decision

`adapters/github.py`'s live transport never parses as JSON the answer to a request whose Accept is exactly `RAW`, the raw media type, at any status. Its body is the text decoded without loss, so `raw()` gives back the bytes GitHub sent. Every other Accept, the raw type's `+json` form among them, is read as before. `RAW` moves to `adapters/github.py`; `adapters/heldout.py` imports it, and `beside` still refuses a body that is not text. Each answer keeps the transport's bound of 64 MiB: a kept file's own bound stays in `beside`, whose code is `too_large`.

Limits: no fixture shows a private repo's raw answer, nor a kept file list's. Trials P-62, P-83, P-94 and P-100 show the type answered following the Accept, in the public canary. A home that answers a raw read with a redirect fails closed, as `unanswered` with its status. A replay hands back a fixture's body as recorded and parses nothing.

## Why

A kept file is pinned by its bytes' sha256. If GitHub typed a kept file list as JSON, the transport would parse it, its bytes would be gone, and every read would come back `unanswered`. A private-repo trial is the Maintainer's to run, and it would only show GitHub's header today. Not parsing makes the read hold whatever type answers it. A bound per file in the transport was rejected: decisions 0045 and 0138 grant one only to the two followed redirects, and a transport refusal would lose the code `too_large`.

## Boundaries

| Boundary | Check |
|---|---|
| A file asked with the raw type is handed as the bytes sent, whatever type answers it; the raw type's `+json` form is still parsed | `tests/test_adapters.py::Transport.test_a_file_asked_raw_is_its_bytes_whatever_type_answers_it`, `adapters/github.py`, mutant: "a raw request's answer typed as JSON is parsed" |
