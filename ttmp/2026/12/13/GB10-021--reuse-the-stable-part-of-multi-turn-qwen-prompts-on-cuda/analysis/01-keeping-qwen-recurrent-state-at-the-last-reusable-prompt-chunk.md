---
Title: Keeping Qwen recurrent state at the last reusable prompt chunk
Ticket: GB10-021
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/engine.rs
      Note: TP2 sampled handoff
    - Path: repo://crates/cuda/src/qwen35.rs
      Note: Checkpoint selection
    - Path: repo://crates/cuda/tests/tp2_qwen35_parity.rs
      Note: Edited and sampled continuations
ExternalSources: []
Summary: Reclaim shared work when a completed assistant turn no longer includes the fresh generation markers.
LastUpdated: 2026-12-13T22:49:13.995490851-05:00
WhatFor: ""
WhenToUse: ""
---

# Restoring a Qwen conversation at a stable prefill boundary

> [!summary]
> Two chat turns shared 6,801 input tokens, yet the CUDA worker initially reported zero reuse. Saving the state after the last complete prefill chunk recovered 6,144 tokens on Qwen3.5-4B and Qwen3.6-35B-A3B. A six-token follow-up took 295 ms on the dense model and 354 ms on the routed model, down from 1.60 and 1.98 seconds. A separate numerical test explains why the location of the checkpoint matters.

A long conversation can spend much more time reading its history than generating a short reply. The first prompt in this experiment contains a public technical passage and a six-digit number. The first assistant response is `485217`. The second request includes the original user message, that answer and a request to return the digits in reverse. With the same model resident in the same server, the desired second response is `712584`.

The models are Qwen3.5-4B Q4_K_M and Qwen3.6-35B-A3B UD-IQ4_XS, served as GGUF on a single GB10. Both use the Qwen35 CUDA worker. The latter routes tokens to a subset of experts as described in [[PROJECT REPORT - GB10-016 - Routing quantized Qwen3.6 experts on a single DGX Spark|the Qwen3.6 execution study]]. The measurements here cover one server slot, ordinary generation, an 8,192-token context and a 1,024-token prefill chunk. The implementation in `b44b49f` uses the worker's configured chunk size.

## Why an append-only conversation can miss

The client sends a list of messages. The engine renders that list into a model-specific string and tokenizes the result. On the first turn, rendering prepares the start of a new assistant answer. On the next turn, the same assistant message is already complete. The demonstration uses the existing template with reasoning effort set to none. The rendered first prompt has 6,805 token IDs. The second has 6,833.

We measured the longest common prefix by comparing IDs from the beginning until the first mismatch. The two sequences agree through the first 6,801 positions. Four additional IDs at the end of the original prompt are [248068, 198, 248069, 271]. At the same location in the completed history, the next IDs are the digits of the first answer. A checkpoint at position 6,805 therefore contains recurrent updates for four tokens absent from the new history.

| Quantity | Token count |
|---|---:|
| Original prompt | 6,805 |
| New prompt | 6,833 |
| Common prefix | 6,801 |
| Last saved full chunk before the changed tail | 6,144 |
| Additional input to process for the second request | 689 |

Editing the template would change the model input. Saving every position would give finer reuse but would require many copies of the recurrent state. Instead the worker can keep a consistent snapshot at an execution boundary it already reaches. That retains nearly 90 percent of the follow-up prompt in this example.

```mermaid
flowchart TD
  A["First 6,144 IDs in six chunks"] --> B["Save convolution and recurrent state"]
  B --> C["657 further common IDs"]
  C --> D["Four first-turn generation markers"]
  D --> E["Generate 485217"]
  B --> F["Restore after the common checkpoint"]
  F --> G["Process 689 remaining prompt IDs"]
  G --> H["Generate 712584"]
```

## What has to be restored

A transformer attention layer keeps keys and values for earlier positions. This worker also executes recurrent layers. They maintain convolution history and a Gated DeltaNet state that changes as the model consumes tokens. Moving a position counter back cannot reconstruct those two arrays.

The implementation reuses `Q35PrefixSlot` in `crates/cuda/src/qwen35.rs`. Each slot records its token prefix, convolution and recurrent state copies, and whether the optional multi-token prediction state was primed. The actual attention keys and values remain in their existing device buffers. The worker tracks which IDs still own that storage in `gpu_kv_tokens`. The copy describes a point in a particular history. It remains usable only while both the incoming prompt and the device-resident history agree with it.

`restore_prefix_or_reset` examines each existing slot. It requires a proper prefix so at least one new input remains for the next prediction. If the request needs multi-token prediction, the checkpoint must also have the relevant state. The longest eligible prefix wins. The worker copies the saved arrays back, restores the live slot and position history, truncates the record of device-resident tokens, and accounts for the hit. On a miss it runs the normal reset and prefill sequence.

```text
for each existing prefill chunk
    run the model for the chunk
    wait for its writes to finish
    record the IDs owning the attention positions
    append the same IDs to the recurrent history
    if one final chunk remains and ordinary reuse is supported
        save the current state in an existing prefix slot

for each new request
    choose the longest safe prefix still present on the device
    restore the matching recurrent state
    evaluate the remaining input and generate the reply
```

The new snapshot is taken before processing the final chunk. When the current prefill divides exactly into full chunks the final chunk still remains for evaluation. For dense generation the existing policy also saves prompt and response ends. Keeping all three automatic checkpoints requires at least three available slots. The routed multi-chunk path uses the completed chunk and avoids adding a competing partial-tail checkpoint. Explicit `prime_prefix` and `save_prefix_ckpt` calls retain their original purpose. The shared worker's `save_generation_prefix` applies only the automatic policy. `crates/cuda/src/engine.rs` also uses that decision when coordinating a second rank. The machine used here has one GPU.

## Numerical evidence for keeping the partition

A smaller probe used 1,063 tokens with a 1,043-token common prefix. With the original automatic end checkpoint the dense result matched all sixteen output IDs. The routed result matched ten. The differing predictions came after an end token in a diagnostic fixed-length generation. That limits the visible consequence of this example, but it gives a useful reproducible numerical test.

A fresh prefill explicitly split at 1,043 reproduced the cached trajectory. A fresh prefill split at 1,024 reproduced the original cold trajectory. Both experiments used the same token IDs. They changed how the rows were grouped for execution. This localized the change to the partition of prefill. It did not establish which individual floating-point operation first differed.

Saving at the existing 1,024-row boundary made all sixteen routed outputs match the cold run. A second 6,828-token history with temperature 0.7, top-k 20, top-p 0.95 and seed 37 yielded sixteen matching IDs on both models. Changing an early token forced the reported hit length to zero. The [direct transcript](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-021--reuse-the-stable-part-of-multi-turn-qwen-prompts-on-cuda/scripts/04-results.txt) includes the exact vectors. The permanent integration test in `crates/cuda/tests/tp2_qwen35_parity.rs` additionally exercises the state transitions using two complete chunks and a short edited tail.

## Timing the stream

Each arm started a fresh server. The client issued a first and a follow-up request within the same process. For each model the order was original, revised, revised, original. The first-event timer stops at a nonempty content or reasoning delta. The complete timer ends when the client finishes reading the stream. All eight first requests reported zero cached tokens. The revised follow-ups reported 6,144 cached tokens on both models in both orders. Every reply had the expected digits, stop reason and answer digest.

![First event and total latency for both prompt turns](../scripts/gb10-021-conversation.png)

| Follow-up | Original ms | Revised ms | Ratio |
|---|---:|---:|---:|
| Dense, first event | 1,510.984 | 202.214 | 7.47× |
| Dense, complete | 1,603.190 | 295.138 | 5.43× |
| Routed, first event | 1,890.104 | 264.662 | 7.14× |
| Routed, complete | 1,979.590 | 353.675 | 5.60× |

The difference between the first event and complete response stayed near 90 ms on both versions. This result reflects avoided prompt work. It provides little evidence about the time to generate a long answer. The original routed first requests themselves varied from 1,986 to 2,345 ms, and neither reported a hit. The limited sample supports a comparison of the recorded trials. It gives no reliable estimate of a first-turn improvement.

## Repeating the investigation

1. Use the [history probe](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-021--reuse-the-stable-part-of-multi-turn-qwen-prompts-on-cuda/scripts/00-history.rs) to render and tokenize the actual client messages. Inspect the printed suffixes and common prefix. [The split probe](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-021--reuse-the-stable-part-of-multi-turn-qwen-prompts-on-cuda/scripts/00-split.rs) separates grouping effects from checkpoint-copy effects.
2. Inspect `b44b49f` in `Qwen35Cuda::prefill`, `save_generation_prefix` and the engine coordinator. Follow `record_kv_written` and `restore_prefix_or_reset` to check device ownership.
3. Run the [balanced service driver](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-021--reuse-the-stable-part-of-multi-turn-qwen-prompts-on-cuda/scripts/05-abba.sh) with the release binaries recorded in [the experiment log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-021--reuse-the-stable-part-of-multi-turn-qwen-prompts-on-cuda/reference/02-experiment-log-and-numerical-results.md). Run `python3 05-reduce.py 05-abba.txt` using [the original streams](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-021--reuse-the-stable-part-of-multi-turn-qwen-prompts-on-cuda/scripts/05-abba.txt). Compare against [the saved medians and hashes](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-021--reuse-the-stable-part-of-multi-turn-qwen-prompts-on-cuda/scripts/05-summary.txt).
4. Look for `usage.prompt_tokens_details.cached_tokens` as well as the reply text. Both fields are necessary to demonstrate that a correct answer actually exercised restoration.

## Later

- An explicit checkpoint inside a chunk is still useful to a caller that requests it. More prompt lengths and preexisting short prefixes are needed to characterize partition sensitivity beyond this test.
- Multi-token prediction also needs correct draft state. [[PROJECT REPORT - GB10-018 - Restoring the complete Inkling draft state for a second turn|The Inkling restoration study]] documents the extra state required in a different architecture.
- Long answers and competing conversations change the ratio of prompt processing to decoding and the availability of saved state. They need their own latency distribution.
