---
Title: How ninfer computes single-user throughput and what transfers to lunatic-local
Ticket: GB10-022
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
      Note: Shared server lifecycle
    - Path: repo://ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/01-inputs.py
      Note: Public revision, workload and hashes
ExternalSources: []
Summary: Compare the GB10 Qwen4 stack with a documented high-throughput implementation on controlled inputs.
LastUpdated: 2026-12-13T22:58:08.12413426-05:00
WhatFor: ""
WhenToUse: ""
---

# Why Qwen4 wins a structured benchmark and trails a mixed workload on DGX Spark

> [!summary]
> On one DGX Spark, lunatic-local generated 323.90 decode intervals per second on an 8,192-token JSONL request and 109.54 across the 75-request public Qwen4 workload. NInfer published 250.34 and 143.46 on the corresponding complete waves. The distinction matters for optimization. Two math problems accounted for 71.7% of local elapsed time. The next speedup must reach those long generations.

![Single-user throughput and the measured contribution of each prompt category](../scripts/gb10-022-workloads.png)

## What does one decode token measure?

A language-model server first processes the input prompt. This operation, called prefill, computes the logits for the first generated token. Each subsequent decode step consumes one or more preceding tokens and produces additional output. Ordinary autoregressive inference usually emits one token per step. Speculative decoding can emit more because the target model checks a proposed continuation in parallel. The unit that allows us to compare the two is an output token that survives that check and is actually returned by the generation API.

Consider a response with 8,192 completion tokens. The first token came from prefill, so the response contains 8,191 decode intervals. Counting every proposed token would reward unsuccessful work. Counting only the visible answer would exclude the model's reasoning tokens from the numerator while charging their computation to elapsed time. This study uses the server's reported completion-token count. Reasoning contributes to output work, and the visible answer gets a separate check.

For $N$ nonempty responses with completion counts $c_i$, let $T$ be the time from the first measured submission through receipt of the final response. The full workload rate is

$$
R = \frac{\sum_{i=1}^{N}(c_i-1)}{T}.
$$

At concurrency one, requests run sequentially. The denominator includes prompt processing, decode, HTTP handling and small client gaps. A long reasoning trace therefore contributes more to the rate than a short translation. An arithmetic mean of per-request speeds answers a different question. An engine's decode-only counter measures yet another interval, starting after prefill.

```mermaid
flowchart TD
    A[Warm up once] --> B[Start client timer]
    B --> C[Process prompt and sample first token]
    C --> D[Draft and verify a block]
    D --> E[Commit accepted prefix and target token]
    E -->|Continue| D
    E -->|Stop or limit| F[Read complete HTTP response]
    F -->|Next request| C
    F -->|Last response| G[Divide decode intervals by total elapsed time]
```

The [NInfer performance report](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L110-L119) gives a useful example. Its single-Spark structured test reports **251.3 tokens/s** over complete steady-state intervals. The entire wave lasted 32.72 seconds. Dividing 8,191 by 32.72 gives **250.336 tokens/s**. I use the latter number because it includes the complete request. Both values come from the same published run.

## Reconstructing the workload

The public comparison uses Qwen4-35B-A3B, a mixture-of-experts model, with a DFlash2 drafter. The [published configuration](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L24-L62) runs on a single GB10 with driver 615.71.09, CUDA 13.4 and device-resident per-layer embeddings. Its optimized Q4 proposal head produces candidates for the verifier. Our development Spark runs driver 580.178.04 and CUDA 13.0. The local binary uses the RadixArk native NVFP4 checkpoint, its separate drafter and a reduced FP8 vocabulary projection. These are distinct implementations of the same model family.

The [fixture extractor](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/01-inputs.py) reads the message files and Python constants from [source revision c64a4600f](https://github.com/Neroued/ninfer/tree/c64a4600f9603ab41c2455845907d754b33c495b). The structured fixture's recorded manifest checksum differed from the actual file in that commit. The extractor pins the file bytes and records both hashes. This matters because the prompt itself controls how easy it is to predict the continuation. The separate public C++ copy-edit experiment depends on a prompt file absent from the pinned source. It is outside this comparison.

The mixed workload has three AIME 2026 problems with reasoning enabled and a 65,536-token cap. Twelve other prompts cover code, stories, translation and structured output. They disable reasoning and cap each response at 4,096 tokens. The client submits all fifteen prompts with five fixed seeds each, in the source's shuffled order. The structured saturation experiment separately increases the JSONL budget to 8,192. Reusing a question does not make these two budgets interchangeable.

```text
fixtures = read_pinned_messages()
schedule = public_order(fixtures, five_seeds, shuffle_seed=20260811)
send_and_check_warmup()
start = monotonic_clock()
for task, seed in schedule:
    response = send_chat(task, seed, stream=false)
    verify_identity_and_zero_cached_tokens(response)
    decode_intervals += response.usage.completion_tokens - 1
rate = decode_intervals / (monotonic_clock() - start)
```

Each request uses temperature 0.6, top-k 20, top-p 0.95, min-p zero, presence penalty 1 and frequency penalty zero. The initial greedy screen helped debug the fixture loader. Its 12 requests at 74.48 intervals/s have different sampling and no long math cases. They cannot serve as the baseline for a claim about the 75-request experiment.

## Why the structured result changed

The runner in `crates/cuda/src/qwen4_runner.rs` obtains an initial candidate block, decides how many positions to verify, and calls `run_df2_round`. The selector in `crates/cuda/cu/qwen4_dflash2.cu` estimates likely next tokens. A proposal has no authority to commit output by itself. Target samples use the seed at the corresponding generated position. On the first disagreement the runner emits the target's correction and discards the remaining speculative positions. This preserves the ordinary target draw when both paths produce identical target scores. Numerical parity needs its own tests, particularly where attention switches to sparse selection.

Two optimizations changed different factors in this process.

| Release condition | Structured full-wave rate | Intervention |
|---|---:|---|
| Initial sampled target | 182.65 | Correct sampling and presence penalty |
| Paired attention control | 225.94 | Faster attention and row sampling |
| Periodic proposal | 323.90 | Longer verified runs on recurring fields |

The first comparison spans several changes. The final two rows form a controlled comparison. Four fresh servers ran in control, candidate, candidate, control order. The two candidate observations were 323.857 and 323.951. The [server checks](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/06-summary.txt) matched the response hashes across all four runs. A direct trace reduced the number of verification rounds from 939 to 637 for the same token sequence. This is an example of reducing the number of model evaluations, described in [[PROJECT REPORT - GB10-030 - Predicting repeated records during Qwen4 decoding on a single DGX Spark|the repeated-record study]]. [[PROJECT REPORT - GB10-029 - Parallel causal attention for the Qwen4 DFlash2 draft on DGX Spark|The earlier attention study]] instead reduced elapsed time within a step.

There is an important quality limitation. The result contains 130 complete parseable objects and part of a 131st line. A sequence discontinuity remains. Output identity demonstrates that the proposal preserved this behavior. It provides no evidence that every requested field was correct.

## What consumed the two hours?

All 75 requests completed on one server with a 131,072-token context. The [recorded responses](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/10-corpus.txt) account for 15,715 prompt tokens, exactly the published aggregate. Our run returned 776,377 completion tokens. Dividing the 776,302 decode intervals by 7,086.893719277 seconds gives **109.5405 intervals/s**. The [published single-Spark mixed workload](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L253-L264) recorded 723,902 intervals over 5,046.15 seconds, or **143.4563 intervals/s**.

The following table pools all local requests in each group. The stop column counts responses that ended naturally. The remaining requests consumed their full generation budgets. Time includes every request in either case.

| Task | Stops / attempts | Mean completion tokens | Client seconds | Intervals/s | Time share |
|---|---:|---:|---:|---:|---:|
| AIME #1 | 5 / 5 | 1,007.0 | 26.64 | 188.78 | 0.38% |
| AIME #15 | 0 / 5 | 65,536.0 | 3,034.72 | 107.98 | 42.82% |
| AIME #30 | 4 / 5 | 49,156.6 | 2,046.71 | 120.08 | 28.88% |
| Code | 0 / 15 | 4,096.0 | 473.90 | 129.62 | 6.69% |
| Story | 3 / 15 | 3,971.5 | 979.22 | 60.82 | 13.82% |
| Translation | 15 / 15 | 1,028.5 | 158.86 | 97.02 | 2.24% |
| Structured | 0 / 15 | 4,096.0 | 366.81 | 167.46 | 5.18% |

The structured category itself has substantial variation. JSONL ran at 306.39 intervals/s across the five shorter requests. CSV ran at 129.39 and SQL at 144.45. A high rate on a particular sequence of recurring fields therefore establishes very little about generating a different structured format. The slowest story, a dialogue in Chinese, ran at 55.91 intervals/s. Even at a fixed token budget, a draft with less predictable text requires more target work.

The math entries also provide a limited quality check. The [reducer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/07-reduce.py) extracts the last numeric box in the final answer. All five answers to #1 contained 277, and four answers to #30 contained 393. These nine matched the expected values. The other #30 response and all five #15 responses reached the cap without a numeric answer. Both implementations exhausted the budget for every #15 trial. A useful operational description of this workload therefore includes **9 of 15 answered correctly**, the six missing answers and the fact that there are only three distinct problems. An application that requires a final number would receive no useful answer from nearly 43% of the elapsed run on #15 alone.

## Would their mix of responses explain the gap?

The two systems produced different sequences. For example, #30 took 49,156.6 completion tokens on average locally and [39,223.6 in the reference](https://github.com/Neroued/ninfer/blob/218171ca023945861d64f5e4373499ab6d96a06e/docs/performance/qwen4-35b-a3b.md#L219-L229). To estimate the effect, hold each local group's measured rate $r_g$ constant and substitute the reference group's approximate decode count $D'_g$. Time adds across groups in this single-request test.

$$
\hat T = \sum_g D'_g / r_g,\qquad
\hat R = \frac{\sum_g D'_g}{\hat T}.
$$

Rounded reference lengths give 723,901.5 intervals and 6,640.95 predicted seconds, or **109.01 intervals/s**. The change is less than one interval per second. This calculation weakens the explanation based on the relative amount of code, math and prose. It leaves open how candidate quality, context length, numerical differences, sampling and kernel cost vary within a group. The reference's per-category engine rates also use a different timer from our client measurements.

## How much faster must the verifier become?

At the observed output length, matching 143.4563 intervals/s requires removing **1,675.48 seconds** from the run. This is a 23.64% reduction in elapsed time and a 30.96% increase in throughput. The entire structured category occupies 366.81 seconds. Even eliminating its runtime would leave more than 1,300 seconds to recover.

The two long math cases took 5,081.43 seconds for 573,453 intervals. If everything else stayed fixed, these two would need to improve from 112.85 to **168.37 intervals/s**. This calculation suggests measuring two independent quantities at increasing context lengths.

- **Time per verification round.** Measure attention scoring and selection, draft attention and projections. Separate growing memory traffic from fixed launch and graph costs.
- **Committed intervals per round.** Record how many proposals were attempted, accepted and delivered to the caller. A block that hits the stop token can deliver fewer positions than the verifier accepted.

NInfer reports 199,278 steps at 25.28 ms per step over the mixed run. That is about 3.63 decode intervals per step. For our measured workload, counters on the actual execution path are necessary before assigning the residual gap to either component. A synthetic speedup on one kernel would give an upper bound only after weighting its contribution to total time.

## Reproducing the comparison

Read [the experimental record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/reference/02-experiment-log-and-numerical-results.md) for the pinned inputs, binary fingerprints, server invocations and timer definitions. Recreate the source fixtures before using the [client](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/03-run.py). In the ticket's scripts directory the following commands recompute the [per-fixture results](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/10-summary.txt) and [time budget](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/11-budget.txt) from the saved run.

```sh
python3 07-reduce.py 10-corpus.txt
python3 11-budget.py
```

## Later

- Repeat the reference implementation on this Spark to separate the software and model choices from the host configuration.
- Test sparse attention at long positions with exact selected indices and fixed input tokens, then measure the complete request.
- Compare speculative policies on held-out seeds and report answer completion alongside rate. A faster loop that exhausts the same budget still leaves the user without an answer.
