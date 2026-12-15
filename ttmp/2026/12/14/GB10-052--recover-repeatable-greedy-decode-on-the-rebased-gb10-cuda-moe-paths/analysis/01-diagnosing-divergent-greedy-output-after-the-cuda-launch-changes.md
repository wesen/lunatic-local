---
Title: Diagnosing divergent greedy output after the CUDA launch changes
Ticket: GB10-052
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/flint_ops.cu
      Note: Normalized BF16 producer and launch trigger
    - Path: repo://crates/cuda/cu/qsc_gemv.cu
      Note: Scalar BF16 F32 F16 matrix vector kernels
    - Path: repo://crates/cuda/src/qsc_cuda.rs
      Note: QSC launch options and routing conditions
    - Path: repo://crates/cuda/tests/qsc_parity.rs
      Note: Captured producer and consumer regression
ExternalSources: []
Summary: Test numerical stability and causal effects of the release update on two mixture-of-experts models.
LastUpdated: 2026-12-14T16:17:19.111403953-05:00
WhatFor: ""
WhenToUse: ""
---

# Diagnosing a CUDA dependency race in Flint and Qwen3.6 on DGX Spark

> [!summary]
> Repeated greedy requests started returning different tokens on a single Spark after an upstream update. Four matrix-vector kernels could read activations before a preceding kernel had finished writing them. In an exact, deliberately stressed device test, 5,947 of 30,720 results were wrong. Four waits reduced the count to zero. All 88 repaired HTTP responses matched the serialized control. A separate comparison of arithmetic implementations explains why some repeatable answers still differed from the older release.

## Which equality failed?

An inference comparison needs a reference precise enough to distinguish a numerical change from a data dependency defect. In the [[PROJECT REPORT - GB10-050 - What changes when the DGX Spark CUDA port moves to lunatic-local 0.4.7|v0.4.7 integration study]], two fresh processes ran each program with the same model, prompt, sampling configuration and request order. Each process handled eleven requests. The first was a warmup, another checked an arithmetic result, and nine measured code, structured and prose responses at 128 tokens. These repeated inputs allowed three distinct comparisons.

- Within a process, does the same greedy request always return the same token sequence?
- Across fresh processes with the same binary, does the output repeat?
- Across different revisions, do the two implementations compute the same output?

The first two comparisons test repeatability. The third also depends on numerical precision, templates, model loading and sampling semantics. A new implementation could produce a different but perfectly repeatable answer. The first diagnostic task is to find which comparison actually failed.

| Model | Earlier binary, exact across processes | Integrated binary, exact across processes | Distinct code, structured, prose responses in one integrated process |
| --- | ---: | ---: | --- |
| Qwen3.5 dense | 11/11 | 11/11 | 1, 1, 1 |
| Qwen3.6 mixture of experts | 11/11 | 8/11 | 2, 1, 3 |
| Flint | 11/11 | 3/11 | 2, 3, 3 |

The [first reduction](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-052--recover-repeatable-greedy-decode-on-the-rebased-gb10-cuda-moe-paths/scripts/00-original.txt) compares response digests, the reasoning channel, lengths and finish status. That distinction matters for Flint. All nine timed responses still occupied the reasoning channel at the generation limit. Comparing visible answers alone would have classified several different completions as identical empty strings. The arithmetic question returned 408 consistently. A single short example missed the issue entirely.

## How a normalized activation reaches an expert router

A mixture-of-experts layer chooses a small subset of its expert matrices for each input. A router projection maps an input vector to a score for every available expert. The Qwen3.6 checkpoint used here has 40 F32 router matrices with 256 output rows and 2,048 input columns. For $M$ input tokens, the projection computes

$$
Y_{mn}=\sum_{k=0}^{2047}X_{mk}W_{nk},\quad 0\le n<256.
$$

The input $X$ is produced by residual addition and normalization. In the code under investigation, `fl_res_add_rmsnorm_q8` writes the BF16 vector that the scalar matrix-vector path reads. The [QscLinear::launch_prequant_ex dispatcher](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/src/qsc_cuda.rs) can select a specialized small router path for at most four input tokens, at most 512 output rows and at least 1,024 input columns. This path assigns one output row to a block. The alternative assigns four. The suffix `m4` specifies the small token extent and is separate from the number of matrix rows computed per block.

If an early projection observes an older activation, the selected experts may change. Even a small difference can become observable later in autoregressive generation. The exact choice of expert is downstream of the defect. Testing the projection on a known vector removes the need to infer correctness from generated prose.

## CUDA Graph replay and programmatic dependent launch

A CUDA stream is an ordered sequence of operations submitted to a device. A CUDA Graph records operations and their dependencies, instantiates an executable and allows the program to submit that executable repeatedly. Input data can change between launches. Graph replay reduces repeated CPU submission overhead. A recorded sequence still requires valid synchronization for its data dependencies.

Programmatic dependent launch, abbreviated PDL, allows a later kernel to begin executing before the earlier kernel has fully retired. A producer can indicate when the scheduler may launch its dependent work. A consumer can then do independent work early. Before accessing the producer's results, it must establish that the dependency has completed. NVIDIA describes the trigger and wait separately in its [programmatic dependent launch specification](https://docs.nvidia.com/cuda/cuda-programming-guide/04-special-topics/programmatic-dependent-launch.html).

The [CUDA launch wrapper](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/src/runtime.rs) passes the programmatic serialization attribute when requested on a compatible device. The [device helpers](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/cu/common.cuh) expose `lf_pdl_launch` and `lf_pdl_wait`. The trigger permits scheduling. The wait establishes the ordering required before the first dependent load.

```mermaid
sequenceDiagram
    participant P as Normalization grid
    participant C as Router grid
    P->>C: Permit dependent launch
    C->>C: Compute independent offsets
    P->>P: Finish storing BF16 activations
    C->>C: Wait for the producer dependency
    P-->>C: Producer writes available
    C->>C: Read activations and accumulate scores
```

Upstream change `8fb9bc8` enabled the producer trigger. The existing four-row F32 and BF16 consumers waited. The three one-row variants and the ordinary four-row F16 variant did not. There are two simple remedies. Serializing the entire path is a useful control and prevents the early read. A local wait in each affected reader preserves the remaining opportunities for overlap. The experiment tested both.

## Construct an exact device oracle

A direct CUDA experiment can make rounding irrelevant. Start with a zero-filled BF16 activation array. Set every matrix element to one. The producer signals launch eligibility and then writes ones to every activation. A controlled delay before the stores makes overlap more likely. If every load observes the correct activation, each dot product is exactly 2,048. All terms and every partial integer sum fit exactly in FP32. The weight representations under test can each represent one exactly.

```text
for each weight format in F32, F16, BF16:
    for each output grouping in one row, four rows:
        for token count in 1, 4:
            for launch in ordinary, dependent:
                for delay in immediate, delayed:
                    zero activation memory
                    capture producer and consumer into a graph
                    instantiate, launch and synchronize
                    compare every output word with 2048
```

These dimensions give 48 combinations per build. With 256 output rows, the two token counts contribute $256(1+4)=1,280$ words per format and grouping in each launch and delay cell. The [standalone experiment](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-052--recover-repeatable-greedy-decode-on-the-rebased-gb10-cuda-moe-paths/scripts/02-depend.cu) uses one delay iteration per input column with the existing device sleep instruction. The delay is designed to expose an ordering problem. It is unsuitable for an estimate of normal incidence or production latency.

| Launch | Producer delay | Words per build | Wrong before | Wrong after |
| --- | --- | ---: | ---: | ---: |
| Ordinary | None | 7,680 | 0 | 0 |
| Ordinary | Extended | 7,680 | 0 | 0 |
| Dependent | None | 7,680 | 827 | 0 |
| Dependent | Extended | 7,680 | 5,120 | 0 |

In the [unpatched run](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-052--recover-repeatable-greedy-decode-on-the-rebased-gb10-cuda-moe-paths/scripts/02-summary.txt), one observed F32 projection returned 1,792. With the delay, exactly four of the six kernel variants returned zero for every output. The two variants already containing a wait were correct. This identifies the failing symbol set independently of the server. The immediate producer also failed in 827 positions, so the injected delay was unnecessary for reproduction.

## Repair the consumers and verify the real producer

Commit `7459eb3` adds `lf_pdl_wait()` before the dependent loads in [four scalar readers](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/cu/qsc_gemv.cu).

| Weight format | One-row symbol | Four-row symbol |
| --- | --- | --- |
| F32 | `qsc_gemv_f32_1r_m4` repaired | Existing wait |
| BF16 | `qsc_gemv_bf16_1r_m4` repaired | Existing wait |
| F16 | `qsc_gemv_f16_1r_m4` repaired | `qsc_gemv_f16_m4` repaired |

The [regression test](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/tests/qsc_parity.rs) `qsc_scalar_gemv_waits_for_normalized_activations` replaces the deliberately delayed producer with the actual normalization kernel. Unit inputs and unit normalization weights with zero epsilon give an exact normalized activation. The test exercises token counts one through four and both groupings for all three formats. That covers $6\times256\times(1+2+3+4)=15,360$ FP32 outputs. The assertion compares every result to 2,048. The test requires CUDA hardware with PDL support. The recorded GB10 run passed all seventeen tests in the target.

## Determine whether the repair transfers to HTTP inference

The same binary ran in four fresh processes per model, with PDL enabled, disabled, disabled and enabled. This order balances a simple linear time trend. Each server saw the same eleven request hashes. The [cross-check](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-052--recover-repeatable-greedy-decode-on-the-rebased-gb10-cuda-moe-paths/scripts/03-summary.txt) compares all eight corrected processes with the earlier serialized reference. All 88 responses agreed on the recorded outcome fields. This includes reasoning and termination status.

| Model | Serialized corrected build, tokens/s | PDL corrected build, tokens/s | Change |
| --- | ---: | ---: | ---: |
| Flint | 111.633121 | 117.431598 | +5.19% |
| Qwen3.6 | 73.477300 | 73.958467 | +0.65% |

The rate is the mean of the two per-process medians across the nine measured streams. Flint improved in both pairs. Qwen3.6 moved less than one percent, and using the older serialized measurement changes the sign. The strong result for that model is repeated agreement. The numbers provide little support for a throughput claim.

## Explain the remaining release differences

An independent [arithmetic comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-052--recover-repeatable-greedy-decode-on-the-rebased-gb10-cuda-moe-paths/scripts/06-drift.txt) enabled `LUNATIC_NVFP4_HMMA` on the same repaired Flint executable. Two runs each matched all eleven older responses. Both default runs matched only one. The aligned dense NVFP4 dispatcher normally selects the newer integer matrix implementation when its other requirements hold. The arithmetic switch changes that choice. It leaves the dependency repair in place.

In a separate prefill experiment, a 512-token prompt ingested in bulk and one ingested step by step still agreed on only nine of sixteen subsequent greedy positions in each tested mode. This asks whether different execution shapes produce the same trajectory. Stable repetition within a shape cannot answer it. For Qwen3.6 the three cross-release differences all occurred in one repeated prose request. The new answer expanded “AI” to “artificial intelligence” at character 590, accounting for the comparison through the output cap.

For another architecture, begin with a fixed prompt and a repeatability comparison. If a change enables earlier scheduling, enumerate every reader of the produced tensor, including fallback formats and small-batch specializations. Construct an exact vector before reasoning about end-to-end text. The [detailed record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-052--recover-repeatable-greedy-decode-on-the-rebased-gb10-cuda-moe-paths/reference/02-experiment-log-and-numerical-results.md) includes the unmodified failure, complete device results, invocation order, server transcripts and reproduction commands.

## Later

- A fixed-history logit study can distinguish small numerical changes from autoregressive divergence between prefill modes.
- A separate quality comparison is needed before selecting a new default precision policy for Flint.
- Other devices require independent scheduling experiments. The stress-trigger counts belong to the tested GB10.
