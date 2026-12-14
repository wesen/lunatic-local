---
Title: Investigation diary
Ticket: GB10-044
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "An implementation-level account of the NInfer Qwen4 DFlash2 path on a single Spark, including measured effects and open performance questions."
LastUpdated: 2026-12-14T13:32:33.948074856-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Trace the published Qwen4 execution path and test its cost assumptions

I tied NInfer’s serving report to the exact Spark code and checked a performance hypothesis with existing, independently recorded route IDs. The experiment connects kernel selection to the number of active tokens in each expert.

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

**Assistant interpretation** — Produce a source-level NInfer architecture article and distinguish measured rates from mechanisms.

**Inferred user intent** — Learn which optimizations transfer to this project and where timing or numerical evidence is still needed.

### What I did

I resolved both revisions by immutable commit and compared the trees. I traced HTTP submission, reservations, graph binding, the draft path, sampling and recurrent commit. I reduced the published tables, checked a probability example exactly and compared the source’s cost feature to local routes. I prepared two charts.

### Why

An artifact supporting FP4 activation calibration does not identify the actual arithmetic at a verification width of eight. Similarly a quoted aggregate throughput cannot identify an individual kernel’s contribution.

### What worked

The source tree IDs matched. The reductions reproduced the reported speeds after rounding. The route reader verified all 22,640 layer observations and every per-token set of eight experts.

### What didn't work

The public web reader did not expose several code pages at their commit URLs. The already cloned Git repository supplied those exact blobs. A direct inference timing still belongs to GB10-040.

### What I learned

The small-batch path can use compensated BF16 activations with NVFP4 weights. The uniform cost feature overpredicts raw distinct experts on local data. Its coefficient is fitted and the model also has an online correction.

### What was tricky to build

The same kernel filename contains paths for one token, sparse groups and large loaded groups. I followed allocation, publication of maximum load and the exact branch instead of inferring execution from a filename.

### What warrants a second pair of eyes

Check the token and column distinction in DFlash2, the probability residual and the caveat that both the external checkpoint and the sample history differ.

### What should be done in the future

Use the publication report as a baseline and compare the same-hardware engine counters when available. Keep acceptance, physical verification cost and service quality separate.

### Code review instructions

Start at `scripts/00-pin.sh`. Check `03-sources.json` against the pinned C++ source and run the two reducers. Review the 49 anchor checks.

### Technical details

Read-only Git archive of c64a4600f plus measurements from 218171ca0. GB10-028 contributes only local observations. Images are derived solely from the saved numerical summaries.
