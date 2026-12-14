---
Title: Optimizing the small batch CUDA verification path on DGX Spark
Ticket: GB10-010
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_norm_res.cu
      Note: Original controller and arithmetic used by the generator
    - Path: repo://crates/cuda/src/runner.rs
      Note: Production launch shape and PDL membership
ExternalSources: []
Summary: Identify the remaining costs of native target verification and measure a hardware-specific alternative against exact outputs.
LastUpdated: 2026-12-13T21:39:55.300903801-05:00
WhatFor: ""
WhenToUse: ""
---

# Reducing GPU controller time in Inkling and measuring the effect on generation

> [!summary] A controlled negative result
> A new CUDA implementation reduced the controller’s weighted warm time from 938.89 to 521.03 microseconds per verification round. An alternating server experiment measured almost exactly the predicted saving per round. Median streaming throughput rose from 74.47 to 74.60 tokens/s, a difference smaller than the variation between launches of the original server. The candidate remains available for research. The production path is unchanged.

## Choosing a kernel by its contribution to a request

A speculative decoder evaluates a number of possible next positions in each target call. On a single GB10 running Inkling-2-Mini, the device work spans many individually small CUDA kernels. The trace described in [[PROJECT REPORT - GB10-007 - Choosing how many draft tokens to verify on DGX Spark|the verification width study]] contained 113 CUDA graph executions. Their mean duration was 41.3951 ms. A graph is an executable set of GPU operations and their dependencies. Its elapsed span can be shorter than the sum of operation durations because some operations can overlap.

The first decision is which operation warrants a different implementation. We considered the large output head, the dense input projections and a smaller repeated computation called the controller. For a bandwidth comparison let $B$ be the bytes to read once and $W$ an independently measured sequential read rate. The idealized duration is $B/W$. This is a model of cost. It omits caching, overlap, stores and the arithmetic itself. It supplies a useful screening test when a large matrix is read once for a small group of positions.

| Component | Data estimate per round | Time in the trace | Interpretation |
|---|---:|---:|---|
| Full target head | 463,963,392 B | 2.0417 ms | One read at 235.77 GB/s takes 1.9679 ms |
| Local dense input projections | 793,313,280 B | 3.5510 ms | Estimated 223.41 GB/s |
| Global dense input projections | 159,842,304 B | 0.6906 ms | Estimated 231.46 GB/s |
| Rank-64 controller | 30,081,024 distinct B | 1.0819 ms | Multiple rows can request the same weights |

The two dense estimates come from grid dimensions. They include unused positions in final tiles and omit scale loads. They are unsuitable as direct hardware memory-traffic counters. Their proximity to the independent bandwidth measurement makes it hard to justify an extensive rewrite that streams the same representation. The controller offers a different experiment because it has repeated setup costs and synchronization across groups of channels. Its estimated requests, counting row reuse, total about 150.67 MB.

The controller’s fraction of graph time is only $f=1.081896/41.395099=0.02614$. If the rest of the graph and the number of useful tokens were held fixed, removing its full cost would improve throughput by at most $1/(1-f)=1.02684$ times. Any realistic speedup is smaller. The reason to test this operation is the ability to preserve the model arithmetic with a small, isolated change. Requantizing the target head would introduce a separate question about output quality.

## What the controller computes

The source is `crates/cuda/cu/inkling2_norm_res.cu`. The kernel `ink2_ctrl_up_rows8_fp8` receives `Ink2CtrlClusterFp8Args`. A row consists of a rank-64 input and the values that the computed controls will mix across 2,304 channels. The projection has two sets of FP8 weight codes and their scales. The implementation produces a mixed value in FP32 for every channel, combines partial sums of squares to compute the normalization factor, then emits normalized BF16 results. FP8, BF16 and FP32 refer here to the storage formats at these specific operations. The sequence of reductions determines how rounding affects the result.

The existing grid assigns a 256-thread block to a 16-channel tile. Sixteen threads cooperate on each channel. There are $2304/16=144$ tiles per token and module. Some launches evaluate one module and others evaluate three. The observed graph had 24 of each, giving 5,424 calls across the trace. Each tile contributes a sum of squares, then participates in a completion protocol. The last block to finish for the row runs the final normalization.

The simplest alternative was the kernel’s existing weight-reuse mode. It reduced the warm time, but one of the normalized BF16 values differed from the reference. This is sufficient to exclude that mode from a study of identical arithmetic. A difference at one position alone provides no quantitative measure of downstream model quality.

## Sharing input and completion work across tiles

The experiment assigned either two or four neighboring tiles to one block. Both group sizes divide 144. For a group of four the grid now has 36 blocks per token and module. Each still writes four separate partial sums at the original indices. Keeping these boundaries matters because changing the grouping of additions in floating-point arithmetic can change a rounded result.

```mermaid
flowchart TD
    I[Load one rank 64 input for the block] --> P[Evaluate four adjacent channel tiles]
    P --> W[Write mixed values and four partial sums]
    W --> F[Publish the writes and increment the row counter once]
    F --> L{Last of 36 blocks}
    L -->|No| E[Finish block]
    L -->|Yes| S[Read all 144 partial sums in original order]
    S --> R[Compute normalization and write BF16]
```

The generated device function retains the original dot product and final reduction. It gives each tile an independent group of intermediate values. A thread-block barrier ensures that the partial sums are ready before the block signals completion. The completion protocol retains a device fence and a device-scope acquire-release atomic increment. The last block reads the published partials. A numerical check alone cannot prove that a synchronization protocol is correct on every architecture. Keeping the protocol close to the existing kernel limits the scope of this change.

```text
for each token, module, group of four adjacent tiles:
    load the shared 64-element input
    for each of the four tiles:
        compute the same 16 channel outputs
        store the partial square sum at its original index
    synchronize this block and signal completion once
    if this block observed the final completion:
        normalize the row using all 144 partial sums
```

The larger work assignment has a cost. A block retains more live weights, and a smaller grid presents fewer independent blocks. The measurements therefore have to include short rows as well as the relatively wide verification calls. A distribution dominated by one-token calls can favor a different grid from a distribution dominated by verification.

## Correctness and timing on isolated device inputs

The standalone benchmark uses the deployed rank, channel count and module counts. It exercises widths one through eight, twelve and sixteen, covering ordinary single-token work and the observed graph sizes. A deterministic generator uses seed 2409. Each output begins with a sentinel so that an unwritten region is detectable. The test compares both FP32 intermediate values and normalized BF16 outputs. Each precision contributes 589,824 scalar comparisons per mode.

Four alternating sweeps time 128 launches between CUDA events for each shape and mode. This puts many launches inside an event interval and reverses the order twice. The experiment measures repeated warm launches. Production graph reuse and competing loads can change the absolute cost. The summary weights the median for each shape by the count of that shape in the original trace.

| Kernel | FP32 differences | BF16 differences | Weighted µs per round |
|---|---:|---:|---:|
| Original | 0 | 0 | 938.8913 |
| Existing weight-reuse mode | 0 | 1 | 876.0176 |
| Two tiles per block | 0 | 0 | 525.4394 |
| Four tiles per block | 0 | 0 | 521.0322 |

Selecting the fastest identical implementation separately for each grid gives 517.6734 µs. That optimistic selection saves only 3.36 µs over always using four tiles. A dispatch table would require more policy and another set of per-shape validations to recover at most that amount on this sample. The integrated test uses the single four-tile choice.

## Comparing complete server requests

An isolated source tree includes the generated device function and the equivalent Rust launch in `crates/cuda/src/runner.rs`. The test selects the original or experimental kernel before CUDA graph capture. Both use the same executable, target, Inco draft and compact draft head. The candidate registers for the same dependent-launch mechanism as the original. The harness checks five direct greedy prompts and starts four separate servers in original, candidate, candidate, original order. This arrangement gives both modes an early and late position in the test.

All five direct sequences and all 36 streamed response digests matched their controls. The server reported no prompt hits. The short workload contains three questions capped at 160 tokens, each repeated three times per launch. The following quantities are pooled across the two launches per mode.

| Measurement | Original | Four tiles |
|---|---:|---:|
| Per-process medians, tokens/s | 73.8315, 74.8548 | 74.7226, 74.4301 |
| Pooled median, tokens/s | 74.47003 | 74.60077 |
| Median first event, ms | 144.1715 | 141.8797 |
| Rounds | 846 | 849 |
| Guesses | 3,687 | 3,708 |
| Accepted guesses | 2,016 | 2,013 |
| Total verification time, ms | 35,101.6 | 34,879.5 |
| Mean time per round, ms | 41.4913 | 41.0830 |

The predicted saving was 417.86 µs per round. The measured difference was about 408.21 µs. The adaptive verifier also took three more rounds, so the full saving in verification was 222.1 ms across eighteen requests. Changes to measured time can affect the width selected later by an adaptive policy. Equivalent decoded answers therefore need not imply identical GPU work.

The pooled rate increased by 0.176%. The two original process medians differed by 1.0233 tokens/s, much larger than the 0.13074 tokens/s difference between pooled medians. This range is a descriptive observation from two launches. It does not supply a confidence interval. On this evidence the maintenance cost of an additional production kernel is difficult to justify. The generated version and its integration script remain reproducible in the research ticket.

## When to repeat this experiment

For new models, record the distribution of actual launch shapes before interpreting a microbenchmark. Calculate the upper bound on the possible end-to-end effect. Test intermediate values as well as the final storage precision. Compare elapsed time per call, calls per answer and the measured rate separately. A reduction in one of these quantities can be hidden by a change in another.

### Later

- Repeat the grouped controller experiment for a model that spends a larger fraction of its execution in the same reduction.
- Revisit the target projections if a representation changes the bytes moved and an independent quality evaluation is available.
- Consider a fixed-width policy as a separate diagnostic if the interaction with adaptation must be isolated.

## Reproduction files

The [K01–K04 record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/reference/02-experiment-log-and-numerical-results.md) gives the build tree and exact commands. The [trace cost calculation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/scripts/00-budget.py), [CUDA generator](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/scripts/01-group.py), [standalone benchmark](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/scripts/02-ctrl.cu), [shape weighting](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/scripts/03-summary.py), [isolated integration](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/scripts/04-apply.py) and [server comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-010--target-projection-costs-and-fused-gpu-work-for-inkling-on-gb10/scripts/06-check.txt) provide the full path from hypothesis to decision.
