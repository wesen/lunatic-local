---
Title: Investigation diary
Ticket: GB10-039
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Measure and reduce the work of Qwen4 attention indexing for long single-user generation while preserving exact scores, stable ties and ordered token positions."
LastUpdated: 2026-12-14T12:25:05.223543736-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Identify the cost of empty scoring blocks and design an exact ordered selector

The earlier sparse trace contains 48 graphs. At the 131,072-token capacity of the active mixed benchmark, a fixed-shape CUDA graph issues eight times the scoring grid used for those observations. This makes visible length and configured capacity independent performance variables.

### Prompt Context

**User prompts (verbatim)**

> how does this compare to internet benchmarks ?
>
> do you think we can beat them?
>
> how does that compare to lunaroute's advantage on other hardwares? are we making the project proud?
>
> (yet)?
>
> ok, thn go for it.
>
> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> how far are we currently? big picture
>
> what do you think makes the difference? is it just the test dataset?
>
> you can also just clone the repos in ~/code/others/llms
>
> how are things going?
>
> big picture, where are we?
>
> before we can do a PR, what would you do? other models? what's next?
>
> what about other models, if we do want to do broad feature coverage? do you think we're at diminishing returns for Inkling rn?
>
> ok, continue keeping regular vault reports, and make sure we document our work so that we can benefit from the knowledge gained down the road for more models (and potentially coming back to inkling as we work on other models and find some promising avenues). ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> what's the bench  / specs
>
> compared to OSTA
>
> what about the other models?
>
> why is cuda loader blocked?
>
> so it's actually just supporting qwen35?
>
> how much is ahead of us?
>
> what are current benchmarks against SOTA, and what's ahead of us?
>
> what's ahead of us?
>
> when do you think would you decide to stop?
>
> ok, continue
>
> ok where are we standing right now? bench wise / work wise?

**Assistant interpretation** — Continue work on the mixed workload while retaining the structured win and other model checks.

**Inferred user intent** — Resolve a production performance difference under reproducible tests that include long contexts and exact output checks.

### What I did

Traced the host grid through `forward_body` to `q4_qsa_indexer_score`, then compared the alternate implementation in `qwen4_ops.cu`. Registered grid-stride and ordered selection variants and staged a disposable Spark tree. [L01–02](02-experiment-log-and-numerical-results.md) includes formulas and exact reproduction commands.

### Why

The visible set changes every round. Reusing a query in registers should remove repeated setup without making a new graph for each position.

### What worked

The grid and per-layer reconstruction agreed across every sparse trace. An independent stable sort agreed with the sequential rank and early-exit model for all 123,864 host cases. The job is queued.

### What didn't work

Direct substitution of the other scorer would change the key representation and where scaling rounds. Treating configured capacity as a measured context length would also obscure the issue.

### What I learned

The original code does four radix passes, even though the old comment describes two. The emission order matters to floating-point attention even for identical sets.

### What was tricky to build

Exact top-k includes ties. Separating the running counts of strictly larger and equal keys lets adjacent warps emit in position order. The partial pool is a separate suffix.

### What warrants a second pair of eyes

Check tail lengths at 2,052 and 2,063, the early-exit mask, full-warp participation and every shared-memory read after a barrier. Read the raw sanitizer output even if timing was good.

### What should be done in the future

Choose the smallest successful geometry, retest the integrated launcher and compare with a long native stream. Discard candidate code that fails the correctness or speed checks.

### Code review instructions

Start with `crates/cuda/src/qwen4_runner.rs` around the `max_pools_vis` calculation. Check the point of each bound in [the score](../scripts/01-score.cuh), [selection](../scripts/01-radix.cuh) and [independent driver](../scripts/01-bench.cu).

### Technical details

`sm_121a`, CUDA 13.0, 256 threads per CTA, width 128, four query heads per token, 512 complete retained pools, stride 2,052, one unshared prefix position. The original kernel is compiled into the same driver.

## Step 2: Keep a bounded decode grid and emit selected pools in input order

The integrated decode symbols at `9bc8650` passed the CPU, frozen-kernel and sanitizer controls. The selector changed substantially, so I retained a separate matrix of cases that target rank ties and incomplete final pools.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results

**Assistant interpretation** — Evaluate the new code against the post-rebase source and keep a measurable control.

**Inferred user intent** — Reduce long-context cost without changing the attention set or increasing short-context allocation.

### What I did

Extracted the previous score and selection code with `05-native.py`. I kept the generic score path and used the shared arithmetic helper for two memory layouts. Added the new path to the single-rank SM121a runner with the measured dimensions. Captured the 68-case screen plus three Compute Sanitizer runs and executed the full CUDA Qwen4 test file.

### Why

A graph knows its allocation size at capture time, but the true sequence length is read on device during replay. The indexer should visit every live pool while avoiding a separate block for every possible pool.

### What worked

All 16 Rust tests passed and the exact comparisons and sanitizers were clean. M=4,8,16 geometric speedups were 3.4172× and 3.1127×. The refactored ordinary score was within 0.2% on geometric mean.

### What didn't work

The earlier microbenchmark's numbers cannot be reused as end-to-end speedups. Generic score timing varied from 0.9774× to 1.0422× at verification widths.

### What I learned

Reading unsorted keys in index order and tracking the number of strictly greater keys separately from admissible ties preserves stable output while permitting a parallel scan.

### What was tricky to build

The complete-prefix shortcut is legal only if the entire selected histogram bin fits. The fourth radix step can leave a partial equal group. The tie rank is relative to the full row across all strips.

### What warrants a second pair of eyes

Review the `int4` alignment calculation, all masks and prefix offsets, handling of partial visible pools and early returns in `q4_qsa_indexer_score_decode`.

### What should be done in the future

Compare eager and captured graph output IDs and timing against `hc38`. Inspect long-context graph utilization separately from short, repetitive text.

### Code review instructions

Start with the test fixture `qwen4_indexer_decode_respects_rank_ties_and_partial_pools`. Read L04–L05 and regenerate `05-summary.txt` before relying on the speed ratios.

### Technical details

GB10 48 SM, ceiling of six 256-thread blocks per SM across rows. One warp evaluates one pool per iteration, four heads × 128 coordinates. The 512 selected pools have four tokens each. The 2,052-entry output stride includes the tail.

## Step 3: Measure indexer changes on exactly matched long outputs

The first end-to-end comparison had a slow initial control. I retained that trial and registered a complementary launch order. The longer AIME comparison meanwhile produced a gain in both graph pairs with every token unchanged.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results
>
> ok, what is needed before we call this done?
>
> how much until we're good enough?

**Assistant interpretation** — Require the faster score and selection kernels to improve complete requests while preserving the response.

**Inferred user intent** — Provide an honest range for the gain and a test independent of the structured workload.

### What I did

I ran the four-way structured comparison and six long-input probes. I compared all prompt and output IDs, termination IDs, accepted and proposed counts, and recorded the exact durations in L06–L07.

### Why

Kernel speedup and model speedup differ because sparse indexing occupies only part of verification. A favorable arithmetic average can also be sensitive to a single slow process.

### What worked

Both graph pairs improved. The candidate delivered 111.946151 versus 101.606946 intervals/s at 16,384 generated tokens and 5,195 rounds.

### What didn't work

The first reduction required every warmup to fill its cap, although the recorded warmup generated two tokens and an explicit stop ID. I restored the stop-aware validation and kept the stricter length check on the measured requests.

### What I learned

The two structured pairs improved by 18.87% and 0.39%. That spread warranted another ordering. The eager 4,096 pair also showed an unusually slow first prefill.

### What was tricky to build

The two timing conventions differ by the initial generated token. I retained the original summary and used the interval-based rates consistently in the comparisons.

### What warrants a second pair of eyes

Review the `compare` call from GB10-033, the stop rule and the output hashes. Check the slow A1 against the fresh reverse order before using a headline rate.

### What should be done in the future

Finish the reverse series and compare the 65,536-token profile in GB10-042.

### Code review instructions

Run `06-compare.py` and the GB10-029 analyzer using the L06–L07 commands. A duplicate input to the new `08-pool.py` must fail its order check.

### Technical details

Active prompt length 305, context allocation 131,072 positions, seed 7968175640111700217, graph acceptance 11,189 of 30,788.

## Step 4: Test the launch-order explanation for the structured request

The first pair suggested a large benefit on a repetitive JSONL request. The opposite first launch incurred a similar loss. Pooling all eight responses shrank the observed difference to 0.35%.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results
>
> ok, what is needed before we call this done?
>
> how much until we're good enough?

**Assistant interpretation** — Check transfer to serving and run the reverse order before attributing the HTTP improvement.

**Inferred user intent** — Retain matched evidence that can inform a later optimization without overstating a first run.

### What I did

I reused the same two executables in the reverse order. The reducer verifies request and answer hashes, order and both executable hashes before grouping by implementation.

### Why

Each response has equal work in token intervals. Dividing total work by elapsed time avoids overrepresenting a fast launch.

### What worked

All outputs matched and the two long graph pairs from L07 remained positive. The isolated speedup in the score and selection kernels survives in that workload.

### What didn't work

The first wave's 8.86% mean speedup did not survive the inverse order. The first candidate launch cost 14.52% against the paired control.

### What I learned

The short-prompt structured request produced 8,192 tokens. It tests saturated speculative generation and says little about general conversation latency.

### What was tricky to build

The usual A and B labels change meaning in the reversed invocation. The script uses the build and file digest to choose the numerator instead.

### What warrants a second pair of eyes

Inspect the equal interval counts and warmup behavior. The intervals in L07 exclude the initial prediction. An HTTP measurement includes additional elapsed work.

### What should be done in the future

Check isolated 65,536-token output and the full public request series before extrapolating beyond L07.

### Code review instructions

Compare `08-summary.txt` with `08-pooled.txt` and inspect `08-pool.py`. Check dispatch guards and tie handling in commit `9bc8650` before the performance claims.

### Technical details

Total work was 32,764 intervals per implementation. The structured test effect was +0.347122%, the AIME-15 16,384-token graph comparison +10.175687%.

## Step 5: Publish the Qwen4 sparse selection study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Qwen4 sparse selection investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I derived the bounded score grid and the rank of each selected pool, documented the FP32 tie policy and gave separate tables for device and service results.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-039 - Exact sparse attention selection for long Qwen4 generations on DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `7c0cc1dea274ccb4d800cb6e1cbd92b4b181ef93` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The eager estimate and first service wave were sensitive to launch order. They are qualified in the report.

### What I learned

The long graph gain and the small HTTP effect can coexist. Each used a different request and time boundary.

### What was tricky to build

I tracked variants by executable digest across inversions so the slower first launch remained in both estimates.

### What warrants a second pair of eyes

Check the score order, ascending tie criterion and 2,052-element output stride in the CUDA implementation.

### What should be done in the future

Use the long matched run and complete service series to test the coverage of the measured gain.

### Code review instructions

Start with `analysis/01-long-context-pool-scoring-and-deterministic-selection-for-qwen4-cuda.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 7c0cc1dea`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
