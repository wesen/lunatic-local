---
Title: Where single row and speculative Inkling predictions diverge
Ticket: GB10-004
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_inkling.rs
      Note: Greedy verification fixtures
    - Path: repo://crates/cuda/cu/inkling2_attn.cu
      Note: Row and reduction indexing
    - Path: repo://crates/cuda/src/runner.rs
      Note: Single slot attention dispatch and regression test
    - Path: repo://ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/06-check.txt
      Note: Cross-run bit and token validation
ExternalSources: []
Summary: Find the first numerical divergence when the same target sees a single token or a speculative block. Check token IDs, state and latency after a repair.
LastUpdated: 2026-12-13T19:40:23.901409303-05:00
WhatFor: ""
WhenToUse: ""
---

# Why two greedy Inkling decoders disagreed on DGX Spark

> [!summary]
> A speculative verifier can accept all proposed tokens, return the same answer as sequential decoding, and still give a different answer on the next call. We found two independent causes in the CUDA attention paths on GB10. Fixing the first restored the five short parity tests. Fixing the second restored nine further cases involving a moving window. The resulting release produced the same response bytes as plain decoding on 36 measured requests, with median throughput of 66.78 tokens/s using DSpark and 48.27 using plain decoding.

The previous report, [[PROJECT REPORT - GB10-003 - How lunatic-local selects a CUDA binary on DGX Spark|How lunatic-local selects a CUDA binary on DGX Spark]], established that the native kernels could run on the integrated Blackwell GPU. That exercise exposed a problem with performance measurement. A speculative run and a plain run could start from the same prompt and spend most of their time generating different text. A faster result in that setting has an ambiguous cause. The second text might simply be easier to predict.

This investigation defines a fixed reference, follows the earliest observable state difference and then measures speed again. All performance data here come from one GB10 executing the native Inkling-2-Mini checkpoint. We use one slot, one GPU, greedy selection, the default zero acceptance margin, a 32,768-token allocation and 4,096-token prefill chunks. The conclusions concern the tested inputs and the native model configuration. Sampling, tensor parallelism and cross-device numerical identity are separate questions.

## The precise meaning of an accepted token

A language model maps a sequence of integer token IDs to a distribution for the next ID. A greedy decoder chooses an index with the highest final score. Let $F(P)$ denote the next ID for prefix $P$ under the project's original one-row CUDA implementation. That implementation is our reference, including its quantization and rounding.

After processing the prompt, the decoder emits one known token, called the anchor. The anchor still needs to enter the target's state. The embedded DSpark draft network can predict up to seven additional tokens. A verifier evaluating eight inputs at once sees the anchor followed by those guesses. Causal attention ensures that predictions for early positions depend only on earlier inputs and the current position. The prediction from the first row tests the first guess. The prediction from the last row can supply a further token if every guess succeeds.

```mermaid
flowchart LR
    P["Processed prompt"] --> A["Known anchor a"]
    A --> D["Draft b, c, d"]
    A --> V["Verify inputs a, b, c, d"]
    D --> V
    V --> T["Target predicts b, c, x, y"]
    T --> K["Consume a, b, c"]
    T --> E["Emit b, c, x"]
    E --> X["Next anchor x"]
    K --> X
```

In the figure, the first two guesses agree. The target replaces the third guess, `d`, with `x`. The prediction `y` follows the rejected input `d`, so it has no role in the next round. The target must commit the state resulting from processing `a, b, c`. The new anchor `x` is already an output, but will be processed as an input in the next round. This distinction explains the position check used later.

For a round of width $w$ with $k$ successful proposals, progress is $k+1$ positions before truncation at an output limit. Under greedy selection the correctness argument is inductive. Assume the committed states agree at the start. Each successful proposal extends the same prefix by one token. The first replacement, or the final bonus if every guess succeeds, must be the original one-row prediction for that prefix. The next round inherits the argument only when committing those inputs leaves an equivalent state.

That last condition requires a separate experiment. Comparing the returned strings alone cannot establish it.

## Isolating the first unequal computation

The first test in `crates/cli/src/bin/perf_inkling.rs` compares five greedy continuations. Three matched before the repair. On the TLS question, the first token was 12 in both runs. The next plain prediction was 157444. The speculative path predicted 149917. There is only one common generated token to inspect. This made the question a useful diagnostic input.

The [instrumentation](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/00-probe.py) runs in a disposable source tree. It captures row zero from six points in each target visit. A visit is one execution of a physical layer. The looped model makes 48 visits to 24 physical layers. The hidden width is 2,304. A query has 24 heads of 128 elements each, giving a width of 3,072. Four captured tensors per visit have hidden width and two have query width. With the final normalized row this yields

$$
48(4\cdot 2304+2\cdot3072)+2304=739\,584
$$

BF16 values per run. Recording tensor shapes and digests allows the comparison program to identify the first unequal tensor. Recording the raw rows on the Spark allows the program to count unequal elements and compute the maximum absolute difference. The ticket stores the exact first unequal pair and the digest of each sampled row, together with the generator for the raw files.

```text
for width in [plain, 1, 2, 4, 8, 10, 11, 16]:
    reset the request
    anchor = prefill(the same 45 TLS token IDs)
    if width is plain:
        prediction = step_m1(anchor)
    else:
        prediction = verify(repeat(anchor, width)).row[0]
    compare the sampled tensors to those from the original plain run
```

Repeating the anchor deliberately removes the drafter from this particular experiment. Causality makes the later inputs irrelevant to row zero. Widths 10 and 11 place the three query heads assigned to each key/value head on opposite sides of 32 queries. Width 16 exercises the maximum verification width. This choice tests a known dispatch boundary.

The normalized input and query agreed up to the first global attention visit, zero-based visit 5. Its output contained 559 different elements out of 3,072. At element 3 the values were 0.002349853515625 and 0.0023651123046875. The maximum absolute difference in this tensor was 0.00390625. By final normalization 2,272 of 2,304 elements differed. The [per-tensor observations](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/03-first.csv) show which comparisons precede that large change.

## The global attention intervention

The runner chooses an attention implementation in `InklingCuda::run_layer_gpu` in `crates/cuda/src/runner.rs`. On the single-slot decode path, three query heads share each key/value head. The original one-row global kernel uses scalar and vector instructions across SIMT lanes. The wider verification path uses tensor-core matrix operations. Both implement attention, including relative-position terms and the same causal visibility restrictions.

Attention weights involve exponentiation and normalization. Implementations split the keys into subsets and combine partial results. If two partials have score maxima $m_1,m_2$, exponential sums $l_1,l_2$ and weighted value sums $u_1,u_2$, the mathematical merge uses $m=\max(m_1,m_2)$ and

$$
l=e^{m_1-m}l_1+e^{m_2-m}l_2,\qquad
u=e^{m_1-m}u_1+e^{m_2-m}u_2.
$$

Changing the order of the arithmetic changes rounding opportunities. A final token is a discrete decision, so a small tensor difference can have an observable effect. The experiment localizes the first recorded difference to attention. It does not identify a single rounded instruction as its cause.

We tried the simplest change in each direction. One experiment removed the specialized global one-row path. Another extended its existing grid to include a separate x coordinate for every verification row. Each test compared the resulting predictions with the original plain control.

| Global attention policy | TLS prediction at output index 1 | Plain vs speculative in that build | Agrees with original plain text |
|---|---:|---:|---:|
| Original split dispatch | 157444 or 149917 | 3/5 | 3/5 speculative |
| Tensor cores for both | 149917 | 5/5 | 3/5 |
| Original one-row arithmetic for both | 157444 | 5/5 | 5/5 |

The second policy would have passed the existing parity test after changing two of the original answers. In the third, all 399 IDs of the original five continuations survived. Each of the seven verification widths also matched all 739,584 sampled values in the TLS experiment. The [comparison code](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/06-check.py) keeps the original plain vectors separate from those produced by each trial.

Commit `98eb5b4` changes the launch dimensions of `ink2_gqa_decode_g3_splitk` and its reducer on the GB10 verification path. It retains the existing single-row equations. The CLI now reports the first unequal index and both observed IDs when a comparison fails. It also exits unsuccessfully on a failed comparison, which lets a benchmark script stop before publishing an invalid result.

## Why every guess could succeed and the continuation could fail

The [state fixture](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/11-state.rs) builds six synthetic prompts with known IDs. Each starts from a fresh prefill. First it generates a reference anchor, 24 further tokens and four additional predictions. It then repeats the same prompt under four proposal policies.

- A scripted proposer supplies the correct seven guesses on each full-width round.
- A second one corrupts every third guess to force partial acceptance.
- A third corrupts the first guess to force single-position progress.
- The fourth uses DSpark and the actual width selection algorithm.

The reference length of 25 includes the first anchor and three fully successful rounds of eight. Four further predictions exercise the history length of the native short convolutions. For every case we check all output IDs, the target position, and all four further IDs. The additional predictions are made with `step_m1`. Any influence of the drafter on this last check must therefore have occurred earlier.

| Initial length | Global fix alone | Both fixes |
|---:|---:|---:|
| 45 | 4/4 | 4/4 |
| 248 | 4/4 | 4/4 |
| 1,019 | 1/4 | 4/4 |
| 2,041 | 4/4 | 4/4 |
| 4,093 | 1/4 | 4/4 |
| 8,193 | 1/4 | 4/4 |

At 1,019, the full-width script accepted 21 out of 21 proposals, completed in three rounds and ended at the expected position 1,043. All 25 IDs agreed. The first additional plain step produced 68014. The original reference had produced 198. This is a direct counterexample to treating successful acceptance and equal visible IDs as sufficient evidence of correct state.

The model has 20 local and four global attention layers in each pass through the physical weights. For a local query at position $p$ the first visible key is $\max(0,p+1-1024)$. At position 1,023 that index is zero. At 1,024 it becomes one. The first round after a 1,019-token prompt includes both positions.

The tensor-core local kernel originally picked a common first key from the earliest query and applied row-specific masks. Mathematically this produces the right set of visible keys. The kernel subdivides the keys into tiles of 32, so the choice of the first key also determines how keys are grouped. One row alone might begin at key 1 with a first tile spanning 1 through 32. That same row evaluated in a batch beginning at 0 could have a first tile containing valid keys 1 through 31, followed by a second tile beginning at 32. Row masking removes an invalid contribution. It cannot restore the original reduction order.

```mermaid
flowchart TD
    R["Row at p = 1024"] --> B["Grouped origin 0"]
    R --> S["Individual origin 1"]
    B --> B1["First tile uses 1 to 31"]
    B1 --> B2["Next tile begins at 32"]
    S --> S1["First tile uses 1 to 32"]
    S1 --> S2["Next tile begins at 33"]
    B2 --> F["Merge partial states in floating point"]
    S2 --> F
```

Commit `1017fb0` changes the launch geometry for a single GB10 verification sequence. The z coordinate gives the query row. Every row shares one physical KV cache. The row offset is added to the starting position in the producer and in the reducer. The flag `0x40000` in `Ink2GqaArgs._pad` distinguishes this use of z from the pre-existing case where z identifies a different sequence and its distinct KV pointers. Both kernels must derive the same effective split count. A mismatch would allow the reducer to consume a partial that had never been produced.

The simpler alternative of processing every token in a separate target forward pass would restore the reference by construction. It gives up the ability to amortize weight reads across multiple inputs. The per-row change isolates the work that needs independent grouping. Attention projections, expert selection and the remaining batched work still operate on several inputs at once.

## A regression test with a known failure

The full-model experiment requires a large checkpoint and substantial memory. The smaller fixture `gb10_gqa3_verification_matches_single_step_taps` in `crates/cuda/src/runner.rs` checks 16 positions with six query heads, two KV heads and hidden width 256. It retains the native loop controller rank of 64. The much smaller rank-16 controller selected a different implementation above eight rows, which introduced a distinct discrepancy. That failure remains recorded in [the geometry sweep](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/08-geometry.txt). Arbitrary synthetic configurations are outside this result's scope.

The local window in the fixture is 64. Starting at position 60 makes row 4 the first query with a shifted left edge. Disabling the new local branch alone produced the first mismatch at row 4, feature 0, column 0. The two BF16 values were 0.13476563 and 0.13671875. Restoring the branch made all 16 rows agree. A separate control disables the global change and produces a mismatch at row zero. This establishes sensitivity to both interventions.

NVIDIA Compute Sanitizer initially reported an invalid driver argument before the test had completed. The loader attempted to reserve 98,304 dynamic shared-memory bytes for `q4_gdn_prefill_chunk32`, a different model's function loaded with the same module set. That function declares 15,488 bytes of static shared storage. Its launch requests zero dynamic bytes. Removing it from the optional dynamic reservation list left the row matrix kernels intact. Commit `5f0628a` includes this cleanup. [The rescan](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/23-rescan.txt) reports zero errors under memcheck and synccheck for the fixture, followed by 15 successful kernel smoke tests. The release timings below predate the loader cleanup.

## Quantifying the performance of the corrected release

The release benchmark uses [sxuff's pinned three-prompt workload](https://github.com/sxuff/inkling-2-mini-spark/blob/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2/scripts/bench.py). Each server launch answers an arithmetic control and one warmup. The client then streams code, prose and math prompts three times each, with low reasoning effort and a 160-token limit. We ran plain, DSpark, DSpark and plain in that order, starting a new server for each launch. This brackets the two speculative trials with controls. It provides two launch observations per mode, too few to characterize long-term variability.

The client timestamps each nonempty content or reasoning event. For $n$ reported completion tokens and elapsed seconds from first to last event, throughput is $(n-1)/(t_{\rm last}-t_{\rm first})$. The digest covers the reasoning bytes, a zero byte and the answer bytes. This is an HTTP-level comparison. The earlier CLI and integration tests check token IDs. These checks answer different questions because a tokenizer can represent the same bytes with different sequences of IDs.

| Median measurement | Plain | DSpark |
|---|---:|---:|
| Code, tokens/s | 48.18 | 65.75 |
| Prose, tokens/s | 48.34 | 66.66 |
| Math, tokens/s | 48.29 | 81.01 |
| All 18 requests per mode, tokens/s | **48.27** | **66.78** |
| First event, ms | 135.67 | 135.81 |

Every measured response reported 160 tokens and zero cached prompt tokens. Each matched the digest of its question under the earlier plain executable. Across launches the individual pooled medians were 48.27, 67.68, 65.91 and 48.31 tokens/s. The ratio of the two pooled mode medians is 1.3833. In the separate binary-search CLI benchmark, which has a 39-token prompt, the same release generated 128 tokens at 107.32 tokens/s. Quoting the CLI number for the mixed workload would overstate its observed median by 61 percent.

### What the next drafter must accomplish

Across 18 measured DSpark requests, the runner recorded 1,128 rounds, 3,912 proposals and 1,734 accepted guesses. The post-anchor token count is $18\cdot159=2862$. That equals $1128+1734$, providing an independent accounting check. Mean progress is 2.537 tokens per round. The accumulated round timer was 40,544.9 ms, or 35.944 ms per round. Dividing progress by that mean time yields an aggregate 70.59 tokens/s inside the timed region. The request median weights observations differently and includes client-visible delays.

At the same mean round cost, reaching 83.34 tokens/s would require about 3.00 useful tokens per round. This is a planning estimate based on an aggregate timer. It is not a prediction of the next HTTP median. An alternative proposal network must justify every additional millisecond with more accepted tokens. The next experiments will record the round count and timing separately.

## Reproducing the investigation

The [numerical record](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/reference/02-experiment-log-and-numerical-results.md) includes all intermediate failures, exact source overlays, timestamps and release hashes. The [ticket directory](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/index.md) also contains the diary and reproduction tools. Start from upstream `3b3fc97` with the architecture change `327d51a`, then inspect `98eb5b4`, `1017fb0` and `5f0628a` in that order.

1. Run `01-run.sh` with its three modes in a disposable checkout and compare the saved digests using `02-compare.py` and `06-check.py`.
2. Run the stock CLI `--verify-parity` and the model-level `11-state.rs` fixture. Compare global-only and per-row results in `11-global-only.txt` and `12-per-row.txt`.
3. Rebuild with `13-row-release.sh`. Use `15-serve.sh` and `16-eval.sh` for the release trials. The serialized launch order is recorded in `17-release-sequence.sh`.
4. From the [scripts directory](file:///home/manuel/code/others/llms/lunatic-local/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/21-verify.py), run `python3 21-verify.py` to recompute the timing and equality checks from the archived data. This last step needs no GPU.

## Later

- **GB10-005** tests the Inco DFlash2 network as a second proposer on the same target.
- **GB10-006** compares the three-prompt results with a 40-prompt workload and its different timing convention.
- **Later optimization work** can restore local KV reuse where grouping is provably unchanged, with the row-4 counterexample as a regression test.
