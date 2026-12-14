---
Title: Token-level reasoning boundaries for streamed and buffered Flint replies
Ticket: GB10-035
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/http.rs
      Note: Shared reply phases and both response modes
    - Path: repo://crates/serve/tests/pure.rs
      Note: Regression cases
    - Path: repo://crates/tokenizer/src/lib.rs
      Note: Exact control token lookup
ExternalSources: []
Summary: Return Flint answer text through content and optional model-generated reasoning separately in streaming and buffered chat.
LastUpdated: 2026-12-14T11:49:58.713401496-05:00
WhatFor: ""
WhenToUse: ""
---

# Separating reasoning and final answers in Flint chat responses

> [!summary]
> A Flint v1.1 server could generate the right digits and still return a field that a client could not use. We changed the OpenAI chat decoder to distinguish a leading reasoning span from the final answer. The result passed twelve checks on one DGX Spark, including a truncated generation and a stop string that also appeared in the reasoning. The change affects how the server presents generated tokens. It leaves inference and the model template intact.

## What a chat client can infer from a successful request

Suppose a client asks for the product of 17 and 24 and requires the response to contain only a number. The model can return `408` after a sequence describing the calculation. If the server sends the whole sequence in `message.content`, a human can still read the answer. A client that converts the entire field to an integer fails. A test that searches all returned text for the three digits can pass even when generation stopped before an answer existed.

This distinction came up while testing RecursiveSI Flint v1.1 on a single NVIDIA GB10. The original service produced 115.93 tokens per second on the short streaming comparison, against 101.71 for llama.cpp. Those measurements came from the [earlier Flint benchmark](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-017--flint-v1-1-nvfp4-inference-on-dgx-spark/reference/02-experiment-log-and-numerical-results.md). Generation rate says how quickly the engine advanced. A separate measurement must determine whether the client received the requested value. A JSON parser, for example, needs a complete JSON document in the answer field.

There are three useful units for this investigation. A **token** is the integer emitted by the decoder. A **channel** is one logical output field, either the answer or the text that Flint explicitly marks as reasoning. A **transport event** is a piece of an HTTP response. Several tokens can contribute to a single printable character. A single event can contain text from several tokens. Comparing counts across those units without specifying the conversion leads to incorrect conclusions about timing and correctness.

## Identify control tokens in the checkpoint

A GGUF file carries tokenizer information in addition to the model tensors. Before changing the response code we inspected the vocabulary in `Flint-v1.1-NVFP4.gguf` using the GGUF reader from the pinned llama.cpp checkout. The [metadata record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-035--split-flint-reasoning-and-final-content-in-openai-chat-responses/scripts/00-vocab.txt) contains the template digest and the relevant entries from a vocabulary of 150,144 tokens.

| Symbol | Token ID in this file | Role in the test |
|---|---:|---|
| `<think>` | 150006 | Opens a reasoning span when emitted first |
| `</think>` | 150007 | Ends an active reasoning span |
| `<\|user\|>` | 150003 | Delimits a user turn in the input |
| `<\|assistant\|>` | 150004 | Delimits an assistant turn in the input |
| `<tool_call>` | 150010 | Remains ordinary output for this Flint change |
| `</tool_call>` | 150011 | Remains ordinary output for this Flint change |

The numbers are useful for diagnosing this checkpoint. The implementation resolves the marker strings with [Tokenizer::special_id](file:///home/manuel/code/others/llms/lunatic-local/crates/tokenizer/src/lib.rs) when it constructs the response decoder. This keeps numeric IDs out of the HTTP layer and makes the transition depend on a single, recognized token. A phrase containing several ordinary tokens that spell a marker cannot by itself change the current channel.

We restricted the opening transition to the first generated token. Clients may explicitly request examples of markup. Interpreting a later literal `<think>` as a second opening delimiter would hide part of such an answer. The first-position rule also means the implementation makes a specific assumption about the model template. A different family that starts with a newline before its opening marker needs an independent inspection.

## A state machine shared with Qwen4

The service already had an incremental decoder for Qwen4 reasoning and tool calls. Adding another substring parser for Flint would require implementing UTF-8 handling, stop matching and streaming behavior a second time. We generalized the existing phase tracker in [crates/serve/src/http.rs](file:///home/manuel/code/others/llms/lunatic-local/crates/serve/src/http.rs). Both model families use its reasoning transitions. The Qwen4 tokenizer alone enables the Qwen4 tool grammar.

```mermaid
flowchart TD
    A[First Flint token] --> B{Opening marker}
    B -->|Yes| R[Reasoning phase]
    B -->|No| O[Answer decoder]
    R --> K{Next token closes span}
    K -->|No| D[Reasoning decoder]
    D --> K
    K -->|Yes| F[Flush reasoning text]
    F --> C[Answer phase]
    C --> O
    O --> M[Content stop matcher]
    M --> E[Emit surviving answer text]
    E -->|More tokens| C
```

The job records whether to split reasoning in `enqueue_prepared`. The token driver `drive_openai_chat_stream` obtains an action from `ChatPhase::step` for every generated token. The following pseudocode lists the Flint transitions. The real function also handles closed clients, final buffer flushes and Qwen4 tool events.

```text
for token in generated_tokens:
    completion_count += 1
    if first_token and token == opening_marker:
        phase = reasoning
        continue
    if phase == reasoning:
        if token == closing_marker:
            flush(reasoning_decoder)
            phase = answer
        else:
            emit_reasoning(reasoning_decoder.push(token))
        continue
    bytes = answer_decoder.push(token)
    emit_answer(stop_matcher.accept(bytes))
    if stop_matcher.finished:
        break
```

An early host test deliberately enabled the old Qwen4 path for a Flint fixture. A literal tool-call example lost its terminal exclamation mark. The Qwen4 parser had entered its state for the gap following a tool call. That behavior explains why simply extending the old family check would have been incorrect. The [regression test](file:///home/manuel/code/others/llms/lunatic-local/crates/serve/tests/pure.rs) now exercises literal markup, punctuation, empty spans, repeated spans, Unicode and truncation. The [failing run](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-035--split-flint-reasoning-and-final-content-in-openai-chat-responses/scripts/01-download.txt) remains available alongside the [passing host suite](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-035--split-flint-reasoning-and-final-content-in-openai-chat-responses/scripts/01-final.txt).

## One token driver, two HTTP representations

For `POST /v1/chat/completions` with `stream: true` the service emits server-sent events. A client concatenates `choices[0].delta.content` to recover the answer. It may separately consume `choices[0].delta.reasoning_content`. The buffered Flint path passes a different callback to the same token driver. It accumulates the answer in `choices[0].message.content` and adds `reasoning_content` when that field is nonempty. The specialized Qwen4 buffered tool parser remains in place.

For both Flint paths a supplied stop string applies to answer text. Consider the digits `408`. They occur in both the model's reasoning and its answer for this item. Applying the stop matcher before classifying tokens would end the request while the model was still reasoning. The corrected endpoint retained all 57 reasoning characters. The matcher suppressed the digits in the answer, and both paths reported the same 20 generated tokens as the ordinary request. Generated tokens still consume time and context when their text is omitted from a field.

## The paired test on the Spark

The [reference builder](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-035--split-flint-reasoning-and-final-content-in-openai-chat-responses/scripts/02-reference.py) derived six expectations from the earlier raw generations. Each expectation fixes the message history, generation limit, finish reason, answer bytes, token counts and a digest of the reasoning and answer in that order with a zero byte between them. This digest compares the two logical fields without depending on how many network events delivered them.

We started one loopback server with the CUDA development build, one slot and a 16,384-token context. The model information command estimated 21.91 GiB. The live client sent each request as a stream and as a single JSON response. Both modes gave the following results.

| Request | Prompt tokens | Completion tokens | Reasoning characters | Answer | Finish |
|---|---:|---:|---:|---|---|
| Product | 17 | 20 | 57 | `408` | stop |
| Product with stop string | 17 | 20 | 57 | empty | stop |
| JSON fields | 29 | 53 | 161 | `{"count":37,"zone":"eu"}` | stop |
| Retrieval, cap 32 | 5,962 | 32 | 125 | empty | length |
| Retrieval, cap 1,024 | 5,962 | 44 | 161 | `485217` | stop |
| Reverse the previous answer | 5,978 | 47 | 174 | `712584` | stop |

The two retrieval requests have identical input hashes. With the smaller cap the response ends inside the first span. A client sees both an empty answer and a length finish. Increasing the cap allows the model to close the span and emit six digits. The 44-token completed response required only twelve more generated tokens than the truncated one. We used the existing 1,024-token experiment budget. The minimum sufficient budget depends on the request.

## Reproduction and limits

Commit `f93ca08` contains the service change. Commit `a49a30e` records the [twelve HTTP results](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-035--split-flint-reasoning-and-final-content-in-openai-chat-responses/scripts/02-live.txt) and the [offline checker](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-035--split-flint-reasoning-and-final-content-in-openai-chat-responses/scripts/03-replay.py). In the ticket's scripts directory, `python3 03-replay.py` validates the recorded pairs without the model. To regenerate them follow the [experiment log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-035--split-flint-reasoning-and-final-content-in-openai-chat-responses/reference/02-experiment-log-and-numerical-results.md) and run [the live harness](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-035--split-flint-reasoning-and-final-content-in-openai-chat-responses/scripts/02-run.sh) with the isolated CUDA tree. The same log distinguishes the 19 host tests from the 20 tests on the CUDA build.

These results cover Flint's leading span in the OpenAI chat endpoint. They establish a property of the response representation. A comparison of model kernels requires the underlying token IDs and identical evaluation histories. [[PROJECT REPORT - GB10-009 - Why the same Inkling prompts give different speculative decoding rates|The Inkling comparison]] explains why the difference matters for performance measurements.

## Later

- Measure time to the first answer character separately from time to the first reasoning character when assessing interactive latency.
- Treat Flint tool input and output as a separate grammar if clients need structured tool calls.
- Continue the independent numerical comparison in GB10-017 before attributing changes in generated text to a particular kernel.
