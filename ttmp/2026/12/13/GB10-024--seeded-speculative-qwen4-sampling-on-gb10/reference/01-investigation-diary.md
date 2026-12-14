---
Title: Investigation diary
Ticket: GB10-024
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Keep one random draw per output position while allowing the native Qwen4 drafter to suggest useful continuations."
LastUpdated: 2026-12-13T23:35:46.052113128-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Make sampled verification observable and preserve the context tail

Native single-slot Qwen4 skipped DFlash2 at positive temperature. I tested deterministic proposals against independent target draws. The short suite succeeded, the long suite exposed a real mismatch and the boundary test exposed a separate truncation.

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

**Assistant interpretation** — Make the public stochastic workload executable and preserve ordinary outputs so performance has a meaningful reference.

**Inferred user intent** — Assess how much work remains before comparing to the strongest published GB10 result.

### What I did

I wrote the mixed-mode parity harness and recorded the baseline, then implemented position-indexed draws and graph dispatch in `e2c5832`. I added the ordinary fallback for the context reserve and `--verify-sampled` to the permanent parity CLI in `71ef538`. I computed the first mismatch and its expected uniform draw against two baselines.

### Why

The first token is already sampled at prefill. Thereafter only the length of the accepted prefix determines the next random position. Advancing by every tested candidate would consume draws from discarded histories.

### What worked

Eight mixed requests and all 361 structured outputs within a 512-token slot agreed. The new CLI validated three sampled and three greedy prompts with nonzero speculative work.

### What didn't work

The 8,192-ID structured run differed at offset 5,683, producing 72 different IDs in total. The initial short-context test stopped 32 IDs too soon. The final context reserve now uses ordinary decode. I excluded the long timing from verified claims.

### What I learned

Greedy equality over the same history gives no assurance about the rest of the probability distribution. A repeated prose request also ran faster with the same ID and acceptance traces, consistent with graph construction affecting the first measurement.

### What was tricky to build

The GPU records accepted input rows and returns a fresh output anchor. At the transition to ordinary decoding, using the last committed input would repeat one token. I retained the last generated token and used the emitted count directly for its next seed.

### What warrants a second pair of eyes

Check the stale graph key risk between positive and zero temperatures. Inspect `sample_seed` and verify the output count before the first row. Pay particular attention to speculative state when a callback stops partway through a committed block.

### What should be done in the future

Use GB10-026 to capture full logits and effective seed at the first failing offset. Repeat the long test on the resulting candidate before publication.

### Code review instructions

Read `reference/02-experiment-log-and-numerical-results.md` S01–S05. Compare the `ROW` and `COMPARE` entries with the CLI acceptance guard. Review `git show e2c5832` and `git show 71ef538` in sequence.

### Technical details

Optimized development profile, driver 580.178.04, one Sm121a. Inputs are from GB10-022. The CLI replacements only exist while compiling the probe in an isolated tree.

## Step 2: Reconcile the original long failure with the attention and sampler fixes

Having a reproducible error at one output position made it possible to separate the quality of a proposal from the fidelity of its verification. The original long test is now covered with and without the public presence setting.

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

**Assistant interpretation** — Finish the sampled verifier tests and connect each observation to its implementation revision.

**Inferred user intent** — Make the original failure and the successful controls reproducible on a future model.

### What I did

I cross-checked the eight short cases and the two separate 8,192-token runs against their ordinary target counterparts. I added S06 to the record and linked the full original traces.

### Why

Comparing only ordinary and speculative short cases would have missed the transition to indexed attention.

### What worked

All requested IDs matched in both long runs, with a direct sampled rate of 180.307802 tokens/s under the public penalty setting.

### What didn't work

S03 was faster than one corrected attempt but had different output. It remains excluded from supported speedups.

### What I learned

Equal outputs through 5,683 positions do not imply equal stored model state.

### What was tricky to build

The first divergent launch occurred long after the attention-mode switch. Comparing the head inputs established that the draw itself had the intended seed.

### What warrants a second pair of eyes

Review how the last full round is counted when the user callback ends generation before all its outputs are consumed.

### What should be done in the future

Use equivalent tests at attention and history boundaries on new target families.

### Code review instructions

Read `e2c5832` then `71ef538` and `b575051`. Inspect S03, S04, S06 and the separate release service trace.

### Technical details

Direct throughput uses generated intervals after the first token. Server throughput includes prompt processing and the initial proposal.

## Step 3: Publish the seeded verification study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the seeded verification investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I documented the worker dispatch, the proof using target draws, the context-tail failure and the experiments needed to validate long generations.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-024 - Seeded target verification with DFlash2 on Qwen4.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `d0f3b6c83ae92e02fc417f31b6c2329ac093393f` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The first long test failed despite good short results. S03 remains in the record with the first different ID.

### What I learned

A fallback can produce matching answers with zero speculative work. The permanent test also checks that rounds occurred.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Review the difference between an accepted input and the next emitted anchor. Check the final callback and request cap independently of the round statistics.

### What should be done in the future

Apply the same position-indexed comparison when a worker admits a second physical slot.

### Code review instructions

Start with `analysis/01-how-native-dflash2-can-preserve-the-target-sampler-at-each-generated-position.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show d0f3b6c83`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
