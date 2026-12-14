---
Title: Tracing candidate selection and long sampled divergence in Qwen4
Ticket: GB10-026
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_mtp.cu
      Note: Bound and refine candidate scores
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Global maximum and overflow cases
ExternalSources: []
Summary: Establish whether the 5684th token differs due to logits, randomness or sampling filters.
LastUpdated: 2026-12-14T00:02:00.160302363-05:00
WhatFor: ""
WhenToUse: ""
---

# Deterministic top-k sampling on the Spark and the first unequal token

> [!summary]
> At position 5,684 two Qwen4 decoders used the same random draw and returned different tokens. Reconstructing their probability distributions explained both choices. An independent test then found a second failure in the CUDA sampler. Correcting the maximum, enforcing the order of the top candidates and keeping a compact list of IDs reduced sampler time from 155.974 to 90.009 µs for sixteen copies of a measured top-20 row on GB10.

An ordinary autoregressive decoder asks the target model for one token at a time. DFlash2 proposes a block, and the target evaluates several possible next positions in one pass. If the server uses the target's own sample to validate each proposal, the two modes can share a precise test. For the same history, numerical model, sampling settings and random stream, compare the emitted token IDs in order. Once the first ID changes, later calls condition on different histories. Diagnosing the initial mismatch is much more useful than counting differences in the rest of the response.

This investigation used a single NVIDIA GB10 with the native Qwen4-35B-A3B checkpoint and a public JSON Lines generation prompt. The target head takes 2,048 BF16 components per position and produces 248,320 single-precision scores, called logits. For the long comparison the sampler used temperature 0.6, top-p 0.95, min-p 0 and top-k 20. The scope of the selection correction is finite logits with the engine's bounded candidate list, including top-k from 1 through 256. Wide sampling with top-k disabled retains the existing 256-entry limit.

## Reconstructing one decision

An output offset, a launch number and a row number identify different quantities. The speculative call began after 5,673 emitted tokens. Row ten, counted from zero, therefore predicted the token that an ordinary launch predicts after 5,683 emitted tokens. Capturing the first row in each launch would compare unrelated states.

| Measurement at absolute output 5,684 | Ordinary | Speculative |
|---|---:|---:|
| Launch width and row | 1 and 0 | 16 and 10 |
| Row seed | 12929778519495673272 | 12929778519495673272 |
| Highest logit, token 15 | 24.796326 | 25.409925 |
| Second logit, token 24 | 24.638506 | 24.477408 |
| Top-20 probability of token 15 | 0.5607100 | 0.8254783 |
| Surviving nucleus size | 2 | 2 |
| Emitted ID | 24 | 15 |

For score $z_i$ and temperature $T$, the sampler forms weights $w_i = \exp((z_i - \max_j z_j)/T)$. The subtraction limits the largest exponent to zero. Sorting and keeping the first twenty scores gives a small distribution. Top-p then retains the shortest prefix containing at least 95 percent of its mass. In both rows the second score crosses that threshold. The final probability of the first token is therefore $w_{15}/(w_{15}+w_{24})$.

The seed mixer supplied the same uniform value, 0.7772482633590698, in both calls. The first probability after renormalization is about 0.565 in the ordinary row and 0.826 in the speculative row. The draw falls between the two. Every one of the 248,320 logits changed, as did 2,036 of 2,048 head input components. The mismatch was already present upstream of the vocabulary projection.

[[PROJECT REPORT - GB10-027 - Why Qwen4 verification must stop at the attention boundary|The Qwen4 attention boundary investigation]] follows that earlier difference through the model and repairs the verification span. It recovered equality in the 8,192-token run. The separate question here is whether a fixed logit row is sampled correctly across the entire vocabulary.

```mermaid
flowchart TD
  A["First unequal emitted ID"] --> B["Align rows by emitted output offset"]
  B --> C{"Same seed and settings?"}
  C -->|No| D["Inspect worker and row offsets"]
  C -->|Yes| E{"Same logits?"}
  E -->|No| F["Capture head input and earlier activations"]
  E -->|Yes| G["Reconstruct the sorted weights and the draw"]
  F --> H["Replay each captured row independently"]
  H --> G
  G --> I["Test maxima, ties and overflow with constructed rows"]
```

## What one CUDA block knows

The shared operation is `ink2_sample_rows_f32` in `crates/cuda/cu/inkling2_mtp.cu`. Its filename reflects its original consumer. The Qwen4 worker uses it too. `Ink2VocabRedArgs` supplies a matrix of F32 logits, a physical stride, a valid vocabulary width, one four-element settings row, a 64-bit seed and one output ID per position. Each CUDA block has 256 threads. The aligned path reads four scores per thread at a time and takes another iteration every 1,024 scores. A scalar path handles other alignments and the tail.

The first pass finds each thread's best token and then uses `ink2_cta_argmax` to reduce the block. A warp is a group of 32 GPU threads. Eight warps contribute their maxima to shared storage. The helper returns the winning ID, while the scratch array still contains intermediate warp values. Treating element zero as the block maximum made a min-p threshold depend on which warp happened to read the best score.

The fix publishes `logits[winning_id]` from thread zero and synchronizes the block before the remaining threads use it. Min-p $m$ keeps scores above or equal to $z_\max + T\log m$ for positive $m$. This follows directly from comparing each weight with $m$ times the largest weight. The two original traces place the best score in the first warp. A synthetic case locating both leading scores elsewhere is necessary to exercise the repair.

## Selecting exactly which scores enter the sort

The previous implementation counted scores in coarse bins and collected candidates into an array with 256 places. Many scores can share the bin containing the cutoff. An atomic increment assigns distinct positions. Arrival order carries no information about the rank of a score. A row with its highest score at the start and second highest at the last column can lose the second score even for top-k two.

Sorting the entire vocabulary would give a straightforward answer. The cost is substantial for a quarter of a million entries per position. The revised selection uses a lower bound and refines only the ambiguous part. Let $b_j$ be the best score owned by thread $j$. The kth greatest $b_j$ represents a score attained or exceeded by at least k distinct vocabulary entries. It is a lower bound on the true kth greatest score. Several winners may belong to one thread, which only makes the bound less selective.

```text
best = one maximum per thread
floor = max(min_p_cut, kth_greatest(best))
ids = indices with score >= floor
if count(ids) > 256
    refine the key prefix containing rank k
    keep every key above it and the qualifying boundary group
sort surviving entries by decreasing score and increasing token ID
apply top-k, top-p and the row's random draw
```

The refinement key consists of two 32-bit quantities. The high half is an order-preserving representation of a float, with signed zeros normalized. The low half is the bitwise complement of the token ID, so a lower ID sorts ahead on equal scores. A histogram of the next byte identifies the bucket containing the remaining rank. Buckets above it are already selected. Refinement stops once the entire retained group fits the 256-entry sort. Each full key is unique. The final comparison therefore remains deterministic even on an extensive tie.

## Compact storage and its measured cost

The first version rescanned the vocabulary on each refinement. Top-20 worked well. Disabling top-k on a measured row increased time from 159.329 to 724.676 µs. The recorded rows had 29 and 27 eligible scores with k equal to 20. At the internal limit of 256 they had 1,492 and 1,069. Six groups of 256 32-bit indices cover the larger observation using 6,144 bytes of shared memory. This size is a measured choice. A larger set triggers a full rescan, preserving selection independently of the storage budget.

| Input, 16 repeated rows | Original µs | First repair µs | Staged indices µs |
|---|---:|---:|---:|
| Ordinary, k=20 | 155.974 | 88.093 | 90.009 |
| Speculative, k=20 | 155.708 | 88.086 | 90.018 |
| Shift scores by 896 columns | 159.611 | 88.088 | 90.050 |
| Broad background, k=2 | 155.706 | 88.078 | 89.920 |
| Ordinary, top-k disabled | 159.329 | 724.676 | 135.650 |

These are CUDA event medians across nine groups of 32 launches after warm-up. Repeating one row allows cache reuse. The ordinary top-20 case saves 65.965 µs per launch here. A speculative step lasting tens of milliseconds contains many other operations. The speed of this kernel alone predicts only a small fraction of the change in request latency. The more important result is stable selection when a wide group of logits shares the cutoff.

## Evidence and review procedure

1. Start with [the row reconstruction](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/00-compare.py) and [its scores and hashes](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/00-compare.txt). The captured BF16 and F32 files live in the same directory. Recompute the two draws independently.
2. Read `d439739` and `c0c10d9` in order. The first changes candidate selection. The second stages IDs. Review `cuda_row_sampling_handles_global_maxima_dense_bins_and_cutoff_ties` in `crates/cuda/tests/qwen4_kernels.rs`. The initial four-case control returned [1, 1, 1, 1] where [1023, 1023, 1, 1023] were expected.
3. Compare [original timings](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/03-before.txt), [first repair](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/03-after.txt) and [staged selection](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/04-faster.txt). The final regression includes 2,048 columns for the rescan and a 1,024-way signed-zero tie for the compact path. [Compute Sanitizer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts/05-sanitize.txt) reported zero memory, race or synchronization errors for the focused test.
4. Use [the experiment log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/reference/02-experiment-log-and-numerical-results.md) for the archive names, scripts and settings. The [long comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-summary.txt) includes the attention repair required to compare complete generations.

## Later

- Full-distribution sampling with more than 256 retained entries needs a larger selection and draw procedure. The present benchmark requests twenty.
- Sampling under slot reuse requires a separate check of the server's per-request seed assignment. The row experiment starts at the CUDA interface.
- Workloads that routinely exceed 1,536 candidates warrant profiling the full rescans again. Sparse top-20 rows rarely need that path in these captures.
