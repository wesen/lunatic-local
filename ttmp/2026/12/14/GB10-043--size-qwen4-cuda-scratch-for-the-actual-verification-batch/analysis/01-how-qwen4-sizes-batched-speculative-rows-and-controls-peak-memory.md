---
Title: How Qwen4 sizes batched speculative rows and controls peak memory
Ticket: GB10-043
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Commit scratch uses the caller-supplied maximum
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Native loader, projection scratch and batch extension
ExternalSources: []
Summary: Ensure the native CUDA runner accommodates batched DFlash2 even with small prefill chunks, and reduce excess allocations for small services.
LastUpdated: 2026-12-14T13:11:24.706517504-05:00
WhatFor: ""
WhenToUse: ""
---

# Sizing Qwen4 verification buffers from reachable batch shapes

> [!summary]
> In the original native Qwen4 CUDA worker a two-slot service allocated several verification arrays for 1,024 rows. The target forward pass could still have room for only 64 rows. The sizes referred to different stages. A shared upper bound saved 1,736,935,680 bytes in the measured two-slot verification arrays and made the small-chunk multi-slot plan large enough for the largest legal batch. At the default prompt chunk, the two builds agreed on 2,026 returned token IDs.

## Identify the quantities that determine a launch

A request slot owns the history of one sequence. The number of configured slots $S$ is the maximum number of histories the worker can maintain. The number $B$ of active slots in an iteration can be smaller. A request may finish early, or the scheduler can assign a group to ordinary generation while another group is eligible for speculation. The loader reserves memory before knowing any of these later choices.

The experiment concerns the native single-GPU Qwen4 worker on a GB10 with one through 64 configured slots. The effective prompt chunk $C$ is at least 64. The DFlash2 drafter produces a block with one anchor and seven proposals. A history extension can increase the batched verification width $W$ from eight to sixteen. The maximum single-sequence verification width has its own constant. The sizing rule tracks both. Inputs must fit the configured slot context and satisfy the existing scheduler's eligibility tests.

During prefill a complete group of prompt positions passes through the network. During ordinary generation each active slot contributes one row. During speculative generation each active slot contributes a block. The target evaluates all those rows before it determines how many proposals are acceptable. If the accepted count varies by slot, the state update can be smaller than the preceding forward pass. A buffer needed before rejection must accommodate the original number of rows.

```mermaid
flowchart TD
    S["S configured slots"] --> R["Reserve scratch at load time"]
    C["Effective prefill chunk C"] --> R
    D["Drafter loaded and width limit"] --> R
    P["Lead-slot prompt processing"] --> F["Target forward pass"]
    B["B active slots"] --> W["B times W verification rows"]
    W --> F
    R --> F
    F --> T["Record state and projection outputs"]
    T --> G["Choose tokens and accepted lengths"]
    G --> A["Update target state for each slot"]
    G --> K["Commit accepted context to the drafter"]
```

The [native runner](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/src/qwen4_runner.rs) exposes the relevant sequence in `prefill_ragged_slots`, `can_batched_spec` and `step_batched_spec_slots`. The first groups equal prompts and clones the lead state. The second checks current eligibility. The third generates and verifies candidates, selects outputs and updates histories. The [draft model](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/src/qwen4_dflash2.rs) has a separate `commit_context_batch` method and its own `max_commit`. Reviewing only the target cannot prove that the draft allocation fits the accepted work.

## Why allocating more in one place left other arrays too small

The [source audit](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/00-rows.py) reads the old expressions from Git revision `8d3b984`. The target used the larger of $C$ and 64. The drafter accounted for the configured slots times the ordinary block size. The verification-specific arrays used a lower bound of 1,024 rows for multi-slot operation. These quantities agree on some common shapes, which explains why a conventional default-chunk run could complete.

Consider eight active slots and a 64-position chunk. At width eight there are 64 rows. At width sixteen there are 128. The earlier target still has 64 and the ordinary draft block bound is still 64. Large verification arrays cannot supply missing entries in the other tensors. For five slots the first extended batch already requires 80 rows.

The host enumerator traverses the multi-slot cases $2\le B\le S\le64$ and both supported widths. This gives $2\sum_{i=1}^{63}i=4,032$ combinations. At the minimum chunk, 3,426 combinations require more than 64 rows. This count describes the shape domain. It does not estimate how frequently real clients reach such a combination. The old GPU binary was compared only at a capacity known to cover the requested operations.

## Derive a common bound and specialize each allocation

Write $V$ for the maximum number of verification rows and $M$ for the capacity of buffers shared with prefill. In this revision the largest ordinary batch is 64 and the independent single-sequence constant is 32. With a drafter, the batch term is $16S$. Without a drafter it is $S$.

$$
V=\max\bigl(64,\;32,\;S\cdot (16\ \text{if drafting else}\ 1)\bigr),
\qquad M=\max(C,V).
$$

For every active group the number of verification rows is at most $V$. Every prompt chunk is at most $M$. The number of accepted rows cannot exceed the number of verified rows. This gives a common capacity for the target tensors that are reused for both purposes and a valid upper bound for draft commit. It also permits a smaller allocation for tensors used only by verification. The code in [verification_rows and the worker constructor](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/src/qwen4_runner.rs) expresses the rule with named constants.

```text
batch_rows = slots * 16 if has_draft else slots
verify_rows = max(batch_rows, single_sequence_stride, ordinary_slot_limit)
shared_rows = max(effective_chunk, verify_rows)

reserve target forward scratch for shared_rows
when loading a draft, reserve context commits for shared_rows
reserve state taps and slot-indexed metadata for verify_rows
reserve vocabulary logits for min(verify_rows, 256) rows
```

The 256-row cap is inherited from the existing tiled logits implementation. It processes the vocabulary in bounded groups. The per-layer recurrent taps must remain available for the full batch until rejection and state commit. Applying the logits cap to those taps would be incorrect.

A simpler fixed 1,024-row rule would cover all current batched verifier shapes. It would also charge a smaller deployment for the full 64-slot service. Allocating exactly the active count on every call would move allocation into inference and complicate captured graphs that refer to stable device addresses. The loader already knows the useful upper bound. No allocator or new service setting is needed.

## Account for the bytes

The measured checkpoint has 30 gated recurrent layers, 32 value heads, key width $K=2,048$, value width $D=4,096$ and vocabulary size 248,320. For one verification row each layer saves key, value, beta and decay as FP32. It also saves a packed BF16 tensor. Let $F=2K+D$ and $H=32$ be the convolution and value-head dimensions used in the allocation. In the [checked allocation model](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/00-rows.txt) the tap contribution for $V$ rows is

$$
30V\left[4(K+D+2H)+2(F+D+2H)\right]\ \text{bytes}.
$$

The other terms are two 256-byte-aligned reduction arrays with one FP32 value per sixteen vocabulary entries per row, three 32-bit arrays, ten five-pointer sparse-attention tables, and the tiled FP32 logits. [The device probe](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/02-measure.rs) reads allocated lengths and checks representative dimensions. A sum of these lengths measures the buffers in scope. It excludes model weights, driver allocations, the KV cache, and unrelated scratch. A GPU-wide free-memory reading would include all of them.

| Slots | Before, bytes | After, bytes | Savings, MiB | Verified rows | Returned IDs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 1,903,587,328 | 166,651,648 | 1,656.47 | 64 | 22 |
| 8 | 1,903,587,328 | 333,303,296 | 1,497.54 | 256 | 112 |
| 64 | 1,903,587,328 | 1,903,587,328 | 0 | 4,032 | 1,892 |

The unchanged full-size case is useful. At 64 slots the extended batch can actually use all 1,024 positions. A claimed reduction at that endpoint would need another method, such as processing verified groups separately. That would require a separate correctness and performance study.

## Verify context commitment after the large batch

The [worker experiment](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/00-probe.rs) uses a 46-token prompt and reverses slot order. For 64 configured slots it runs active sizes 5, 9, 16, 32 and 64. A first width-eight call is followed by an instrumented width-sixteen call and another width-eight call. The middle round copies actual proposals into the extension under a test-only hook. The final round consumes the committed state. Checking only the output of the middle call would miss state errors visible one iteration later.

The [default-chunk results](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/04-initial.txt) cover 4,352 verifier rows. Equal prompt inputs in a group produced equal answers. At chunk 2,048 every returned ID matched between the original and the resized builds. At chunk 64 the revised worker completed the previously uncovered sizes, but some answers differed from the same executable at 2,048. The first differences involved how many candidates were accepted in the last round. A common prefix through the shorter answer was inadequate evidence.

Two controls located another cause. Disabling the split reduction in the hyper-connection projection made both chunks agree at every tested size. Holding the third proposal block constant while retaining the original projection policy exposed different token IDs in two groups. The [controlled comparisons](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/04-summary.txt) record both effects. The projection had been using the prompt chunk to decide how many partial sums to form. GB10-058 treats this as a separate numerical problem. The [[PROJECT REPORT - GB10-038 - Reusing FP8 weights across Qwen4 verification rows on DGX Spark|four-row projection report]] covers the different load-reuse problem within a fixed reduction policy.

## Reproduction and limits

Review commit `3a33c26` with the [extracted Rust test](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/01-host.py) and [device launcher](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts/02-batches.sh). The [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/reference/02-experiment-log-and-numerical-results.md) identifies source revisions, launch order, the safe historical control and the failed cross-chunk comparison. Reconstruct the old runner from the pinned revision if repeating the two-build experiment. Check the exact buffer lengths before interpreting the token comparison.

## Later

- For any increase in speculative width, repeat the capacity proof for the draft, target and commit paths.
- Measure end-to-end memory pressure separately before claiming a larger useful context on a loaded service.
- Multi-GPU partitioning needs its own local tensor dimensions and communication buffers.
