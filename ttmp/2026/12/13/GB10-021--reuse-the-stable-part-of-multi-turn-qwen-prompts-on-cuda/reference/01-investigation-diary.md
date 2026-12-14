---
Title: Investigation diary
Ticket: GB10-021
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Reclaim shared work when a completed assistant turn no longer includes the fresh generation markers."
LastUpdated: 2026-12-13T22:49:13.882863551-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Checkpoint recurrent state while the prompt is still shared

The real cache miss and the routed token disagreement came from different parts of the request. The best tested intervention used an existing prefill boundary and kept rendering intact.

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

**Assistant interpretation** — Reduce repeated work in ordinary model conversations without changing prompt semantics.

**Inferred user intent** — Reuse the integration techniques across dense and routed architectures and keep exact evidence of when state can be reused.

### What I did

I instrumented the existing perf executable with real tokenization and compared cold, fresh split, hit and edited executions. I added one intermediate checkpoint in non-MTP prefill and separated the automatic end-of-generation policy from explicit saves. I added toy and real fixed-seed tests.

### Why

Generation markers disappear in the completed history. The last stable chunk is available at an existing synchronization point. There is no need to divide a matrix into new pieces to make a snapshot.

### What worked

Both models restored 6,144 tokens on the long follow-up and matched fresh greedy and sampled results. Both returned a miss after an earlier edit. The routed 1,063-token test recovered all 16 IDs.

### What didn't work

Restoring 1,043 routed tokens gave only 10 matching IDs. A fresh split at that length reproduced the same disagreement. The problem persisted without any copy operation.

### What I learned

Prefix length and equivalent arithmetic are separate requirements. The bytes of the snapshot can be correct even when the restored suffix selects a different computation.

### What was tricky to build

End states fill two pre-existing slots. On dense devices with only two slots the extra snapshot would be evicted immediately. The routed path saves the boundary instead of automatic end states for long histories.

### What warrants a second pair of eyes

Review the independent explicit-prime test, the source and destination of recurrent copies, both rank commands and the non-MTP condition.

### What should be done in the future

Use interleaved release measurements to quantify latency with the published controls. Consider more snapshots only if a different history actually benefits.

### Code review instructions

Use P01–P04 in the numerical record and compare the two SPLIT lines in each run. Test `tp2_qwen35_parity` with real GPU enforcement.

### Technical details

At 1,024 rows per chunk, six completed groups leave 689 new input tokens on the 6,833-token follow-up. The GPU retains the attention cache. Only the convolution and GDN states are copied.
