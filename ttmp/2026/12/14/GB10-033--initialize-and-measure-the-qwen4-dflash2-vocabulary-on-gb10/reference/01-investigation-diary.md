---
Title: Investigation diary
Ticket: GB10-033
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Separate the draft vocabulary initialization defect from its effect on speculative acceptance and optimize the useful rows under the same target."
LastUpdated: 2026-12-14T11:34:41.864686674-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Check initialization before optimizing coverage

I followed the target selection path from the first proposal back through the row loader while the 75-request service run was still occupying the GPU. I found an initialization problem independent of any speed result.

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

**Assistant interpretation** — Look for transferable improvements where the public corpus still costs time. Preserve existing output and report the experiments separately.

**Inferred user intent** — Make a defensible decision about the next engine change, with code and results that a second developer can reproduce.

### What I did

Read `DeviceBuffer::alloc`, `Qwen4DFlash2::load`, `note_tokens_async`, the top-k kernels, and all callers in `qwen4_runner.rs`. I changed the loader and added a rank-partition test. Commit `5fc77bc` contains the production diff. I built a controlled matrix around the existing GB10-024 temporary CLI injection.

### Why

The sampler checks the target, but a poorly initialized proposal matrix can waste verification work. A speed comparison alone would miss the invalid memory read.

### What worked

The host test passed on both scores with a strict order and all scores equal. The Rust syntax probe parsed every variant. The control staged on the Spark matched the original SHA.

### What didn't work

The initial sandbox mount of `/mnt/pico` briefly failed. Direct read-only inspection worked and the regular workspace resumed. The older temporary harness was generated remotely. The durable source is the GB10-024 script, so I referenced that file directly.

### What I learned

Eligibility is already restricted to vocabularies larger than the projected width. The existing gather writes token IDs, so a separate upload of zero-padded IDs is redundant.

### What was tricky to build

The initial static partition must stay byte-for-byte comparable, even though the new code selects the best of the remaining scores. The second partial sort is restricted to the excluded portion of the first partition.

### What warrants a second pair of eyes

Check whether the per-worker ring should persist across resets. Its entries change proposals only. Compare the original static prefix and first-token behavior on the real checkpoint.

### What should be done in the future

Retrieve the trace after the serialized hardware jobs. Compute coverage, ID equality, rounds per token and time per round independently. Repeat only the promising variants.

### Code review instructions

Read `scripts/00-host.sh` first. Check `git show 5fc77bc`, then `scripts/01-arm.py` and the one-time device inspection. Confirm `01-matrix.sh` restores both modified paths in the disposable tree.

### Technical details

Each gather launches one CTA per row. The loader adds one 4,096-row launch on Qwen4, no launch on the fully populated Inkling path. Each feedback probe updates after delivery to the sink. The immediately following proposal was already captured in the previous graph.

## Step 2: Test the complete vocabulary and reduce rounds with two changes

All fifteen task prefixes agree with the ordinary target in every arm. The fastest arm combines the larger prior and feedback. Its contribution to late reasoning still needs measurement.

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

**Assistant interpretation** — Use the existing model architecture to improve the speed of sampled Qwen4 while preserving the target.

**Inferred user intent** — Find a general speed improvement rather than relying only on regular JSON output.

### What I did

I compared all eight processes, checked GPU row contents, reconstructed the ring from the public prompts and matched 7,680 IDs per process. I implemented the combined policy in 738b1c0 and built paired release cases using the previous revision as control.

### Why

Both coverage and projection cost affect time per delivered token. The full vocabulary can win on acceptance while losing on elapsed time.

### What worked

The 61,440-row updated prior measured 106.6683 completion tokens/s versus 97.2747 and 97.2702 on the smaller, fully initialized controls. Every class improved in that screen.

### What didn't work

The original comparison was much slower on its earliest prompts. It cannot support a causal estimate of the initialization speedup. The host-only Rust probe first emitted a warning about a constant no longer needed in the extracted test. I removed that redundant constant.

### What I learned

Code and translation improved much more than the first 512 tokens of math. The 40.703125 MiB GPU increase is only worthwhile if release trials confirm real gains.

### What was tricky to build

Inserting output into the proposal set has a one-round delay because the graph proposes again before returning. I preserved the existing graph and ensured stopped or unconsumed suffixes never enter the update.

### What warrants a second pair of eyes

Review the candidate and repeated controller timing. Confirm stable responses under the held-out seed, and do not conflate acceptance with a speed result.

### What should be done in the future

Run both lengths in opposite orders, recheck the 8,192-token request and integrate the winning policy with long-context work.

### Code review instructions

Inspect V05 and V06, recompute scripts/02-summary.txt, then read git show 738b1c0. The scripts/04-probe.txt comparison explicitly reuses one combined result.

### Technical details

The short screen used 15 prompts, 512 generated IDs each, 7,665 delivered intervals and a full 248,320-token ordinary target head.
