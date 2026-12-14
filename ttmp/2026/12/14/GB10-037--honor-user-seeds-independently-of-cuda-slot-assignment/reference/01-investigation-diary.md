---
Title: Investigation diary
Ticket: GB10-037
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Keep the caller's RNG seed when assigning a request to a CUDA slot, and distinguish seeded sampling from floating-point batch effects."
LastUpdated: 2026-12-14T12:06:44.536056869-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Preserve the caller's seed before touching sampler kernels

The live comparison between serial and simultaneous requests prompted an audit of the settings passed to CUDA, before making a numerical claim about any GPU kernel.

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

**Assistant interpretation** — Determine what part of the apparent batching difference comes from the scheduler.

**Inferred user intent** — Report reproducible sampling behavior and leave the numerical batch experiments interpretable.

### What I did

I inspected the HTTP parser and both Rust conversion sites. I replaced the duplicated conversions with the shared private `cuda_sample` function in `62c176a`. I tested the two admission expressions directly and prepared an instrumented HTTP replay.

### Why

The parser supplies a per-request seed. A second perturbation at scheduling time changes an explicit input, including on a multi-slot worker serving one sampled request.

### What worked

Two host tests passed. All 18 measured assignments now preserve the original seed. The three sampled identities and all fourteen requests were prepared in the dry run.

### What didn't work

The control did not preserve any tested seed. Two same-seed requests could appear to disagree even if their CUDA logits were identical.

### What I learned

A duplicate prompt can share model evaluation without sharing a sampling parameter. Existing workers already pass separate configurations for the followers.

### What was tricky to build

Sending the requests in a defined order is insufficient to establish which slot the server actually selected. The server must report both values at admission.

### What warrants a second pair of eyes

Review preservation of zero and wraparound inputs, and check the per-token progression on the active state. Neither greedy nor single-user sampling requires a new policy.

### What should be done in the future

Compare the admitted values and generated digests after the Spark jobs. If they diverge with unchanged seeds, record the first output difference and investigate batch arithmetic independently.

### Code review instructions

Use `git show 62c176a`, then the original and candidate expressions reproduced in `scripts/00-host.sh`. Inspect `01-run.sh` to confirm no tracing remains in production.

### Technical details

The old scheduler XORed slot-plus-one with a position-dependent constant and multiplied by a second constant using wrapping arithmetic. That transformation is absent in the shared conversion. The target's absolute-position generator remains intact.
