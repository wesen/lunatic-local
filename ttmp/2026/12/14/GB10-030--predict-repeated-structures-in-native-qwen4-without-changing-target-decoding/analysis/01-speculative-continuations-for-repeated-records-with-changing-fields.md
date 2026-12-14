---
Title: Speculative continuations for repeated records with changing fields
Ticket: GB10-030
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Periodic proposal and pinned rows
    - Path: repo://ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/02-replay.py
      Note: Information available at each recorded anchor
    - Path: repo://ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/05-compare.py
      Note: Paired token and time comparison
ExternalSources: []
Summary: Measure whether the native Qwen4 suffix table can exploit repeated spans with predictable differences while preserving independent verification of every token.
LastUpdated: 2026-12-14T00:44:14.451974821-05:00
WhatFor: ""
WhenToUse: ""
---

# Predicting repeated records during Qwen4 decoding on a single DGX Spark

> [!summary]
> On the public JSONL saturation request, our native Qwen4 server returned the same 8,192 output IDs in 637 verification rounds instead of 939 in the direct test. The release HTTP comparison increased from 225.94 to 323.90 decode tokens per second. The improvement came from proposing more tokens that the target would accept. The pooled rate on six other prompts changed by just 0.28%. The distinction is important for interpreting the benchmark.

![Paired measurements on seven prompts with the single-request public rate for comparison](../scripts/gb10-030-periodic.png)

## The decision after kernel tuning

An autoregressive model normally evaluates one output distribution for each token. DFlash2 supplies a block of candidate tokens and the target evaluates several distributions together. The target may reject the second candidate after accepting the first. Every distribution conditioned on the rejected candidate then becomes unusable. Those discarded rows have already consumed memory bandwidth and compute time.

The [[PROJECT REPORT - GB10-028 - Measuring the cost of verified Qwen4 tokens on DGX Spark|verification cost study]] measured the effect on a native Qwen4-35B-A3B model. At a full window, a sixteen-row round read an estimated 4.14 GB of routed weights and scales across the model. The [[PROJECT REPORT - GB10-029 - Parallel causal attention for the Qwen4 DFlash2 draft on DGX Spark|parallel draft attention kernel]] had already reduced one major cost. A remaining question was whether the same target evaluation could produce more committed positions.

For the public JSONL workload, the earlier implementation delivered about 8.72 tokens every 40.22 milliseconds in a direct run. The [published NInfer whole-wave result](https://github.com/Neroued/ninfer/blob/master/docs/performance/qwen4-35b-a3b.md) implies a rate of 250.34 decode tokens per second. At the measured round cost that would require about 10.07 delivered positions per round, plus enough margin for prompt processing and service time. A strategy that proposes better continuations could achieve this without changing the target kernels.

The implementation in `d57cf0b` operates during native single-request DFlash2 verification on `Sm::Sm121a`. It uses the request's own committed token history. It runs only when the existing controller permits wide verification. The controller still selects shorter rounds for low acceptance. The engine still supports the ordinary exact suffix extension when the periodic rule has no match.

## Which information is available at prediction time?

Write the known history as $h_0,\ldots,h_{n-1}$. The last element is the anchor, an already emitted token that will be evaluated as the first input of the next block. The learned draft supplies seven more IDs. The target can verify up to sixteen rows, so the runner can add eight further guesses.

In repetitive output, punctuation, keys and fragments of values recur at roughly fixed offsets. A changing number can cause a recent exact substring lookup to fail. The hypothesis is that an approximate period in the recent history identifies useful correspondences across those changes. Finding a period requires only equality checks on IDs. The implementation has no JSON parser, field names, record lengths or prompt identifiers.

For candidate period $p$ compare the most recent 32 IDs with the block ending $p$ positions earlier. Define

$$
S(p) = \sum_{j=1}^{32}\mathbf{1}\{h_{n-j}=h_{n-j-p}\}.
$$

The procedure selects the shortest period with $S(p)\ge24$ among the integers from 16 to $\min(2048,\lfloor n/3\rfloor)$. The lower limit ensures that the next fifteen guesses can refer entirely to known positions. The history must contain three complete periods for the tests below. The search limit follows the existing recent-history window in `crates/model/src/suffix.rs`. The measured choice of 24 matches is explained below. These are parameters of the proposer. They do not restrict which histories the target may generate.

Let $j=n+i-1$ be the absolute position for guess $i$, where $1\le i<16$. The three aligned observations are $a=h_{j-p}$, $b=h_{j-2p}$ and $c=h_{j-3p}$. The code uses two different rules because the first seven positions already have learned predictions.

```text
block[0] = last committed token
block[1..7] = DFlash2 proposals
if a period was found:
    for i in 1 through 15:
        a, b, c = three earlier values at the aligned offsets
        if i <= 7:
            if a == b == c:
                block[i] = a
        else if a == c:
            block[i] = b
        else if a - b == b - c and 2*a - b is a valid ID:
            block[i] = 2*a - b
        else:
            block[i] = a
else:
    try the existing exact suffix extension
```

A constant field can replace a learned prediction. A changing field in the first seven positions retains the learned estimate. In the extension, an alternating field can use the second most recent value. A field following a constant numerical step can use its extrapolation in token-ID space. Token IDs generally have no arithmetic meaning. Some digit sequences occupy consecutive vocabulary entries, so this can make useful guesses. A signed wide intermediate and an explicit vocabulary bound keep the result legal. Even a legal guess can be wrong.

## Why the target can still be exact

A causal target distribution at the first disagreement depends only on the preceding accepted IDs. The rest of a proposed block has no authority to commit itself. If the target and proposal differ at row $i$, the target emits its own selection and the verifier discards the remaining guesses. For sampled generation the seed advances by the number actually emitted. A rejected suffix must not consume future draws.

```mermaid
flowchart TD
    H[Committed prompt and output IDs] --> S[Compare recent spans at earlier offsets]
    H --> D[Learned DFlash2 block]
    S --> A{Qualifying period?}
    A -->|Yes| P[Use stable fields and predict the tail]
    A -->|No| E[Use ordinary suffix extension]
    D --> P
    D --> E
    P --> W[Apply the attention boundary]
    E --> W
    W --> B[Write the same IDs to verifier and embedding inputs]
    B --> V[Target selects tokens in causal order]
    V --> C[Commit accepted prefix and target decision]
    C --> H
```

There is an implementation detail beyond the mathematical argument. `Qwen4Cuda::generate_stream` reads the initial eight rows from the pinned `verify_toks_host` buffer. It also prepares the per-layer embedding input from a local copy. Previously the extension modified only positions eight and above. A stable field can now change one of the first seven guesses. Both views must therefore receive the same selected prefix, including when `verify_span` shortens the call to eight or fewer rows at an attention boundary. [[PROJECT REPORT - GB10-027 - Why Qwen4 verification must stop at the attention boundary|The attention-boundary investigation]] explains how a wrong choice here can remain invisible in token output for thousands of positions.

The production implementation extends the existing `SuffixHashTable` in `crates/cuda/src/qwen4_runner.rs`. It reuses the request history and reset logic. The two unit tests check the anchor, learned variable fields, constant steps in both directions, alternation, vocabulary limits, clearing and the absence of a match. Independent end-to-end checks are still needed because equality of the abstract algorithm alone cannot establish equality of the GPU states.

## Select the rule using a fixed trace

We recorded the original proposals and accepted lengths on the first 2,304 output IDs of the JSONL response. We also generated the ordinary target sequence independently. At each usable anchor the replay procedure passes only the prompt and output up to that anchor to the proposal function. The remaining ordinary target IDs are available only to the scorer.

For a block starting with the correct anchor, the common-prefix length against the ordinary continuation counts one anchor plus the matching guesses. This equals the number of tokens the target can deliver before the next verification, subject to the end cap. The replay retained 267 anchors, whose original scores summed to 2,288.

| Replacement policy at 24 matches of 32 | Net positions across fixed anchors |
|---|---:|
| Copy the entire previous record | −527 |
| Copy just the extension | −25 |
| Predict the extension with cycles and constant steps | +347 |
| Also replace learned positions with three matching values | +971 |
| Also allow alternating fields to replace learned positions | +862 |
| Use cycle and step predictions throughout the block | +403 |

The chosen rule improved 145 eligible anchors and worsened eight. At 10 matches of 16 it obtained the same aggregate gain. At 26 matches of 32 it gained 951. The selected setting requires more matching evidence than the shorter condition while retaining its measured benefit. A further fallback to the old extension for individual fields increased the score by two positions. We left out the additional search.

A fixed-position replay reuses anchors that a better predictor might never visit. The summed gain is a ranking criterion for that trace. It cannot be added to the original number of delivered IDs. The live test below permits the anchors to move.

## Measure the complete sequence

The original and revised direct runs used the same native target, prompt and seed. The reference produced 8,192 IDs. Both speculative sequences matched every one. The first ID came from prefill, leaving 8,191 timed decode positions.

| Direct measurement | Earlier version | Predictor |
|---|---:|---:|
| Verification rounds | 939 | 637 |
| Accepted proposals | 7,259 | 7,562 |
| Attempted proposals | 12,929 | 9,424 |
| Delivered IDs per round | 8.723 | 12.859 |
| Mean ms per round | 40.218 | 39.957 |
| Decode tokens/s | 216.898 | 321.814 |

The GPU can produce more positions than the caller requires in the last round. We use delivered length for throughput. The direct times were collected at different times of day. Their nearly equal cost per round supports the interpretation that acceptance supplied the gain. The release experiment controls timing more closely.

We started four independent servers in A, B, B, A order, using the release profile, one slot and a 16,384-token context. Each server received a warm-up and the same 150-token public request with reasoning disabled. Temperature was 0.6, top-k 20, top-p 0.95, minimum probability zero, presence coefficient one and frequency coefficient zero. The seed was 7632647173703958409. We timed the entire nonstreaming request wave. Model loading and warm-up were outside the interval.

| Trial | Wave seconds | Decode tokens/s |
|---|---:|---:|
| A1 | 36.298823 | 225.655 |
| B1 | 25.292015 | 323.857 |
| B2 | 25.284707 | 323.951 |
| A2 | 36.206977 | 226.227 |

The response digest was identical across trials. The medians differ by **43.36%**. The revised median of 323.90 exceeds the [published single-Spark wave](https://github.com/Neroued/ninfer/blob/master/docs/performance/qwen4-35b-a3b.md) by **29.39%** using 8,191 divided by 32.72 seconds for the external figure. NInfer separately reports 251.3 tokens/s on steady intervals. It uses a packed target, a different draft head, driver 615.71.09 and CUDA 13.4. The local stack uses native weights, driver 580.178.04 and CUDA 13.0. The paired A and B trials isolate the local implementation change much more closely than the cross-project comparison.

## Evaluate transfer and output quality

The shorter direct ABBA matrix uses separate SQL, CSV, table conversion, timed event, code and prose prompts. None contributed to the calibration scores. The event sequence improved by 4.01%. The other five changed by between −0.83% and +0.33%. Across these six prompts the pooled pair differences were +0.61% and −0.05%, with a median-rate change of +0.28%. The calibrated JSONL prompt gained 38.87% in this shorter test. A claim of a general 43% improvement would be unsupported.

The public request asks for 160 objects. The cap interrupts the 131st line. In all four responses the first 130 objects had valid keys, sequential IDs, alternating model labels and the requested tags. They contained 22 warnings instead of the 26 expected under a four-to-one pattern. One synthetic numeric progression reset at row 91. Exact agreement with the ordinary target preserves those mistakes. We report task quality separately from decoding speed.

## Reproduction

Read the [C01–C07 experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/reference/02-experiment-log-and-numerical-results.md). The [manifest check](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/06-release.py) verifies the sole changed production source among the recorded inputs. The [mixed comparator](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/05-compare.py) validates every input and output ID before timing. The [HTTP reducer](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/scripts/06-analyze.py) validates request and answer digests and the [quality checker](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/06-audit.py) tests each completed line. The [figure generator](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/07-figure.py) uses the resulting numerical files directly.

## Later

- Use GB10-022 to compare the entire public corpus and report the length distribution for reasoning tasks.
- Revisit this rule on Inkling only if its own trace shows enough aligned history and unused verification capacity.
- Evaluate fresh output formats separately from the calibration case before changing the default eligibility policy.
