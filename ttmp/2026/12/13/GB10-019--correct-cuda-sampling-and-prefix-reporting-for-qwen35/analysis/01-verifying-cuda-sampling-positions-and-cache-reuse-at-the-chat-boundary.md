---
Title: Verifying CUDA sampling positions and cache reuse at the chat boundary
Ticket: GB10-019
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/engine.rs
      Note: Restoration result for chat
    - Path: repo://crates/cuda/src/qwen35.rs
      Note: Row selection and sampled logits
    - Path: repo://crates/cuda/tests/tp2_qwen35_parity.rs
      Note: Screened graph regression and prefix counts
    - Path: repo://crates/serve/src/lib.rs
      Note: Service telemetry
ExternalSources: []
Summary: Trace repeated initial predictions on the CUDA Qwen35 path and report the true number of prefix tokens reused.
LastUpdated: 2026-12-13T22:32:39.664602027-05:00
WhatFor: ""
WhenToUse: ""
---

# How a CUDA graph replay selected the wrong Qwen logits

> [!summary] A deterministic wrong answer
> Greedy generation on Qwen3.5-4B returned plausible answers at about 72 tokens per second on the NVIDIA GB10. A fixed-seed sampling test repeatedly produced the opening word until the 64-token limit. The same request succeeded after moving one row index to the Rust methods that execute every time a graph runs. This report follows the numerical discrepancy from a chat response to an offset in GPU memory, then describes how to test the repair.

## A reproducible sampling failure

Consider an application asking the server to name three common database indexes in a sentence. It sends a short prompt to a server that has already processed other questions. Each of two calls uses temperature 0.7, nucleus probability 0.9, seed 37 and a limit of 64 completion tokens. The beginning of the answer reads `ThreeThreeThreeThreeThreeBThreeThreeThree`. Both calls produce identical text and stop at the length limit.

Reproducing the same string is useful for debugging. It establishes that a given sequence of earlier requests is sufficient to reproduce a symptom. It tells us little about whether the probability distribution given to the sampler was the correct one. The identical strings in this case would have passed a test that compared only the two completion digests.

The model was the GGUF Qwen3.5-4B-Q4_K_M checkpoint. Its token embedding also serves as its output projection. The preceding study, [[PROJECT REPORT - GB10-014 - Loading Qwen3.5 tied embeddings as a quantized CUDA output projection|Loading tied embeddings]], explains how the loader selects that tensor. The important fact for this investigation is its individual storage format. Despite the name of the file, the output matrix is Q6_K. It has 248,320 vocabulary rows and 2,560 columns. Those dimensions select a specialized CUDA computation.

## Two consumers of the output projection

Let $h_t$ be the normalized hidden vector at token position $t$ and let row $w_j$ represent vocabulary item $j$. The projection produces a vector of real scores

$$
z_{t,j}=\sum_{k=0}^{D-1} h_{t,k} w_{j,k}.
$$

The greedy consumer needs only the index of the largest score. The sampler needs scores for a distribution. Under temperature $T>0$, before any filtering, a token has probability proportional to $\exp(z_{t,j}/T)$. Applying top-k or top-p changes which candidates survive. Each policy still starts with the scores of the same hidden vector.

For large Q6_K matrices the engine uses a representation called `Q6KP`. It separates the high four bits and low two bits of each code. During greedy selection a screened evaluation can avoid fetching low bits for many candidates. The selection produces the winning token. For callers that require a full score vector, `Qwen35Cuda::read_local_logits` launches the full one-row quantized projection on demand. It relies on the input activations still present in the scratch buffers. The two consumers therefore have a precise agreement condition. With a unique maximum and the same activation, the greedy winner must equal the index of the maximum in the returned full scores.

```mermaid
flowchart TD
    A[Normalized activations in GPU scratch] --> B[Screened greedy selection]
    A --> C[Full one-row projection]
    D[Host index of current output row] --> C
    B --> E[Winning token ID]
    C --> F[Vector of vocabulary scores]
    F --> G[Argmax for the regression test]
    F --> H[Temperature and sampling]
    E --> I{Same token}
    G --> I
```

The test uses the full logits that the engine already produces for a sampling request. A second numerical implementation would require an additional argument about rounding, activation packing and quantization scales. Comparing the two real consumers directly isolates whether the selected token can be recovered from the scores handed to the sampler.

## Absolute token position and scratch row are different coordinates

A prefill processes several input tokens together. The matrix of current activations contains one row per token in that launch. For a final prefill chunk of $m$ tokens, its last row is $m-1$. Decode ordinarily processes one token. Its current activation always occupies row zero, even when the absolute token position is several thousand.

The method `read_local_logits` takes a stored host index $r$ and computes three byte offsets relative to the corresponding allocations. For hidden width $D$ they are

| Buffer | Representation | Byte offset |
|---|---|---:|
| `d_xn_bf16` | BF16 activation | $2rD$ |
| `d_xn_q8` | One quantized byte per column | $rD$ |
| `d_xn_ds` | Eight bytes of metadata per group of 16 | $8r(D/16)$ |

For the 4B model, a stale value of two advances those pointers by 10,240, 5,120 and 2,560 bytes. All three offsets can remain inside their allocations. The old rows still contain finite numbers and a complete projection produces finite logits. Bounds checks cannot identify an activation from the wrong step.

## What graph capture actually recorded

The original `launch_trunk_body` selected kernels, submitted their work and assigned the host field `last_head_row0`. On the first execution the host calculated the right index. During graph capture the closure also ran. When the engine later launched the instantiated graph, the GPU performed the recorded computation. Rust did not call the body-builder closure again. Any later prefill could therefore leave the host field pointing at a different activation.

The smallest useful reproduction must include a previous execution. Starting a new process and checking only its first token can conceal the problem. The sequence below is the one used by `qwen35_screened_logits_follow_graph_replay_after_prefill` in `crates/cuda/tests/tp2_qwen35_parity.rs`.

```text
execute one-token steps for tokens 1 and 2 to warm and capture
reset sequence state while retaining the reusable graph
first = prefill([5, 7, 9])
winner, logits = step_logits(first, absolute_position = 3)
assert winner == index_of_maximum(logits)
```

After the three-token prefill the correct host index is two. The following one-token step writes the new activation to row zero. The old implementation kept reading row two. In the failing synthetic model the GPU chose token 14420 and the maximum of the returned vector was token 61. These integer results made the failure independent of judgments about how a sentence should read.

## Varying one optimization at a time

The synthetic output matrix has 16,384 rows and 256 columns. These are the smallest dimensions that satisfy the existing screen policy in `QscLinear::enable_q6kp_screen`. A smaller toy model would exercise a different output computation. The test reuses the finite quantized blocks that already supported QSC parity checks. Both suites now use `crates/cuda/tests/common/mod.rs`.

| Execution policy | Original | Repaired |
|---|---|---|
| Disable CUDA graphs with `Q35_NO_GRAPH=1` | Pass | Pass |
| Disable output screening with `LUNATIC_NO_Q6KP=1` | Pass | Pass |
| Use both optimizations | 14420 versus 61 | Pass |

Each control removes one condition needed by the failure. Eager execution runs the host assignment on each step. With screening disabled, the normal projection has already supplied the complete scores. These observations guided the repair and also explain why kernel-level tests of either optimization on its own had not revealed the defect.

## Moving the assignment to execution

Commit `90ad14b` stores a plain Rust `usize` in the mutable runner. The entry points set the row after submitting their corresponding computation. The final prefill chunk selects $m-1$. A single-token step selects zero after either a graph replay or a direct launch. Verification records the origin of its output rows. No new device allocation, synchronization or host-device copy is needed.

Disabling graph replay would also have passed the test. It would have changed the launch cost of every greedy token. Disabling screening would have required reading more of the output matrix. A host assignment at each execution preserves both optimizations. The important review question for a new launch path is whether it updates every host-side fact consumed after the graph returns.

The same investigation exposed a measurement problem. `CudaEngine::chat_stream` calculated a restored prefix length, then passed only the uncached suffix downstream. The service reported zero even in a synthetic case that restored 18 tokens. `CudaSpecStats::cached_tokens` now carries the measured count to `chat_tokens_with_opts`. A test verifies that the next incompatible request reports zero. On a real long dialogue the corrected value was still zero. That observation led to a separate investigation of the changing assistant markers in GB10-021.

## Verification on the real checkpoint

The fixed-seed response now reads “Three common database indexes are B-tree, hash, and full-text indexes.” Both calls stopped naturally after 15 completion tokens. The repair also preserved all 17 other response digests in the original suite. Running a separate release build reproduced all 19 development-build replies, including finish reasons and token counts.

| Observation | Original release | Repaired release |
|---|---:|---:|
| Median generation, nine 128-token requests | 72.325598 tok/s | 72.298662 tok/s |
| Median first event on those requests | 38.830343 ms | 39.174518 ms |
| First fixed-seed request, complete | 1,085.264 ms | 296.898 ms |
| Second fixed-seed request, complete | 1,071.349 ms | 285.481 ms |

The fixed-seed calls have different lengths. Their elapsed times quantify the user-visible symptom. The fixed-length greedy comparison is the appropriate one for an execution cost estimate. A 0.037% change in median generation on these samples gives no evidence of an appreciable slowdown or speedup. The model still wrapped one JSON response in a Markdown fence, which fails a strict JSON test.

## Reproduction and review

Begin with the [six experiments and exact commands](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-019--correct-cuda-sampling-and-prefix-reporting-for-qwen35/reference/02-experiment-log-and-numerical-results.md). The [control matrix](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-019--correct-cuda-sampling-and-prefix-reporting-for-qwen35/scripts/01-control.sh) records a child status for every mode. Compare the [original failure](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-019--correct-cuda-sampling-and-prefix-reporting-for-qwen35/scripts/01-first.txt) with the [repaired GPU tests](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-019--correct-cuda-sampling-and-prefix-reporting-for-qwen35/scripts/02-tests.txt). The [original-to-development comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-019--correct-cuda-sampling-and-prefix-reporting-for-qwen35/scripts/03-summary.txt) and [development-to-release comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-019--correct-cuda-sampling-and-prefix-reporting-for-qwen35/scripts/06-summary.txt) retain both timing denominators. Run the [streaming client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/07-stream.py) through its service wrapper to preserve the request order.

### Later

- Check the same score identity on a physical two-GPU connection. The available Spark validated only the single-device computation and simulated rank partitioning.
- Evaluate broader sampling quality separately. A unique argmax regression detects the stale row, while distributional agreement also depends on the lower-scoring alternatives.
