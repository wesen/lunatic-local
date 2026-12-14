---
Title: Investigation diary
Ticket: GB10-030
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Measure whether the native Qwen4 suffix table can exploit repeated spans with predictable differences while preserving independent verification of every token."
LastUpdated: 2026-12-14T00:44:14.32393895-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Use committed history to propose regular token sequences

The CUDA trace showed that an additional committed token per step could be more valuable than a small expert-kernel improvement. I evaluated a history predictor on ordinary target IDs before changing the runner. The experiment changes proposals only and checks every output with the original target.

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

**Assistant interpretation** — Find a transferable improvement on the most comparable published workload and show how much of the gain persists elsewhere.

**Inferred user intent** — Separate architecture-level progress from effects peculiar to a prompt or a measurement clock.

### What I did

I pinned the 8,192-token reference, produced shorter and mixed controls, replayed proposal alternatives at fixed recorded anchors, then built the selected variant and ran ordinary target comparisons, two CPU tests, six CLI parity cases and a four-trial ABBA comparison. I committed the engine change in `d57cf0b`.

### Why

Many recent positions agree exactly while a few fields change. The existing history lookup needs an exact suffix match and preserves all learned proposals. The extension can sometimes do better by using agreement between previous aligned rows.

### What worked

The 32-token, 24-match policy with replacement only on stable first-block fields gave +971 positions in the calibration replay. Live 8,192-token decoding required 637 rounds rather than 939, with all IDs equal. The paired short JSONL measurement increased by 38.873%.

### What didn't work

Copying the entire prior record at selected periods lost 527 positions in the fixed-anchor test. The six non-JSONL cases together moved just +0.282%, with opposite signs by pair. One missing script interrupted staging before the production client check. I restored it from GB10-024 and repeated successfully.

### What I learned

The first seven proposals always have a learned estimate. Changing them needs stronger evidence than filling the remaining eight positions. Token ID arithmetic only proposes a hypothesis, with no semantic guarantee.

### What was tricky to build

Both the pinned buffer and the per-layer embedding input must describe the same row, even when the attention budget reduces a wide proposal to eight or fewer rows. The history includes the anchor. A new request clears it.

### What warrants a second pair of eyes

Inspect the bounded search on irregular long outputs, the three-period indexing at the shortest history and the use of the original sampler after disagreement. The calibration trace and the longer continuation share a prompt.

### What should be done in the future

Complete the independent HTTP trial against the preceding release. Use the full corpus to determine what can be claimed outside repetitive output.

### Code review instructions

Read `git show d57cf0b`. Run `python3 02-replay.py`, `python3 03-combine.py`, `python3 03-tail.py` and `python3 05-compare.py 05-paired.txt`. Compare all reported IDs with C01.

### Technical details

The prefix scoring model includes the matching anchor as the accounting equivalent of the target's final token. Prospective results must use live elapsed time. All six CLI controls and four mixed trials passed.
