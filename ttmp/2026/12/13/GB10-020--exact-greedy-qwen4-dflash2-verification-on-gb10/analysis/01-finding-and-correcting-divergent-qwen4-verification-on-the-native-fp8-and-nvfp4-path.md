---
Title: Finding and correcting divergent Qwen4 verification on the native FP8 and NVFP4 path
Ticket: GB10-020
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_hc_ple.cu
      Note: Per-row two-way FP32 partials
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Single-slot selection
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Partial-by-partial verification
ExternalSources: []
Summary: Pin the source of the default greedy response difference measured in GB10-015.
LastUpdated: 2026-12-13T22:38:14.907719529-05:00
WhatFor: ""
WhenToUse: ""
---

# Preserving the native Qwen4 target during speculative verification on DGX Spark

> [!summary]
> A Qwen4 DFlash2 run agreed with ordinary greedy decoding on two of six prompts. We could make both outputs agree on all six by disabling a specialized kernel. That changed four of the ordinary answers. Reusing the original two-part FP8 reduction for each verified token preserved all six ordinary answers and matched every one of 8,192 IDs on a longer public prompt. On that prompt, verification reached 179.544 tokens per second and the original target reached 57.446.

A benchmark for lossless speculative decoding has an unusually strong criterion for a greedy request. Given the same prompt, model, arithmetic and tie policy, the target defines an ordered sequence of token IDs. A draft is free to produce a different sequence. The protocol that checks it must recover the sequence that the user would have obtained by running the target alone.

This article examines native RadixArk Qwen4-35B-A3B NVFP4 weights with the corresponding DFlash2 drafter on one NVIDIA GB10. The CUDA runner uses FP8 dense inputs and a quantized key/value cache. We work with the current single-slot greedy algorithm and its actual verification widths. Native safetensors loading and this runner have different call sites from the GGUF graph implementation. An engineer investigating the latter should begin with the model dispatch in `crates/cuda/src/engine.rs`.

## A precise reference for a speculative round

After a prompt, the target has already produced an output token. Call it the anchor. Its row has yet to be inserted into the target state. The drafter supplies seven additional tokens. A history search can extend a repeated sequence by four or eight more tokens. For a width of eight the verification inputs are the anchor and the seven candidates. Each output row predicts the token following its input.

Suppose the draft begins A, B, C and the corresponding target choices are A, B, X. The target has validated two proposals. A third token, X, is immediately available. The state must now include the old anchor, A and B. X becomes the next anchor. Retaining C or a later candidate in the recurrent state makes the next round incorrect even if its first three visible outputs are right. The same principle applies to attention state, per-layer token features and the draft's view of target activations.

```mermaid
flowchart TD
    H["Committed prompt and output history"] --> A["Current anchor"]
    A --> D["Draft seven continuations"]
    D --> X["Choose width and extend repeated suffixes"]
    X --> V["Compute target rows with causal visibility"]
    V --> T["Select one greedy target ID per row"]
    T --> P["Count matching proposals until first mismatch"]
    P --> S["Commit anchor and matching proposal inputs"]
    P --> E["Emit matching IDs and one target choice"]
    S --> H
    E --> A
```

The proof is by induction on the accepted prefix. The first target row has the same history as ordinary decoding. If its result matches, the next row also has the correct history. At the first mismatch only the target's choice is valid. Rows after that decision were computed using an incorrect history and can be discarded. The argument requires the target choice to be the same for a given history under both ways of evaluating it. Floating-point code can violate this premise.

## Two comparisons expose a misleading success

The direct harness loads the target and draft, records the rendered prompt IDs and generated IDs, releases the runner and loads the ordinary target. The model, tokenizer, initial sequence, stop rules and limits are held fixed within each pair. The baseline ordinary run is retained separately for later comparisons. This design makes it possible to distinguish a repaired verifier from a changed reference.

| Configuration | Speculation equals its ordinary run | Ordinary run equals original |
|---|---:|---:|
| Initial runner | 2/6 | 6/6 |
| Disable the single-row hyperconnection kernel | 6/6 | 2/6 |
| Disable QSA tensor cores | 1/6 | 1/6 |
| Disable both | 6/6 | 2/6 |
| Disable the split reduction | 6/6 | 1/6 |
| BF16 language model head | 3/6 | 4/6 |
| BF16 dense inputs | 6/6 | 1/6 |
| BF16 option | 6/6 | 1/6 |
| Apply the single-row reduction to each verified input | **6/6** | **6/6** |

The two passing baseline prompts were short arithmetic and code. The four failures shared 13, 22, 55 and 4 initial generated tokens with the original answers. A test that limited evaluation to the first generated token would have passed every case. Testing only a few examples of one type can conceal the same issue.

The simplest change was to disable the fast single-row kernel. The second column gives a reason to try it. The third column disqualifies it for this purpose. Changing precision throughout the model has an even wider effect. The full variant table and first differing positions are in [the direct comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/03-summary.txt).

## Locate the first difference with identical input

A hyperconnection mixes multiple residual streams. The first operation examined here projects an 8,192-component normalized activation into 256 low-rank components and four injection components. Both implementations read the same input and FP8 weights. They divide the inner product into partial sums and multiply each result by a scale. The next kernel reduces those partials.

For a single output component, the mathematical expression is

$$
d_j = s_j \sum_{k=0}^{8191} x_k W_{jk}.
$$

The single-row implementation divides the inner dimension into two parts. The multi-row implementation uses eight parts and different instructions within each part. The placement of rounding in these sums and in the multiplication by the scale changes with the grouping. FP32 accumulation still has finite precision. An early difference can disappear when converted to BF16 or survive in another component and influence a later block.

We replayed the same first input of layer zero through both policies and captured the normalized words, projected sums, converted low-rank values, injection buffer and mixed activation. The [first-layer trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/06-anchor.txt) shows exactly where equality was lost.

| Verification | Unequal normalized words | Unequal FP32 sums | Unequal injection words | Unequal mixed words |
|---|---:|---:|---:|---:|
| Original width 8 | 0 | 248/260 | 4 | 0 |
| Revised widths 4, 8, 12, 16 | 0 | 0 | 0 | 0 |
| Forced width 32 | 0 | 0 | 0 | 1,670/2,048 |

The first component was −18.848196 in one evaluation and −18.848198 in the other. The initial mixed activation still agreed at width eight. The trace establishes an arithmetic discrepancy. It does not locate the exact later layer where a winning vocabulary ID changes. The intervention and full sequence comparison supply separate evidence that targeting this reduction is sufficient for the tested cases.

## Implement the same reduction once per row

`Qwen4Cuda::forward_body` calls `launch_hc_mix` before attention, before the feed-forward computation and at the output head. The selection argument is `spec_verify && !batched`. For an eligible FP8 projection the existing `q4_hc_down_m1_fp8` kernel now indexes the token on the third launch dimension. Four warps cover four output components and the second dimension identifies the two partial sums. Keeping the token index independent of that dimension preserves the ordinary arithmetic.

```text
for each input row i in parallel
    for each split s in {0, 1} in parallel
        for each output component j in parallel
            a = decode_warp_sum(x[i], weights[j], s)
            partial[(s * M + i) * N + j] = a * scale[j]

for each i, j
    output[i, j] = partial[0, i, j] + partial[1, i, j]
```

The offset convention matters. The consumer expects split-major planes with row-major storage inside each plane. If a second token writes to the first token's address, a width-one test cannot catch it. The regression `qwen4_hc_verification_preserves_each_decode_partial` compares each split independently with separate single-row calls. All ten tests in [the CUDA Qwen4 kernel suite](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/07-kernels.txt) passed.

Space for the intermediate buffer follows the largest product of row count and split count among supported launches. A small configured prefill chunk alone is insufficient to establish that bound. The ordinary multi-row implementation can use 16 rows and eight partials, while verification reserves up to the compile-time maximum width with two partials. The allocator accounts for both.

The forced 32-row result explains why a maximum scratch dimension is a poor description of supported operation. `SuffixHashTable::try_extend` starts at eight and appends at most eight. Shortening produces a four-row case. Twelve and sixteen are reachable. Thirty-two requires a different continuation policy and additional checks on later operations. Width 32 remains outside this result.

## Graph execution and the no-graph control

The diagnostic switch `Q4_NO_GRAPH=1` originally bypassed graph construction. The single-slot draft loop then lacked a launch for that case. It could proceed to inspect host storage without a submitted round. A temporary check stopped that experiment before any result was accepted. The fix extracted `launch_df2_round` so that capture and direct dispatch call the same implementation. A repeat with graphs disabled matched all 128 generated IDs in 21 rounds.

This is a useful check whenever graph replay is suspected. Verify that both controls actually enqueue the intended work. In [[PROJECT REPORT - GB10-019 - How a CUDA graph replay selected the wrong Qwen logits|the Qwen graph study]], a changing selection of output rows was the decisive variable. Here a different reduction was present inside the computation itself.

## Generation speed with the reference held fixed

The long test used the [public ninfer Qwen4 workload](https://github.com/Neroued/ninfer/blob/master/docs/performance/qwen4-35b-a3b.md), its structured JSONL request, a 16,384-token context and a 4,096-token prefill chunk. An instrumented optimized development binary recorded widths and output IDs. For 8,192 generated IDs, the prefill has already supplied the first token. The rate below divides 8,191 by timed generation seconds.

| Policy | Rounds | Accepted / offered | Seconds | Generated tokens/s | Ordinary tokens/s |
|---|---:|---:|---:|---:|---:|
| Allow history extension | 901 | 7,297 / 12,667 | 45.621220 | 179.544 | 57.446 |
| Cap width at eight | 1,286 | 6,912 / 9,002 | 49.251934 | 166.308 | 56.837 |

Both runs match every generated ID in both ordinary runs. The extended policy completed 106 width-eight rounds and 795 width-sixteen rounds. The fraction of accepted candidates fell as the number offered grew. Yet the rate increased by 7.96%. A useful performance model is the number of emitted tokens divided by the duration of the round. Acceptance fraction alone omits both the change in width and the cost of verification. Counts include work done in the last block even if the client reaches its requested limit partway through it.

For another check, nine fixed-length streamed replies had median generation rates of 58.184 and 130.819 tokens/s. Short and feature-test response digests agreed. A long request first encountered a 2,048-token context limit despite a request for 32,768. A later run received the requested capacity and answered both retrieval questions. Two simultaneous requests also produced different digests from serial requests. The narrow selection in this change leaves batched arithmetic open for separate investigation.

## Reproduction and review

1. Use the native checkpoint and draft identities in [the family inventory](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/02-list.txt). The comparison uses one GPU and one sequence. Keep the original ordinary answers.
2. Run [the width experiment](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/08-wide.sh) in a disposable tree following [the chronological record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/reference/02-experiment-log-and-numerical-results.md). Recompute the equal prefixes with [the ID reducer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/03-analysis.py). Inspect [the complete long-run result](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/08-summary.txt).
3. Review `c815ce8` in `crates/cuda/cu/qwen4_hc_ple.cu`, `crates/cuda/src/qwen4_runner.rs` and `crates/cuda/tests/qwen4_kernels.rs`. Review `5c35f80` for direct execution. Inspect grid dimensions, physical addresses and the reduction order before measuring generation.
4. Keep the timing definition with the output. This greedy direct experiment ran alongside a CPU build. It cannot establish a lead over an external stochastic benchmark using a different checkpoint representation and measurement window.

## Later

- Apply the fixed-history comparison to batched rows where other requests can change the kernel selection.
- Compare seeded target draws before accepting sampled speculation.
- Recheck each intermediate projection before allowing a new 32-row verification policy.
