---
Title: How to measure the Inkling distribution and choose CUDA precision on a DGX Spark
Ticket: GB10-049
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compare complete target distributions after GB10-048 using held-out text and independent checkpoint arithmetic."
LastUpdated: 2026-12-14T14:42:01.244010567-05:00
WhatFor: ""
WhenToUse: ""
---

# How to measure Inkling precision and throughput on DGX Spark

> [!summary]
> The native Inkling-2-Mini kernels reproduced 753 of 768 next-token decisions of an independent BF16-boundary calculation. vLLM's last-row path reproduced 759. The mean divergence favored vLLM overall and native execution on the Rust source. The largest improvement came from fixing a misplaced learned scale. Turning off individual low-precision conversions bought smaller improvements at measured cost.

## What should two implementations agree on?

Suppose two inference engines generate a different next token. Their sampling policies may differ, an approximation may have changed two nearly equal scores, or the engines may implement different functions. Once the next input token differs, each engine receives a different problem on the following step. Counting equal tokens in the rest of those completions gives little information about the original source of error.

The experiment in this chapter evaluates each implementation on exactly the same histories. It covers the quantized Inkling-2-Mini checkpoint on one NVIDIA GB10, one sequence at a time, without drafting. We can measure numerical fidelity to a specified calculation and prediction loss on a specified continuation. [[PROJECT REPORT - GB10-047 - When two Inkling decoders disagree on tokens and agree on the answer|The separate answer experiment]] evaluates what a user receives after generation. These are distinct tests, and their rankings can differ.

Start with [[PROJECT REPORT - GB10-046 - Evaluating Inkling directly from its quantized checkpoint on DGX Spark|the independent calculation of the checkpoint equations]]. It expands stored weight values and evaluates each layer through the final vocabulary projection and score cap. The primary reference converts intermediate tensors at BF16 boundaries. A second evaluation retains FP32 intermediates. Both use the same stored parameters. Neither can recover information discarded before release of the checkpoint. The FP32 calculation changes the arithmetic convention, so agreement with it is a sensitivity check.

The native implementation also changed during this investigation. On two paths it had calculated a norm before applying the learned per-coordinate scale. The intended operation uses the norm of the scaled vector. The repair is available as [the CUDA change and its regression test](https://github.com/wesen/lunatic-local/commit/67712671034a6b9b6fda7fcaef8bdf48c8956e2a). Running the old and repaired kernels on a separate text panel tells us whether the localized error had a substantial effect away from the inputs used to find it.

## Define a position before measuring its logits

The [window builder](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/00-windows.py) selects the start of chapter one of [Alice’s Adventures in Wonderland](https://www.gutenberg.org/ebooks/11), the beginning of the [project's Rust GGUF reader](https://github.com/lunaroute/lunatic-local/blob/3b3fc97b35c64f1d2980006cc24f518d61032932/crates/gguf/src/lib.rs), and a generated JSONL record of a tool exchange. The last includes a failed lookup, a corrected request and state updates. No engine generated any of the three continuations. We fixed the first 512 tokenizer IDs per source without a chat wrapper or automatically added tokens. The complete [input arrays](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/00-ids.json) have SHA-256 beginning `7fdf278e`.

In a causal model the hidden vector at input position 255 predicts the token at position 256. We score labels 256 through 511 inclusive in each array. That gives three sequences and 768 conditional distributions. The length follows the earlier 512-token prompt tests and the half-window scoring convention in the [Diffbot Spark evaluation](https://huggingface.co/diffbot/Inkling-2-Mini-DFlash2-DGX-Spark#quality). Reusing the convention does not establish equality with their inputs or model revision.

```mermaid
flowchart TD
    I["Three fixed sequences of 512 IDs"] --> P["For label j, supply IDs up to j minus one"]
    P --> R["Independent equations with BF16 or FP32 boundaries"]
    P --> N["Native prefill of 255 IDs followed by single steps"]
    P --> V["vLLM prompt logits and one last row per prefix"]
    R --> C["Align source, position and vocabulary ID"]
    N --> C
    V --> C
    C --> M["Measure top choice, teacher loss and full divergence"]
```

An implementation can compute many prompt positions in a single causal forward pass. Another can append one token at a time. The following pseudocode describes the required alignment in both cases.

```text
for sequence in frozen_sequences:
    runner.reset()
    runner.prefill(sequence[0:255])
    for j in range(256, 512):
        scores = runner.step_logits(sequence[j-1], position=j-1)
        assert length(scores) == 200058
        save(sequence.name, j, sequence[j], scores)
```

The consumed input always comes from the fixed array even if the most likely prediction was wrong. This is teacher forcing. The [native probe](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/02-write.rs) checks that the winner reported by the runner is the maximum of the saved score vector. Each candidate writes 768 × 200,058 FP32 numbers, or 614,578,176 bytes. Copying these vectors over a device boundary would distort any latency measurement. We time a different entry point after checking that it produces the same choices.

## Three statistics answer three questions

Let $P_j$ be the normalized reference distribution for label position $j$ and $Q_j$ the implementation being tested. Both have the same vocabulary. Scores are converted to log probabilities after subtracting the row maximum to control the exponential range.

- **Top-1 agreement** counts positions where the maximizing vocabulary ID agrees. A small change between the top two scores can change this count.
- **Teacher negative log likelihood** is the mean of $-\log Q_j(x_j)$ over the observed label $x_j$ at each position. Lower loss means that the recorded text was more probable under that implementation.
- **Forward Kullback–Leibler divergence** measures the expected change in log probability under the reference. It uses every vocabulary entry. Lower is closer to the reference under this criterion.

$$
D_{KL}(P_j\,\|\,Q_j)=\sum_{v=0}^{200057}P_j(v)\big[\log P_j(v)-\log Q_j(v)\big].
$$

We average the 768 divergences. Each source contributes exactly one third. A model that assigns more probability to the observed label can have lower teacher loss and a larger divergence at the same time. The label is one outcome. Divergence integrates over all possible outcomes. This distinction matters when choosing a default.

## Recover the missing part of the vocabulary

A normal log-probability request returned twenty entries at 761 positions and twenty-one at seven where the label was also included. Combining all omitted IDs into one residual category gives a lower bound on the full divergence. The grouped comparison discards how the engines redistribute mass within that category. In 176 rows, rounding even put represented mass at or above one. The grouped reducer combined the largest reported entry with the omitted group across all candidates in those rows. That produced a positive residual, at the cost of discarding additional detail.

To remove this ambiguity, the [worker observer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/06-instrument.py) verifies the hashes of two files in a pinned ARM vLLM image and creates read-only replacements for a temporary process. In `prompt_logprob.py` it records prompt logits, input IDs and row offsets before the log-probability reduction. In `sampler.py` it records the scores, IDs and positions presented to the sampler before sampling adjustments. The second run sends the prefix for each target position separately. This reproduces the server's last-row computation for each prefix. It does not establish how a long cached decode stream behaves.

The [full-vocabulary checker](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/07-score.py) matches the observed maxima to the public API outcomes and verifies the row positions. All 768 prompt dictionaries stayed identical with the observer installed. Its extracted winner log probabilities differed from the returned scores by at most 0.00000313 in the prompt path and 0.00000251 on the last row. The two vLLM paths agreed with each other on 757 of 768 winners. The difference between arithmetic paths is measurable within one product.

## Read the precision experiment

The four optional conversions in `cuda::CudaOpts` determine sixteen combinations. The number identifying an arm is a bit mask used by the test harness. An enabled bit selects the corresponding fast representation. The underlying quantized weights stay fixed.

| Bit value | Option | Data affected |
| ---: | --- | --- |
| 1 | `fp8_dense_in` | Inputs to dense projections |
| 2 | `mxfp8_wo` | Attention output projection |
| 4 | `fp8_unembed` | Final vocabulary projection |
| 8 | `kv_fp8` | Cached attention keys and values |

The table uses complete distributions, with divergence and negative log likelihood in nats. Each agreement count has denominator 768.

| Execution | BF16 agreement | BF16 divergence | FP32 agreement | FP32 divergence | Teacher loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| vLLM prompt | 754 | 0.009819 | 754 | 0.010907 | 0.297957 |
| vLLM last row | 759 | 0.011357 | 757 | 0.011958 | 0.294299 |
| Native 15, default | 753 | 0.015030 | 755 | 0.015236 | 0.301503 |
| Native 14 | 754 | 0.012059 | 758 | 0.012231 | 0.291859 |
| Native 12 | 756 | 0.011576 | 756 | 0.011680 | 0.291906 |
| Native 0 | 756 | 0.012763 | 752 | 0.014247 | 0.291709 |

Before the learned-scale fix, the default's mean divergence was 0.085885 and its agreement was 725. The correction reduced divergence by 82.5%. With the repaired operation, turning off the dense input conversion alone gave the best mean result among the four single omissions. This was the criterion registered for the timing comparison. A later inspection of all sixteen combinations selected mask 12, which also disables the output projection conversion. The same texts informed this selection, so a second text panel is required to estimate its performance on unseen data.

The best native setting exceeds the last-row divergence by 1.93% against the primary calculation. Changing the reference to FP32 puts it 2.33% below. With the default, the Rust source yields 0.005891 against 0.008947 for vLLM's last row. The prose result goes in the other direction at 0.031644 against 0.021109. These are three texts with strongly dependent neighboring histories. Treating all 768 positions as independent replications would overstate the strength of a model-wide conclusion.

## Price each conversion in the production loop

The [timing probe](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/05-clock.rs) opens the same checkpoint in release mode, disables draft and prefix cache use, and warms `step_m1` with real input. Each timed sequence prefills 255 tokens, then makes 256 synchronous single-token predictions. We compare all returned winners with the earlier `step_logits` export for the same mask. The two timing panels checked 27,648 predictions in total, with no discrepancies. Speed refers to those single-token steps on the Spark. It excludes model loading, the separately timed prefill, network service, speculative acceptance and text decoding.

Each panel has three configurations and executes all six permutations. This gives each setting two turns in each order position. The pooled rate divides the total number of steps by their elapsed time. To measure a treatment effect, compute the fractional change within each block against the default and average the six changes. The two panels have their own controls because host conditions vary with time.

| Timing panel | Native mask | Prefill tokens/s | Step tokens/s | Mean paired change |
| --- | ---: | ---: | ---: | ---: |
| Single omission | 15 | 1315.79 | 46.77 | Reference |
| Single omission | 14 | 1154.62 | 36.74 | −21.44% |
| Single omission | 0 | 1126.03 | 31.34 | −32.99% |
| Exploratory | 15 | 1330.22 | 47.67 | Reference |
| Exploratory | 12 | 1152.78 | 34.43 | −27.75% |
| Exploratory | 0 | 1140.18 | 31.91 | −33.05% |

![Mean full-vocabulary divergence and warmed native graph step throughput](../scripts/gb10-049-precision.png)

The figure pools equal-work repeats of the two common controls. Interpret the paired differences using the table. Mask 12 reduced divergence from 0.015030 to 0.011576, about 23%, and reduced step throughput by 27.75%. Every block in its panel measured a loss between 27.02% and 29.14%. No variant at the tested precision points improved both speed and divergence over the repaired default.

For a latency-sensitive application the current default is the defensible choice. For debugging, start by checking the scale and clipping order, then evaluate one conversion at a time on a fixed history. Mask 14 is a useful first intervention because it removes only the dense-input conversion. Turning all four conversions off is an easy control to build. It is slower and its mean divergence is greater than that of masks 12 and 14. Interactions between rounded inputs and later projections matter.

## Reproducing the comparison

The [scientific record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/reference/02-experiment-log-and-numerical-results.md) supplies binary hashes, the pinned model and image, the two reference profiles, all commands and the initial write-permission failure. The native timing binary was built before integrating the upstream v0.4.7 update. The pre-rebase source is preserved in the research history. Do not combine its rates with later measurements from a different build.

1. Check the SHA-256 of the input arrays and run [the reference driver](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/01-reference.py) using the recorded container invocation. The per-position output has a fixed vocabulary stride. Offsetting a label by one changes the conditional distribution.
2. Validate the native and observed server results with [the join and scoring checks](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/07-reduce.py). The [full score table](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/07-summary.txt) includes all sixteen masks and both references. For large arrays the ticket retains hashes and row reductions. Binary logits remain in the Spark experiment directory.
3. Compare the [single-omission timing](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/05-summary.txt) with the [exploratory timing](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/08-summary.txt). Check the parity totals before comparing rates. The [figure script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/09-figure.py) reads the measured rows directly.

## Later

- Reserve a new panel for testing mask 12. The current corpus was used to select it.
- Measure speed and fidelity over long contexts separately. All scored positions here fall below 512.
- Test whether the conversion choice changes completed answers in a downstream application. Logit divergence alone cannot establish that.
