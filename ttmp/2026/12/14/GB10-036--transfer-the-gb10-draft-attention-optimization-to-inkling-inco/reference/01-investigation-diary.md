---
Title: Investigation diary
Ticket: GB10-036
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Test if the GB10-029 paired-query attention reduction also helps the noncausal five-layer Inco drafter used by Inkling-2-Mini."
LastUpdated: 2026-12-14T11:57:55.958017656-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Transfer the paired reduction to a noncausal drafter

I revisited Inkling because a measured Qwen4 improvement applies to the same shared CUDA file. The relevant difference is the upper limit of the proposal attention interval.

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

**Assistant interpretation** — Reuse demonstrated engineering work across model families and quantify its benefit before selecting it.

**Inferred user intent** — Find an evidence-based reason to return to Inkling and report where the project stands.

### What I did

I reconstructed all visible addresses, then extracted the causal CUDA implementation into a typed device function with one wrapper per measured geometry. I registered a double-precision comparison, an unchanged-Qwen4 check, live parity and ordered release runs.

### Why

The Qwen4 optimization hides serial softmax dependency by reducing independent groups of keys. The method needs no change to Inco's model or target verifier.

### What worked

The 368 CPU masks matched. The former Qwen4 implementation is recoverable from the preceding source. Existing CUDA helper and entry point patterns cover both shapes.

### What didn't work

The earlier traces ruled out a large short-prompt improvement from this operator alone. A fixed total-length cap of 2,048 also fails the actual noncausal mask.

### What I learned

Inco permits future proposal rows within the block. Its visible context still advances one key per query. The full window therefore contains up to seven additional noise keys.

### What was tricky to build

A key and its value must use the same row in the physical ring. Noise keys use the logical batch row. The test swaps slots and exposes any mistake in either indexing choice.

### What warrants a second pair of eyes

Confirm the grouped-query ratio and noncausal visibility on the current checkpoint. Check output stability for Qwen4 before interpreting an Inco speedup.

### What should be done in the future

Retrieve both jobs, separate elapsed time per round from matches per round, and select or decline the dispatch on complete requests.

### Code review instructions

Read `git show cd98d0b`, `00-masks.py`, `01-generate.py` and the release scripts in order. The original comparison implementations are pinned by source SHA and a revision.

### Technical details

The metadata comes from GB10-002 `00-inputs.txt`. The case-specific sweep starts from the GB10-029 vector prototype. Only the shared paired implementation enters the CUDA crate.

## Step 2: Confirm the long-context improvement and challenge the short result

The paired implementation sped up a full ring by a factor of 8.27. The application measurements varied by input length, and two short direct comparisons were negative. I kept that difference visible and scheduled matched repetitions with the same release binaries.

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
>
> what's the current specs?
>
> give spencs rundown
>
> why do you think ninfer is so much faster?
>
> why does inkling not match? that seems like... maybe a problem (not sure?)
>
> also write a detailed analysis doc as a vault report about the ninfer architecture and how it works and how they are so fast.  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).
>
> which one is better, it's not necessarily vllm, right

**Assistant interpretation** — Revisit Inkling using the head-sharing technique learned from Qwen4 and report the tradeoffs.

**Inferred user intent** — Retain a broadly useful optimization only if whole-request measurements support it.

### What I did

I reduced the hardware test, checked all six original Qwen4 outputs and compared Inco against FP64. I reduced two independent builds and four complete release trials in reverse order, and prepared the repeated binary-search control.

### Why

The small original share of attention on the 39-token prompt limits the benefit of a faster attention kernel. A negative application result there needs checking even if filled-window performance improves.

### What worked

Both parity sets passed, all HTTP controls agreed, long continuations matched ordinary decoding on all 128 positions, and all three compute sanitizer tools reported clean results. The pooled type-panel decode rate rose from 91.795 to 94.925 tokens/s.

### What didn't work

The 128-token short CLI test fell 4.29% and the short SSE median fell 1.47%. The latter changed sign when the order changed. A 37-second CPU-only build overlapped part of the fourth category panel. See A06.

### What I learned

The four-head variant saved six more microseconds per full-window launch at roughly twice the shared storage. Its additional benefit is much smaller than the available gain from the reusable paired kernel.

### What was tricky to build

The per-request cost adaptation selected different work despite equivalent visible output. A kernel benchmark lacks that feedback mechanism. I preserved both per-position metrics and client timing.

### What warrants a second pair of eyes

Check whether fresh direct trials exhibit a consistent regression and confirm that the change in Qwen4 register use has a negligible contribution at service scale.

### What should be done in the future

Run the registered follow-up using the released control files, decide the final scope and publish the report.

### Code review instructions

Read A05 through A07 and rerun `04-reduce.py`. Inspect `05-stats.py` against three inputs, the first measured pair, the reverse order and the fresh control.

### Technical details

The hardware stage completed at 18:29:25 and the full paired trial at 19:16:53 UTC. Raw client records are gzip-compressed with the original uncompressed digest in `04-summary.txt`.

## Step 3: Measure the draft change with the repaired target

The original comparison no longer had a valid ordinary control after the clipping fix. I ran both draft implementations on the corrected target and re-established both HTTP panels from the same ordinary binary.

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
>
> what's the current specs?
>
> give spencs rundown
>
> why do you think ninfer is so much faster?
>
> why does inkling not match? that seems like... maybe a problem (not sure?)
>
> also write a detailed analysis doc as a vault report about the ninfer architecture and how it works and how they are so fast.  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).
>
> which one is better, it's not necessarily vllm, right
>
> fork and push btw, so we don't lose our work
>
> Include the complete ticket history on the public fork too
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results

**Assistant interpretation** — Report verifiable rates and separate the effects of a model fix and a draft acceleration.

**Inferred user intent** — A future change should be tested against the intended reference for its exact arithmetic.

### What I did

Used the GB10-048 builds for serial and paired runs. Saved the ordinary short and category replies from the corrected binary, and added an optional control input to the existing reducer. Re-ran the earlier reduction with its original inputs.

### Why

An ordinary reply is reference evidence for one target configuration. A different target can legitimately generate a different sequence.

### What worked

All 196 corrected-target HTTP cases matched their new controls. The mean of the pooled decode rates rose from 98.01313 to 102.13322 tokens/s. Both long-context follow-ups improved in both launch orders.

### What didn't work

Running the reducer away from the repository root failed to import the earlier script. The old baseline failed on the first short code reply. A09 explains both observations.

### What I learned

Zero of nine short replies and 13 of 40 category replies retained the old digest. This prevents a causal speed comparison across the normalization change.

### What was tricky to build

Preserving the old reduction mattered. I checked its byte equality and left the original evidence untouched.

### What warrants a second pair of eyes

Verify the use of one prompt position for the long follow-up after a speculative round and inspect the category-specific medians as well as the totals.

### What should be done in the future

Retain the shape-specific paired implementation and publish the limits on the short-context benefit.

### Code review instructions

Run the two commands in A09 from the project root. Check all RATE and HISTORICAL rows and the control digest assertion.

### Technical details

Clock times are in UTC. The comparison used the GB10-048 source before the GB10-050 rebase, CUDA 13 and ctx=32768. A06 and A09 measure different target semantics.

## Step 4: Publish the paired Inco draft attention study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the paired Inco draft attention investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I documented the combined attention interval, exact changed slots and resources. I tied the four timed HTTP runs to their own corrected ordinary replies and the earlier ten-pair noise check.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-036 - How paired draft attention changes Inkling inference on a DGX Spark.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `90aa45f9d5ceaf94d7392d6e6c982effafa58c49` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

Internal draft reductions can differ in low bits. Committed generation was checked directly. The four-query kernel had higher resource cost and remains experimental.

### What I learned

Reducing one call from 679 to 82 microseconds affects long responses and has little effect on the original short trace.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Review the causal upper bound, the physical slot selection and the weighted merge. Inspect the 40-reply totals before interpreting any aggregate.

### What should be done in the future

If another attention shape becomes important, profile its graph fraction before reusing the geometry.

### Code review instructions

Start with `analysis/01-noncausal-ring-attention-for-the-inkling-dflash2-proposal-model.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 90aa45f9d`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
