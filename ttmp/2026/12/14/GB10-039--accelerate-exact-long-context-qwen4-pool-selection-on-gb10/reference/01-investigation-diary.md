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
