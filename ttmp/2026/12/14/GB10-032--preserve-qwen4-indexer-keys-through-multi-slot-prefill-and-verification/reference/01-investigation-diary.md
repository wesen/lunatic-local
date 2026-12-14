---
Title: Investigation diary
Ticket: GB10-032
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Keep raw indexer keys distinct until the completed pools consume them, including speculative rows in a physical slot."
LastUpdated: 2026-12-14T10:59:28.724660792-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Retain every indexer key until the pool reads it

The multi-slot audit led to a distinct issue in the sparse-attention index. The old implementation sized the raw key buffer for one compressed group. All raw rows were written before the first group was read. The overlap is provable by index arithmetic, independent of when a generated token might change.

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

**Assistant interpretation** — Treat each significant implementation problem discovered during validation as its own reproducible investigation.

**Inferred user intent** — Retain a reliable long-context path and maintain useful evidence about its storage cost.

### What I did

I reconstructed the simultaneous live rows, measured collisions, added a before-and-after CUDA regression in `a8f2e73` and corrected allocation, admission and row addressing in `4c71f2f`. I staged additional one-slot, two-slot and duplicate-prefill checks using the real checkpoint.

### Why

A capacity of four was safe for one-at-a-time appends. A single prefill launch can write 4,096 keys, and up to three older ones can still be required.

### What worked

The capacity bound avoids every collision in the host sweep. With a 4,096-token chunk the single-slot count decreases by 19.985 MiB. The explicit cost for two slots increases by 39.990 MiB.

### What didn't work

The old two-slot prefill reuses 42 locations in a 46-token launch. Address arithmetic is enough to demonstrate overlap but cannot tell how frequently that affects model responses.

### What I learned

The allocation and the compressed scale array have independent extents. The dispatch already has the address of both the first scale and the first packed code, so the kernel can recover the common scale offset.

### What was tricky to build

A rejected prediction may have overwritten a later row of its own group. Recomputing only the next requested keys must preserve the committed part of that group.

### What warrants a second pair of eyes

Review the interval proof, the packed-pool pointer offset and the context-admission calculation. The CPU probe quantifies allocation bytes. GPU checks are still scheduled.

### What should be done in the future

Compare the prior and patched GPU tests and every production pool byte once the long benchmark and GB10-031 controls release the device.

### Code review instructions

Review `git show a8f2e73` and `git show 4c71f2f`. Run `00-addresses.py` and follow I02–03 for GPU reconstruction.

### Technical details

The implementation shares the original raw-key buffer type and existing admission code. No argument layout changes were needed. Checks use identical policy and one GPU at a time.
