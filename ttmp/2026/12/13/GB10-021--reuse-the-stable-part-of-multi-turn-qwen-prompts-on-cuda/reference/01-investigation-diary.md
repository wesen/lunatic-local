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

## Step 2: Measure two turns in each order with the release server

Both models can recover a common checkpoint under the actual HTTP rendering. I compared the last pre-change release with the next full release and kept both directions of test order.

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

**Assistant interpretation** — Verify user-visible benefit from retaining the shared part of a long conversation.

**Inferred user intent** — Measure first-event and complete latency under identical client histories and keep control evidence.

### What I did

I used the common loopback service harness and a fresh process for each two-turn trial. I paired by family and order, checked all response digests and rendered a chart from the resulting table.

### Why

Fast recovery in a direct harness alone does not show whether chat rendering, server state and telemetry permit the same reuse.

### What worked

Both revised trials restored 6,144 positions. Whole follow-up response times fell from 1,603 to 295 ms for dense and from 1,980 to 354 ms for routed, with the requested numbers unchanged.

### What didn't work

Cold routed results varied by hundreds of milliseconds between the two original runs. I attributed no first-turn gain to reuse.

### What I learned

The measured saving was concentrated before the first nonempty event. The rest of the six-token stream changed little.

### What was tricky to build

The two binaries differ in unrelated CUDA work. I inspected the Qwen35 file history separately and kept the earlier controlled fixed-ID tests beside the service measurements.

### What warrants a second pair of eyes

Review automatic saves when an earlier prefix is shorter than a complete prefill chunk, and verify explicit priming remains intentional.

### What should be done in the future

Use additional independent conversation lengths to estimate performance away from the measured 6,833-token request.

### Code review instructions

Inspect `05-abba.sh`, rerun `05-reduce.py` and compare P05 with the tables. Regenerate the chart using P06.

### Technical details

The old and new release binaries begin `fc30cf2d` and `e29e9984`. The 6,801-token common prefix is longer than the 6,144-token saved state.

## Step 3: Publish the Qwen conversation cache study

The go-go-parc report brings the engineering result and its limits together. The ticket retains the runnable procedures and machine-readable evidence.

### Prompt Context

**User prompt (verbatim)**

> after each ticket completed,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
> Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Present the Qwen conversation cache investigation in a form a new engineer can review independently.

**Inferred user intent** — Retain the inputs, comparison method and follow-up criteria for future work.

### What I did

I compared stable chunk and end-of-prompt checkpoint policies. I explained causal state ownership, reported the fixed-length disagreement and linked both GPU probes and the repeated server measurements.

I wrote `Projects/2026/12/13/PROJECT REPORT - GB10-021 - Restoring a Qwen conversation at a stable prefill boundary.md`, checked the vault diff, committed the named note and verified the pushed branch.

### Why

Separate the explanation needed to interpret the experiments from the logs needed to repeat them.

### What worked

Vault commit `53aebfc7cf87169157ade5a3758f268e96e79546` reached origin/main. The article text, metadata, file links and diagrams passed the local checks.

### What didn't work

Two runs per release and a fixed short response establish the measured result on this conversation. They leave shorter prefixes and competing requests for later study.

### What I learned

The next user message can share thousands of IDs without preserving the four final generation markers of its predecessor.

### What was tricky to build

The repository and vault have independent histories. I checked the article body against the ticket text and verified the remote commit directly.

### What warrants a second pair of eyes

Review the existing prefix-slot ownership test and the explicit priming API independently of automatic saves.

### What should be done in the future

Carry the same distinctions into future draft checkpoints and samples of shorter prompts.

### Code review instructions

Start with `analysis/01-keeping-qwen-recurrent-state-at-the-last-reusable-prompt-chunk.md`. Follow the experiment record and inspect the cited raw results. In go-go-parc, use `git show 53aebfc7c`.

### Technical details

Vault HEAD and the remote main reference agreed at verification. Only the named report and its figure entered the vault commit.
