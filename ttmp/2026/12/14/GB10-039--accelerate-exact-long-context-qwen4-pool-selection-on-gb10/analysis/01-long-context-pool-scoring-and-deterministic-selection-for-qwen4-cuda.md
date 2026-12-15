---
Title: Long-context pool scoring and deterministic selection for Qwen4 CUDA
Ticket: GB10-039
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_ops.cu
      Note: Prior grid stride implementation
    - Path: repo://crates/cuda/cu/qwen4_qsa.cu
      Note: Original native indexer
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Dynamic visible length and captured grid
ExternalSources: []
Summary: Measure and reduce the work of Qwen4 attention indexing for long single-user generation while preserving exact scores, stable ties and ordered token positions.
LastUpdated: 2026-12-14T12:25:05.632957346-05:00
WhatFor: ""
WhenToUse: ""
---

# Exact sparse attention selection for long Qwen4 generations on DGX Spark

> [!summary]
> The Qwen4 sparse indexer scores groups of earlier tokens, then selects a fixed number of groups for attention. A captured CUDA graph can reserve far more context than a request has reached. On a GB10, keeping queries in registers and assigning each warp a sequence of groups accelerated scoring by 3.42× across the measured multirow shapes. Parallel, stable selection improved by 3.11×. A 16,384-token AIME-15 generation improved from 101.61 to 111.95 measured intervals/s with all output IDs unchanged. A separate 8,192-token structured HTTP request improved by only 0.35% after reversing launch order.

## The computation between the KV cache and attention

Suppose a model can attend to at most a selected subset of its previous tokens. A correct implementation must determine which positions are eligible for each query. It must also supply those positions to attention in the order assumed by the existing kernel. The code studied here makes that decision once per query row and indexed layer. It uses a lightweight query and key representation distinct from the values used by the final attention operation.

This experiment covers the native Qwen4 CUDA worker on one DGX Spark. It uses a single active sequence, one to sixteen query rows, four indexer heads of width 128 and four tokens per complete pool. The configured budget is 2,048 tokens, or 512 complete pools. The model and test inputs produce finite, nonnegative FP32 scores. The gate in [Qwen4Cuda::forward_body](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/src/qwen4_runner.rs) checks the architecture, sharding, batching and model dimensions. Other combinations retain the existing implementation. The earlier [[PROJECT REPORT - GB10-028 - Measuring the cost of verified Qwen4 tokens on DGX Spark|cost analysis of verified tokens]] describes how a speculative round can produce several query rows even when there is only one client.

For query position $t$, starting at zero, let $N=\lfloor(t+1)/4\rfloor$ and $R=t+1-4N$. The row can see $N$ complete pools and $R$ tokens in a partial one. Until $N>512$, the kernel writes a negative count to select ordinary dense attention. Above the transition it ranks the complete pools and always includes the visible partial tail. A later verification row can cross a pool boundary before the earlier rows do. Each row needs its own count.

```mermaid
flowchart TD
    Q["Four indexer query heads per row"] --> S["Compute FP32 score for each visible complete pool"]
    K["E4M3 pooled keys and FP16 scales"] --> S
    S --> H["Find the score boundary and tie count"]
    H --> E["Emit selected pool positions in increasing order"]
    T["Visible incomplete tail"] --> E
    E --> A["Attention reads the selected KV positions"]
    D["At most 512 complete pools"] --> B["Negative count selects the dense path"]
    B --> A
```

For a complete pool $p$, let $k_p$ be the reconstructed vector after applying its scale. The score evaluated by `q4_qsa_pool_score` is

$$
s_p = \sum_{h=0}^{3}\frac{\max(0,q_h^\mathsf{T}k_p)}{\sqrt{128}}.
$$

A mathematical identity leaves the floating-point evaluation order unspecified. Here a warp gives each lane four adjacent components. The implementation keeps the same nested fused multiply-adds, warp reduction, rectification and order of the four head contributions. The common helper accepts a compile-time stride because the original and specialized kernels store the same query values differently. The correctness comparison checks every output score as bits.

## Make the captured grid independent of the live prefix

A CUDA graph replays a fixed launch shape. In the device-position path the kernel reads the current position from a device pointer. The host cannot specialize the grid for that exact position without changing how the graph is launched. The earlier scorer allocated one warp per possible pool, with eight warps per block. Each block staged a query and synchronized its threads before deciding how much of that work was visible.

At a capacity of 131,072 tokens the indexer reserves 32,768 complete pools. Eight query rows require 32,768 blocks per layer under the original mapping. At 8,192 visible tokens only 2,048 blocks contain a live pool. The ratio of issued blocks to useful blocks is sixteen. It is a count of work submitted. Cache hits and instruction scheduling prevent a direct conversion to DRAM bandwidth.

A simple alternative would read the position on the host and launch just the needed grid. That introduces a dependency on device progress on every replay. Instead the new kernel uses a bounded grid. Each warp holds sixteen query components per lane in registers and visits multiple pools, advancing by the total number of warps assigned to its row. The first live index test occurs before the query loads.

```text
x_blocks = min(ceil(reserved_pools / 8), ceil(SM_count * 6 / rows))
for each row in parallel:
    N = floor((device_position + row + 1) / 4)
    if N <= 512:
        one thread sets the dense marker
        return
    first = 8 * block_x + warp_in_block
    if first >= N:
        return
    query = load four adjacent values for each of four heads
    for p = first, first + 8*x_blocks, ... while p < N:
        score = score_one_pool_in_original_order(query, pool[p])
        lane zero writes score[row, p]
```

The positive stride partitions the pool IDs into disjoint residue classes. Every live pool belongs to exactly one warp in a row. More visible context increases loop iterations without increasing the captured grid. The GB10 has 48 streaming multiprocessors. Its limit of 1,536 resident threads permits at most six 256-thread blocks by thread count. Register pressure can make actual residency lower. The [launch sweep](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-039--accelerate-exact-long-context-qwen4-pool-selection-on-gb10/scripts/03-summary.txt) tried one, two, four and six blocks per SM and several numbers of queries per warp. One query and a grid budget of six blocks per SM gave the strongest consistent range. At eight rows that is 36 blocks per row.

## Preserve both tie selection and position order

A complete sort is the simplest independent reference. Sort pools by decreasing score, resolve equal scores by increasing pool ID, retain the first 512, and order these by position before expanding each to four tokens. Sorting the whole row would impose extra stages and storage. The production selector finds the boundary by scanning a histogram of the ordered FP32 keys, one byte at a time. It then emits the result in position order in a single traversal.

At each byte, only keys matching the already determined high-order prefix participate. A 256-thread block computes a descending inclusive sum over the 256 bins. Let $B$ be the count in strictly higher bins, $C$ the count in this bin and $k$ the remaining one-based rank. Exactly one nonempty bin satisfies

$$
 B < k \le B+C.
$$

The next rank is $k-B$. If the entire bin is needed, its prefix with a zero suffix is a valid lower bound and refinement can stop. Otherwise the remaining bytes are examined. After the last byte the outstanding count specifies how many exact ties can enter. The selector keeps FP32 keys throughout. Reducing them to FP16 first would merge distinct scores near the boundary.

For a pool at position $i$, denote by $G_i$ the number of strictly higher scores before that position and by $E_i$ the number of earlier ties. If $q$ ties are permitted, the destination of an accepted pool is

$$
 d_i=G_i+\min(E_i,q).
$$

The predicate accepts each score above the boundary and exactly the first $q$ equal scores. The expression counts selected predecessors, so two accepted pools cannot occupy the same output slot. The kernel uses ballots and population counts over eight consecutive 32-lane segments per warp. Eight warps cover 2,048 pools in each tile. A selected pool writes four adjacent indices with an aligned `int4` store. The row stride of 2,052 integers accommodates the 2,048 selected positions, up to three tail positions and alignment. The [score and selection kernels](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/cu/qwen4_qsa.cu) implement both calculations.

## Test the operation, then the request

The [host test](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-039--accelerate-exact-long-context-qwen4-pool-selection-on-gb10/scripts/02-check.py) compares the selection rule against stable sorting for 123,792 small input and budget combinations and 72 boundary cases. The [native CUDA tests](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/tests/qwen4_kernels.rs) include `qwen4_indexer_decode_respects_rank_ties_and_partial_pools`. A deliberately small score grid forces repeated iterations. The instrumented device test checked 68 cases including repeated scores, close keys and untouched padding. The integrated run passed sixteen tests plus memory, race and synchronization checks on the designated probe cases.

The following timings come from the [integrated reduction](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-039--accelerate-exact-long-context-qwen4-pool-selection-on-gb10/scripts/05-summary.txt) for eight rows. Units are microseconds per indexed layer. The harness warms a shape through parity verification and takes nine samples of ten launches. Repeating a key array can improve cache locality compared with traversing ten actual layers.

| Visible tokens | Original scoring | New scoring | Original selection | New selection |
| ---: | ---: | ---: | ---: | ---: |
| 8,192 | 83.9040 | 10.3552 | 20.8000 | 6.2464 |
| 131,072 | 178.2720 | 116.9376 | 98.4128 | 36.9696 |

At full capacity every pool is live. The benefit of avoiding empty work is smaller. Across the fifteen combinations of four, eight and sixteen rows with five measured lengths, the geometric mean ratios were 3.4172× for scoring and 3.1127× for selection. A control that ran the refactored ordinary score averaged 1.0016×. Moving arithmetic into the shared function explains very little of the gain.

In the [AIME-15 graph trial](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-039--accelerate-exact-long-context-qwen4-pool-selection-on-gb10/scripts/06-summary.txt), a prompt of 305 tokens and seed 7968175640111700217 produced exactly 16,384 output IDs. Each execution took 5,195 verification rounds, with 11,189 accepted proposals out of 30,788. Divide twice 16,383 intervals by the sum of both measured durations for each binary. The two follow-up tokens in a normally terminated warmup never enter this calculation.

| Build | Elapsed seconds in launch order within build | Intervals/s |
| --- | --- | ---: |
| Control | 166.221409, 156.256545 | 101.606946 |
| Optimized | 145.994282, 146.700016 | 111.946151 |

Both paired ratios were positive, +13.85% and +6.51%. The pooled gain was 10.18%. The separate eager pair improved by 48.08%, but its first prompt processing time was unusually long and only one pair was available. The graph trial is the better estimate for graph execution.

## Why the structured HTTP result is smaller

The [[PROJECT REPORT - GB10-030 - Predicting repeated records during Qwen4 decoding on a single DGX Spark|structured generation workload]] repeatedly produces similar records. Its first control launch was slow. Reversing the order also slowed the first optimized launch. The [combined crossover](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-039--accelerate-exact-long-context-qwen4-pool-selection-on-gb10/scripts/08-pooled.txt) retains all eight launches and compares the same 130 complete objects and output hash. It measured 311.1888 versus 312.2690 intervals/s, +0.35%. The median paired change was +0.08%. These data provide no persuasive speed advantage for that request.

Keep the dispatch for the measured native shapes. The demonstrated benefits concern the sparse operation and one replicated long generation. End-to-end throughput depends on how many sparse layers the request visits, how many proposals are accepted and how long work outside the indexer takes. The experiments vary several of these factors together.

## Later

- A 65,536-token replay with the same output and round counts can establish how the attribution changes late in generation.
- A full public workload can measure the effect across request types and natural termination lengths.
- Batched, sharded and other architecture paths need their own shape and traffic measurements before expanding dispatch.
