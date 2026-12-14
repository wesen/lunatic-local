---
Title: Investigation diary
Ticket: GB10-025
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Match the public Qwen4 sampler’s presence term across ordinary and speculative generation."
LastUpdated: 2026-12-13T23:55:11.116164871-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Apply the presence term to the history visible at each position

The public benchmark has a setting our native HTTP path used to ignore. I found its exact meaning in the published source, implemented the generated-only term and compared ordinary and speculative replies.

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

**Assistant interpretation** — Resolve a missing input in the Qwen4 comparison so a performance claim can use equivalent sampling parameters.

**Inferred user intent** — Separate an optimization of the same computation from a benchmark that silently does less work.

### What I did

I pinned the three relevant reference files and the prior HTTP mapping. I added the field to both sampling structs, updated constructors and passed it to the CUDA engine. I implemented first-visible-row bookkeeping and a CUDA logit update before the existing sampler. I added Rust and GPU tests and a five-request HTTP probe. The implementation is `f0225f3`.

### Why

An already generated token is visible to all rows. A token introduced by the proposal is visible to a subset of rows. Recording a single bit before the round would apply the coefficient too early.

### What worked

All 38 component tests passed. Both HTTP engines returned the same five answers, including repeated coefficient changes and a zero control. Each sign changed the baseline.

### What didn't work

The old server treated every coefficient identically. The shared HTTP reducer expected a suite name, so I wrote a narrow comparison for this custom request sequence. It also verifies unchanged input hashes and response usage.

### What I learned

Storing one byte per ID makes duplicate handling simple. The first visible row determines the adjustment for that ID. After verification every surviving stamp becomes one and every exclusively rejected ID returns to zero.

### What was tricky to build

Captured CUDA argument values survive across requests. I used the existing mapped host storage type for coefficients and visibility markers so graph reuse can read a different penalty. The graph distinguishes ordinary sampling, adjusted sampling and greedy selection.

### What warrants a second pair of eyes

Review the public Rust struct literals. Callers constructing these structs now need the new field. The feature covers positive-temperature native Qwen4 CUDA. Other engines still have their original behavior. Inspect slot reset and admission, especially with one active row in a larger slot table.

### What should be done in the future

Run the long public JSONL fixture after the independent fixes for the sampler and QSA transition. Compare the matched profiles and report the scope explicitly.

### Code review instructions

Inspect `stage_presence`, `commit_presence`, `launch_sampled_head` and `q4_apply_presence`. Read `scripts/04-compare.py` then the raw streams. Re-run `scripts/03-tests.sh penalty` in the isolated Spark build.

### Technical details

One byte per token per slot plus one FP32 coefficient. The Qwen4 vocabulary has 248,320 columns. The launch uses the existing 256-thread sampling block to cover contiguous columns, one independent output row per grid y index. The physical slot ID comes from the existing batch mapping.
