# 2368. Google's chat answer is its total less its prompt

Status: accepted. 2026-12-20, the Solution Architect, issue 2361. Amends decision 1939 for Google's chat alone, and adds `derived` to the `nulled` codes of decisions 2320 and 2354.

## Decision

Where Google's host answers on the chat API and its usage contradicts itself only by an answer of none or a total above the two, the answer is counted as the total less the prompt.

| What | Decided |
|---|---|
| Fires on | `answer_none` or `total_above`, or both, and no other rule. Any other rule that fired keeps the cost null. |
| Holds only where | The prompt is a whole count, the total is a whole count above it, and the total less the prompt is at most the reader's `output_tokens`. |
| Priced at | The reader's output rate, as any answer is. |
| Logged as | `nulled=derived` on the usage line. |
| Every other host or API | Unchanged: a count that contradicts itself stays null, and 1939 counts the reader's worst case. |

## Why

Trial P-113, run 50699928300, recorded Google's chat answering a completion of 0 beside a total of 42161 above a prompt of 9393: its thinking is in the total alone. Nulled, every such read counted at its whole worst case and spent the Run's ceiling on reads that were billed less. The total less the prompt is what was billed for thinking and answer together, so the derived cost is no less than the bill; the cap bounds it, so a total past it is still no count.

Limits: owed before this merges, trial P-114, the Maintainer's: a billing figure that the derived cost is at or above. Other hosts that count thinking apart are untouched until a trial records their shape.

## Boundaries

| Boundary | Check |
|---|---|
| Google's chat answer of none is its total less its prompt | `tests/test_advisory.py::Parser.test_googles_chat_answer_is_counted_as_its_total_less_its_prompt_and_no_other_hosts_is`, `adapters/advice.py`; mutant: "a host that counts its thinking in its total is never derived" |
| A total above the two alone is derived too | `tests/test_advisory.py::Parser.test_googles_chat_answer_is_counted_as_its_total_less_its_prompt_and_no_other_hosts_is`, `adapters/advice.py`; mutant: "a total above the two is never derived" |
| Another rule that fired keeps it null | `tests/test_advisory.py::Parser.test_googles_chat_answer_is_counted_as_its_total_less_its_prompt_and_no_other_hosts_is`, `adapters/advice.py`; mutant: "an answer derived beside another rule is counted" |
| An answer past the cap is null | `tests/test_advisory.py::Parser.test_googles_chat_answer_is_counted_as_its_total_less_its_prompt_and_no_other_hosts_is`, `adapters/advice.py`; mutant: "a derived answer past the cap is counted" |
| A total no more than the prompt is null | `tests/test_advisory.py::Parser.test_googles_chat_answer_is_counted_as_its_total_less_its_prompt_and_no_other_hosts_is`, `adapters/advice.py`; mutant: "a total no more than the prompt is derived" |
| No other host is derived | `tests/test_advisory.py::Parser.test_googles_chat_answer_is_counted_as_its_total_less_its_prompt_and_no_other_hosts_is`, `adapters/advice.py`; mutant: "any host's answer is derived" |
| Google's other API is not derived | `tests/test_advisory.py::Parser.test_googles_chat_answer_is_counted_as_its_total_less_its_prompt_and_no_other_hosts_is`, `adapters/advice.py`; mutant: "Google's answer on any API is derived" |
| The step tells a reader its family | `tests/test_advise.py::Advise.test_a_reader_on_googles_chat_is_told_its_family_and_cap_and_counts_its_total_less_its_prompt`, `harness/advise.py`; mutant: "a reader is not told its family" |
| The step tells a reader its cap | `tests/test_advise.py::Advise.test_a_reader_on_googles_chat_is_told_its_family_and_cap_and_counts_its_total_less_its_prompt`, `harness/advise.py`; mutant: "a reader is not told its cap" |
