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
