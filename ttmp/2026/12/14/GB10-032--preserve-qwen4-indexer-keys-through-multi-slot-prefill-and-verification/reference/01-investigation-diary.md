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

## Step 2: Locate a partial group left by an API transition

I checked the synthetic overlap and the actual checkpoint separately. The latter caught a second flaw in my original choice of a control. All generated tokens matched despite large internal differences.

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

**Assistant interpretation** — Keep the first failure visible and test the actual state before claiming a fix.

**Inferred user intent** — Produce reliable broad coverage that future model work can use.

### What I did

Reproduced a mismatch at byte 64, ran all 14 Qwen4 GPU tests and three sanitizer tools on the fix. I saved 24 compact pool snapshots at three lengths and compared complete groups and scales after prefill and after 16 more steps.

### Why

The indexer can be wrong without changing the next sampled token. Comparing only generated text hides this failure.

### What worked

Fixed one-slot and two-slot bytes agree in all six observations. The control also matches exactly on one-slot prefill. The old two-slot run disagrees in 1,268,276 of 1,331,200 bytes at length 4,099.

### What didn't work

I had used the old one-slot worker as the reference after stepping. It changed the addressing rule when entering the batch API. The original comparison therefore failed after 46 prompt tokens plus 16 steps.

### What I learned

The one-slot mismatch occupies the same single incomplete pool in all ten layers. Ordinary prefill and subsequent calls must share a modulus, even if the request stays on the same physical slot.

### What was tricky to build

FP8 values and FP16 scales are contiguous in two separate regions. I reconstructed a logical group before comparing the affected indices.

### What warrants a second pair of eyes

Check the separate full serial run against both patched paths. The bad old post-step assumption and its assertion are preserved so a reviewer can repeat the failure.

### What should be done in the future

Run the old serial path through generate_stream with the same inputs, then compare its saved bytes to the corrected worker. Include any residual difference in the report.

### Code review instructions

Follow I04 through I06 and inspect the original 02-compare.py condition and 03-localize.txt. Digest checks run before any numerical comparison.

### Technical details

Each layer stores 128 code bytes and two scale bytes per group. The first differing original one-slot groups were 11, 512 and 1024. The remaining groups agreed.

## Step 3: Establish an independent reference without a pointer-table transition

I replayed the old one-slot engine using its original serial API for the entire generation. This avoids the incorrect assumption that a single active slot always means the scalar layout.

### Prompt Context

**User prompts (verbatim)**

> commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> also make sure to rebase or so, then continue
>
> ok, and also look at what changes we got when rebasing and how that influences our optimization work / if there are things we can learn or need to address
>
> where are we at, and what's the current benchmarks / results
>
> ok, what is needed before we call this done?

**Assistant interpretation** — Close a state-correctness question before relying on batched timing or a new sparse selector.

**Inferred user intent** — Keep the evidence for the state and the visible output separately.

### What I did

Collected three independent serial snapshots using the earlier binary tree. I verified all source hashes and inputs, compared each copy with the four histories in the previous trial, and added I07.

### Why

The previous post-step comparison had discrepancies on the very path it used as the reference. We needed an execution which never changed its raw-address formula.

### What worked

Both repaired layouts matched a total of 2,026,700 reference bytes each. All 17 generated IDs matched at all three lengths.

### What didn't work

The original one-slot batch call still differed by 1,250 to 1,273 bytes. Comparing token choices alone would have missed both problems.

### What I learned

Every initial prediction follows prefill and every subsequent prediction consumes a previous token. With 17 predictions, exactly 16 newly appended rows enter the pool calculation.

### What was tricky to build

Changing only the caller was necessary. Switching back to the same API would use the addressing behavior under investigation.

### What warrants a second pair of eyes

Confirm that the old serial runner never invokes `step_batched_slots`. Review the equality of FP8 code and FP16 scale bytes separately from numerical quality of the full model.

### What should be done in the future

Retain the serial snapshot reference while examining residual multi-slot differences in GB10-031. Test any smaller storage design at both prompt boundaries.

### Code review instructions

Start with `00-probe.rs` and `02-read.rs`. Compare the three `SERIAL` records to `04-serial-check.txt`. Confirm the body of `q4_qsa_pool_update` in `4c71f2f`.

### Technical details

One CPU client, GB10, 8,192-token configured context, 4,096-token chunk, BF16 state, greedy, no drafter. Tested the short input and the two partial-pool boundaries.

## Step 4: Publish the Qwen4 raw key lifetime study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Qwen4 raw key lifetime investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

Published the capacity derivation, the pointer transition defect, the isolated synthetic case and the complete serial checkpoint comparison.

I wrote `Projects/2026/12/14/PROJECT REPORT - GB10-032 - Why Qwen4 must retain unpooled keys across an entire CUDA append.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `71d767b9b161ac04e6ee43b62aa28ea7ecb025ae` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

Token identity on this short continuation did not establish state correctness. Full model snapshots covered one and two slots.

### What I learned

Compare the true serial API to a one-slot batch call before treating the latter as a reference.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Check the pool and scale addresses after a pointer-table transition and distinguish a 17-token response from 16 additional cache writes.

### What should be done in the future

Keep the pooled-state test with later batch and selection experiments. Investigate other numerical batch differences in GB10-031.

### Code review instructions

Start with `analysis/01-correct-per-slot-key-pooling-for-qwen4-sparse-attention-on-gb10.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 71d767b9b`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report entered the vault commit.
