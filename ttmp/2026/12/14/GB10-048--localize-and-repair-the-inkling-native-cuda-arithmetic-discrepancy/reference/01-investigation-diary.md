---
Title: Investigation diary
Ticket: GB10-048
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigate the 752 of 860 native agreement result in GB10-046 using matching operator inputs and controlled interventions."
LastUpdated: 2026-12-14T14:23:30.875723327-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Localize the first large operator error and correct scale-before-clip semantics

The reference agreement gap was reproducible with every optional FP8 conversion disabled. I temporarily instrumented a disposable tree on the Spark. The 44-row prefill and four forced rows isolated the attention clipping operation. The original CUDA test oracle had repeated the same ordering error. The fixed kernels pass the new device case and the model-level replay.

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

**Assistant interpretation** — Find out if disagreement is normal or signals incorrect execution. Test a concrete correction before naming a cause.

**Inferred user intent** — Require independent evidence before declaring either engine a better implementation.

### What I did

**Commit (code)** — `cd83701`. I compared the intermediate tensors over 48 visits, created a two-head regression that failed on the old code and changed the common CUDA helper, standalone kernel, fused preparation and CUDA test oracle. I reran the original histories.

### Why

Our independent scalar model already had a precise calculation. Correcting the kernel while leaving two other implementations with a conflicting order would make future regressions difficult to detect.

### What worked

The isolated test produced −6 before the patch and −3 after. All 45 CUDA cases passed. The full forced-history default improved from 752 to 816 of 860. Mask 0 reached 828 and the comparison prompt scorer reached 827.

### What didn't work

The default still differs from the FP32 candidate on 44 prefixes. Passing easy tasks does not settle the fidelity question.

### What I learned

An internally consistent CUDA test oracle can preserve the same incorrect mathematical assumption as a CUDA kernel. Inputs that cross the threshold distinguish the implementations.

### What was tricky to build

Transient buffers are reused across stages. I collected them before the next launch could overwrite them, then replaced computed outputs with the observed values one boundary at a time. I kept the free pass as a separate measurement.

### What warrants a second pair of eyes

Check the reduction participation in `ink2_clip_head` and distinguish model-level errors from BF16 rounding. In particular only warp zero executes the short relative projection.

### What should be done in the future

Confirm the per-stage reduction after repair, repeat answer tests, rebuild optimized releases and quantify the value and cost of retaining optional FP8 conversions.

### Code review instructions

Read `crates/model/src/inkling.rs::l2_clip` first. Compare `crates/cuda/tests/kernels_smoke.rs` with its prior failing result in `03-red.txt`. Read the kernel diff in `cd83701` and run `03-test.sh` on a disposable GPU tree.

### Technical details

The input, intervention, SHA-256s, job times and counts are in A01–A05. The scripts include every injector, GPU entry point and analysis program. `05-compare.py` accepts the original experiment log as a zero-change control.
