---
Title: Investigation diary
Ticket: GB10-038
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Evaluate reuse of identical FP8 rows while preserving the existing warp reduction and split planes bit for bit."
LastUpdated: 2026-12-14T12:16:14.389605246-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Constrain an exact FP8 projection experiment before changing the runner

The repeated verification kernel accounts for 1.25–2.36 ms per dense graph. Each token reads the same weight vectors. The reduction order is part of the behavior, since a previous correction needed it to reproduce the ordinary target. I separated bandwidth, arithmetic reuse and exactness tests.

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

**Assistant interpretation** — Continue both the optimized kernel work and the evidence trail, and keep the public comparison current.

**Inferred user intent** — Recover additional target speed with deployable kernels and explicit correctness checks.

### What I did

Joined the GB10-028 graph records with the original per-kernel interval accounting. Wrote the [projection experiment](../scripts/01-bench.cu), staged the untouched production control and [nine candidate variants](../scripts/01-tile.cuh) in `reuse38`, and queued `gb38-bench` behind the existing sessions.

### Why

At width sixteen the charged down-projection time alone is 5.6643% of the graph. Sharing conversions preserves every FMA and can improve throughput without a different target distribution.

### What worked

The 517 dense graph observations have the same 80 + 1 layer pattern for every width. Simple parser and shell checks passed. The new run has its own source tree.

### What didn't work

Treating each token's logical bytes as separate DRAM traffic overpredicts elapsed time. The scalar baseline already benefits from the memory hierarchy.

### What I learned

The speedup bound from eliminating this work entirely is 1.051–1.060×, even before cache effects and launch overlap are considered.

### What was tricky to build

At 260 rows a two-row warp leaves a partial final block. Each extra warp must leave as a unit before dereferencing either weight or scale. The two time orders keep a possible drift visible.

### What warrants a second pair of eyes

Check that every per-lane scalar FMA uses the original 16-value order, especially across the boundary between the two activation vectors. The output stride for the last tap is 256.

### What should be done in the future

Compare hot and streaming medians, then use the launcher tests, sanitizer and a release run for any improvement retained in the library.

### Code review instructions

Read [W01 and W02](02-experiment-log-and-numerical-results.md) before inspecting `q4_hc_down_m1_fp8`, `launch_hc_mix` and [the candidate](../scripts/01-tile.cuh).

### Technical details

The controls are the 128-thread scalar kernel, 8192 columns, two 4096-column splits and exactly 40 registers per lane in the original graph. The reducer rejects duplicates, omitted widths and inconsistent resource records.
