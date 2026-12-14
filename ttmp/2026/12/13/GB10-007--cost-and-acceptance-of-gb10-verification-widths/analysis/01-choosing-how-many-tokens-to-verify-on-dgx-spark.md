---
Title: Choosing how many tokens to verify on DGX Spark
Ticket: GB10-007
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/runner.rs
      Note: Adaptive decisions and CUDA graph replay
    - Path: repo://ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/01-extract.py
      Note: Graph attribution
    - Path: repo://ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/04-replay.py
      Note: Sequential counterfactuals
ExternalSources: []
Summary: Identify the costs of verification and drafting on the GB10, reconstruct exact progress from traced guesses and measure real requests.
LastUpdated: 2026-12-13T20:46:50.201398148-05:00
WhatFor: ""
WhenToUse: ""
---

# Choosing how many draft tokens to verify on DGX Spark

> [!summary]
> A GB10 verification round with eight target positions took 51.13 ms on average. With two positions it took 30.27 ms. Most of the increase occurred in routed expert projections. On code and prose the additional positions often failed to produce enough accepted tokens to pay for the longer round. We measured the cost of those positions, recorded proposals at every possible starting token and evaluated two simpler scheduling policies on the device. Neither justified changing the default.

## What a verification width means

Lunatic runs Inkling-2-Mini with a target model and an optional draft model. The target processes the user's prompt and selects the first output token. That token is the next input the target must consume. We call it the anchor. Inco DFlash2 proposes up to seven tokens after the anchor. A target pass with eight input positions can check all seven proposals. With two input positions it can check one. The number of target input positions is the verification width.

The target consumes only the prefix for which the guesses agree with its own greedy predictions. At the first mismatch the target supplies the next token itself. If all checked guesses agree, it also supplies the token immediately after the checked prefix. This is why a width of $w$ can advance the output by between one and $w$ tokens before accounting for the output limit.

We studied a single CUDA GPU and a single active text request. This report uses the fast native target and full draft head from `1d37473` with temperature zero and no acceptance margin. The preceding [[PROJECT REPORT - GB10-005 - Native DFlash2 drafting for Inkling on DGX Spark|implementation report]] defines the checkpoint files and data path. The [[PROJECT REPORT - GB10-004 - Why two greedy Inkling decoders disagreed on DGX Spark|target verification study]] explains why a rejected guess must leave both the attention history and recurrent state aligned with the consumed prefix.

The question here is local to each round. Given the current guesses, a confidence estimate for each one and measured execution costs, how many positions should the target evaluate?

## Expected progress

Suppose $p_j$ estimates the probability that guess $j$ agrees with the target conditional on guesses 1 through $j-1$ having agreed. The probability that position $j$ yields an additional accepted token is then the product of those conditional probabilities. The expected output progress for width $w$ is

$$
E(w) = 1 + \sum_{j=1}^{w-1}\prod_{k=1}^{j}p_k.
$$

The leading one represents the target's guaranteed next token. This expression needs calibrated conditional probabilities. Independent per-position classification accuracy alone is insufficient. Every correct guess after a rejection belongs to a state the target will discard.

Consider an illustrative pair of probabilities 0.9 and 0.5. For width two the expected progress is 1.9 tokens. For width three it is 2.35. Using the measured mean costs of 30.27 and 34.83 ms below, these estimates correspond to about 62.8 and 67.5 tokens per second. If the second conditional probability were 0.1 instead, the width-three estimate would fall to 57.1. A later guess can increase the expected number of tokens and still lower the rate.

In `crates/cuda/src/runner.rs` the function `pick_calibrated_verify_width` scans the possible widths in ascending order, bounded by the remaining token and context capacities. The normal learned range is one through eight. The function uses the session’s measured round prices. The following pseudocode describes the decision for a nonempty request.

```text
survival = 1
expected = 1
best_width = 1
best_rate = 1 / cost[1]
for width in 2 through min(8, remaining_tokens, remaining_context)
    survival = survival * confidence[width - 1]
    expected = expected + survival
    rate = expected / cost[width]
    if rate > best_rate
        best_rate = rate
        best_width = width
return best_width
```

The engine obtains these confidences from a candidate selector. `SpecCalibration::apply` combines a model confidence with the observed acceptance frequency of earlier guesses in the same confidence range. The inherited implementation uses ten equal-width bins and prior weight 3.5. `SpecCalibration::record` counts the accepted prefix and the first failed guess, restricted to positions actually checked. It halves the bin totals once the observed count exceeds 64. These are existing implementation parameters. This study tests the effect of retaining or bypassing that calibration. It does not fit new constants to the public requests.

A separate suffix search can extend a promising continuation beyond eight rows by reusing a matching sequence of previous tokens. Verification is still required. We include these executions in the GPU profile and isolate them in a live comparison. The simulation below covers only the learned proposals.

## Measuring the price of one more row

A CUDA graph records a sequence of launches so that a later request can replay that sequence with new data. `InklingCuda::pipelined_spec_round_body` combines target evaluation, prefix acceptance and preparation of the next proposals in one such sequence. Each kernel has a start and end timestamp in the Nsight Systems trace. Some kernels can start before preceding kernels finish. A plain sum of their durations counts that overlap more than once.

We used the same convention as the public [programmatic dependent launch timing analysis](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/tools/kernel_time.py). Sort nodes by start time. Charge only the portion of a node extending beyond all earlier ends. Keep any interval in which no node ran as a gap. This is a partition of elapsed time. The attribution of a concurrent interval to the earlier launch is a convention and cannot tell us which instruction determined the overlap.

```mermaid
flowchart TD
    A["Nsight SQLite export"] --> B["Group by graph correlation"]
    B --> C["Find target accept and next draft"]
    C --> D["Infer width from target grid"]
    D --> E["Assign each interval once"]
    E --> F["Check the sum against graph span"]
    F --> G["Group costs by verified width"]
```

The [extraction script](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/01-extract.py) found 113 complete rounds in the five-prompt parity run. The five application counts were 8, 13, 35, 15 and 42, summing to the same 113. All five outputs agreed with sequential decoding. The [compressed node record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/01-nodes.json.gz) retains 86,106 kernels, relative intervals, launch dimensions, registers and shared memory. It is sufficient to recompute the time partition without a CUDA installation.

![Observed verification times by width, with separate expert and remaining time](../scripts/gb10-007-rounds.png)

*Each group contains the actual measured graphs at that width. Horizontal lines mark group means for repeated widths. The small horizontal displacement separates points at the same integer width. Widths 12 and 16 have a single sample each.*

| Width | Rounds | Mean graph ms | Range in ms | Expert ms | Remaining ms |
|---:|---:|---:|---:|---:|---:|
| 2 | 18 | 30.27 | 29.10–30.99 | 13.09 | 17.18 |
| 3 | 17 | 34.83 | 33.56–37.61 | 17.34 | 17.49 |
| 4 | 15 | 38.21 | 35.07–41.19 | 20.46 | 17.74 |
| 5 | 28 | 42.29 | 38.97–46.51 | 24.24 | 18.06 |
| 6 | 5 | 46.03 | 42.16–47.76 | 27.35 | 18.69 |
| 7 | 3 | 46.38 | 43.03–49.37 | 27.81 | 18.57 |
| 8 | 25 | 51.13 | 46.29–54.79 | 31.83 | 19.29 |
| 12 | 1 | 65.39 | — | 44.46 | 20.93 |
| 16 | 1 | 70.47 | — | 48.71 | 21.77 |

The average graph span is 41.3951 ms. Adding unadjusted kernel durations gives 42.0425 ms, an overcount of 1.56%. Gaps between active kernel intervals average just 0.00384 ms. This observation concerns the interval from the first device operation to the last. Any host work before or after that interval requires a separate clock.

The routed projections account for 23.2311 ms per graph. The two dominant kernels are `ink2_nvfp4_w13_m8` at 13.3305 ms and `ink2_nvfp4_w2_m8` at 6.5646 ms. Rows can use different experts, increasing the union of required weights as more positions enter the pass. From width two to eight the mean span increases by 20.856 ms, of which 18.746 ms appears in expert projections. Width also correlates with the kinds of token sequences the width controller chooses. These group means describe the observed execution. They do not isolate a causal effect for each individual extra row.

Dense target projections take 6.1402 ms, attention 1.0433 ms and the target vocabulary operation 2.0417 ms on average. Drafting takes 4.9030 ms, including another 2.0445 ms over the vocabulary. A separate proposal head therefore offers a specific optimization opportunity. Losing some candidates can change acceptance, yet the target can retain its full vocabulary. That distinction motivated GB10-008.

## Constructing a comparable history for every policy

A normal speculative run records only the positions at which it starts a round. If a round advances four tokens, we have no record of what the draft model would have proposed one token later. A different policy can reach exactly that position. Replaying just the observed rounds would systematically omit those alternatives.

We generated a teacher-forced trace. Here teacher forcing means that the ordinary target prediction always becomes the next input. The trace records the proposal but never uses it to advance the target. Each new position therefore has a fresh anchor, a correctly aligned target history and the draft model’s actual candidate list. The method calls `step_m1_taps` so the draft model also receives the hidden-state features it would see after consuming the same inputs.

```text
anchor = prefill(prompt)
while there is another output position
    assert target_position == draft_position
    guesses, confidences, candidates = propose(anchor)
    record(anchor, guesses, confidences, candidates)
    anchor = target.step_m1_taps(anchor)
assert sequential_output == ordinary_speculative_output
```

There were six requests of 160 tokens and one of 128 tokens, covering the three published low-effort inputs, the binary-search CLI case and three additional questions. This yields $6\times159+127=1,081$ possible starting positions. Each record contains seven guesses and 16 candidate IDs per guess. The 7,567 guesses overlap in their histories. They measure opportunity within these sequences and cannot be treated as independent validation samples.

The difficulty of the CLI prompt differs markedly from that of either other coding request. All seven guesses formed a correct prefix at 93 of the 127 CLI positions. That happened at 23 of 159 positions in the published code prompt and 10 of 159 in the additional Go question. Positions at the end with too little remaining output cannot contribute a full seven-token match. The same counting rule applies to all three. The CLI result is useful for detecting regressions on repeated structure. It is insufficient for estimating the benefit on a new coding task.

### A minimum-time calculation with known future tokens

For every starting position $i$, let $a_i$ be one plus the number of consecutive guesses agreeing with the sequential output, truncated by the remaining length. A hypothetical scheduler with access to the answer can choose a width between one and $a_i$. Let $C(w)$ be the measured cost assigned to width $w$. The minimum remaining time in this model satisfies

$$
T(n)=0,\qquad
T(i)=\min_{1\leq w\leq a_i}\bigl(C(w)+T(i+w)\bigr).
$$

This calculation can choose to stop a correct prefix early if the subsequent proposal would be more valuable. The simplest alternative is to take the entire correct prefix at each position. That strategy gives 89.66 tokens/s on the public code trace. The minimum-time calculation gives 93.13. Both use future information unavailable during live decoding.

A second calculation asks what would happen if a selector always chose the correct token whenever it appeared among that position’s 16 candidates. It relaxes the constraint on $a_i$. In particular, it ignores the difficulty of selecting a consistent sequence across positions. It serves as a diagnostic for where correct IDs remain available in the draft model.

| Trace, estimated tokens/s | Calibrated | Raw confidence | Width eight | Best path with chosen guesses | Best path using candidate membership |
|---|---:|---:|---:|---:|---:|
| Published code | 71.97 | 73.77 | 60.17 | 93.13 | 129.60 |
| Published prose | 73.97 | 70.78 | 63.37 | 93.67 | 118.63 |
| Published math | 99.25 | 97.12 | 91.94 | 118.25 | 146.52 |
| Binary search | 136.55 | 135.18 | 132.50 | 148.45 | 152.85 |
| Additional code | 64.79 | 62.67 | 52.05 | 82.93 | 122.17 |
| Additional prose | 72.83 | 72.09 | 57.69 | 88.18 | 114.01 |
| Additional math | 99.49 | 99.81 | 94.24 | 124.95 | 147.00 |

These are simulated rates. The [calculator](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/04-replay.py) uses the independently measured 25.64076 ms width-one startup estimate and the width-two through width-eight averages above. It omits the initial proposal, host scheduling and streaming overhead. It cannot predict unmeasured changes to the kernels or the value of longer suffix extensions. Its main result is that, at these prices, even a scheduler with knowledge of future acceptance has limited ability to accelerate the difficult cases without changing the proposals.

## Testing simpler alternatives on the GPU

We first changed the draft body from FP8 to BF16 while keeping the target and shared unembedding fixed. On the published code prompt both configurations used 51 rounds. FP8 took 2.178 seconds inside verification and BF16 took 2.361. On prose BF16 saved one round and added about 170 ms overall. The binary-search case went the other way, saving one round and about 35 ms. All seven target histories matched across both draft variants. The additional precision did not produce a consistent end-to-end benefit.

The second comparison reused one development executable and changed only two existing configuration switches, one at a time. Each launch measured nine streams at 160 tokens. All 27 matched the original greedy response hashes. The following results are live client measurements.

| Policy | Median tokens/s | Code | Prose | Math | Total verification seconds |
|---|---:|---:|---:|---:|---:|
| Current adaptive | 73.37 | 73.37 | 70.89 | 102.08 | 17.860 |
| Use raw confidence | 73.78 | 73.78 | 65.99 | 105.73 | 18.172 |
| Disable longer extensions | 69.49 | 69.49 | 67.25 | 102.00 | 18.566 |

The raw confidence option has a slightly higher median, yet it costs more aggregate verification time and reduces the prose rate. Each launch calibrates its own costs. A single pair of process launches cannot resolve a small median difference. We kept the existing policy. A separate fixed-eight test in [GB10-009](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/06-boundary.txt) also preserved the output IDs and slowed the public code request from 73.87 to 58.92 tokens/s on the direct callback clock with the original preopened prompt.

## Reproduction and engineering implications

The [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/reference/02-experiment-log-and-numerical-results.md) gives all invocations and the narrow conditions of each measurement. The following steps are sufficient for offline review.

- Run `python3 02-nodes.py` in the ticket’s `scripts` directory. Its assertions verify that each partition sums to the recorded span. Compare the output with [the saved partition](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/02-costs.txt).
- Run `python3 06-figure.py` with Matplotlib to regenerate the figure from all recorded graphs. The dots and mean bars share the same source as the table.
- Inspect `03-trace.py` and verify that the input prefix advances by exactly one target token. Run `python3 04-replay.py` to recompute the [simulated alternatives](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/04-replay.txt). For the actual process results use [the stream audit](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/05-check.txt).

A reduction in a fixed per-round cost changes the benefit of adding a further position. The appropriate response is to measure round prices again after the kernel change and keep the independent equality tests. The study also identifies two distinct ways forward. Reducing proposal projection time benefits every round. Better candidate selection can reduce the number of rounds, with the largest potential in the code and prose traces.

## Later

- Measure longer contexts and multiple active sequences separately. Their attention and expert reuse patterns differ.
- Study candidate ranking on unseen histories before changing selection. The idealized candidate calculation uses the answer during the decision.
- Revisit longer widths with deliberately repeated text. One graph at either extended width cannot establish a reliable average.
