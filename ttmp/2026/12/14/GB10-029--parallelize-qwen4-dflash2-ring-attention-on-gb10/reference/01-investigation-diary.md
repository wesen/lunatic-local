---
Title: Investigation diary
Ticket: GB10-029
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Shorten Qwen4 draft attention by splitting the ring across cooperating threads. Confirm the final choices of the independent target."
LastUpdated: 2026-12-14T00:27:38.773213777-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Parallelize the causal draft window

I started with 16 thread blocks doing most of the work sequentially over the key range. The change in `0caab80` assigns two query heads to a block, reads aligned vectors and combines sixteen stable softmax partials. The generic launch remains available to the other supported shapes.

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

**Assistant interpretation** — Measure a structural kernel change and compare both its mathematical result and its application benefit.

**Inferred user intent** — Find improvements that transfer to other low-batch operations while keeping the target's decisions intact.

### What I did

I built and timed scalar, split, vectorized and unrolled CUDA variants. I added the winning geometry to the existing kernel module, selected it at the current dispatch site and added a slot-aware test. I ran memory and synchronization checks, compared the model's token IDs and measured a four-run HTTP pair.

### Why

The GB10-028 trace showed a rising cost with context. Splitting keys and reading each vector once for two query heads offers more parallelism without a global temporary or second kernel.

### What worked

At position 2,048 one call fell from 686.714 to 48.453 µs. The two release builds measured 198.364 and 226.150 tokens/s on the same full request. Their answers match. All 13 required kernel tests and three targeted sanitizer runs passed.

### What didn't work

More groups cost time in the fourfold-unrolled variant. The initial 512-output timing also declined on one pair. Fourteen BF16 elements in the 2,048 probe differ from the serial draft. The target comparison is essential.

### What I learned

A reduction over keys can run in one CTA using a shared maximum, mass and unnormalized output vector for each group. Changing the grouping preserves the real-arithmetic expression while changing floating-point order.

### What was tricky to build

The physical slot follows the ring, while the hypothetical draft rows follow the batch. The left endpoint advances with query index even at the first wrap. The test puts high weight precisely on the keys that leave the window.

### What warrants a second pair of eyes

Check the 16-byte alignment of each load and the half-warp participation mask. Check that the one-ULP test is justified by the positive closed-form reference. The release pair also includes `c0c10d9`.

### What should be done in the future

Recheck other attention shapes using their own head geometry and numerical assumptions. Keep the target's attention arithmetic independent of this draft optimization.

### Code review instructions

Read `git show 0caab80`, then follow K01–05. Run `bash 05-summary.sh` and `python3 06-analyze.py 06-abba.txt` in this ticket's scripts directory.

### Technical details

NVCC 13.0.88, 256 threads per CTA, grid 8 × count × active batches, BF16 input/output, FP32 reductions. The production interface remains `Q4Df2AttnArgs`.
