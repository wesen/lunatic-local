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
