---
Title: Experiment log and numerical results
Ticket: GB10-053
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Chronological test inputs, raw artifacts, controls, numerical results and limits."
LastUpdated: 2026-12-14T16:52:18.581744323-05:00
WhatFor: ""
WhenToUse: ""
---

## V01. Determine which claims the integrated build must support

Freeze these checks on 2026-12-14 at 21:52 UTC, before the same-machine competitor and revised full corpus results. The working implementation is [the code branch](https://github.com/wesen/lunatic-local/tree/gb10-spark). It contains the 43 local patches through `119906e686875092dfb55434329de8317f4ccf80`. [Its verification receipt](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/03-indexer.txt) corresponds to [the complete record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-002--fast-single-user-inkling-decoding-on-dgx-spark/scripts/04-indexer.txt) at `59583e503318745207b62a08f86811b6c296db91` with 164 local changesets and 2,174 examined blobs. This is a checkpoint, not the final build. Both v0.4.5 archives remain frozen. The research history retains failed trials as well as candidate implementations that may later be withdrawn.

| Question | How to settle it | Exclusions |
| --- | --- | --- |
| Does the port build? | Export a committed tree with Cargo manifests and lockfile. Run the host feature tests and the CUDA tests and release build on the Spark, without experimental source overlay. Hash the binaries and source tree. | A Linux ARM build cannot validate macOS, Vulkan or a second GPU. |
| Is a greedy run repeatable? | Repeat identical inputs in independent processes on the two unstable model families. Compare fields and digests and inspect control text. Check the scalar GEMV against an analytic result. | Agreement of two strings cannot prove general numerical identity. |
| Does verification preserve the intended result? | Exercise Qwen4's eager and captured-graph cases, ties, tails, the sparse boundary and single versus multiple slots. Check any bit-preserving change against a control for IDs and graph outputs. | Distinct sampling algorithms need distribution and quality controls. Do not require equal text from unrelated engines. |
| Which changes help? | Keep release measurements in both orders on the matching workload and investigate reversals and regular one-token regressions. Distinguish microseconds saved in isolation from output rate. | A peak kernel ratio cannot qualify an implementation by itself. |
| How close are the two serving stacks? | Same GB10, same 75 requests, seed schedule, token caps and uncached one-slot wave. Retain stop counts, output lengths, math answers, structured validity, executed parameters and absolute time. | Different checkpoints and proposal algorithms preclude attributing the whole gap to the engine. |
| Can another person reproduce it? | Record all ticket scripts and measured logs, exact commits, build instructions, limitations and review scope. Verify the public heads and the article commit. | A PR or a request to merge upstream would require a separate decision. |

The clean build is necessary because most experiments used isolated overlays. The simpler alternative, copying the fastest binaries together, can combine incompatible changes or compare two copies of the same executable. For the large corpus the unit is \(\sum_i(n_i-1)/T\). Here \(T\) is elapsed wall time from after the unmeasured warmup to completion of all 75 requests and \(n_i\) is generated tokens for request \(i\). Match [the input schedule and original reduction](../../../13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/reference/02-experiment-log-and-numerical-results.md). The previous local 109.540517 intervals/s and the public 143.456298 intervals/s are descriptive reference values. Preserve the result even where it falls short of the latter.

The primary matrix covers Inkling-2-Mini with and without Inco, Qwen3.5 4B Q4_K_M, Qwen3.6 35B UD-IQ4_XS, Flint v1.1 NVFP4, and Qwen4 35B NVFP4 with and without DFlash 2. [The cross-model ticket](../../../13/GB10-011--gb10-validation-across-cuda-model-families/reference/02-experiment-log-and-numerical-results.md) owns the detailed family comparisons. [The independent runtime ticket](../../GB10-040--run-the-published-ninfer-qwen4-configuration-on-the-same-dgx-spark/reference/02-experiment-log-and-numerical-results.md) owns the local competitor build. [The integration audit](../../GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/reference/02-experiment-log-and-numerical-results.md) fixes the upstream reference and reports the first complete matrix. New model architectures, broad quantization coverage, multi-GPU speed claims and any unrelated scheduler redesign are outside this release study.
