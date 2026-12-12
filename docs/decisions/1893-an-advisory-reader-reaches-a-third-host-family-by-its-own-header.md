# 1893. An advisory reader reaches a third host family by its own header

Status: accepted. 2026-12-12, the Solution Architect, on the Maintainer's word of that day; issue 1882, part of issue 1749. Extends `docs/decisions/1771-an-advisory-reader-reaches-azure-or-bedrock-each-by-its-own-header.md`.

## Decision

The second transport, `adapters/azure.py`, serves a third host family, Google's. No other file reaches the network.

| What | Decided |
|---|---|
| Host | Google's one host for a model's API, `generativelanguage.googleapis.com`, matched whole. |
| Header | A Bearer token, as Bedrock's; never Azure's `api-key`. |
| Acts | A chat completion alone, sent at Google's own path for the same API; a response's create, read, cancel or delete is refused. |
| Key | Its own secret, `ADVISORY_GOOGLE_KEY`, held by the advise step alone, beside the other two. |
| Effort | `max`, which Google's chat does not document, is sent as `xhigh`, its highest; any other effort is sent as given. |
| Quota | A 429, however its body is shaped, is that reader's `rate_limited`: an incomplete Result that binds nothing. It is asked once more only as decision 0243 allows, and the other readers are asked as before. |

Limits: the usage fields of Google's answer and the model name it echoes are not yet tried; a reader on this host waits on that trial. Google takes `xhigh` on Gemini 4 Neon and Hydrogen alone, so a reader on another model names an effort its model takes.

## Why

The Maintainer set the key on 2026-12-12 for a third family's read. Google serves the same chat API as Azure and Bedrock, at another path, so the transport's framing, bounds, TLS and redirect rules hold it unchanged. Google's quota runs out often: a reader cut short by it must cost the review nothing but its own advice.

## Boundaries

| Boundary | Check |
|---|---|
| Google's host is matched whole | `tests/test_advisory.py::Transport.test_a_google_host_is_asked_a_chat_alone_at_its_own_path_under_a_bearer_key`, `adapters/azure.py`; mutant: "a Google host's first dot may be any character" |
| Its key goes as a Bearer token | `tests/test_advisory.py::Transport.test_a_google_host_is_asked_a_chat_alone_at_its_own_path_under_a_bearer_key`, `adapters/azure.py`; mutant: "a Google host is sent Azure's header" |
| It is asked a chat alone, at its own path | `tests/test_advisory.py::Transport.test_a_google_host_is_asked_a_chat_alone_at_its_own_path_under_a_bearer_key`, `adapters/azure.py`; mutant: "a Google host is sent Azure's chat path" |
| A configured reader there has the chat API | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "a Google reader may be asked a response" |
| Its quota is `rate_limited` and holds up no other reader | `tests/test_advise.py::Advise.test_a_google_quota_or_rate_limit_answer_is_rate_limited_and_holds_up_no_other_reader`, `adapters/advice.py`; mutant: "Google's quota is a fault of the transport" |
| It has its own key, named by its one workflow alone | `tests/test_tools.py::Workflows.test_a_key_and_its_environment_are_named_by_their_one_file`, `tools/check_workflows.py`; mutant: "the Google key may be named by any workflow" |
| That key is held by the advise step alone | `tests/test_tools.py::Workflows.test_the_runs_jobs_keep_each_key_apart_and_always_leave_the_outcome`, `.github/workflows/run-jobs.yml`; mutant: "the advise step holds the model's credential beside the Google key" |
| A Google host is asked a chat alone, not a response | `tests/test_advisory.py::Transport.test_a_google_host_is_asked_a_chat_alone_at_its_own_path_under_a_bearer_key`, `adapters/azure.py`; mutant: "a Google host is asked a response" |
| A `max` effort is sent to Google as `xhigh` | `tests/test_advisory.py::Transport.test_a_google_host_is_sent_its_highest_effort_for_max_and_every_other_effort_unchanged`, `adapters/azure.py`; mutant: "a Google host is sent max as its effort" |
