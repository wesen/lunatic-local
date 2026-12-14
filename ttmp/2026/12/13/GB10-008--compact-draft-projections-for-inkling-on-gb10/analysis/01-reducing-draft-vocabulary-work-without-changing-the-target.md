---
Title: Reducing draft vocabulary work without changing the target
Ticket: GB10-008
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/mtp.rs
      Note: Markov ranking and bound
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Existing draft projection and gather
    - Path: repo://crates/cuda/src/runner.rs
      Note: Single GPU loader
ExternalSources: []
Summary: Price the proposal head, estimate token retention, validate the compact projection and confirm the complete target verifier.
LastUpdated: 2026-12-13T20:55:15.650552124-05:00
WhatFor: ""
WhenToUse: ""
---

# Reducing the Inkling draft vocabulary on DGX Spark

> [!summary]
> A speculative decoder can propose from a restricted vocabulary while the target still scores every valid token. We selected 61,440 candidates using a learned matrix already present in the Inkling checkpoint. On the GB10 release build, the median for nine short requests repeated in two launches rose from 72.47 to 74.99 tokens/s. The mean of eight category medians rose from 105.54 to 108.60. Every measured response matched the corresponding greedy control. We retained a full-head control and restricted the new default to the measured CUDA path.

## Why a second vocabulary projection matters

The Inkling-2-Mini target predicts the next token from a hidden vector with 2,304 components. A linear transformation produces one score, called a logit, per token. The row indexed by a particular token contains the weights for its dot product. Greedy generation selects the token with the highest logit.

Lunatic also runs a smaller model called Inco DFlash2. Its input consists of recent target activations and the newest token. It proposes a sequence that the target can check in one pass. DFlash2 reuses the target's vocabulary matrix. Sharing the matrix avoids loading a second complete copy into device memory. Both operations still read the matrix when they run.

The [[PROJECT REPORT - GB10-007 - Choosing how many draft tokens to verify on DGX Spark|previous study]] measured the two operations inside 113 verification graphs. The full target projection occupied 2.0417 ms per graph. The draft projection occupied 2.0445 ms of the 4.9030 ms spent on the entire proposal path. The whole graph averaged 41.3951 ms. The draft head thus accounted for about 4.94% of the graph, placing a useful upper bound on a change that only accelerates that operation.

The matrix in the fast FP8 path contains 201,024 physical rows, including alignment padding. Only 200,058 token IDs are valid. Each weight occupies one byte, and each row has a four-byte scale. Reading every physical row once requires

$$
201\,024 \times (2\,304 + 4) = 463\,963\,392\ \mathrm{bytes}.
$$

The sustained device read experiment in GB10-001 measured 235.77 decimal GB/s. At that rate a full read takes 1.968 ms. The proximity of this estimate to the observed duration motivates a change in the number of bytes read. Cache hits, activation traffic and overlap limit the accuracy of this simple calculation. The estimate uses a rate measured on this device.

## Which decisions can change

The target determines the token the caller receives. For a proposed block, verification starts at the already known token, called the anchor. At each subsequent position the target compares its greedy choice to the corresponding guess. After the first mismatch it emits its own choice and discards the remaining guesses. If every checked guess matches, the target can emit an additional token. A missing proposal candidate can cost an extra round while leaving the correct next token available to the target.

```mermaid
flowchart TD
    A["Accepted context and anchor"] --> B["DFlash2 hidden states"]
    C["Selected rows and original token IDs"] --> D["Compact projection and candidate selection"]
    B --> D
    D --> E["Proposed original token IDs"]
    A --> F["Target verification over the full vocabulary"]
    E --> F
    F --> G["Accept the matching prefix and emit a target token"]
    G --> A
```

This reasoning depends on the target computing the same greedy choice at each accepted position as it would compute one token at a time. The [[PROJECT REPORT - GB10-004 - Why two greedy Inkling decoders disagreed on DGX Spark|verification study]] found actual counterexamples before the attention path was corrected. A shorter draft table changes which positions are evaluated together. We therefore test the target, the accepted tokens and the state used by the next request.

The supported case here is native Inkling-2-Mini with the bundled Markov weights, the Inco checkpoint, greedy decoding, one active request on one SM 12.1 GB10, and an FP8 vocabulary projection and draft path. The implementation leaves the separate DSpark and Qwen draft policies available. It makes no quality or performance claim for sampling, different vocabularies or multiple GPUs.

## How to decide which rows to keep

The simplest option is to keep all rows. This supplies an unambiguous baseline and removes the need to maintain an index. Another option is to copy the existing Qwen ranking. That code uses statistics from the draft selector's predecessor and successor vectors, preferential treatment of certain ID ranges and properties of the tokenizer. Different tokenizers need not assign frequent tokens to the same ranges.

Inkling supplies a further signal. The bundled DSpark model has a learned transition head whose first weight matrix is `markov_head.markov_w1.weight`. Its rows correspond to token IDs. For a valid row $i$, we compute

$$
s_i=\sqrt{\sum_{j=1}^{r} W_{ij}^2}.
$$

Here $r$ is the Markov rank recorded in the checkpoint. A large norm is an empirical criterion. It does not directly measure token frequency or the probability of accepting a particular proposal. Its advantage is that the matrix is available before the first request, and the scores depend only on the checkpoint.

The [ranking experiment](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/00-recall.py) used seven existing histories from GB10-007. Each of 1,081 positions supplied seven guesses and a list of sixteen candidate IDs for each guess. This yields 7,567 selected guesses and 121,072 candidate occurrences. Of the selected guesses, 3,596 belonged to correct contiguous prefixes. A correct guess following an earlier rejection cannot advance a round, so we counted it separately.

For a proposed set of rows we first counted missing guesses. We then allowed the complete observed prompt and generated history up to the anchor to supply additional IDs. These histories fit within the simulated context reserve. The final column counts omitted guesses in a correct prefix after adding this history.

| Ranking | Static rows | Missing guesses | Missing after history | Missing correct after history |
|---|---:|---:|---:|---:|
| Qwen-style prior | 36,864 | 3,767 | 1,725 | 616 |
| Markov row norm | 28,672 | 160 | 116 | 17 |
| Markov row norm | 36,864 | 51 | 46 | 10 |
| Markov row norm | 61,440 | 7 | 7 | 0 |

In the largest measured set, appending the seen history restored none of the seven missing guesses. None of the seven belonged to a correct prefix. This gave a concrete reason to omit updates to a context ring for this model. The three capacities came from the existing Qwen static size and two neighboring powers of two less one 4,096-row transfer batch. The experiment leaves the global optimum unknown.

There is another way to lose a correct prefix. At 61,440 rows we omitted 585 of the original top-sixteen candidate occurrences. Changing the candidates can change normalized probabilities and therefore the selected path through them. The offline test can reject a poor ranking. It cannot establish the behavior of a new decoder without running the decoder itself.

## How the loader assembles the projection

The production code is in `08d119c`. The loader in `crates/cuda/src/runner.rs` checks the device architecture, the active draft precision and the target head representation. It invokes `df2_static_ids` in `crates/cuda/src/mtp.rs` only on the measured path. An absent bundled prior or an explicit `INK_FULL_MTP=1` selects the full projection on this checkpoint. No DSpark layer needs to reside on the GPU.

The ranking operation reads BF16 values, accumulates squares in FP32 and orders equal scores by smaller token ID. It partitions the scored rows at the requested count and then sorts the retained IDs in ascending token order. The second ordering is a storage decision. It places neighboring source IDs in order and makes the compact index deterministic.

```text
scores = []
for id in 0 .. unpadded_vocab_size:
    scores.append((norm(markov_w1[id]), id))
selected = first_by_descending_score_then_id(scores, 61440)
ids = sort_ascending(token_ids(selected))

for chunk in groups_of_at_most_4096(ids):
    for slot, original_id in chunk:
        codes[slot]  = target_codes[original_id]
        scales[slot] = target_scales[original_id]
        original_ids[slot] = original_id
```

`Qwen4DFlash2::load` in `crates/cuda/src/qwen4_dflash2.rs` already knows how to gather rows and map compact indices to original IDs. An optional vector of fixed IDs lets Inkling use that code. Each gather pair contains a destination slot and a source token ID. The CUDA operation `ink2_mtp_shortlist_gather` copies code bytes and scales. A fixed table has zero dynamic slots. A Qwen table retains its own static selection and dynamic region.

At 61,440 rows, weights plus scales require 141,803,520 bytes per complete read. The extra permanent storage for those rows and the 32-bit ID map is 142,049,280 bytes, before auxiliary allocations. The original target head remains resident. The saving per full scan is 322,159,872 bytes, or roughly 1.37 ms at the measured read rate. The new projection therefore trades memory capacity and initialization work for lower repeated memory traffic.

## What changed in a complete request

The development sweep ran eight processes, first in increasing experiment order and then in reverse. Each process served three code, three prose and three arithmetic requests. All 72 response digests agreed with the corresponding plain controls. The full head reached a pooled median of 73.35 tokens/s. The three smaller tables reached 76.96, 76.35 and 77.61 tokens/s respectively in ascending order of size. The smallest table actually used slightly less aggregate verification time than the largest one. We chose 61,440 for its measured retention. Small differences among the development medians did not justify more omissions.

A separate release build used the same executable for both modes. We ran full, compact, compact and full in that order. The direct benchmark used a 39-token input with 128 requested output tokens. The HTTP benchmark timed the interval from the first to the last nonempty event and counted the remaining completion tokens. These clocks answer different questions.

| Measurement | Full | Compact |
|---|---:|---:|
| Direct decode, mean of two launches in tokens/s | 125.01 | 128.23 |
| Short requests, pooled median in tokens/s | 72.47 | 74.99 |
| Code median in tokens/s | 72.47 | 74.99 |
| Prose median in tokens/s | 69.86 | 71.16 |
| Arithmetic median in tokens/s | 101.54 | 105.14 |
| Median first event in ms | 139.58 | 141.82 |
| Verification rounds across eighteen streams | 855 | 855 |
| Accepted proposals | 2,007 | 2,007 |
| Summed verification time in ms | 36,142.9 | 35,146.1 |

Both modes made the same aggregate progress in the short experiment. The mean cost fell by 1.166 ms per round. The first event arrived slightly later at the median. These observations support a steady-state improvement with no demonstrated improvement in first-event latency.

The second workload consisted of forty separate prompts across eight categories with the production template and reasoning effort set to none. Each arm produced 7,773 tokens and forty natural stops. The mean of the category medians rose from 105.5375 to 108.6000 tokens/s. Seven categories improved. Counting went from 163.6 to 162.7. This run used one launch per arm and the full arm ran first.

The longer set reveals a distinction that is easy to miss. The compact head required 1,985 rounds compared with 1,967 for the full head. Average verification time fell from 43.569 to 41.548 ms. The product of round count and mean cost fell by 3,228.1 ms. The lower cost outweighed the additional eighteen rounds. A decision based solely on proposal accuracy would have missed this result.

## Review and reuse

The [experiment record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/reference/02-experiment-log-and-numerical-results.md) gives the exact command lines, raw token counts, compiler inputs and run order. The [device log](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/06-tests.txt) contains 51 passing tests, 24 continuation checks and four targeted Compute Sanitizer invocations. Both release modes passed all five direct parity cases. Review the [release transcript](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/07-confirm.txt), [short-stream audit](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/08-check.txt) and [category audit](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts/08-types.txt) together. The response hashes test the externally visible requests. The direct tests also compare token IDs.

For a new architecture, begin with a trace that separates target projection from proposal projection. Preserve the complete target scoring operation. Measure candidate retention, then measure actual rounds and duration with both proposal paths. The ranking discovered here depends on the checkpoint. The method works even when a new family has an entirely different source for its vocabulary statistics.

## Later

- Revisit rare identifiers, non-English text and extended context before claiming the same retention outside the sampled histories.
- Compare initialization latency and additional device allocation where capacity limits simultaneous requests.
- Keep alternative template results in GB10-009 separate from the production measurements here.
