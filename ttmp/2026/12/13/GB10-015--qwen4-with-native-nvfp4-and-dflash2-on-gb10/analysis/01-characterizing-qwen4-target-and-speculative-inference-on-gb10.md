---
Title: Characterizing Qwen4 target and speculative inference on GB10
Ticket: GB10-015
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda.rs
      Note: Native GPU test and benchmark
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Qwen4 generation and target verification
ExternalSources: []
Summary: Verify the shared DFlash2 implementation against its original CUDA model family. Measure prompt, generation, acceptance and exactness independently.
LastUpdated: 2026-12-13T22:09:28.029634396-05:00
WhatFor: ""
WhenToUse: ""
---

# Measuring native Qwen4 from checkpoint load to the last streamed token on DGX Spark

> [!summary]
> The native Qwen4-35B-A3B NVFP4 checkpoint and DFlash2 ran on one DGX Spark. On a fixed three-prompt test, two pairs of fresh servers gave 2.21× and 2.25× the ordinary streaming rate. A 6,816-token document with a six-token response behaved differently. The repeated request took about 2.04 seconds to its first output event in either mode. Measuring both intervals explains where the additional model is useful.

## What a native checkpoint supplies

A CUDA inference engine needs the model's tensor data, its architecture, and the tokenizer and message format used to turn a conversation into integer inputs. A GGUF container can hold much of that information in one file. The native Qwen4 path accepts a directory. Its configuration describes the layers and tensor shapes, and a Safetensors index associates tensor names with individual files. A second directory describes the smaller DFlash2 model that proposes candidate tokens.

Our copy of the RadixArk target occupied 46,909,818,878 bytes on disk. The draft occupied 790,328,424 bytes. The [load record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/02-native.txt) includes the SHA-256 of each configuration and of the target index. The serving binary identified version 0.4.5. The driver on this GB10 was 580.178.04, and the CUDA dispatcher selected `Sm121a`. The test used one generation slot and a 32,768-token context.

Disk footprint, allocated model memory and current device-wide occupancy answer three different questions on a unified-memory system. The direct process reported 118.63 GiB occupied after the first load. That value also reflects other allocations. The initial load took 45.47 seconds. Several fresh processes subsequently took approximately six to nine seconds each. Clearing shared host caches to reproduce a first load would affect unrelated workloads. The experiments retain both observations and keep startup separate from generation. [[PROJECT REPORT - GB10-023 - Choosing a context length on the shared memory of DGX Spark|The memory study]] explains how the runtime sizes a slot against its available budget.

The GGUF-oriented `info` command failed on the directory. We therefore ran `perf_qwen4_cuda` with this exact input and checked its reported context, device, draft status and precision before starting the HTTP test. A successful native load supplies evidence that the backend accepted the files. It leaves the question of numerical agreement open.

## What the verifier commits

The model mixes recurrent layers with attention layers. For every sequence, the runner maintains recurrent state, attention keys and values, the history needed by per-layer embeddings, and the token position. Prefill processes the prompt in chunks and returns the first output token. In ordinary greedy decoding, the current output becomes the next model input. The token with the highest score wins.

DFlash2 uses activations from the target to predict a sequence of possible continuations. Its initial block contains the current anchor and seven proposed tokens. The target computes a row of scores for each possible next position. The engine accepts the matching prefix, emits the target's next decision and advances only the corresponding state. A disagreement early in a block leaves later rows with the wrong input history, so their scores cannot determine subsequent output.

```mermaid
flowchart TD
    A[Read target and draft configurations] --> B[Prefill prompt and produce the anchor]
    B --> C[Propose seven tokens]
    C --> D[Verify candidate rows on the target]
    D --> E[Locate the first disagreement or block end]
    E --> F[Commit only the valid prefix to sequence state]
    F --> G[Deliver output to the request]
    G -->|More requested| C
    G -->|Stop or limit| H[Finish response and record usage]
```

The relevant functions are `Qwen4Cuda::prefill_slot`, `generate_stream` and `run_df2_round` in `crates/cuda/src/qwen4_runner.rs`. The draft's `commit_ctx_async` and `propose_block8_async` live in `crates/cuda/src/qwen4_dflash2.rs`. The direct harness is `crates/cli/src/bin/perf_qwen4_cuda.rs`. Its counters distinguish verification rounds from accepted proposals. A final round may accept more positions than the response budget allows the client to receive.

Let $K$ be the number of verification rounds, $A$ the number of matching proposals and $N$ the delivered completion length. For an uninterrupted round, the target contributes one decision in addition to the accepted proposals. The internal average is $1+A/K$. The client receives $(N-1)/K$ decode intervals per round when all decode work is speculative. The two ratios may differ at a stop or length limit. The prefill token accounts for the subtraction.

## Keeping one target definition

The first [three-prompt comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/00-native.txt) failed on prose. One path continued a sentence with “When” and the other with “As”. Comparing elapsed times after this split would mix the computational change with a change in generated content. The direct test stopped, and we reran the failing configuration with precision controls.

| Converted dense weights | KV cache | Exact greedy answers |
|---|---|---:|
| FP8 | FP8 | 2 / 3 |
| FP8 | BF16 | 1 / 3 |
| BF16 | FP8 | 3 / 3 |
| BF16 | BF16 | 3 / 3 |

The NVFP4 routed experts were present in every row. The `--bf16` switch changes several other projections at once. Code and prose in the successful BF16-weight, FP8-cache control took about twice as long per token on the ordinary path. This control isolated a class of numerical choices. To locate the change precisely, the [[PROJECT REPORT - GB10-020 - Preserving the native Qwen4 target during speculative verification on DGX Spark|verification study]] compared reductions with identical input rows. Matching the single-row projection arithmetic during verification restored the three greedy answers without requiring a global precision change. A subsequent [[PROJECT REPORT - GB10-024 - Seeded target verification with DFlash2 on Qwen4|seeded study]] treated the additional sampling state separately.

The direct run then measured the quality of the proposed continuation. It recorded 100 accepted proposals out of 210 on code, 108 of 176 on structured output and 52 of 233 on prose. Including the target decision gives means of 3.94, 6.40 and 1.69 positions per round respectively. This ordering predicts which streaming requests should benefit most. It cannot predict the absolute rate because the cost of a verification round varies with its width and the experts selected by the input.

## What the HTTP client measures

The client posted to `/v1/chat/completions` on loopback. The short suite rotates code, structured generation and prose through three positions. Each generated 128 tokens. A first event records the elapsed time from submission to the first timed output. If a response contains $N$ completion tokens and the recorded first and last event times are $t_1$ and $t_N$ in seconds, the streaming rate is

$$
R_{\mathrm{stream}} = (N-1)/(t_N-t_1).
$$

The whole-request rate divides the complete output count by elapsed time from submission to completion. Tokenization, prefill and the first event all contribute to that denominator. For each suite the reducer checks event ordering, request hashes, response digests, termination and token accounting before comparing speed.

The [initial service pair](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/03-summary.txt) used a later release with the attention-boundary fix. The table reports medians. Each task has three runs, and the combined row takes the median over all nine.

| Request | Ordinary | DFlash2 | Rate ratio |
|---|---:|---:|---:|
| Code | 58.41 | 132.21 | 2.26× |
| Structured | 58.55 | 202.41 | 3.46× |
| Prose | 58.62 | 69.22 | 1.18× |
| All nine, streaming | 58.55 | 132.21 | 2.26× |
| All nine, whole request | 57.42 | 125.15 | 2.18× |

First-event medians were 61.56 and 61.14 ms. The two servers matched on all 19 recorded responses, including arithmetic, JSON parsing, a repeated seed, stop handling and two document questions. The long question was an exception in elapsed time. The ordinary service took 16.08 seconds in total, and the speculative one took 2.23 seconds. A previous test had also observed a slow first document question with the draft enabled.

## Separating process startup from file access during a request

To investigate, we started four more servers in ordinary, speculative, speculative, ordinary order. This alternates which mode runs first in each adjacent pair. The same long question and follow-up appeared twice in each process. The [measurement client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/04-memory.py) reads the owned server's minor and major page-fault counters and bytes read from storage around each request. A page fault occurs when a process accesses a virtual address that requires the operating system to establish or update a mapping. A minor fault requires no storage read. The process counters do not identify the underlying file.

```text
for server in [ordinary, draft, draft, ordinary]:
    start_fresh_process_and_check_model()
    replay_short_and_feature_requests()
    for repetition in [first, repeat]:
        for message_history in [document, follow_up]:
            before = process_counters(server)
            reply = stream(message_history)
            after = process_counters(server)
            verify_against_original_response(reply)
            save(after - before, first_event, whole_request)
```

All 84 responses matched the original controls. The two matched short comparisons gave 124.01 versus 56.09 and 129.21 versus 57.42 intervals/s. The [long-request measurements](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/05-summary.txt) tell a different story.

| Process | Major faults, first | Read bytes, first | First event, ms | Repeat first event, ms |
|---|---:|---:|---:|---:|
| Ordinary A1 | 2,332 | 268,267,520 | 2,874.28 | 2,064.74 |
| Draft B1 | 9 | 897,024 | 2,134.75 | 2,055.25 |
| Draft B2 | 0 | 0 | 2,137.97 | 2,025.84 |
| Ordinary A2 | 0 | 0 | 2,175.67 | 2,023.57 |

Every repeated document question reported zero major faults, zero bytes read and zero tokens reused from the application prefix cache. Warm memory mappings can coexist with a fully recomputed prompt. The largest storage read coincided with the slowest first event. The observed 810 ms difference from its repeat explains only a fraction of the earlier outlier. The original request lacked these counters, so its cause remains undetermined.

## Applying the result

A short response following thousands of prompt tokens leaves little time for a faster decode loop to save. On a longer answer, the number of matching proposals becomes important. Compare these three deliberately small greedy cases with [[PROJECT REPORT - GB10-022 - Why Qwen4 wins a structured benchmark and trails a mixed workload on DGX Spark|the 75-request sampled workload]] before choosing a deployment expectation. The two studies use different binaries and output distributions. The [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/reference/02-experiment-log-and-numerical-results.md) retains the exact configurations, raw responses and reduction commands.

## Later

- Extend the process counters to a longer latency study when there is a specific service-latency objective.
- Compare prefill and verification at multiple simultaneous slots only after testing each slot's numerical behavior and cache contents.
