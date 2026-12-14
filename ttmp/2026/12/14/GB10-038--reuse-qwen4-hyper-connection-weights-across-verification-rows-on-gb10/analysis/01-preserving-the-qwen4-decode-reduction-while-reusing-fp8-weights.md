---
Title: Preserving the Qwen4 decode reduction while reusing FP8 weights
Ticket: GB10-038
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_hc_ple.cu
      Note: FP8 reference reduction
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Existing decode and verification dispatch
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Partial plane parity test
ExternalSources: []
Summary: Evaluate reuse of identical FP8 rows while preserving the existing warp reduction and split planes bit for bit.
LastUpdated: 2026-12-14T12:16:14.556382459-05:00
WhatFor: ""
WhenToUse: ""
---

# Reusing FP8 weights across Qwen4 verification rows on DGX Spark

> [!summary]
> A Qwen4 verifier evaluates several proposed tokens with the same parameters. On the GB10, assigning a warp four token positions and two output rows reduced the time for 81 hyper-connection down projections from 1,514 to 1,192 µs at width eight and from 2,383 to 1,294 µs at width sixteen. All 9,769,984 checked partial sums matched bit for bit. Width four and single-token decoding retain the original implementation.

## What the verifier computes

A speculative decoder uses a smaller model to propose a continuation. The target model then evaluates several positions together. The number of evaluated positions determines how much work a verification pass performs. The number accepted determines how much of that work becomes visible output. An optimization can change either quantity. To measure the cost of computation alone, compare identical inputs while keeping accepted tokens, output IDs and the model's arithmetic under observation.

In this Qwen4 checkpoint, the hyper-connection calculation operates on several streams of hidden activations. The down projection reads the concatenated activations and computes a smaller set of coefficients used to mix the streams. Some projections also produce coefficients for an injection step. The profiler identified 80 down projections with 260 output components and one with 256. Each dot product consumes 8,192 input components. These shapes repeat as the target processes a block of proposals.

Write $M$ for the number of token positions, $K=8192$ for the reduction dimension and $N$ for the number of output rows. The matrix of activations has shape $M\times K$. The weight matrix has shape $N\times K$. The weights are FP8 E4M3 codes with a scale per output row. The activations are BF16. Ignoring intermediate rounding, one result is

$$
Y_{m,n}=s_n\sum_{k=0}^{K-1} X_{m,k}\operatorname{decode}(W_{n,k}).
$$

For parity testing, this expression leaves out essential information. The current decoder splits the reduction into two halves and writes two FP32 values for every $m,n$. Within each half, lanes process assigned columns in a particular order, then the warp reduces the partial sums. Reassigning columns or changing when the scale is applied can change the rounded result. A later decision between two almost equal vocabulary scores can expose that difference. The work here preserves each partial before the existing combination step.

## Establish a plausible upper bound

The [[PROJECT REPORT - GB10-028 - Measuring the cost of verified Qwen4 tokens on DGX Spark|verification profile]] measured the time attributed to these projections in a captured graph. Reading each FP8 code exactly once across the 81 matrices amounts to

$$
(80\cdot260+256)\cdot8192=172{,}490{,}752\text{ bytes}.
$$

An independent streaming read probe measured a median of 235.77 GB/s. At that rate one such read would take approximately 732 µs. The original warp assignment requests each weight again for every token. The memory hierarchy can satisfy repeated requests without reading all those bytes from system memory. Dividing the logical traffic by elapsed kernel time therefore does not measure physical DRAM bandwidth.

| Token positions | Graph time | Down projections | Share | Maximum speed ratio if all down projection time vanished |
|---:|---:|---:|---:|---:|
| 4 | 24.798 ms | 1.250 ms | 5.04% | 1.053 |
| 8 | 31.367 ms | 1.528 ms | 4.87% | 1.051 |
| 16 | 41.646 ms | 2.359 ms | 5.66% | 1.060 |

For the specified graph, a component occupying fraction $f$ and accelerated by a factor $s$ gives a whole-graph ratio of $1/(1-f+f/s)$ if every other interval stays fixed. At width sixteen a 1.84-fold kernel gain predicts roughly a 2.7% graph gain under that assumption. A much larger observation on a complete request deserves scrutiny of the launch order, system activity and work performed. The measured graph shares belong to one trace.

## Assign independent dot products to one warp

The original `q4_hc_down_m1_fp8` assigns one token and one output row to each warp. The candidate assigns four tokens and two output rows. Within a stripe the warp reads two vectors of FP8 weights and four vectors of BF16 activations. Each decoded weight contributes to four accumulators. Each activation contributes to two. Every lane maintains eight independent FP32 sums.

```mermaid
flowchart LR
  W["Weight rows n and n+1"] --> P["One warp on a fixed K half"]
  X["Tokens m through m+3"] --> P
  P --> A["Four sums for row n"]
  P --> B["Four sums for row n+1"]
  A --> R["Reduce each sum in the original lane order"]
  B --> R
  R --> S["Lane 0 stores eight scaled partials"]
```

The block has 128 threads, hence four warps. A block covers eight output rows and four token positions for one half of the input dimension. The grid is $(\lceil N/8\rceil,2,M/4)$. At $N=260$ the last block has four valid rows. The two excess warps return before accessing the matrix. The selected widths are multiples of four. The guard also checks the input dimension. The launch contract is in [Qwen4Cuda::launch_hc_mix](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/src/qwen4_runner.rs).

The following pseudocode omits vector type conversions but preserves the sequence of columns in each accumulator. The two $K$ halves are selected by the second grid dimension.

```text
row = 2 * (4 * block_x + warp_in_block)
token = 4 * block_z
half_start = 4096 * block_y
sum[2][4] = 0

for stripe in 0 .. 8:
    col = half_start + 16 * (32 * stripe + lane)
    w = load 16 codes from each of two rows at col
    x = load 16 values from each of four tokens at col
    for pair in 0 .. 8:
        for r in 0 .. 2:
            a, b = decode two FP8 codes from w[r, pair]
            for t in 0 .. 4:
                sum[r,t] = fma(a, x[t, 2*pair], sum[r,t])
                sum[r,t] = fma(b, x[t, 2*pair+1], sum[r,t])

for each row and token:
    reduced = warp_sum(sum[row, token])
    lane zero writes reduced * scale[row] to the selected partial plane
```

A half contains 4,096 components. Eight stripes times 32 lanes times 16 components accounts for each exactly once. Reuse occurs within the registers of one lane, so the calculation needs no new shared-memory exchange. The kernel still participates in the existing programmatic dependent launch sequence. Inspect [the two CUDA loops](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/cu/qwen4_hc_ple.cu) for the wait, the early return and the completion signal.

## Why the same tile loses at width four

A benchmark that repeats one matrix keeps more data available in cache than a full pass over the 81 projections. We tested both schedules. The first screen found that the four-by-two tile reduced repeated-input time at width four from 834.032 to 539.968 µs. Changing weights between projections reversed that result. Time increased from 1,067.728 to 1,214.368 µs.

The grid explains one cost of aggressive reuse. At $N=256,M=4$ the tiled launch has $32\cdot2\cdot1=64$ blocks. The scalar mapping has $64\cdot2\cdot4=512$. There is less independent work available while loads are outstanding. Doubling or quadrupling the token count increases the number of tiled blocks. These counts explain why parallelism is a concern. They do not independently measure memory latency or active warps.

At width eight another candidate saved a further 9.952 µs over all 81 launches, less than 0.04% of the recorded graph. The chosen kernel handles both eight and sixteen. A separate width-eight implementation would have added another dispatch decision and another arithmetic loop for that small measured difference.

## Preserve the actual single-token implementation

The first integrated version expressed both paths through a templated loop. The scalar specialization produced the expected output but changed register use from 40 to 27 per thread. Its streaming time went from 1,007.184 to 1,051.296 µs. We tried four degrees of unrolling. None improved on the original width-one loop in the streaming experiment.

The implementation therefore retains the original scalar function and adds a specialized verification function. The similar arithmetic in these two functions is intentional. Sharing the loop was simpler to maintain, but it changed the generated scalar code and imposed a measured decode cost. Both paths still use the same parameter structure and partial buffers. Only SM 12.1a, rowwise verification at $M=8$ or 16, FP8 weights, $K=8192$ and $N=256$ or 260 take the new path. Existing controls on the FP8 split and rowwise reduction remain effective.

## Verify partials and then time the service

The [Rust parity test](https://github.com/wesen/lunatic-local/blob/b57d47acbc4d14c991561a5d4eb98e18731726db/crates/cuda/tests/qwen4_kernels.rs) checks both partial planes. The separate benchmark compiles the older CUDA symbol as a control and fills output buffers with sentinels to expose missing writes. We measured nine CUDA event samples per condition, took their median, reversed the launch order and averaged the two medians. The final results for one pass over 81 matrices follow.

| Width | Streaming control | Streaming retained | Speed ratio | Repeated control | Repeated retained |
|---:|---:|---:|---:|---:|---:|
| 1 | 1,022.192 µs | 1,019.232 µs | 1.003 | 488.512 µs | 488.672 µs |
| 4 | 1,090.352 µs | 1,101.712 µs | 0.990 | 818.928 µs | 819.920 µs |
| 8 | 1,513.712 µs | 1,191.552 µs | 1.270 | 1,188.208 µs | 814.864 µs |
| 16 | 2,383.072 µs | 1,293.632 µs | 1.842 | 2,144.896 µs | 1,067.664 µs |

All 9,769,984 checked FP32 partials matched. All 15 CUDA cases passed, and the focused verification test passed under memcheck, racecheck and synccheck. Width four uses the original mapping. Its two measured ratios had opposite signs relative to unity.

The end-to-end test submitted the same 150-token structured prompt, obtained 8,192 output tokens and divided 8,191 inter-token intervals by each HTTP duration. In control, candidate, candidate, control order the rates were 279.68, 309.07, 313.06 and 308.47 intervals per second. All responses had identical digests. The two paired improvements were 10.51% and 1.49%. Averaging rates within each build gives 294.07 and 311.06, or 5.78%. The first control was unusually slow. The isolated graph budget and the second pair are reasons to avoid extrapolating the larger effect to every request.

Read the [experiment log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-038--reuse-qwen4-hyper-connection-weights-across-verification-rows-on-gb10/reference/02-experiment-log-and-numerical-results.md) for the earlier failed specialization and full commands. The [graph accounting](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-038--reuse-qwen4-hyper-connection-weights-across-verification-rows-on-gb10/scripts/00-cost.txt), [kernel measurements](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-038--reuse-qwen4-hyper-connection-weights-across-verification-rows-on-gb10/scripts/05-summary.txt) and [HTTP comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-038--reuse-qwen4-hyper-connection-weights-across-verification-rows-on-gb10/scripts/05-wave-summary.txt) preserve the distinct denominators used in this study. The [[PROJECT REPORT - GB10-029 - Parallel causal attention for the Qwen4 DFlash2 draft on DGX Spark|draft attention investigation]] explains another component of the same decoding loop.

## Later

- Use the integrated 75-request comparison to measure the combined effect of all retained changes on a broader distribution of verification widths.
- Revisit width four only if a new mapping improves changing-weight execution. Repeated-input performance was misleading in the initial screen.
