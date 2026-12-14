---
Title: First divergent layer and causal state in the GB10 Qwen4 verifier
Ticket: GB10-027
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_qsa.cu
      Note: Inspect split partials and softmax reduction
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Bound verification at the per-model QSA budget
ExternalSources: []
Summary: The first previously unequal output has the same seed but different target logits.
LastUpdated: 2026-12-14T00:07:35.409649006-05:00
WhatFor: ""
WhenToUse: ""
---

# Why Qwen4 verification must stop at the attention boundary

> [!summary]
> A seeded Qwen4 request returned identical IDs for the first 5,683 tokens with and without speculation. The first disagreement in the underlying hidden states occurred much earlier, at the 1,886th committed decode row. A sixteen-position verification call had applied the long-context attention algorithm to thirteen positions still inside the dense prefix. Shortening the call to thirteen restored equality over all 8,191 measured hidden rows and all 8,192 output IDs.

## Two meanings of an identical run

The CUDA implementation supports direct decoding and DFlash2 verification of several candidate positions at once. The purpose of the draft is to reduce the cost of advancing through a sequence. The caller expects the native target to decide the output. For a fixed prompt and seed we can compare the selected token after every position. A second, stronger diagnostic compares the vector supplied to the output projection at each position on the same committed history.

The two checks can disagree. Many different vectors lead to the same winning token. At positive temperature the selected token can also remain constant while its probability changes. A later selection may be the first externally visible indication of a numerical difference introduced thousands of positions earlier.

This investigation concerns the native RadixArk Qwen4-35B-A3B target on a single GB10 with one active sequence. The model's attention index budget is 2,048 positions. The DFlash2 verifier proposes variable widths with normal CUDA graph sizes of 4, 8, 12 and 16. The test uses a 150-token public JSONL prompt, a common seed and the ordinary target as the reference. The [[PROJECT REPORT - GB10-020 - Preserving the native Qwen4 target during speculative verification on DGX Spark|greedy verification study]] explains the choice of reference. The findings here apply to the single-request CUDA path, including sampled generation.

## Reconstruct the late disagreement

The application constructs one draw per logical output position. Rejected draft rows do not advance the committed random stream. In the failing example the speculative launch started after 5,673 outputs and the divergence occurred at offset ten. Ordinary decoding began that step with 5,683 outputs. The effective kernel seed was 12929778519495673272 in both calls.

The [saved selection analysis](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/00-compare.txt) shows that both paths ranked ID 15 first. The normalized probability assigned to it in the leading twenty candidates was approximately 0.82548 on one path and 0.56071 on the other. The two retained nuclei each held two candidates. Applying the same random draw, approximately 0.7772483, to their renormalized masses produced IDs 15 and 24. The inputs to the samplers already differed in 2,036 of 2,048 BF16 components, and all 248,320 projected scores differed.

One possible repair would change how the sampler selects among its candidates. That would leave different hidden states in the two runs. We instead searched for the first activation that differed. An independent sampler issue is covered in GB10-026. The controlled sequence here starts from the pre-penalty build `71ef538`, so subtracting a history penalty cannot explain the result.

## Align committed positions

The large model verifies more positions than it ultimately consumes. A trace of every row in launch order therefore contains rejected suffixes. It cannot be directly aligned with a single-token trace. The diagnostic in [00-dump.rs](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/00-dump.rs) records vectors associated with the accepted prefix and the final target decision of each round. The first output has already been produced by prefill. The diagnostic compares subsequent rows against ordinary decoding on the matching history.

```mermaid
flowchart TD
    A[Same prompt and generation settings] --> B[Run verified decoding]
    A --> C[Run ordinary decoding]
    B --> D[Retain rows used for committed decisions]
    C --> E[One target row per position]
    D --> F[Align by absolute sequence position]
    E --> F
    F --> G[Compare all 2048 BF16 components]
    G --> H[Replay the first differing row by layer]
```

The instrumented trace ends at the first different token. It contains 5,683 pairs of post-prefill vectors. The first 1,885 agree. Every subsequent vector differs. The first discrepancy occurs at absolute position 2,035, since the prompt contributes 150 positions and the first comparison begins at position 150. The first row in the offending launch already differs in 2,036 components. That row is independent of any later proposals in a correctly masked causal calculation.

| Committed decode row | Position | Offset in block | Width | Unequal BF16 values |
|---:|---:|---:|---:|---:|
| 1883 | 2032 | 8 | 16 | 0 |
| 1884 | 2033 | 9 | 16 | 0 |
| 1885 | 2034 | 10 | 16 | 0 |
| 1886 | 2035 | 0 | 16 | 2036 |

The complete [alignment table](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/00-summary.txt) also records the launch index. Use this recorder only with its specified fixture. It determines the role of a call from the observed width. The principal parity harness labels ordinary and speculative runs independently and can handle single-row verification.

## An algorithm switch inside a causal sequence

Qwen4 has both recurrent layers and attention layers. The latter can use the entire visible prefix while its length fits the attention budget. For longer contexts an index selects relevant pools and the attention reduction processes the resulting positions. The choice of reduction affects the order in which partial maxima, probability masses and weighted values are combined. Floating-point representations have finite precision, so the order can matter even when the same positions are visible.

In `crates/cuda/src/qwen4_runner.rs`, `forward_body` groups the work for a block. For up to sixteen remaining rows, the short and long paths use four and eight partitions respectively. The attention kernels `q4_qsa_attend_splitk` and `q4_qsa_splitk_reduce` in `crates/cuda/cu/qwen4_qsa.cu` produce and combine these partials. The earlier controller derived a single Boolean from the last position in the launch. At position 2,035 a width of sixteen spans the half-open interval [2,035, 2,051). Its first thirteen positions belong to the dense prefix. Its last three positions belong to the next attention regime. The decision for the last row had affected the arithmetic of the first.

The [layer replay](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/02-layer.rs) resets the model, prefills an identical history of 2,035 IDs, and compares the first row of several calls. The width-sixteen long-context calculation first diverges at layer index three, immediately after attention. There are 49 differing entries out of 4,096 there, 171 out of 2,048 at the following feed-forward input and 2,032 at the final head. Changing the long path to use four partitions for this diagnostic restores every recorded first-row component. All dense widths from one through sixteen also reproduce this row. The full trace and isolated layer replay use different prefill procedures, explaining the different final counts of 2,036 and 2,032. Neither count describes a failure at the output projection itself.

## Constrain the verification interval

The simplest local change is to shorten only a call that would cross the boundary. Forcing all contexts to use the short reduction would change ordinary long-context behavior. Selecting a different reduction per row inside a mixed kernel would complicate the existing launch and buffer layout. The runner already accepts a width and a short-context flag.

```text
verify_span(position, requested_width, budget):
    if position < budget:
        return min(requested_width, budget - position), true
    return requested_width, false

width, dense = verify_span(current_position, suggested_width, index_budget)
prepare per-layer embeddings for width positions
prepare one target draw per position if sampling
if width in the existing graph sizes and graphs are enabled:
    replay graph keyed by width, dense and target head
else:
    launch the same verification body directly
advance positions by the committed length
```

The invariant applies to every row $r$ in the selected interval. The value of $r<\mathrm{budget}$ must equal the Boolean passed to the kernel. This holds even if the draft is rejected before the shortened call reaches the boundary. The next decision uses the number actually committed. The controller can shorten another call if needed.

The graph cache stores common sizes. An uncommon remainder such as thirteen can use the ordinary launch path. Caching every possible remainder would add capture overhead and retained resources for a transition visited infrequently in one response. The existing `run_df2_round` and `launch_df2_round` provide both mechanisms. Commit `b575051` changes the width calculation and the cache decision. Its unit test enumerates every remaining distance up to each controller width and checks the per-position invariant.

## Repeat the original experiment

A diagnostic run with the shortened width reproduced every one of 8,191 hidden rows. Of these, 503 came from eight-row calls, thirteen from one thirteen-row call and 7,675 from sixteen-row calls. The first token and all subsequent outputs also matched. The number of rows attached to a width need not be divisible by that width. Rejections reduce the committed count.

After integration, the independent [ID comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-summary.txt) gave the following results. Rates refer to the structured prompt inside each invocation. The tests include a priming request. A CPU build overlapped some timings.

| Invocation | Exact sequences | Draft tokens/s | Ordinary tokens/s | Structured rounds |
|---|---:|---:|---:|---:|
| Mixed controls with history penalties | 8/8 | 179.169 | 56.677 | 67 |
| 8,192 outputs without a penalty | 2/2 | 187.591 | 54.973 | 905 |
| 8,192 outputs with the public penalty | 2/2 | 180.308 | 54.936 | 940 |

These comparisons establish that the verifier preserved the tested target while still delivering several tokens per round. They do not isolate a throughput gain due to the boundary change itself. The previous implementation returned a different response. GB10-022 uses an independent release binary and end-to-end client timing for the public workload.

## Reproduction and review

The [QSA01–QSA05 record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/reference/02-experiment-log-and-numerical-results.md) contains exact build paths, scripts, hashes, inference parameters and the failed initial parser attempt. Start with `00-read.py` on the two hidden-state logs. Compare `02-layer.txt` at layer three. Then inspect `verify_span`, its unit test and the width used to fill the host input before graph execution. A future optimization that selects an algorithm by sequence length should repeat the crossing test at every relevant transition.

## Later

- Exercise independent positions in one multi-request call, where selecting by maximum position can affect shorter requests.
- Use direct activation comparisons when changing reduction order in the target on another GPU.
