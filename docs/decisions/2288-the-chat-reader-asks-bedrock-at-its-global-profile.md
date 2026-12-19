# 2288. The chat reader asks Bedrock at its global profile

Status: accepted. 2026-12-19, the Factory Builder, on the Maintainer's word of that day; issue 2285, part of issue 390. Extends `docs/decisions/1771-an-advisory-reader-reaches-azure-or-bedrock-each-by-its-own-header.md`: its Bedrock host now serves a configured reader.

## Decision

The reader `kimi` asks Bedrock's runtime host in us-west-2 at its global inference profile, with its effort, caps, time and share unchanged.

| What | Decided |
|---|---|
| Host | `bedrock-runtime.us-west-2.amazonaws.com`, `chat`, the global profile as deployment and model |
| Price | $4 input, $20 output a million tokens: the Kimi K3.1 Pro Highspeed row, global cross-region inference, https://aws.amazon.com/bedrock/pricing/, 2026-12-19 |
| Why that row | The page has no row for the base model; the dearer row prices a read high, the safe side of the ceiling |
| Worst case | Astra 190,000 × 10 + 72,000 × 40 = $4.78; Kimi 190,000 × 4 + 64,000 × 20 = $2.04, each over a million. With `carbon` at $2.04 (decision 2293), the sum is $8.86, under the Run's $9 |

Limits: a Bedrock outage leaves the reader silent for that Run; the fallback is issue 2287. A price the page later lists for the base model owes a change of this row.

## Why

The Maintainer moved this reader's spend from Azure to AWS on 2026-12-19, so that the Azure credit lasts to 2027-06-10. The adapter already reaches the host (decision 1771). Waiting for a row of the base model was rejected: a price too high only counts a read high, never admits one past the ceiling.

## Boundaries

| Boundary | Check |
|---|---|
| The worst case covers every reader's caps and prices | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "the worst case may be under what a read may cost" |
| A configured Bedrock reader has the chat API | `tests/test_tools.py::Repo.test_a_reader_is_an_advisory_lens_and_the_days_ceiling_has_no_default`, `tools/check_examples.py`; mutant: "a Bedrock reader may be asked a response" |
