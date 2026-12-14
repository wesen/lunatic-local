---
Title: Tracing Inkling from native checkpoint values to token probabilities
Ticket: GB10-046
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/weights.rs
      Note: Layout and gate serialization
    - Path: repo://crates/model/src/inkling.rs
      Note: GGUF arithmetic and loop semantics
    - Path: repo://ttmp/2026/12/14/GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts/00-fixed.json
      Note: Three shared prompts and six histories
    - Path: repo://ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/02-math.py
      Note: Independent checkpoint arithmetic
ExternalSources: []
Summary: Use the published checkpoint and explicit numerical operations to evaluate disagreements independently of either fast decoder.
LastUpdated: 2026-12-14T13:39:54.250480372-05:00
WhatFor: ""
WhenToUse: ""
---

# Evaluating Inkling directly from its quantized checkpoint on DGX Spark

> [!summary]
> Two greedy decoders can choose different tokens after the same prefix. An independent evaluation of Inkling-2-Mini on the DGX Spark identified a systematic discrepancy in our original CUDA implementation. On 860 distinct input histories, the native default matched 752 of the independent FP32 choices. vLLM matched 823 at its sampling boundary. Repairing the order of two operations raised native agreement to 816, or 828 with four optional conversions disabled. The comparison measures numerical agreement conditional on the input. Task success requires a separate evaluation.

## What an independent calculation can establish

A language model specifies a score for every token after an input sequence. The checkpoint stores values used in that function. A serving engine adds decisions about data layout, numeric precision, parallel reduction, caching and speculation. The output of any one engine is consequently an incomplete specification of the intended computation.

Our first evidence came from three prompts about programming, arithmetic and prose. The original native run and a speculative vLLM run first chose different IDs at completion indices 50, 4 and 43. Each discrepancy occurred after identical preceding IDs. The final answers to the arithmetic question were both plausible at the point where they diverged. We needed a comparison that would still be valid after the first different choice.

Let $h$ be an ordered list of input token IDs. Let $z(h)$ be the vector of next-token scores, or logits, from one evaluation. Our measurement holds $h$ fixed and asks which choice maximizes a separately computed vector $z_R(h)$. We also calculate the difference between the largest and second-largest entries. This difference is unchanged if a constant is subtracted from every score. It can therefore be read equally well from logits or from log probabilities.

The [published checkpoint](https://huggingface.co/thinkingmachines/Inkling-2-Mini/tree/ed40e7da625f594fc9c4990f5f66be24873c22d7) already contains quantized expert matrices. Expanding those matrices into FP32 preserves the information stored on disk. No evaluation here reconstructs the weights before quantization. That distinction determines the meaning of the entire experiment.

## The supported inputs

The calculation accepts the frozen short text histories, the original single-shard `inkling2_loop` checkpoint and the fixed three-pass schedule. There are no image tokens. Every position lies within the configured local attention window, the relative embedding extent and the interval before the global length scaling changes. The script asserts these conditions against the loaded configuration. A long-prompt experiment would require implementing the extra attention conditions.

The simplest independent option was an existing model loader. The [loader probe](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/00-torch.txt) read 1,244 tensors, but the installed Transformers build did not recognize the loop architecture through `AutoConfig`. The scalar Rust code in [inkling.rs](https://github.com/wesen/lunatic-local/blob/6a20648cd5486bbd1e66affac8d2194dbe2bdbcb/crates/model/src/inkling.rs) operates on GGUF. Using it would introduce a second conversion of the expert tensors. We used its layer schedule and scalar formulas to check the implementation, and read the original tensor values with `safetensors.safe_open`.

The [source inventory](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/00-source.txt) identifies the installed NVIDIA implementation of the loop, the attention residual, short convolutions and quantization operators. The independent [evaluation program](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/02-math.py) calls eager tensor operations. It imports neither serving engine. The CPU and GPU probes check the required casts, stable sort, gather and padding before any result is collected. This approach isolates implementation errors in the fused kernels and in incremental state maintenance. A mistaken formula common to all three descriptions could still survive the comparison.

```mermaid
flowchart TD
    H["Frozen prompt and continuation IDs"] --> B["Build causal input rows"]
    W["One native safetensors shard"] --> D["Expand one group of experts"]
    B --> E["Eager evaluation with specified rounding"]
    D --> E
    H --> N["Native step on each forced input"]
    H --> P["Worker prompt scores and final-row scores"]
    E --> J["Join by history, prompt and label index"]
    N --> J
    P --> J
    J --> S["Count distinct histories and score disagreements"]
```

## How 24 layers produce 48 visits

Each token has a hidden vector of length 2,304. Layers zero through five form the prelude. Layers six through seventeen run three times using the same matrices. Layers eighteen through twenty-three run once. The resulting count is $6+3\times12+6=48$. A visit index distinguishes computations at different passes through the same stored layer.

The input to an attention sublayer includes a normalized mixture of earlier residual blocks. The current partial block changes at each sublayer. A new block begins at a six-layer boundary. On entering a second or third pass, the evaluator preserves the preceding pass's outputs in a separate list and restores the prelude. Learned queries select earlier residual values. A controller computes a gain and a forget term for each stream. For current value $x$ and retrieved message $s$, it returns $(1-f)x+g s$. Simply feeding the last vector from one pass to the first layer of the next would compute a different function.

```text
partial, blocks = embed_and_normalize(input_ids), []
for (layer, pass_index) in schedule():
    if first_entry_into_core:
        saved = snapshot(partial, blocks)
    if reentry_into_core:
        messages = completed_core_outputs(blocks, partial)
        partial, blocks = restore(saved)
    if entering_final_layers:
        messages = absent
    partial = run_layer(layer, pass_index, partial, blocks, messages)
scores = unembed(normalize(mix(blocks, partial)))[:200058]
```

The attention calculation uses 24 query heads, eight key and value heads, and three queries per key head. Each head has 128 channels. A separate 16-channel relative vector contributes scores indexed by token distance. The implementation projects the query and relative vectors, applies learned scales and limits their lengths. It includes the attention sink in the softmax denominator. The sink contributes no value to the weighted sum. The causal mask removes positions to the right of the current query. A short convolution uses only the current and three preceding positions, with zero padding at the start. These details permit a full parallel evaluation of the short histories without a KV cache.

## Reading a mixed-precision expert layer

The router computes 128 sigmoid scores. It adds a learned bias to choose eight experts and gathers the **unbiased** scores for their normalized mixture. The evaluator sorts the assignments by expert, applies each matrix to its input rows, restores the original token and assignment order, and sums eight contributions. This order matters for reproducibility. The native combined gate and up matrix stores alternating rows. Treating its two halves as separate projections, as in a different serialized layout, would silently change every expert result.

The script expands each packed NVFP4 byte into low and high nibbles in that order. The magnitude table is $0,0.5,1,1.5,2,3,4,6$. A sign bit selects the sign. For a group of 16 values, the decoded code is multiplied by the stored E4M3 scale and the checkpoint's outer scale ratio. MXFP8 uses an E4M3 number and a shared power of two for 32 consecutive values. The stored exponent has bias 127. The [small tests](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/02-test.py) include zeros, opposite signs, midpoint rounding, nibble order and powers of two. One early fixture attempted to store a very small combined scale directly in E4M3. The conversion yielded zero. Separating the inner and outer scales made the fixture representable.

Only two experimental switches change the eager calculation. One rounds selected vectors and sublayer results to BF16 and expands them back to FP32. The other simulates quantization of the expert inputs. For each NVFP4 block, it tries scales derived from maximum magnitude divided by six and four, and retains the reconstruction with the smaller sum of absolute errors. The four resulting settings share the same schedule, checkpoint, code and token histories.

## Count the input once

The external and original native continuations provide six sequences with 160 decisions each. At completion index $j$, construct the history as the prompt followed by the first $j$ continuation IDs. If a prompt contains $p$ tokens, row $p-1+j$ predicts the label at $j$. Supplying the label itself to the model before taking the row would leak the answer.

At the first different decision, the input is still shared. There are therefore $51+5+44=100$ duplicated histories among the 960 rows. The independently computed winners and score margins agreed exactly across those duplicates under all four arithmetic settings. We kept one copy of every shared history and both distinct histories after each split.

```mermaid
flowchart LR
    A["Same 3 prompts"] --> B["Two 160-token histories per prompt"]
    B --> C["960 row observations"]
    C --> D["Check 100 repeated input histories"]
    D --> E["860 distinct conditions"]
    E --> F["Top choice and margin under four arithmetic settings"]
```

## Results and causal interpretation

The table reports matching top choices out of 860. The last-row worker received a separate request ending at the required prefix. The prompt method read the prediction from a longer causal input. The corrected columns replay the original IDs after fixing the native operator. All entries can be recomputed from [the initial reduction](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/03-live.txt) and [the corrected rows](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-048--localize-and-repair-the-inkling-native-cuda-arithmetic-discrepancy/scripts/05-live.txt).

| Reference rounding | Original default | Worker prompt | Worker last row | Corrected default | Corrected, four conversions off |
|---|---:|---:|---:|---:|---:|
| FP32 | 752 | 827 | 823 | 816 | 828 |
| Expert activations | 756 | 820 | 817 | 820 | 824 |
| BF16 boundaries | 754 | 831 | 829 | 821 | 833 |
| Both | 757 | 822 | 818 | 814 | 829 |

The first code and prose disagreements favored the original native winner. Across all 47 disagreements on the external histories, the FP32 calculation favored the external choice 37 times, native six times and a third choice four times. The original native misses on the distinct set had a mean reference margin of 0.6615 nats. The worker's final-row misses averaged 0.2135 nats. The larger discrepancies warranted comparing intermediate activations.

That subsequent [operator investigation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-048--localize-and-repair-the-inkling-native-cuda-arithmetic-discrepancy/reference/02-experiment-log-and-numerical-results.md) found that native code applied the learned scale after clipping a vector. Moving the scale before clipping fixed the earliest arithmetic discrepancy and improved agreement under every reference setting. The remaining choices depend in part on precision. The FP32 and BF16 references themselves chose differently on 13 histories.

The numbers describe three correlated continuations. Their 860 prefixes are useful for locating an error. They cannot be treated as 860 independent questions. The [[PROJECT REPORT - GB10-047 - When two Inkling decoders disagree on tokens and agree on the answer|answer-level evaluation]] scores complete responses against predetermined answers. The [held-out distribution experiment](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/reference/02-experiment-log-and-numerical-results.md) compares every vocabulary entry on fresh text and measures the cost of changing precision.

## Reproduce and extend the evaluation

1. Inspect the [source inventory script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/00-source.sh) and [operator probe](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/01-probe.py). Check the image digest and the checkpoint revision against the [experiment log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/reference/02-experiment-log-and-numerical-results.md).
2. Read `schedule`, `layer`, `experts` and `evaluate` in that order. Compare the router IDs and residual summaries at the first disagreement in the [complete trace](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/02-all.txt.gz).
3. Use [the row join](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/03-reduce.py) with the ordinary worker trace. Check the 100 duplicated histories before interpreting any table. Preserve the native and external histories when comparing another implementation.

## Later

- Extend the reference past the local attention window and global scaling boundary in a separate long-context test. The present inputs cannot validate either transition.
- Repeat the distribution evaluation on additional independent documents before choosing a default precision policy for other models.
