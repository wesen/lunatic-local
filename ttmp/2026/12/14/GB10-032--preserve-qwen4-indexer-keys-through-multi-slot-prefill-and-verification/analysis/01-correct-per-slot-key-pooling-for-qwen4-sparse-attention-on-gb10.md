---
Title: Correct per-slot key pooling for Qwen4 sparse attention on GB10
Ticket: GB10-032
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_qsa.cu
      Note: Raw-key writes and compressed pools
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Capacity charged at admission
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Overlapping partial-group test
ExternalSources: []
Summary: Keep raw indexer keys distinct until the completed pools consume them, including speculative rows in a physical slot.
LastUpdated: 2026-12-14T10:59:28.866662997-05:00
WhatFor: ""
WhenToUse: ""
---

# Why Qwen4 must retain unpooled keys across an entire CUDA append

> [!summary]
> Two Qwen4 runs produced the same 17 tokens on a 4,099-token prompt. Comparing the compressed indexer state exposed 1,272,502 different bytes out of 1,336,400. A ring buffer retained just four uncompressed keys even when a single launch appended thousands. We derived the size from the lifetime of those keys, then verified both direct and batched addressing against a serial reference.

## What must be true between two launches

Qwen4 can attend to a small subset of the token history in a long sequence. An indexer scores groups of positions and supplies the attention kernel with indices. Grouping reduces the work of deciding which keys to examine. If a group is represented by a key computed from the wrong positions, the scorer can select a different set of inputs for attention.

This chapter concerns the 35B-A3B text checkpoint in the CUDA runner, with ten sparse-attention layers, a pool width of four, 128 indexer coordinates and a sparse budget of 2,048 tokens. The observed prefill chunks range up to 4,096 rows. The verification path can stage a block before it knows which prefix of the proposals will survive. A physical slot is the storage for one sequence. A batch can refer to several slots or advance one active slot with the same pointer-table API. One active request alone tells us little about the address calculation.

For each layer and slot we need two representations of a key.

- **Raw keys** contain one FP32 vector for each recently appended position. The vector must survive until every pool that uses it has been formed, including a group that crosses two appends.
- **Completed pools** contain 128 FP8 code bytes and a two-byte FP16 scale per group. They persist in the sequence cache. The indexer can score them without revisiting the raw vectors.

The code that writes the first representation and the code that reads it run in different grids. In `crates/cuda/cu/qwen4_qsa.cu`, `q4_qsa_prep_append` writes the raw rows. The subsequent `q4_qsa_pool_update` processes complete groups. One block at each ending position divisible by four after adding one computes a mean, normalizes the result, applies rotary position encoding with the group’s starting position and encodes the scaled vector. The downstream scorer sees the FP8 bytes and their scale.

```mermaid
flowchart TD
    A["Prompt chunk or speculative rows for one slot"] --> B["q4_qsa_prep_append writes every raw row"]
    B --> C["FP32 rows addressed by position modulo capacity"]
    D["Unfinished rows from the last append"] --> C
    C --> E["q4_qsa_pool_update reads four consecutive keys"]
    E --> F["Mean, RMS normalization and rotary position"]
    F --> G["128 FP8 codes and one FP16 scale per group"]
    G --> H["Pool scores and stable selection"]
    H --> I["Sparse attention reads selected positions"]
```

Consider one coordinate of an uncompressed key vector $x_t$ at token position $t$. For pool $g$, the input to normalization is

$$
\bar{x}_g=\frac{1}{4}\sum_{j=0}^{3}x_{4g+j}.
$$

The group of four is a property of this reduction. The lifetime of its four operands depends on which writes can occur before the reduction reads them.

## Derive a capacity that survives an append

Let $K$ denote the group width and $C$ the maximum number of rows appended for one slot in a single launch. Suppose the next position is $p$, so $r=p\bmod K$ earlier keys still belong to an incomplete group. A new append of $m$ rows needs the contiguous range from $p-r$ through $p+m-1$. Its size is $r+m$. Since $0\le r<K$ and $m\le C$, a sufficient capacity is

$$
L=C+K-1.
$$

Map position $t$ to $t\bmod L$. If two distinct positions in the live interval mapped to the same row, their difference would be a nonzero multiple of $L$. The largest possible difference in that interval is $L-1$. This proves that the live range uses distinct rows at every starting position.

The [address probe](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-032--preserve-qwen4-indexer-keys-through-multi-slot-prefill-and-verification/scripts/00-addresses.py) also supplies an input that defeats a smaller allocation. At $p=4095$, three earlier positions 4,092 through 4,094 are live. A 4,096-row append ends at 8,190. With capacity 4,098, positions 4,092 and 8,190 share an address. Capacity 4,099 separates them. This bound relies on the existing launch order. Fusing production with pooling and changing how unfinished vectors survive could change the bound, at the cost of a different kernel and storage protocol.

### Two ways the original address calculation failed

With several slots configured, the old allocation reserved only four rows per layer and slot. Even a 46-token prompt caused 42 writes to reuse a row during one append. There was no necessary out-of-bounds address. All writes could be within their allocation while overwriting values still needed by the following grid.

A second problem appeared with only one slot configured. The ordinary prefill path used an 8,192-row ring for a 4,096-row chunk. The batch step path selected a four-row modulus whenever it used a pointer table. After 46 prompt positions, keys 44 and 45 occupied physical rows 44 and 45. Completing that group under a modulus of four instead read rows zero and one for those positions. The [per-layer comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-032--preserve-qwen4-indexer-keys-through-multi-slot-prefill-and-verification/scripts/03-localize.txt) found differences in exactly the interrupted group of each layer on that path. The groups were 11, 512 and 1,024 for the three prompts.

## Implement a single layout invariant

The Rust constructor in `crates/cuda/src/qwen4_runner.rs` already computes the effective prefill chunk and the number of sparse layers when admitting the context. The existing lower bound of 64 rows on a chunk covers the single- and multi-slot verification widths in this runner. For every physical slot, allocate $L$ vectors per layer and include that exact number of bytes in the fixed memory estimate. At launch, divide the actual allocation length by the bytes per raw vector to recover the capacity.

```text
capacity = effective_chunk + compression_ratio - 1
bytes_per_layer = capacity * indexer_head_dim * sizeof(float)
reserve bytes_per_layer per sparse layer and slot

for each appended position p:
    raw[slot][p mod capacity] = projected_key(p)

for each completed group ending at position p:
    first = p + 1 - compression_ratio
    rows = [raw[slot][j mod capacity] for j in first through p]
    store the normalized, rotated and compressed mean of rows
```

The original batched path also overloaded `Q4QsaPrepArgs.tail_cap` as the number of reserved compressed groups. That assumption would put the scale array at the wrong address once the raw ring changed. The code now computes the byte distance between the pool base and the scale pointer in their common allocation. It adds that same offset to the physical slot's compressed pool base. The two pointers used for this calculation are passed by the runner. There is no new kernel parameter and the existing 184-byte argument layout remains unchanged.

The simplest alternative for one slot would have retained power-of-two rounding and corrected just the batch modulus. Multiple slots still require a larger raw allocation. Applying the same rounded allocation to all slots would nearly double this component at the common 4,096-row length. The exact bound also lets the Rust memory estimator and CUDA addressing share one definition.

| Configured slots | Effective chunk | Former total MiB | Corrected total MiB |
| ---: | ---: | ---: | ---: |
| 1 | 4,096 | 40.000 | 20.015 |
| 2 | 4,096 | 0.039 | 40.029 |
| 16 | 4,096 | 0.313 | 320.234 |
| 17 | 2,048 | 0.332 | 170.249 |
| 64 | 2,048 | 1.250 | 640.938 |

These are allocation calculations for raw keys alone. The existing chunk policy changes at more than 16 slots. The smaller amount at 17 slots reflects the shorter chunk. Full device memory also includes model weights, compressed pools, recurrent state, attention caches and scratch allocations.

## Test the contents before looking at the answer

The first test isolates two kernels and has no model dependency. In `crates/cuda/tests/qwen4_kernels.rs`, `qwen4_indexer_pools_survive_prefill_and_overlapping_verification` builds vectors whose single active coordinate lies beyond the 64 rotary coordinates. Each input activates a distinct coordinate. Rejected proposals use disjoint coordinates. For 24 ordinary appends the six completed groups must each contain four known active coordinates and a nonzero scale.

The independent execution appends three rows, proposes 16 with six retained and then appends 15 starting at position nine. The same 24 positions survive. Testing direct pointers and the pointer table against the reference checks both overlapping proposals and how prior rows are recovered. The [original test](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-032--preserve-qwen4-indexer-keys-through-multi-slot-prefill-and-verification/scripts/01-before.txt.gz) first failed at byte 64. After `4c71f2f`, all 14 tests in that version of the Qwen4 target passed. Compute Sanitizer found no memory, race or synchronization errors in the focused test. The expected-coordinate assertions check the meaning of the stored bytes, which an allocation bounds check cannot determine.

The second test uses the full checkpoint. Three histories exercise a short prompt, the sparse threshold plus three tokens and the chunk boundary plus three tokens. `prefill_ragged_slots` creates one or two copies. We advance the last copy using `step_batched_slots` and verify that the other copy stays unchanged. The independent reference uses the original `generate_stream` throughout with one slot and speculation disabled. This avoids the incorrect one-slot transition that invalidated the first reference attempt.

| Prompt tokens | Bytes after 16 steps | Former one-slot differences | Former two-slot differences | Corrected differences, either layout |
| ---: | ---: | ---: | ---: | ---: |
| 46 | 19,500 | 1,250 | 13,766 | 0 |
| 2,051 | 670,800 | 1,270 | 637,807 | 0 |
| 4,099 | 1,336,400 | 1,273 | 1,272,502 | 0 |

Each execution returned 17 token IDs per input. The first came from prefill. Sixteen subsequent calls consumed the previous prediction. This explains the snapshot size $10\times130\times\lfloor(p+16)/4\rfloor$. The [serial comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-032--preserve-qwen4-indexer-keys-through-multi-slot-prefill-and-verification/scripts/04-serial-check.txt) verifies all 2,026,700 bytes per repaired layout. Even the old layouts matched all 51 generated IDs. These prompts demonstrate why a cache regression test needs explicit state comparisons.

## Reproduce the finding

Use [the test record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-032--preserve-qwen4-indexer-keys-through-multi-slot-prefill-and-verification/reference/02-experiment-log-and-numerical-results.md) for the frozen old source, the exact red and green commands and the copied data. Run `00-addresses.py` against the original revision for the alias examples. The [temporary reader](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-032--preserve-qwen4-indexer-keys-through-multi-slot-prefill-and-verification/scripts/02-read.rs) copies the completed group codes and scales. The [test driver](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-032--preserve-qwen4-indexer-keys-through-multi-slot-prefill-and-verification/scripts/00-probe.rs) recreates the partial inputs. With the archived snapshots in place, `python3 04-verify.py` validates sizes, SHA-256 values and equality against the complete serial runs. The numerical claim covers the three lengths, one or two configured slots and the committed indexer state in the ten tested layers.

## Later

- GB10-031 investigates differences that survive correct indexing when the set of active slots changes matrix arithmetic.
- GB10-039 measures faster scoring and ordered selection over the same completed groups. The storage fix leaves those decisions unchanged.
- GB10-043 measures the larger shared scratch allocation separately. Its size depends on how many rows a batch may verify.
