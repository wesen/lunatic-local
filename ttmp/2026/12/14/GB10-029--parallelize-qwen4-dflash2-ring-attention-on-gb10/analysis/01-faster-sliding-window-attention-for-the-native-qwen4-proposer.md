---
Title: Faster sliding-window attention for the native Qwen4 proposer
Ticket: GB10-029
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Vectorized causal ring reduction
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Shape and SM dispatch
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Physical slot and wrap test
ExternalSources: []
Summary: Shorten Qwen4 draft attention by splitting the ring across cooperating threads. Confirm the final choices of the independent target.
LastUpdated: 2026-12-14T00:27:38.899023076-05:00
WhatFor: ""
WhenToUse: ""
---

# Parallel causal attention for the Qwen4 DFlash2 draft on DGX Spark

> [!summary]
> On the GB10, a 2,048-key attention call in the native Qwen4 drafter took 686.714 microseconds. Partitioning the key range across sixteen groups of threads, reading eight BF16 values per lane and sharing each key and value between two query heads reduced it to 48.453 microseconds. The corresponding release pair increased one long structured response from 198.36 to 226.15 decode tokens per second, including the client wait. Four complete answers had the same digest.

![Measured draft attention time and service rate](../scripts/gb10-029-draft-window.png)

## Where the draft spends its time

The function `propose_block8_batch_async` in `crates/cuda/src/qwen4_dflash2.rs` produces a candidate block for the main Qwen4 model. It computes attention over recent committed history and a small set of hypothetical current positions. The target then checks each candidate against its own prediction. Changing an intermediate value in the draft can change which candidates it offers. The target retains the authority to reject them.

[[PROJECT REPORT - GB10-028 - Measuring the cost of verified Qwen4 tokens on DGX Spark|The CUDA graph measurements]] identified a specific problem. With a long history, almost 6.24 ms per wide verification round was spent in the attention of the smaller model. The cost rose with the live window. The original CUDA kernel assigned one block to each key/value head at each query position. The measured model has two key/value heads and an eight-position draft. A request therefore generated only sixteen blocks. Each block held eight warps, one for each associated query head. Each warp traversed the time dimension serially.

A first decision concerns where to partition the calculation. The simplest alternative, launching more threads to compute the same 128-component dot product, shrinks the serial work per dot product only. It leaves the sequence of up to 2,048 dependent softmax updates. Splitting the time dimension allows several independent updates to proceed simultaneously. A second kernel could combine the partial results. This implementation keeps them in the shared memory of a single block. It avoids global scratch allocation and additional graph nodes.

## Derive the row addresses before choosing a launch

The new entry point `q4_df2_attn_ring_g8` is selected for `Sm::Sm121a` with causal attention, sixteen query heads, two key/value heads, head dimension 128 and window 2,048. The usual draft count is eight. Other shapes continue to use the original dispatch. The Rust and CUDA sides already share `Q4Df2AttnArgs`. The relevant fields are defined in `crates/cuda/src/params.rs` and `crates/cuda/cu/params.h`.

| Argument | Meaning during a proposal |
|---|---|
| `q_raw` | Query vectors indexed by active batch, current position, query head and component |
| `k_ring`, `v_ring` | Past key/value vectors indexed by physical slot and circular position |
| `k_noise`, `v_noise` | Current key/value vectors indexed by active batch and relative position |
| `d_pos`, `pos_offset` | Device context length for each request or a scalar length |
| `d_slot_ids` | Map from batch index to the physical ring that holds committed history |
| `out_bf16` | One output vector for each query |

Let $c$ be the number of committed positions, $t$ a zero-based index in the new block and $W=2048$. The visible keys are the integers

$$
\max(0,c+t+1-W) \le p < c+t+1.
$$

If $p<c$, the physical row is $sW+(p\bmod W)$, where $s$ denotes the slot. Otherwise the row in the current array is $bT+p-c$, where $b$ is the batch index and $T$ the block length. The distinction is operationally important. The scheduler can pack two active requests into a different order from their physical slots.

As an example, set $c=2048$ and $t=2$. The visible positions run from 3 through 2,050 inclusive. There are 2,045 historical rows and three current rows. A formula that always retains 2,048 historical rows would include three expired keys. A formula that admits the whole current block would include five future keys.

```mermaid
flowchart TD
    A[Query at position c plus t] --> B[Compute the causal interval]
    B --> C{Key position below c?}
    C -->|Yes| D[Physical slot and circular position]
    C -->|No| E[Active batch and relative current position]
    D --> F[Load one key and one value vector]
    E --> F
    F --> G[Apply to two query heads sharing this KV head]
    G --> H[Combine sixteen partial sums per head]
    H --> I[Store two BF16 result vectors]
```

## A stable reduction over disjoint key sets

For a query $q$, key $k_p$ and value $v_p$, the score is $s_p=q^\mathsf{T} k_p/\sqrt{128}$. Define a partial maximum $m$, mass $z$ and vector $u$ for a subset $S$.

$$
m=\max_{p\in S}s_p,\qquad z=\sum_{p\in S}e^{s_p-m},\qquad u=\sum_{p\in S} e^{s_p-m}v_p.
$$

The shift by $m$ bounds the exponentials by one. There is no need to retain the scores. On receiving a new score $s$ and value $v$, compute $m'=\max(m,s)$. Rescale the previous terms by $\alpha=\exp(m-m')$ and add the new terms with weight $\beta=\exp(s-m')$.

```text
m = lowest finite FP32 value
z = 0
u = zero vector
for p in positions assigned to this group:
    s = dot(q / sqrt(128), key[p])
    next = max(m, s)
    z = z * exp(m - next) + exp(s - next)
    u = u * exp(m - next) + value[p] * exp(s - next)
    m = next
publish m, z, u
```

Combining groups uses the same change of origin. Let $M$ be the maximum of the group maxima. The final answer is

$$
y = \frac{\sum_g e^{m_g-M}u_g}{\sum_g e^{m_g-M} z_g}.
$$

A group assigned no key has zero mass and a zero numerator. This occurs frequently for the first query of a short input. The current query always has at least its own visible key.

## Map the calculation onto CUDA

The final block has 256 threads. Sixteen adjacent lanes cooperate on one score, so each lane owns eight dimensions. A `uint4` load transfers eight contiguous BF16 components. The base allocation is aligned, each head occupies 256 bytes, and lane offsets are multiples of 16 bytes. The half-warp shuffle mask selects the sixteen lanes that share the same key index. Neighboring half-warps can have different loop trip counts near the left edge.

Two consecutive query heads always share their key/value head because each group has eight queries and the first index of a pair is even. Both queries use the same loaded key and value, with separate accumulators. Each thread block computes two 128-component outputs. The grid has eight blocks per query position instead of two. A batch-one eight-position call therefore has 64 blocks.

The partial numerators occupy $2\cdot16\cdot128\cdot4=16{,}384$ bytes. Maxima, masses and merge weights add 384 bytes. A block barrier precedes the two warp reductions for maximum and mass. A second barrier makes the resulting weights visible to the output threads. Each thread then reduces sixteen partials for one output component and writes one scalar.

## Select a geometry by measurement

The [CUDA benchmark](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/scripts/01-bench.cu) draws fixed-seed input arrays, evaluates a scalar double-precision reference, checks each launch and records nine groups of 32 launches with CUDA events. All configurations use the same arrays. We compare medians within each screen. Short records start at zero or at the 150-token public prompt. Intermediate and boundary cases cover 1,024, 2,047, 2,048 and 8,342 positions.

| Screen at a full window | Representative result, µs |
|---|---:|
| Original, final screen | 686.714 |
| One query, 16 lanes and 16 groups, first screen | 94.937 |
| Vector loads, 32 groups and two queries | 49.260 |
| 16 groups and two queries, no extra unrolling | 59.434 |
| Same geometry, unroll twice | 52.843 |
| Same geometry, unroll four times | 48.453 |
| 32 groups and two queries, unroll four times | 51.310 |

The last two configurations use the same register count per thread. Doubling the groups doubles the shared footprint and threads per block. It did not shorten the observed time. The chosen version uses 83 registers per thread and 16,768 bytes of shared memory. In the short 150-token case it took 8.010 µs against 54.988 µs. The warm arrays favor cache reuse. The full application measurement tests whether this behavior persists with other layers operating between invocations.

## Numerical and application evidence

Floating-point addition is order dependent. At position 2,048 fourteen of 16,384 BF16 values changed relative to the serial reduction. Both implementations had a maximum absolute error of 0.000333506 against the scalar reference. The new fixture `qwen4_draft_ring_respects_causal_window_and_physical_slots` places high scores at positions that expire as the query advances. A second request uses the empty history. The physical slots are reversed. For these positive reference values, a one-step difference in BF16 encoding covers the final rounding of a mean near a midpoint. All thirteen GPU tests passed. The targeted Compute Sanitizer runs reported zero memory errors, races or synchronization violations.

At the model level the eight short cases agreed exactly with ordinary target decoding. The long JSONL output also agreed over all 8,192 IDs. The number of rounds changed from 940 to 939. One short 512-output timing decreased from 179.17 to 172.58 tokens/s. The full response increased from 180.31 to 206.88 in the direct harness. These isolated runs motivated the interleaved release test.

For the latter we started fresh servers in A, B, B, A order, warmed each on the same Chinese arithmetic question and requested the identical seeded response. The client counted 8,191 decode tokens and measured the entire timed wave. Server A at `d439739` returned 196.79 and 199.93 tokens/s. Server B at `0caab80` returned 225.97 and 226.33. The median improvement was 14.01%. The release builds also differ by the sampling refinement `c0c10d9`. The isolated kernel screen and the earlier graph trace separate the attention work from that second change.

## Reproduction and limitations

Use the [K01–K05 record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/reference/02-experiment-log-and-numerical-results.md) for exact invocations, source hashes and full timings. The figure comes from [the plot script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/scripts/07-figure.py). The independent [NInfer causal planner](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/softmax_attention/sliding_window/plan.cpp#L67-L111) uses additional splits and a reduction pass for the same head geometry. The present measurements establish a benefit for our native draft and its existing storage layout. A different head ratio, numeric type or target attention path requires its own analysis.

## Later

- Compare alternative splits if a larger batch changes the number of resident blocks.
- Keep the physical-slot fixture in the GPU suite when changing the scheduler.
- Recheck accepted length and entire response rate on natural code and prose workloads.
