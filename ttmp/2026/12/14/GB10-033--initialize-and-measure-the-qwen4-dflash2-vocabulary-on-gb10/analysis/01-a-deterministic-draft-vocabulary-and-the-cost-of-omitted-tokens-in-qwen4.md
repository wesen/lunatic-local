---
Title: A deterministic draft vocabulary and the cost of omitted tokens in Qwen4
Ticket: GB10-033
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_mtp.cu
      Note: Shared row gather
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Small prior and rolling token set
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Prefill and speculative output
ExternalSources: []
Summary: Separate the draft vocabulary initialization defect from its effect on speculative acceptance and optimize the useful rows under the same target.
LastUpdated: 2026-12-14T11:34:41.992853504-05:00
WhatFor: ""
WhenToUse: ""
---

# How the draft vocabulary changes Qwen4 decoding speed on DGX Spark

> [!summary]
> On one DGX Spark, a Qwen4 DFlash 2 proposal head with 61,440 populated token rows and feedback from generated output delivered **111.33 decode intervals per wall second** across 15 short tasks. The repaired 40,960-row control delivered **98.93**. All four trials produced the same 14,931 tokens. A separate comparison against ordinary sampling checked all 15 shorter trajectories. The speedup comes from completing more of the answer per verification round.

## The work performed for one token

A language model converts a hidden state into scores over its vocabulary. For a hidden vector $h$, output matrix $W$, and token ID $i$, the logit before sampling corrections is $w_i^\top h$. A model with a large vocabulary has to read many rows for each projection. Speculative decoding introduces another decision. Which rows should a smaller draft model project when it predicts tokens for the target model to verify?

This experiment concerns the native Qwen4-35B-A3B NVFP4 path, a DFlash 2 draft model and one active sequence on SM121a. Each block of eight positions includes an anchor and up to seven new predictions. The target can verify several predictions together. If the first proposal fails, most of the work spent predicting later positions produces no output in this round. If a token has no row in the proposal head, a prediction from that head cannot select it. The target still has access to its own full output projection.

The metric of interest is delivered decode intervals divided by time. Let $n_i$ be the number of generated tokens for request $i$, $R$ the total number of verification rounds, and $T_v$ the elapsed time in the decoding loop. Prefill selects the first token of each request. For the measured requests with at least one token, the following identity separates progress from cost.

$$
D = \sum_i(n_i - 1), \qquad
\frac{D}{T_v} = \frac{D/R}{T_v/R}.
$$

A high fraction of accepted proposals is useful when it improves this ratio. It can also increase the denominator. This is measurable by changing just the rows offered to the draft model and keeping the target, prompt schedule and sampling parameters fixed.

## A correctness problem in the initial projection

The original allocation reserved 36,864 rows for a fixed prior and 4,096 for a rotating set. Only the fixed rows received an initial copy of the output weights and scales. The IDs in the unused part had a zero placeholder. Device memory for the codes and scales came from a CUDA allocation without a fill. The projection used all 40,960 rows.

For a first prompt containing 150 tokens, even if every one inserted a distinct new row, at least 3,946 rows would have lacked initialized weights. Repeated tokens and tokens already in the fixed set increase this lower bound. ID zero is itself a valid token. A mask based solely on that ID cannot distinguish an unused row.

There is no evidence that a particular defective row won the selector in these runs. The first process also had anomalously high latencies on two math cases. Comparing every optimized policy with this initial process would combine startup variation and the initialization defect with the effects of the optimization. We therefore fixed initialization first and retained this smaller, fully populated head as the control.

The [prior builder](https://github.com/wesen/lunatic-local/blob/f208b4c7c213278c2b93d44ab7a14eed83ced3b0/crates/cuda/src/qwen4_dflash2.rs#L124-L182) keeps the existing ranking. It pins the low IDs and a reserved range. For other tokens it estimates the joint magnitude of the predictor and successor vectors by sampling every fourth coordinate. It applies the existing frequency and printable-token bonuses. These coefficients are inherited heuristics. This experiment changes the number of rows selected and the replacement policy. It provides no estimate of optimal ranking coefficients.

```text
pinned = low_ids ∪ reserved_ids
candidates = rank tokens outside pinned using the existing score
fixed = pinned ∪ highest scoring (static_size − count(pinned)) candidates
ring = next 4096 candidates ordered by increasing score
for row, token in enumerate(sorted(fixed) followed by ring):
    copy token, FP8 codes and FP32 scale for this row
    record the row address for each rotating token
```

Two order-statistic selections partition the candidates. The code sorts only the portions for which order matters. The lowest-scoring rotating row is the first one evicted. A zero fill would have avoided reads of uninitialized bytes, but it would have left repeated identities and invalid score competitors. Reducing the projection width until every row is valid would require a second way to select the graph's projection shape. Prepopulating the reserved rows preserves the fixed shape and gives each row a valid interpretation from the first proposal.

## How feedback reaches a captured graph

The GPU uses a compact row number. Sampling needs the original vocabulary ID. A change to one without the corresponding change to the other would select the wrong token. The host keeps a membership set for fixed IDs, a map from rotating IDs to rows, an array ordered by replacement position, and a cursor. The existing `note_tokens_async` routine ignores tokens already present. For an insertion it removes the evicted mapping, records the new mapping and queues a gather from the target head on the inference stream. The destination is `total_len - ring_len + cursor`. Deriving that offset from the allocation matters once the permanent portion grows.

```mermaid
flowchart TD
    P["Prompt and first target token"] --> H["Update rotating vocabulary"]
    H --> D["Propose a block"]
    D --> V["Verify proposals with the target"]
    V --> N["Graph computes the next proposal"]
    N --> S["Deliver verified tokens to the caller"]
    S --> C{"Continue generation?"}
    C -->|Yes| R["Gather newly delivered IDs on the same stream"]
    R --> W["Verify the already computed proposal"]
    W --> N
    C -->|No| E["Finish this request"]
```

The next proposal has already been calculated when the CPU sees the accepted prefix. An update at this point can affect the following proposal. Counting every repeated output token as an immediate opportunity for acceptance overstates the effect. The loop exits before the update if the sink stops in the current block. The request reset clears attention state while the rotating vocabulary can persist. The warmup and the order of requests are therefore part of the experiment.

The [single-sequence condition](https://github.com/wesen/lunatic-local/blob/f208b4c7c213278c2b93d44ab7a14eed83ced3b0/crates/cuda/src/qwen4_runner.rs#L2531-L2564) requires SM121a, one slot and no tensor-parallel endpoint for output feedback. The larger Qwen prior requires the corresponding single-slot GPU and enough distinct IDs for both selections. The fixed Inkling prior has no rotating entries. [[PROJECT REPORT - GB10-008 - Reducing the Inkling draft vocabulary on DGX Spark|The Inkling vocabulary study]] provides the earlier 61,440-row candidate size. Choosing one previously practical size and measuring it against the original and full projections limited the search. There may be better intermediate sizes.

For the measured hidden width of 2,048 and seven proposal positions, the extra 20,480 rows require 2,048 bytes of FP8 codes, four bytes for a scale, four bytes for the vocabulary ID and 28 bytes of logit storage each. This accounts for **42,680,320 bytes, or 40.703125 MiB**, in those device arrays. Host maps and unrelated allocations are outside that calculation.

## Measure coverage, then measure performance

We started with the 15 public prompts described in [[PROJECT REPORT - GB10-022 - Why Qwen4 wins a structured benchmark and trails a mixed workload on DGX Spark|the mixed workload study]]. The development pass generated up to 512 tokens per task. The sampler used temperature 0.6, top-k 20, top-p 0.95, min-p zero and presence penalty 1.0. A first warmup request of eight tokens initialized the model. It contributes no reported tokens or time. The verifier compared target prompt IDs, output IDs and stop tokens. The device inspection compared each populated ID, weight row and scale with the corresponding target row.

The smaller prompt-only configuration missed 1,402 of 7,665 ordinary target positions after the initial tokens. The larger one missed 1,151, of which 252 had already occurred in the output of the current request. Those 252 positions motivate the feedback experiment. They cannot determine how proposed prefixes, evictions or the one-round delay will interact.

| Draft policy | Rounds | Accepted proposals | Mean round time in ms | Verification time in s |
|---|---:|---:|---:|---:|
| 40,960 with prompt updates | 2,861 | 36.56% | 26.87 | 76.89 |
| 40,960 with feedback | 2,669 | 38.69% | 27.92 | 74.52 |
| 61,440 with prompt updates | 2,739 | 37.55% | 27.21 | 74.54 |
| 61,440 with feedback | 2,589 | 39.35% | 27.02 | 69.96 |
| Full projection | 2,435 | 41.22% | 30.39 | 74.01 |

All seven speculative executions, including the repeated control and the initial build, matched the ordinary target on all 15 cases. The full projection saved another 154 rounds relative to the best smaller policy. It took about 3.37 ms longer per round, adding four seconds to the loop. The speed optimum in these measurements lies at a smaller projection.

![Measured verification times and matched release throughput](../scripts/gb10-033-vocabulary.png)

## A second seed and longer requests

The release comparison used the next seed in the public schedule and a maximum of 1,024 tokens per task. Each process started fresh, performed the same warmup and consumed all 15 prompts in order. We ran the control, the candidate twice, then the control again. Comparing the first pair and then the reverse-order pair gave wall-rate changes of **+15.33% and +9.67%**. Pooling the actual times and interval counts gives **+12.53%**. These two observations are a check on the order effect. They are insufficient for a precise confidence interval.

The control took 5,406 rounds for 14,916 measured intervals. The new policy took 4,778. Mean loop time per round rose from 27.4273 to 27.6145 ms. Intervals per round rose from 2.7592 to 3.1218. The gain in progress per round explains how the slightly more expensive operation produced a faster completion. Each of the five groups improved at this length, with translation rising from 92.19 to 112.72 intervals per wall second. These prompts also appeared in the development run, so the second seed tests sampled trajectories on familiar inputs.

The second release test used AIME problems 15 and 30 at 16,384 generated tokens each. Both requests reached the cap on every run. The two orderings gave wall-rate gains of 11.72% and 6.51%. The table reports intervals divided by the time summed across both trials per policy.

| Input | 40,960 with prompt updates | 61,440 with feedback | Change |
|---|---:|---:|---:|
| AIME 15 | 106.82 | 114.60 | +7.28% |
| AIME 30 | 115.86 | 128.85 | +11.21% |
| Pooled | 111.16 | 121.31 | +9.13% |

Verification cost rose from 28.52 to 29.16 ms per round. The number of rounds per pair of requests fell from 10,327 to 9,254. Each policy produced exactly the same 32,768 output tokens as the other. Both policies share the target verification code, so long-run agreement isolates the effect of changing the draft vocabulary. The shorter ordinary run is the independent control for the target trajectory. The longer runs also do not imply correctness of the final math answers, since the completions stop at the token limit.

## Reproducing the decision

1. Read the [development record through V08](https://github.com/wesen/lunatic-local/blob/e9fdbafc7916c0c6579daa6a5406cfaf42360bbe/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/reference/02-experiment-log-and-numerical-results.md) and the [full experiment notebook](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/reference/02-experiment-log-and-numerical-results.md). Start with the initialized control in [the loader](https://github.com/wesen/lunatic-local/blob/f208b4c7c213278c2b93d44ab7a14eed83ced3b0/crates/cuda/src/qwen4_dflash2.rs). The host test `qwen_prior_populates_every_projection_row` exercises the minimum eligible vocabulary and tied scores. It requires distinct IDs even when a tie permits several valid orders.
2. Run [the policy comparison](https://github.com/wesen/lunatic-local/blob/e9fdbafc7916c0c6579daa6a5406cfaf42360bbe/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts/01-matrix.sh) and [the coverage analysis](https://github.com/wesen/lunatic-local/blob/e9fdbafc7916c0c6579daa6a5406cfaf42360bbe/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts/02-analyze.py). The device inspector skips the original uninitialized rows. For repaired policies it checks every FP8 row and every scale before timing.
3. Use [the paired build](https://github.com/wesen/lunatic-local/blob/e9fdbafc7916c0c6579daa6a5406cfaf42360bbe/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts/03-release.sh) and [the two release tests](https://github.com/wesen/lunatic-local/blob/e9fdbafc7916c0c6579daa6a5406cfaf42360bbe/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts/04-heldout.sh). The second client checks an identical prompt schedule across independent processes. Use [the combined measurements](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts/04-summary.txt) to verify each timing denominator.
4. Review [the update after sink consumption](https://github.com/wesen/lunatic-local/blob/f208b4c7c213278c2b93d44ab7a14eed83ced3b0/crates/cuda/src/qwen4_runner.rs#L2668-L2682). If changing the graph schedule, verify which proposal actually observes each update. Recheck accepted IDs and the complete response.

## Later

- Evaluate different vocabulary sizes on independent languages. Translation had the largest short improvement, but the three public translation prompts are too few to choose a language-specific policy.
- Measure multiple active requests separately. They can share the proposal head, so a replacement policy that is useful for one sequence can evict useful tokens for another.
- Compare the integrated system on the full public schedule. Short and long prefixes share prompts with that benchmark and their speedups cannot simply be multiplied with those of other kernels.
