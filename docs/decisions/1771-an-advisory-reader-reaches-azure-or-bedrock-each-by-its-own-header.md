# 1771. An advisory reader reaches Azure or Bedrock, each by its own header

Status: accepted. 2026-12-08, the Solution Architect, on the Maintainer's word of that day; issue 1749. Extends `docs/decisions/0224-a-second-model-family-reads-a-change-as-an-advisory-lens-inside-the-reviews-run-and-pr-review-adopts-only-what-it-checked.md`, and amends its row The key: one secret per host family.

## Decision

The second transport, `adapters/azure.py`, serves two host families. No third file reaches the network.

| What | Decided |
|---|---|
| Hosts | An Azure host as before, or Bedrock's runtime host of one commercial region, each matched whole by `FAMILIES`. |
| Header | The host's family picks it: `api-key` for Azure, a Bearer token for Bedrock. No field of the configuration chooses it. |
| Acts | Bedrock is asked a chat completion alone; a response's create, read, cancel or delete is refused. |
| Keys | One secret per family. Until the advise step holds Bedrock's, a Bedrock reader is `no_key` and the others are still asked. |
| Data | A change's diff and the base's rules may go to Bedrock, as to Azure, for every repo the Factory serves. |

Limits: the pattern holds a region's form, not that AWS serves it; nothing installed signs a request, so a Bedrock key is a Bearer key alone, never SigV4.

## Why

The Maintainer moved Kimi's spend to the AWS credit on 2026-12-08, and Bedrock serves the same chat path as Azure. Only the host and the header differ, so a second file would copy the framing, bounds, TLS and redirect rules and their tests. A header named in the configuration was rejected: text would choose where a key goes. So was one secret holding both keys: one leak would expose both vendors.

## Boundaries

| Boundary | Check |
|---|---|
| A host is Azure's or Bedrock's of one region, matched whole | `tests/test_advisory.py::Transport.test_a_bedrock_host_is_asked_a_chat_alone_under_a_bearer_key`, `tests/test_advisory.py::Transport.test_the_azure_transport_reaches_one_host_and_two_apis`, `adapters/azure.py`; mutant: "a host that only ends as one of the families' forms is taken" |
| Bedrock's key goes as a Bearer token, never under Azure's header | `tests/test_advisory.py::Transport.test_a_bedrock_host_is_asked_a_chat_alone_under_a_bearer_key`, `adapters/azure.py`; mutant: "a Bedrock host is sent Azure's header" |
| Azure's key goes under `api-key` alone | `tests/test_advisory.py::Transport.test_the_azure_transport_reaches_one_host_and_two_apis`, `adapters/azure.py`; mutant: "an Azure host is sent a Bearer key" |
| Bedrock is asked a chat alone | `tests/test_advisory.py::Transport.test_a_bedrock_host_is_asked_a_chat_alone_under_a_bearer_key`, `adapters/azure.py`; mutant: "a Bedrock host is asked a response" |
| The Azure key never goes to a Bedrock host | `tests/test_advise.py::Advise.test_each_familys_key_goes_to_its_own_host_alone`, `harness/advise.py`; mutant: "a key named for another family than its host's is sent" |
| Each family's key goes to its own host alone | `tests/test_advise.py::Advise.test_each_familys_key_goes_to_its_own_host_alone`, `harness/advise.py`; mutant: "every reader is given the first key" |
| A configured Bedrock reader has the chat API | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "a Bedrock reader may be asked a response" |
