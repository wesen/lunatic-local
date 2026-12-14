---
Title: Separating prompt construction from inference cost on one GB10
Ticket: GB10-009
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/runner.rs
      Note: One-token and speculative histories
    - Path: repo://crates/serve/src/http.rs
      Note: Streaming channel boundary
    - Path: repo://crates/serve/src/lib.rs
      Note: Inkling effort renderer and extra stops
ExternalSources: []
Summary: Reconcile published and local Inkling requests, isolate the effect of template changes and compare model execution on the same Spark.
LastUpdated: 2026-12-13T20:58:39.794581682-05:00
WhatFor: ""
WhenToUse: ""
---

# Why the same Inkling prompts give different speculative decoding rates

> [!summary] Experiment on a single DGX Spark
> After matching all 3,870 input token IDs across forty questions, two runtimes returned different response digests on 39 of them. On one coding question, feeding the other runtime’s answer through the same local proposal model reduced the number of target passes from 55 to 34. The requested text, the generated text and the cost of each pass are independently relevant to a throughput comparison.

## The quantities a server benchmark measures

The original question was whether a difference in test data explained the relative speeds of two implementations of Inkling-2-Mini. A useful answer requires distinguishing at least three objects. The client submits messages. A chat template converts those messages into a sequence of token IDs. The language model then generates a second sequence that becomes input to subsequent steps. A fixed list of questions controls the first of these objects. Each of the remaining two requires a separate check.

Consider a greedy speculative decoder with a verification width of eight. Its draft network proposes the next seven tokens. The target network evaluates the known current token together with those seven guesses. If the first three agree with the target and the fourth differs, the decoder can return three confirmed tokens and one correction. Its next call begins four positions farther along the sequence. A different continuation of exactly the same length can therefore require a different number of target calls.

For a completion of length $N$, the first token is obtained from prompt processing. Let $p_i$ be the number of new positions advanced on subsequent call $i$ and $c_i$ its elapsed time. The generation rate after the first token is approximately

$$
R = \frac{\sum_i p_i}{\sum_i c_i}, \qquad \sum_i p_i = N-1.
$$

This expression includes the final partial call. A server adds detokenization, request scheduling and transfer costs. Streaming several tokens in a single event also changes the time at which the client observes them. A rate computed from first and last visible events is an operational measure of a client’s experience. It cannot identify a kernel’s execution time.

```mermaid
flowchart TD
    U[Client messages] --> T[Render the checkpoint template]
    T --> I[Compare complete input ID lists]
    I --> L[Local single token target]
    I --> S[Local speculative target]
    I --> V[vLLM on the same GB10]
    L --> A[Check local response equality]
    S --> A
    L --> F[Replay both histories using the local proposer]
    V --> F
    F --> P[Measure target passes at width eight]
```

## Establishing an independent control

The public [sxuff Spark recipe](https://github.com/sxuff/inkling-2-mini-spark/tree/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2) contains deployment files and previous results. The experiment used the ARM64 container identified by manifest `ecdf0ccc663d86332459f5a50a38c30861a5079bc3924aa08fdc657ef10dd648` with the six pinned source overlays. The target shard, template and tokenizer matched the checkpoint manifest. The target shard alone contained 19,526,019,168 bytes. The same Inco draft checkpoint supplied the proposals. The independent server used the recipe’s quantized draft body and head. The local implementation used its own weight preparation and CUDA path.

The published short test consists of coding, prose and mathematics prompts, each repeated three times at low reasoning effort with a 160-token cap. The clock spans the first to last nonempty stream event. Sorting all nine rates and taking the middle one gives a pooled median. The published raw rows give 83.3432 tokens/s. Replaying the workload locally on vLLM gave 81.4574. The nine local response digests matched the corresponding published rows. An older summary field reported six matches, so the check recomputed every comparison from the individual records.

The [forty-question test](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark/tree/2fe0eb57429013c0ccb1c6535339ae61a9e44d9a) uses five questions in each of eight categories and a 1,024-token limit. It reports the arithmetic mean of eight within-category medians. That gives counting as much weight as coding even if counting emits fewer tokens. The published values of 105.5 for TensorFold and 88.2 for vLLM belong to that protocol. We reproduced vLLM locally. TensorFold is an external reference only.

## The two tokens at the end of a prompt

In the native serving path, `crates/serve/src/lib.rs` handles the Inkling reasoning effort and stop delimiters. Its format for the short requests already opens the assistant channel. The checkpoint format leaves two additional IDs, 200001 and 200008, for the model to generate. Comparing decoded strings can hide the distinction because the visible user text is unchanged and the server can consume both markers internally.

The direct experiment alternated the two inputs for each of three questions under one-token, adaptive and fixed-width decoding. Three repeats per case produced 54 samples. All three local policies generated identical IDs at each given input. After aligning the two markers, the answers obtained with the two forms of the prompt shared 103 more IDs on coding, 49 on prose and only two on mathematics.

Prefill kernels process a group of positions at once. Decode kernels process different row counts and can accumulate partial sums in different orders. Floating-point arithmetic makes such differences a possible cause of a later change in the winning token. These experiments establish where sequences diverge. They do not isolate a particular instruction or show that one answer has higher quality.

A disposable streaming implementation removed the prefilled opening segment, handled the two generated channel markers and retained the end-of-sampling delimiter. Its input domain was single-turn text with the tested effort settings. It did not implement the general multi-turn API. The nonstreaming check still showed the raw frame. It stayed under the ticket scripts and was restored after each run. Replacing a shipping chat contract to improve a benchmark would also change user-facing semantics.

## Results with matched checkpoint prompts

The table separates the two aggregations. All local checkpoint-format rows used the temporary renderer. The local development profile used Rust optimization level one with optimized device kernels. Compilation overlapped part of the investigation. These numbers describe the measured configurations.

| Configuration | Short pooled median, tokens/s | Mean of eight medians, tokens/s | Longer test completion tokens |
|---|---:|---:|---:|
| Independent vLLM | 81.4574 | 84.4250 | 23,684 |
| Local single-token control | 48.4729 | 47.4250 | 24,184 |
| Local DFlash2 with full draft head | 89.1173 | 102.8750 | 24,184 |
| Local DFlash2 with reduced draft head | 94.5917 | 106.5125 | 24,184 |

The compact local run was 16.12% faster on the first measure and 26.16% faster on the second than the local vLLM run. The short coding case separately measured 69.52 against 81.46 tokens/s. It favored vLLM. The pooled figure conceals this reversal. Nor does the small difference from the external TensorFold average establish a lead. We have no repeated paired TensorFold measurements on this machine.

| Category | vLLM | Local full head | Local reduced head |
|---|---:|---:|---:|
| Coding | 95.2 | 101.1 | 108.2 |
| Mathematics | 82.3 | 104.9 | 108.3 |
| JSON | 92.7 | 109.1 | 110.9 |
| HTML | 83.2 | 95.7 | 96.4 |
| Prose | 70.4 | 85.5 | 88.1 |
| Narrative | 66.5 | 85.4 | 88.3 |
| Summary | 71.7 | 88.2 | 91.7 |
| Counting | 113.4 | 153.1 | 160.2 |

Within the local implementation, both speculative modes matched the plain control on all 49 measured requests, including response digest, usage and finish reason. The reduced head used 5,445 speculative rounds across the longer questions, compared with 5,386 for the full head. Verification time nevertheless fell from 252,667.0 to 245,645.3 ms. The smaller projection saved enough work to offset additional rounds. The separate release experiment is documented in [[PROJECT REPORT - GB10-008 - Reducing the Inkling draft vocabulary on DGX Spark|the draft vocabulary study]].

Across implementations only one of forty longer answers and zero of nine shorter ones matched by digest. A second untimed audit extracted the prompt IDs from both tokenizers with the controlled rendering. The 40 longer inputs agreed at every one of their 3,870 positions. This audit reconstructed the inputs separately from the timed stream. It also checked every previously reported prompt length. An assumption that equal token counts imply equal token sequences would have been insufficient.

## Measuring the effect of the generated sequence

A second experiment changed the continuation while holding the local proposer, its precision, the target forward pass and the initial prompt fixed. At every position the single-token target evaluated the observed prefix. One run advanced with the local greedy answer. The other advanced with the stored vLLM answer. This procedure is called teacher forcing. The hidden states in both runs came from the local computation.

```text
for each answer with 160 tokens:
    evaluate the local proposer at all 159 possible starts
    i = 0
    passes = 0
    while i < 159:
        hits = length of the matching prefix of up to seven guesses at i
        i = min(159, i + 1 + hits)
        passes += 1
```

The procedure generated 954 sets of proposals. Comparing a proposal with the external continuation answers a conditional question about the ability to predict that text. The local target agreed with the recorded next token at 433 of 480 positions along the forced histories. The forced answers would therefore be invalid as a claim about actual local greedy generation.

| Question | Passes for local answer | Passes for forced answer | vLLM draft rounds |
|---|---:|---:|---:|
| Coding | 55 | 34 | 37 |
| Prose | 41 | 52 | 50 |
| Mathematics | 38 | 39 | 39 |
| Total | 134 | 125 | 126 |

The coding answer saved 21 passes. Prose required eleven more and mathematics one more. The total difference was nine. A single global multiplier for the effect of the workload would have given the wrong direction for two questions.

A final accounting detail matters when reproducing this result. In `crates/cuda/src/runner.rs`, `step_m1_taps` can handle the final remaining token without incrementing the speculative-round counter. That target evaluation still takes time. The replay counts it, and the local assertions check passes against logged rounds plus these single-token tails. The vLLM counters can also include proposals beyond the output limit. The difference between 125 and 126 cannot be interpreted as a difference in algorithmic efficiency.

## A repeatable procedure for another model

1. Pin weight, template, tokenizer and runtime versions. Record the actual precision used after loading.
2. Preserve raw input IDs and compare them position by position. Keep stop IDs and channel processing with the measurements.
3. Test plain and accelerated decoding within each runtime before comparing timing. Save the output IDs or channel digests and distinguish early stops from truncation.
4. Report prompt processing, first visible event, generation, whole request and cache hits independently. Retain each category even when publishing an aggregate.
5. When continuations differ, replay both histories through a common implementation before attributing the difference to kernels.

### Later

- Evaluate multi-turn template compatibility as an API task if checkpoint framing becomes a product requirement.
- Inspect layer outputs at the first disagreement if exact cross-runtime numerical parity becomes a goal.
- Repeat the independent runtime tests on additional prompts before making a general ranking.

## Reproduction files

The [experiment record R01–R08](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/reference/02-experiment-log-and-numerical-results.md) lists the commands, commits, server options and timing limitations. Start with the [container launcher](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/03-vllm.sh), then inspect the [temporary renderer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/05-matched.py), [full comparison](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/06-all.txt), [input audit](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/10-check-ids.py) and [forced-history reduction](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts/08-progress.py). The corresponding production HTTP implementation is in `crates/serve/src/http.rs`. No renderer change from this experiment is included in the shipping path.
