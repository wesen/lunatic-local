---
Title: How prompt boundaries determine Qwen3 reasoning and answer channels
Ticket: GB10-051
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/http.rs
      Note: Prompt selection and shared stream decoder
    - Path: repo://crates/serve/src/lib.rs
      Note: Qwen assistant suffix
    - Path: repo://crates/serve/tests/pure.rs
      Note: Byte tokenizer and channel regression cases
ExternalSources: []
Summary: Track Qwen3.6's duplicate answer and closing marker through the model prompt, decoder and HTTP event handling.
LastUpdated: 2026-12-14T16:12:08.765850939-05:00
WhatFor: ""
WhenToUse: ""
---

# How a Qwen prompt changes the answer and the HTTP reasoning channel

> [!summary]
> Our Spark server returned the answer 408 twice with a closing reasoning tag between the two copies. The disabled-reasoning prompt differed from the checkpoint template by one line break. A separate omission in the HTTP handler could expose a generated reasoning span as visible text. Correcting both paths gave a single answer in three tokens on Qwen3.6. All 24 buffered and streamed request pairs agreed across the two checkpoints and both builds.

## Begin with the bytes that the user sees

Consider a single user message asking for the product of 17 and 24, with the instruction to give the number and nothing else. In a deterministic test the Qwen3.5-4B-Q4_K_M server produced `408`. Qwen3.6-35B-A3B-UD-IQ4_XS produced the following string, shown with literal line breaks.

```text
408
</think>

408
```

Both requests had 29 prompt tokens. The first server reported three completion tokens and the second nine. Four independent processes reproduced the second result, including versions before and after the 0.4.7 integration. A sampling error or an occasional timing-dependent result would be a poor first explanation for this particular observation.

An assistant turn has two separate boundaries. The input renderer tells the model what kind of text to produce next. After generation the server decides which tokens form a user-visible answer, which belong to reasoning and which are protocol delimiters. A defect at the first boundary changes the sequence the network predicts. A defect at the second changes how the server presents a sequence it already has. A single request can encounter both.

The supported inputs for this study are text-only chat and Responses requests on the two GGUF checkpoints above. Both use a local OpenAI-compatible server on Linux with one active slot and context 8,192. Measurement uses temperature zero. We test disabled reasoning, a low-effort request that may generate an explicit span and one-token truncation. The service also has model-specific tool and image paths. Those are outside the hardware experiment.

## Decode the checkpoint template before changing a renderer

A GGUF stores tokenizer metadata as well as weights. It can include a chat template describing how role boundaries, message content and the prefix for the next assistant response should be assembled. A runtime with its own hand-written renderer must reproduce the parts of this contract used by the request.

The [metadata probe](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/scripts/00-vocab.txt) reads the two templates and both token tables using the GGUF reader already used for Flint. Both vocabularies contain 248,320 entries. IDs 248068 and 248069 are the opening and closing reasoning controls, respectively. The templates have different defaults when the thinking option is absent. Under explicit false, however, they give the same suffix.

| Renderer | Text after the assistant role and its newline |
| --- | --- |
| Former server | `<think>\n</think>\n\n` |
| Both GGUF templates, thinking disabled | `<think>\n\n</think>\n\n` |

In this table `\n` denotes one line-feed byte. Tokenizers can encode a run of whitespace as a single token. It follows that a length check is inadequate even if the request and checkpoint use exactly the same tokenizer. In the real service the prompt length stayed at 29 after the edit, while the answer changed. The host regression instead creates both strings and compares the complete encoded vectors. The test tokenizer assigns different numerical IDs from the GGUF tokenizers. This keeps a machine-specific vocabulary out of the code.

```mermaid
flowchart TD
    A["User request and default effort"] --> B["prepare_prompt"]
    B --> C["Choose dialect and render assistant prefix"]
    C --> D["Tokenizer encodes prompt IDs"]
    D --> E["CUDA prefill followed by generation"]
    E --> F["ChatPhase examines generated IDs"]
    F --> G["Reasoning deltas"]
    F --> H["Visible content deltas"]
    F --> I["Consume control IDs"]
    G --> J["Stream events or collect items"]
    H --> J
    J --> K["Chat completion or Responses object"]
```

Follow `Engine::render_chat_effort` in `crates/serve/src/lib.rs`. The renderer emits one start marker, role, newline, body and end marker for each input message. After the last message it emits the next assistant role. For an explicit disabled effort or its existing equivalent spellings the final suffix closes an empty reasoning span. In `crates/serve/src/http.rs`, `prepare_prompt` now also takes account of `enable_thinking=false` in the request or within `chat_template_kwargs`. The existing request effort and server default retain their roles in the absence of that override. A call without an effort or a disabled flag continues to use the ordinary generation prefix.

The simplest possible repair to the observed duplicate would be to remove the closing marker from the final text. That would still leave two copies of 408, and the model would still have spent nine completion tokens. More generally, a user may ask for an explanation of a literal tag. Stripping arbitrary substrings after decoding could alter a correct response. Changing the renderer repairs the input that produced the extra text.

## Route only the initial generated reasoning span

For a second test ask for the same product at low effort. In this case the output of the language model can start with an opening delimiter. The previous Qwen3 route decoded it as ordinary text. The fix uses `ChatPhase`, which already operates on special token IDs, and leaves the Qwen4 tool parser conditional on the tokenizer's tool grammar. This is enough to implement the common state transition without introducing a new parser for the two Qwen3 checkpoints.

```text
for token in generated_ids:
    if this is the first token and it opens reasoning:
        enter the reasoning phase and consume the delimiter
    else if in the reasoning phase:
        if token closes reasoning:
            end the span and consume the delimiter
        else:
            append the token to the reasoning channel
    else:
        pass the token to the content decoder and its stop matcher
```

This is the text-only transition for a closed initial state. Qwen4 also supports entering the decoder with reasoning already open and has its own tool transitions. With the text-only input, a second opening delimiter after the answer has begun is data. A closing delimiter without a leading opening delimiter also remains ordinary content. The host tests exercise these cases and multibyte text. A stop string occurring inside reasoning should not cut off a later answer. Read `qwen35_and_flint_chat_route_only_a_leading_reasoning_span` in `crates/serve/tests/pure.rs` for the expected results.

## Verify both protocols with the same questions

`POST /v1/chat/completions` accepts messages, `max_tokens` and `reasoning_effort`. Its streaming form sends deltas. `POST /v1/responses` accepts text in `input`, the budget in `max_output_tokens` and effort in `reasoning.effort`. A result can contain separate reason and message items. The Responses client reconstructs text by item ID from delta events, compares every completed item against the terminal output array and checks that the terminal event agrees with the final status. It verifies that usage adds up in both modes.

On the server, `drive_openai_chat_stream` provides the channel split for this Qwen branch. The buffered path collects the same deltas. Implementing one splitter per endpoint would require a second set of transition rules for the same token stream. A shared splitter makes it possible to test prompt behavior, channel behavior and transport behavior independently.

The [hardware trial](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/scripts/02-trial.sh) launches a control and a corrected server per family. In each process three chat inputs and three Responses inputs run in both modes. The two versions use identical wire hashes for each combination. The control disables programmatic dependent launch on both sides because GB10-052 separately identified variation in mixture-of-experts runs. The non-Qwen3 difference in the implementation bases is confined to a Qwen4 projection.

| Case | Control | Corrected |
| --- | --- | --- |
| Qwen3.6 arithmetic, disabled | Nine generated tokens, duplicate number | Three generated tokens, one 408 |
| Qwen3.5 arithmetic, disabled | Three tokens, one 408 | Three tokens, one 408 |
| Qwen3.5 JSON | 25 tokens including a Markdown fence | 20 tokens, a parseable object |
| Qwen3.6 JSON | 13 tokens, a parseable object | 13 tokens, a parseable object |
| Qwen3.5 low effort | Reasoning appeared in content at the 64-token limit | 208 characters in reasoning, empty answer, incomplete |
| Qwen3.6 low effort | Seven tokens including both visible tags | Seven tokens, two reasoning characters and an answer with leading whitespace |

For the JSON cases the checker decodes the whole response and requires exactly the two requested fields and values. One working example gives no general guarantee of constrained generation. Similarly, a caller should handle the dense low-effort result as incomplete. The model used its entire budget on reasoning. The corrected server does not invent an answer when this happens.

## How to reproduce and review the change

1. Inspect [the checkpoint metadata command](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/scripts/00-inspect.sh) and verify the explicit-disabled branch of both templates.
2. Run [the host test script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/scripts/01-host.sh) at `82f1cf0`. The [initial failing test](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/scripts/01-red.txt) showed the missing line feed. The corrected test target passed all 20 cases, including Qwen4 tool calls and separate reasoning.
3. Use [the client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/scripts/02-http.py) against each binary with the same model, launch policy and request bodies. Compare the two protocols separately with [the reducer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/scripts/02-reduce.py). All 48 requests are retained in the [compressed trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/scripts/02-trial.txt.gz).
4. Read [the numerical record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/reference/02-experiment-log-and-numerical-results.md) for exact counts. The identity check compares two transports within each model and version. A pair with the same wrong string passes that check. The answer and marker checks provide the separate content test.

## Later

- A long multiround prompt replay on the integrated release checks the interaction with prefix restoration. The single-turn experiment isolates only the renderer and decoder.
- A different model with an implicit thinking prefix needs its own template inspection. The disabled branch alone gives no information about that default.
- An explicit grammar for structured outputs would be a separate feature. The JSON request here tests ordinary text generation.
