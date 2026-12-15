---
Title: Investigation diary
Ticket: GB10-043
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Ensure the native CUDA runner accommodates batched DFlash2 even with small prefill chunks, and reduce excess allocations for small services."
LastUpdated: 2026-12-14T13:11:24.446069018-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Derive a common row count from the largest actual call

I found a mismatch between per-prompt chunk size and aggregate verification width while evaluating the cost of storing multi-slot recurrent state. Changing the capacity at allocation time preserves the worker's requested prompt partition.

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

**Assistant interpretation** — Follow the multi-slot verification evidence into memory safety and actual memory cost.

**Inferred user intent** — Support useful concurrency without silently changing outputs, consuming unnecessary memory or leaving narrow configurations untested.

### What I did

Created GB10-043 before editing the worker. Enumerated all supported active counts, tied launch width and allocation together in 3a33c26, and scheduled matched runs with a safe old-code control.

### Why

The full batch is processed before the accepted count is known. Limiting the number of accepted tokens cannot protect scratch written earlier.

### What worked

The host test compiled from the actual function and passed. The diagnostic parser accepts consistent synthetic records and rejects a changed token and an insufficient allocation.

### What didn't work

The original allocation failed the arithmetic bound at five slots and sixteen rows with a 64-row chunk. No old binary was deliberately sent an oversized batch.

### What I learned

A large per-layer allocation can coexist with an undersized trunk. Each has a different lifetime and maximum shape.

### What was tricky to build

The first eight proposed rows precede the history extension. A second launch must read the state left by accepting part of an extended block.

### What warrants a second pair of eyes

Check that the recorded allocation excludes trunk changes from comparing different chunks. Inspect the final call of each triplet for evidence of a bad prior commit.

### What should be done in the future

Measure the compiled allocation lengths on the Spark, verify all IDs including the maximum supported batch and use the real freed space when evaluating FP32 state.

### Code review instructions

Start with 00-rows.py, then the diff in 3a33c26. The instrumented CLI controls only the proposal width and checks capacity before calling the model.

### Technical details

At two slots the arithmetic estimate is 1,736,935,680 bytes saved. The 64-slot, 16-row maximum remains 1,024 verification rows.

## Step 2: Retain the short-chunk failure and separate allocation from arithmetic

The default chunk reproduced all 2,026 returned IDs across the old and new verification allocations. The extra condition comparing against a 64-row chunk failed. I kept the failure, traced the first different length and registered two controls.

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

**Assistant interpretation** — Require evidence that reduced scratch preserves outputs and investigate an explicit test failure even when the main allocation comparison passed.

**Inferred user intent** — Avoid shipping a memory optimization on the strength of a size estimate alone.

### What I did

Collected all nine device runs, reran the strict comparison and extracted its parser for a separate prefix analysis. Prepared isolated repeats with the split-K projection disabled and with known third-step proposals.

### Why

Changing allocation capacity and changing launch selection can both affect the same result. Holding the chunk constant isolates the allocation decision.

### What worked

All return vectors, positions and widths matched at 2,048. The byte savings were 1,736,935,680 at two slots and 1,570,284,032 at eight. The maximum case retained its full allocation.

### What didn't work

At chunk 64 the third round returned a different number of IDs for every active count. The strict historical test exited nonzero and the [transcript](../scripts/03-failure.txt) is preserved.

### What I learned

A speculative verifier can return a different length without having emitted a single different token among the overlapping positions. The remaining continuation requires its own proof.

### What was tricky to build

The forced proposal must write both the mapped verifier input and the host-side IDs for PLE. The ordinary width-eight path assumes the draft already populated the device input.

### What warrants a second pair of eyes

Check the prefill dispatch condition and the comparability of prompt, anchor and history. The new analysis leaves the original strict assertion intact.

### What should be done in the future

Determine whether fixed candidates or disabling the projection split resolves the difference. Report the smallest supported chunk separately.

### Code review instructions

Follow B04–B05, run [04-chunks.py](../scripts/04-chunks.py) and inspect [04-force.py](../scripts/04-force.py). Compare each controlled run against its own unmodified reference.

### Technical details

2, 8, 64 configured slots. Active counts include 5, 9, 16, 32 and 64. Each case used widths 8, 16 and 8. At matched chunk the comparison covered 4,352 forward rows.

## Step 3: Control the third proposal block and identify the chunk-dependent projection

The scratch patch kept every returned token unchanged at a common chunk size. A separate control explains why changing only the chunk could change an answer even with the same candidate tokens.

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

**Assistant interpretation** — Compare the actual CUDA buffers, then distinguish a memory problem from a change in numerical dispatch.

**Inferred user intent** — Keep the smaller allocation only if it preserves the verified default behavior.

### What I did

I reran the matrix with HC down splitting disabled, then forced the same third candidate block on both host and device. I preserved the failure from the original strict reducer and wrote a diagnostic that reports where each pair diverges.

### Why

The ordinary draft changes across settings. A comparison with the same proposals directly tests whether a changed verifier result could still occur.

### What worked

The smaller verification tensors matched the original allocation at chunk 2,048 on all seven batch sizes. Disabling the split matched across chunks too.

### What didn't work

With identical candidates the final committed token differed on two of seven sizes. The minimum chunk accepted 14856 where the default chose 18904.

### What I learned

The HC down launch depends on the space intended for prompt processing. A switch in the number of partial sums changes the arithmetic even for a 46-token prompt.

### What was tricky to build

Only replacing the host vector would leave stale proposal IDs in device memory. The experiment updates both sources and checks the anchor.

### What warrants a second pair of eyes

Inspect `04-force.py` and `04-chunks.py` against the original code. A prefix match up to the shorter sequence cannot establish full output equality.

### What should be done in the future

Test the partial-buffer sizing and launch policy together in GB10-058. Preserve the full-size upper bound for 64 slots.

### Code review instructions

Read B04 for byte counts, then the opposite controls in B06. Check `3a33c26` separately from `8b837d6`.

### Technical details

Trials used a 46-token prompt, verification widths 8, 16 and 8, configured slot counts 2, 8 and 64, and active groups 2, 8, 5, 9, 16, 32 and 64.

## Step 4: Publish the Qwen4 verification capacity study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Qwen4 verification capacity investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I related the batch dimensions to the draft commit and target scratch buffers, reconstructed the measured bytes and documented the round following the forced extension.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-043 - Sizing Qwen4 verification buffers from reachable batch shapes.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `1dd443e40a13a01ac8ddcb1417f0db4be9c6bac9` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

The first cross-chunk discrepancy was retained and separated from the same-chunk memory result.

### What I learned

Configured capacity and launch shape affect different allocation terms. Both must enter the proof.

### What was tricky to build

The older target could not safely execute every minimum-chunk combination. The comparison uses a common feasible capacity and an independent static enumeration.

### What warrants a second pair of eyes

Check that the maximum batch formula reaches 1024 rows at 64 slots and keeps the single-sequence stride. The byte counts exclude the KV cache.

### What should be done in the future

Use the independent GB10-058 comparison for the cross-chunk numerical question.

### Code review instructions

Start with `analysis/01-how-qwen4-sizes-batched-speculative-rows-and-controls-peak-memory.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 1dd443e40`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
