---
Title: Experiment log and numerical results
Ticket: GB10-025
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
LastUpdated: 2026-12-13T23:55:18.802291326-05:00
WhatFor: ""
WhenToUse: ""
---

# Positive-temperature presence adjustment

Time is UTC on 2026-12-14. Hardware, model and working-directory convention are the same as GB10-024. Native target, native DFlash2, one user. Every run used the streamed OpenAI-compatible API on loopback. A stable digest includes the reasoning text, one NUL delimiter and the visible answer. The fixture contains three distinct penalty values and five requests so both zero and a previously active bias recur.

## H01 · 04:56:59 · Establish scope

From the engine repository root with the pinned ninfer checkout alongside it, run [00-source.sh](../scripts/00-source.sh). [00-source.txt](../scripts/00-source.txt) records the blob hashes and relevant lines of source. [Reference binding](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/session/context_execution.cpp#L65-L70) counts generated tokens, [commit](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/models/qwen4/program/commit.cpp#L146-L156) adds valid columns and [selection](https://github.com/Neroued/ninfer/blob/c64a4600f9603ab41c2455845907d754b33c495b/src/ops/sampling/kernels/distribution.cuh#L103-L108) subtracts the presence term for positive counts. The original HTTP and CUDA sampling structures lack this coefficient. The control `python3 01-check.py 0 before` loaded the shared client's public record-generation request.

## H02 · 05:00:26–05:00:59 build, 05:02:55–05:03:09 baseline

Prepare fresh tree `penalty` from upstream and overlay the paths hashed in [02-build.sh](../scripts/02-build.sh) at `f0225f3`. The initial [build transcript](../scripts/02-build.txt) predates the two test functions. Their final source hashes are in H03. The Spark compiled the dev candidate in its own tree while the pre-change tests ran in `budget`. The unmodified control server is the `71ef538` binary with SHA-256 beginning `2f88796c`. The diagnostic build for GB10-026 ended after this server had started.

Use [08-serve.sh](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh) from the parent with `budget/target/debug q4 df2 16384 1 --client repo/<ticket>/scripts/01-check.py before`. The [client](../scripts/01-check.py) repeats the existing 128-token structured request at temperature 0.6, nucleus 0.95, k of 20 and seed 7632647173703958409. The first response omits presence_penalty. Subsequent requests set it to 1, −1, 0 and 1. The [control](../scripts/01-before.txt) returned digest `ecac4a8a…` five times.

## H03 · 05:03:09–05:03:33 · Exact component checks

Run [03-tests.sh](../scripts/03-tests.sh) with `penalty` and the test sources from `f0225f3`. [03-tests.txt](../scripts/03-tests.txt) records 1 history test, 11 CUDA Qwen4 kernel tests, 19 HTTP and service tests, and 7 sampling tests. The input IDs [1, 2, 3, 2, 0, 3] with ID 0 already present exercise first appearances, repetitions and two rejected copies. Keeping two inputs must retain IDs 0, 1, 2 only. The kernel test checks all logits for three causal rows and reverses the slot order on a two-sequence test with opposite penalty signs. Expected values are exactly representable FP32 numbers.

## H04 · 05:03:33–05:04:09 · End-to-end effects

Repeat H02 with `penalty/target/debug`, first `df2`, then `plain`, and client argument `after`. Preserve [speculation](../scripts/04-df2.txt) and [ordinary](../scripts/04-plain.txt). The standard reducer expected a `SUITE` record, absent in this custom client. Its first assertion failed on the key `(None, 'presence-None', 0)`. Run [04-compare.py](../scripts/04-compare.py) to check every request digest, response digest, actual string, usage and finish reason. [Results](../scripts/04-summary.txt) include whole-request rates as well as the generation rates below.

| Index | Coefficient | Ordinary tokens/s | DFlash2 tokens/s | Shared digest prefix |
|---:|---|---:|---:|---|
| 0 | omitted | 57.476727 | 181.180486 | ecac4a8a |
| 1 | 1 | 58.983407 | 166.833137 | 94e744d0 |
| 2 | −1 | 58.608038 | 193.145651 | cdd6f33b |
| 3 | 0 | 59.033854 | 195.559458 | ecac4a8a |
| 4 | 1 | 58.721227 | 182.366744 | 94e744d0 |

The two +1 cases share the same history and answer, but one had a cold graph. Zero- versus nonzero-penalty rates involve different generated text. They cannot isolate kernel cost. This validation used the original GPU candidate sampler, whose independent behavior on dense score distributions is being corrected under GB10-026. Long-context equivalence needs GB10-027.

## H05 · 05:24–05:43 UTC GPU captures, 16:14 UTC extraction · Time the actual presence operation

Use the existing GB10-028 [baseline](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/runs/base/summary.csv) and [ring](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/runs/ring/summary.csv) tables from Nsight Systems 2025.3.2. Both cover mixed draft workloads. The initial CSV probe encountered an IndexError because diagnostic lines precede the header. A first path check used the day of GB10-025 for both tickets and raised FileNotFoundError. [05-cost.py](../scripts/05-cost.py) resolves the neighboring day explicitly and starts at the table header. Run `python3 05-cost.py >05-cost.txt`. [The output](../scripts/05-cost.txt) includes both input digests. It divides the kernel's total nanoseconds by its launch count and separately by the sum of all listed kernel durations.

| Build | Launches | Kernel total ms | Mean µs | Median µs | Share of kernel time |
|---|---:|---:|---:|---:|---:|
| Base | 533 | 15.747008 | 29.544105 | 25.408 | 0.077898% |
| Ring | 532 | 15.347648 | 28.848962 | 24.832 | 0.079160% |

This counts only `q4_apply_presence`. It excludes host staging, buffer reset, synchronization and changes in acceptance due to different sampled text. The denominator is all kernels in the captured application, including kernels unrelated to verification. The [subsequent direct replay](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/03-summary.txt) at the public setting matched all 8,192 IDs with a coefficient of one and also with the term removed. Each comparison is within a setting.
