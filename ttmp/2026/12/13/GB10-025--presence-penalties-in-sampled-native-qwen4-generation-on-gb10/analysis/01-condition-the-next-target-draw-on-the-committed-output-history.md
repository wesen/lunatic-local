---
Title: Condition the next target draw on the committed output history
Ticket: GB10-025
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_ops.cu
      Note: Subtract penalties before the softmax
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Stage, commit and reset first appearances
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Causal and reordered-slot checks
    - Path: repo://crates/serve/src/http.rs
      Note: Parsing the coefficient into the sampling configuration
ExternalSources: []
Summary: Match the public Qwen4 sampler’s presence term across ordinary and speculative generation.
LastUpdated: 2026-12-13T23:55:11.784350554-05:00
WhatFor: ""
WhenToUse: ""
---

# Causal presence penalties during native Qwen4 verification

> [!summary]
> Speculative generation can evaluate several positions before it knows which proposals the target will accept. The presence penalty for each row must reflect exactly the generated tokens available at that position. A byte per vocabulary entry records the earliest visible row. The implementation preserved five paired streamed answers and the later full 8,192-token comparison. The GPU adjustment took about 29 µs per launch across two mixed activity traces.

The public single-Spark Qwen4 benchmark sends `presence_penalty=1` at positive temperature. The original native CUDA path accepted the HTTP request yet the coefficient never reached the sampler. This difference affects the generated text, the probability of accepting speculative proposals and sometimes how long inference runs. A speed comparison requires an account of all three.

This work covers positive-temperature native Qwen4 generation on CUDA. The end-to-end tests use one GB10, one slot and the RadixArk Qwen4 target with either ordinary decoding or the native DFlash2 drafter. A separate device test checks the mapping from batched rows to physical slots. Frequency adjustment, prompt repetition controls and other backends have separate semantics. The public setting uses a zero frequency coefficient.

## The distribution at one position

For token ID $v$ with raw logit $z_v$, let $H_i$ be the generated sequence available when predicting output $i$. The adjusted score is

$$
z'_{i,v}= z_{i,v} - p\,\mathbf{1}\{v \in H_i\}.
$$

A positive coefficient $p$ reduces a score once, whether the token occurred once or a hundred times. A negative coefficient increases it. Temperature, top-k, top-p and the final random draw operate on the adjusted scores. With temperature 0.6, a coefficient of one multiplies the relative weight of an already generated token by $\exp(-1/0.6)$, approximately 0.189, compared with an unchanged token. A candidate can also cross the top-k boundary, which changes the set available for the draw.

The [reference request setup](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/session/context_execution.cpp#L65-L70) uses generated history. Its [commit operation](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/program/commit.cpp#L146-L156) updates the retained entries. The [distribution calculation](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/sampling/kernels/distribution.cuh#L103-L108) tests whether the count is positive. These details establish a testable meaning of the coefficient for this workload. A token appearing only in the prompt receives no penalty on the first draw.

## How a request reaches the kernel

The change in `f0225f3` extends the existing sampling configuration. This is a source change for Rust callers that construct either configuration with a complete struct literal. They must supply `presence_penalty`. Existing ordinary behavior uses `0.0`. HTTP clients that omit the field continue to select zero.

| Component | Responsibility |
|---|---|
| `crates/serve/src/http.rs`, `sample_of` | Read the coefficient on the existing positive-temperature path. The parser uses the interval [−2, 2]. |
| `crates/model/src/sample.rs`, `SampleCfg` | Carry the field alongside temperature, top-k, top-p and min-p. |
| `crates/serve/src/lib.rs` and `crates/cuda/src/runner.rs` | Convert request settings to `CudaSampleCfg`. |
| `crates/cuda/src/qwen4_runner.rs` | Reset physical history, stage the current inputs and choose the appropriate vocabulary projection and sampler. |
| `crates/cuda/src/params.rs` and `crates/cuda/cu/qwen4_ops.cu` | Pass `Q4PresenceArgs` and execute `q4_apply_presence` on the projected logits. |

The ordinary path adds the current generated input ID before computing the next target choice. Speculative verification evaluates several input positions together. A Boolean per token for the entire proposed block would penalize IDs before they had occurred. Duplicating the full history for every position would avoid that problem, at a memory and update cost proportional to the width.

## Representing the first visible row

For a fixed block, visibility is monotone. A token can first appear at some input row and it stays present through every later row of that block. Store that first row using one-based indexing. Zero means absent. One also represents a previously committed occurrence, since that ID is visible to every row. The largest verification width is sixteen. The representation therefore fits in one byte. For a vocabulary of 248,320 IDs the table uses 242.5 KiB per physical slot, plus one float for the coefficient. The table and coefficients use the worker's existing host-mapped buffer type.

Consider a committed history containing ID 0. The current input sequence is [1, 2, 3, 2, 0, 3], where ID 1 is the current generated anchor. The first row predicts the next token after processing 1. The second row predicts the token after 2, conditional on 2 being accepted.

| State | ID 0 | ID 1 | ID 2 | ID 3 |
|---|---:|---:|---:|---:|
| Before staging | 1 | 0 | 0 | 0 |
| Earliest visible row | 1 | 1 | 2 | 3 |
| Visible when predicting from row two | yes | yes | yes | no |
| After consuming two inputs | 1 | 1 | 1 | 0 |

If the first two inputs survive, ID 2 stays present even though a later copy was rejected. Both appearances of ID 3 are discarded. The repeated ID 0 retains its previously committed status.

```text
for each input id at zero-based row r
    if first[id] == 0
        first[id] = r + 1

for each projected row r and vocabulary ID v in parallel
    if 0 < first[v] <= r + 1
        score[r, v] -= coefficient

after the target reports how many inputs it consumed
    for each id in the proposed block
        first[id] = 1 if 0 < first[id] <= consumed else 0
```

The commit operation visits only IDs in the current block. When an ID occurs twice the second visit sees the normalized value left by the first visit. The retained prefix always contains at least the anchor when a round commits. Zero remains zero and one remains one, so repeated visits preserve the result.

```mermaid
flowchart TD
  A["Start request and clear its history"] --> B["First draw from prompt logits"]
  B --> C["Stage anchor and provisional inputs"]
  C --> D["Project rows to vocabulary scores"]
  D --> E["Apply visible penalty per row"]
  E --> F["Sample target and compare proposal prefix"]
  F --> G["Commit consumed inputs and discard later appearances"]
  G --> H{"Continue?"}
  H -->|Yes| C
  H -->|No| I["Finish response"]
```

The GPU kernel runs a grid with one dimension covering vocabulary columns in groups of 256 threads and the second covering rows. A single verification block uses temporal row order within slot zero. With a physical slot table, each row is a different ordinary sequence. The relevant visible position is then one for every row. A reversed slot table in the device test catches accidental reliance on row order.

## Demonstrating the effect through the service

The client sends the same structured prompt and seed 7632647173703958409 five times, changing only the coefficient. Temperature is 0.6, top-p 0.95, top-k 20 and the output cap is 128. Each response digest covers reasoning text, a zero byte and visible text. The [pre-change service](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-025--presence-penalties-in-sampled-native-qwen4-generation-on-gb10/scripts/01-before.txt) produced the same digest for every request. The corrected service produced three distinct answers.

| Coefficient | Digest prefix in both modes | Ordinary tokens/s | DFlash2 tokens/s |
|---|---|---:|---:|
| Omitted | ecac4a8a | 57.477 | 181.180 |
| +1 | 94e744d0 | 58.983 | 166.833 |
| −1 | cdd6f33b | 58.608 | 193.146 |
| 0 | ecac4a8a | 59.034 | 195.559 |
| +1 repeated | 94e744d0 | 58.721 | 182.367 |

The [comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-025--presence-penalties-in-sampled-native-qwen4-generation-on-gb10/scripts/04-compare.py) checks request identity, actual text, finish reasons and usage across ordinary and speculative modes. Returning to zero reproduces omission. Repeating +1 after changing the sign and then disabling the term reproduces the first positive answer. These transitions exercise graph reuse and request reset. The [component suite](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-025--presence-penalties-in-sampled-native-qwen4-generation-on-gb10/scripts/03-tests.txt) also checked first occurrences and every score in the small causal and reversed-slot examples.

The early experiment predates two later corrections. [[PROJECT REPORT - GB10-026 - Deterministic top-k sampling on the Spark and the first unequal token|Candidate selection]] and [[PROJECT REPORT - GB10-027 - Why Qwen4 verification must stop at the attention boundary|the attention transition]] explain why a short successful stream is insufficient. With both corrections, the [long sampled run](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-summary.txt) matched the ordinary sequence in all 8,192 positions under the unit coefficient. [[PROJECT REPORT - GB10-024 - Seeded target verification with DFlash2 on Qwen4|Seeded verification]] derives the position-dependent draw used for each target row.

## Direct operation cost

Differences between rows in the HTTP table include different generated tokens, verification lengths and graph capture overhead. To isolate time spent in the adjustment kernel I used the saved Nsight Systems activity summaries from the mixed workload.

| Capture | Calls | Median µs | Mean µs | Total ms | Share of all listed kernel time |
|---|---:|---:|---:|---:|---:|
| Original draft attention | 533 | 25.408 | 29.544 | 15.747 | 0.0779% |
| Revised draft attention | 532 | 24.832 | 28.849 | 15.348 | 0.0792% |

[The extraction script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-025--presence-penalties-in-sampled-native-qwen4-generation-on-gb10/scripts/05-cost.py) reports the two input hashes and the sum of all listed kernel durations in [its output](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-025--presence-penalties-in-sampled-native-qwen4-generation-on-gb10/scripts/05-cost.txt). The denominator includes other GPU activity. It excludes the CPU work of resetting and staging the table. A fused adjustment might remove one launch, but this measurement gives it a low priority relative to vocabulary projection and expert traffic.

## Later

- Validate worker scheduling and seed identity separately from the kernel's reversed-slot test. Physical row mapping alone does not establish complete concurrent request behavior.
- Other backends require their own history semantics before advertising this option across the engine.
- A nonzero frequency penalty requires counts. The first-appearance table deliberately contains only enough information for presence. The [experiment log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-025--presence-penalties-in-sampled-native-qwen4-generation-on-gb10/reference/02-experiment-log-and-numerical-results.md) preserves the exact supported settings and scope.
