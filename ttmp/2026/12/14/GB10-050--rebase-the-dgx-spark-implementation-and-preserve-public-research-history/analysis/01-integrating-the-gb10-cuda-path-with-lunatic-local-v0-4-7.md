---
Title: Integrating the GB10 CUDA path with lunatic-local v0.4.7
Ticket: GB10-050
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Dispatch and sharded vocabulary semantics
    - Path: repo://crates/cuda/tests/qsc_parity.rs
      Note: Exercise every embedded compilation target
    - Path: repo://crates/serve/src/http.rs
      Note: Common reasoning handling for Responses and chat
ExternalSources: []
Summary: Keep replayable public history for the Spark work while integrating the changes in upstream main.
LastUpdated: 2026-12-14T15:15:56.017410017-05:00
WhatFor: ""
WhenToUse: ""
---

# What changes when the DGX Spark CUDA port moves to lunatic-local 0.4.7

> [!summary]
> We replayed 148 local commits across eleven upstream changes. The rebased build passed 137 native tests. In a separate repeated generation test the same build changed greedy answers between processes on two mixture-of-experts models. That difference determines how to interpret the performance numbers. On Qwen4 the plain decode rate remained close to 58 tokens/s. With speculation, run order explained enough variation to reverse the sign of the apparent improvement.

## What the comparison measures

A rebase changes the program against which each local patch runs. Suppose an upstream commit keeps the same CUDA function signature and changes the scheduling rules for its caller. A local patch to the body of that function can apply cleanly and compile. It may now read a buffer while another kernel is still producing it. The compiler checks types and launch arguments. Testing the order of the memory accesses requires another experiment.

This chapter covers Linux on one NVIDIA GB10, 48 streaming multiprocessors (SMs), 24 MiB of L2, compute capability 12.1, driver 580.178.04 and CUDA 13.0.88. The examples use a single active request. The two builds contain our existing Spark changes. The old build starts from upstream `3b3fc97`, the new one from `2f366c8`. No comparison here measures the benefit of the entire port against an unmodified public binary.

[The upstream changes](https://github.com/lunaroute/lunatic-local/compare/3b3fc97...2f366c8) include optimizations for paired RTX 5060 Ti and RTX 3090 cards, the Responses API, Intel Vulkan work and native Metal kernels. The new Inkling prefix cache in the Metal implementation serves a different backend. The PCIe tensor-parallel path can inform how we partition work on CUDA, but this host has a single GPU. The useful unit of review is each decision that the GB10 will actually execute.

## Separate history preservation from executable equivalence

The public fork has a [complete research history](https://github.com/wesen/lunatic-local/tree/gb10-research) and a [review branch](https://github.com/wesen/lunatic-local/tree/gb10-spark). The former includes the scripts and measurements under `ttmp`. The latter is generated in a disposable clone by excluding that directory from the local range. The publication script compares the modes, names and Git object IDs of the remaining top-level entries before updating a branch. The two `-v045` archive branches preserve the original commit IDs. A merge would have retained those IDs in the live branch. We chose a rebase so that each patch can be reviewed in sequence on the new upstream base.

```mermaid
flowchart TD
    A["Upstream 3b3fc97"] --> B["148 local commits ending at b154a01"]
    A --> C["11 upstream changes ending at 2f366c8"]
    B --> D["Replay and resolve 21 regions"]
    C --> D
    D --> E["9c58a24 with the original ticket tree"]
    E --> F["25b4d54 and a0dbbdd for host integration and CUDA tests"]
    B --> G["Build old50 on Spark"]
    F --> H["Build merge50 on Spark"]
    G --> I["Alternate fresh processes and check outputs"]
    H --> I
```

The [commit map](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/00-map.tsv) pairs 148 old and new subjects in order. The ticket subtree is identical at replay completion. These tests validate provenance. To check executable behavior we have to read the [23 overlapping paths](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/00-impact.tsv), including the 16 where Git required no manual resolution. The new HTTP handler assumed a field absent in the local job structure. Three new CUDA tests assumed a fixed set of two compilation targets. Both problems occurred in regions that Git accepted automatically. The corrected tests enumerate the actual nonempty `CUBIN_TABLES` and check each required symbol.

## From a hardware property to a kernel choice

A grid contains blocks that can run independently. A split along the reduction dimension $K$ increases the available block count at the cost of a second operation that combines partial sums. For a matrix product with $g_m$ by $g_n$ output tiles, the initial block count is $g_m g_n$. In `crates/cuda/src/qsc_cuda.rs`, `compute_prefill_split_k` considers splitting in mode 1 when the count is positive, the allowed split count exceeds one and the grid has at most $\max(16,\lfloor S/2\rfloor)$ tiles for $S$ SMs. That last number is 24 on this machine. The floor and the half-device rule come from the upstream dispatch policy. They describe when the implementation will try to make more work available. They do not prove which split is fastest.

Read the other decisions with the same procedure.

| Code and input | Decision on this GB10 | Reason to check it |
| --- | --- | --- |
| `qsc_cuda.rs`, Q6 rescoring | The grid uses `max(48,36)` blocks in the first dimension | A constant tuned for a larger card would create more blocks for the same rows. |
| `qwen4_runner.rs`, sparse decode | The split limit is four below 128 SMs and eight above or at that threshold | A limit changes both the amount of work per block and the number of partial results. |
| `launch_hc_mix`, small FP8 projection | The upstream shortcut for at most 16 rows requires at least 128 SMs | A separate row-wise condition is needed to preserve the reduction order during verification. |
| `runner.rs`, `should_enable_l2_prefetch` | The automatic policy requires 32 MiB, exceeding the local 24 MiB | An explicit on/off trial can test the default on this hardware. |

The last decision is particularly easy to test. The [RTX 5060 Ti study](https://github.com/lunaroute/lunatic-local/blob/2f366c8/docs/superpowers/specs/2026-12-13-rtx5060ti-16gb-benchmarks.md) reports a benefit from fetching future weights into L2 on cards with 32 MiB. We ran the same 39-token Inkling input with 128 decode steps per process. Four off/on pairs in balanced order gave 46.67 versus 47.29 tokens/s in ordinary decode. The first off run measured 42.95 and the other three pairs favored off. With the Inco drafter the averages were 140.95 versus 138.12. The evidence supports leaving automatic prefetch disabled on this machine.

Arithmetic choices need a separate test. The dense NVFP4 path checks hardware support and the activation representation. A Q8 activation needs an explicit override to enter the W4A4 path. In the grouped path the default utilization test asks for at least 64 token–expert pairs per expert on average. Forcing a path past its normal gate changes the arithmetic as well as the cost of the operation. With Flint, two individual overrides each produced 16 matching continuation positions out of 16. Using them together produced nine. The default also produced nine. Repetition under controlled launch ordering is necessary before inferring an accuracy benefit.

## Preserving the target distribution in speculation

DFlash 2 proposes multiple tokens. Verification evaluates target probabilities for those positions in parallel. At temperature zero we want the same token as ordinary greedy decode at each accepted position. Two floating-point reductions can use the same inputs and still differ in their last bits. A close contest between two logits can change which token wins. In the hyper-connection projection, `launch_hc_mix` therefore retains the row-wise reduction for ordinary single-token work and for the corresponding single-slot verification path. The upstream condition on SM count is an independent throughput decision.

The vocabulary introduces another distinction. A logical token ID, a row within a sharded projection and the capacity of a padded output buffer have different meanings. The new tensor-parallel path gathers some BF16 rows on the host. It can bypass the local GPU gather that previously populated the row-ID array. The integration must make the IDs available on both paths.

```text
construct the logical candidate list and its padded row layout
upload the row IDs required by verification
if the head is sharded
    use the rank-local projection and coordinate ranks
else
    gather the local head rows for the candidate list
restrict selection to the valid logical vocabulary
enable the Spark sampling policy only for SM121a, one slot, no TP endpoint
```

See `crates/cuda/src/qwen4_dflash2.rs` and `qwen4_runner.rs` for these decisions. A synthetic checkpoint test compares two logical ranks against one rank on the same GPU. It exercises the mapping. The cost and ordering of inter-device PCIe transfers require two physical cards.

## Measure identity and throughput together

For each family, launch independent release processes in order old, rebased, rebased, old. The pairs reverse the order in which the builds run. For each process send an arithmetic check, a warmup and nine measured requests. The last nine rotate three prompts covering code, structured data and prose. They all produced 128 completion tokens. Retain the two preliminary responses in the identity check.

For a streamed completion with $n$ tokens and first and last event times $t_1$ and $t_n$ in seconds, define the rate $r=(n-1)/(t_n-t_1)$. This estimate excludes first-token latency. Speculative servers can emit multiple tokens per event. Keep the event timestamps and the whole-request rate as well. We take the median rate of the nine requests and average the two process medians for each build. A compact measure of repeatability counts how many of the eleven request positions have the same response in both runs of that build. The [reducer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/05-reduce.py) compares a text digest that distinguishes the reasoning and answer channels, completion length and finish reason. Exact token IDs require a separate direct test.

| Checkpoint and decode | Old tok/s | Rebased tok/s | Old repeats | Rebased repeats |
| --- | ---: | ---: | ---: | ---: |
| Qwen4 35B plain | 58.010 | 58.005 | 11/11 | 11/11 |
| Qwen4 35B DFlash 2 | 138.333 | 156.171 | 11/11 | 11/11 |
| Qwen3.5 4B Q4_K_M | 71.888 | 72.150 | 11/11 | 11/11 |
| Qwen3.6 35B UD-IQ4_XS | 72.399 | 71.013 | 11/11 | 8/11 |
| Flint v1.1 NVFP4 | 111.300 | 112.936 | 11/11 | 3/11 |
| Inkling-2-Mini ordinary | 47.356 | 47.481 | 11/11 | 11/11 |
| Inkling-2-Mini with Inco | 100.915 | 94.522 | 11/11 | 11/11 |

The 28 processes produced 308 response records. A background model download was still running. Flint used its 128-token budget on reasoning. Its numbers describe generated tokens, with no evidence of a completed visible answer. The Qwen3.6 arithmetic case included an extra closing reasoning tag under both builds. That observation motivated an independent prompt and channel experiment in GB10-051. It cannot explain why two processes running identical code disagree.

For the two mixture-of-experts models, a router selects some of the experts for each token. Changing one router decision can change the next token, the next routing decision and all later work. A useful first intervention is to disable programmatic dependent launch while holding the weights and kernels fixed. In this CUDA scheduling mode a kernel may signal readiness to launch its successor before it exits. The consumer must wait before making a dependent read. An audit of `flint_ops.cu` and `qsc_gemv.cu` found new producers and four short matrix-vector paths without an explicit wait. GB10-052 tests that hypothesis with a delayed writer, a real normalization kernel and fresh servers.

## Interpret startup effects before choosing the next optimization

The first Qwen4 DFlash 2 process produced 121.31 tokens/s. Its three successors produced 157.13, 155.21 and 155.35. The first comparison favored the rebase by 29.53%. The second favored the original by 0.09%. The old binary ran both first and last. A linear drift cancels under a balanced ordering. A one-time cost paid by the first process does not.

A different trial used the [[PROJECT REPORT - GB10-030 - Predicting repeated records during Qwen4 decoding on a single DGX Spark|repeated JSONL request]] with 150 prompt tokens and 8,192 generated tokens. The [four measurements](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/07-summary.txt) in process order were 262.14, 307.68, 306.46 and 311.34 tokens/s. This client divides 8,191 steps by whole-request wall time. The four response hashes matched. The two pairs again disagreed on the sign of the change. The mean of 307.07 on the rebased build exceeds the [published 250.34](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md) for that structured request. The [[PROJECT REPORT - GB10-022 - Why Qwen4 wins a structured benchmark and trails a mixed workload on DGX Spark|75-request workload]] has a different distribution of acceptance lengths and a previous result of 109.54 tokens/s against [143.46 published for NInfer](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L110-L119). Comparing those two workloads directly would overstate the utility of a repeated-record predictor.

The largest relevant memory mapping is the per-layer n-gram embedding table. A lookup needs a sparse subset of rows conditioned on recent tokens. The upstream RTX report identifies storage faults and shows that reading its 41 GB table before inference changed throughput. On the Spark the loaded tensors are E4M3. Parsing the safetensors headers identifies 128 ranges containing 20,480,458,752 bytes in total. A reproducible local test reads each range after the model has loaded, then records the server's minor faults, major faults and storage reads around the same eleven requests. Reading every tensor in the checkpoint would touch weight pages unrelated to the hypothesis.

The [read-ahead experiment](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/08-warm.py) begins after each server has finished loading. A reader process measures how many storage bytes it was charged to read the 128 ranges. The server counters cover only the subsequent eleven requests. A major page fault can require storage access. A minor fault can be satisfied from an already available page. Neither counter measures time spent by the GPU.

| Process | Reader storage, GB | Server major faults | Server storage, MB | Median tok/s |
| --- | ---: | ---: | ---: | ---: |
| Old A1 | 20.435 | 333 | 40.35 | 154.20 |
| Rebased B1 | 0.581 | 255 | 32.04 | 149.90 |
| Rebased B2 | 0.451 | 0 | 0 | 155.91 |
| Old A2 | 0 | 0 | 0 | 154.79 |

Reading the ranges first did not eliminate all subsequent storage activity. The [balanced comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/08-summary.txt) gave 154.49 versus 152.90 tokens/s by mean median and 117.31 versus 116.87 by pooled stream rate. First-event medians averaged 62.56 versus 62.53 ms. The last two runs, both with zero recorded server storage reads, differed by 0.73% in favor of the rebased build. There is little support for a substantial speed change. We did not measure storage counters on the first unprepared run, so we cannot assign a causal share of that earlier delay to faults.

## What required code changes

The first intervention in the mixture-of-experts trials was to set `INK_NO_PDL=1`. On fresh servers Flint went from 2/11 repeat agreement to 11/11 and Qwen3.6 from 7/11 to 11/11. In an independent graph test a producer wrote a vector of ones and a matrix-vector kernel with unit weights had to produce exactly 2,048. The old code returned 5,947 wrong words out of 30,720, including 827 with no added delay. Adding four calls to `lf_pdl_wait` in `7459eb3` removed every observed error. In the [real server replay](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-052--recover-repeatable-greedy-decode-on-the-rebased-gb10-cuda-moe-paths/scripts/03-summary.txt) all 88 corrected responses matched the serialized reference. The matched comparison measured 117.43 versus 111.63 tokens/s on Flint and 73.96 versus 73.48 on Qwen3.6 with overlap enabled versus disabled. Keeping the waits preserves the ability to overlap independent work.

The HTTP change required a different control. All nine pairs of buffered and streamed Responses requests matched even before the channel repair. An answer can be consistently wrong in both transports. The [[PROJECT REPORT - GB10-051 - How a Qwen prompt changes the answer and the HTTP reasoning channel|prompt and channel study]] traces the duplicate 408 to the empty reasoning suffix and verifies the separate routing of a leading generated reasoning span. These fixes can change completion length. Compare prompt and output identities before interpreting raw rate changes.

## A reproducible decision after the rebase

- Retain the native AArch64 target selection, upstream rank handling and the existing Spark reduction order. Run the ordinary decode and sparse checks in addition to symbol tests.
- Leave L2 prefetch and NVFP4 arithmetic overrides at their defaults until controlled trials support a change. The [prompt study](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/06-summary.txt) found Flint prefill down 4.64% at 512 tokens and 4.92% at 4,096 in the initial build. These warrant further arithmetic controls.
- Interpret the two cross-release benchmarks as measurements of specific binaries. The upstream integration builds are separate from the later candidate with routing, prompt and projection changes.
- Start from [the experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/reference/02-experiment-log-and-numerical-results.md) to reproduce the exact commits, archive hashes, 103 passing host tests, seven ignored fixture tests, 137 passing Spark tests and all before-and-after trials.

## Later

- Check the effect of previous dense NVFP4 arithmetic under deterministic dispatch in GB10-052. An exact match to the serialized reference establishes ordering only.
- Evaluate the complete set of changes on one clean release build and the full public corpus in GB10-053.
- Quantify actual multi-device transfer behavior on a system with two GPUs. A single GB10 cannot answer that question.
