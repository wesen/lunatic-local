---
Title: Investigation diary
Ticket: GB10-045
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Check how often and why Inkling targets differ when both engines consume precisely the same tokens."
LastUpdated: 2026-12-14T13:32:36.678949965-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Measure the first disagreement on a fixed history

The 39 unequal longer responses justify a target check. We have already proved that matching our own unrestricted greedy path cannot by itself identify a reference implementation.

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

**Assistant interpretation** — Compare target scores and numerical options before deciding whether the discrepancy is benign.

**Inferred user intent** — Protect answer correctness without treating vLLM as an authority or dismissing large gaps.

### What I did

I rebuilt the three shorter forced histories and verified the 433/480 count. The Spark ran the same score collector on both historical paths, with the draft taps present and absent, and across all combinations of four optional precision changes. The vLLM controls are queued separately.

### Why

A difference in a single greedy decision can change the rest of an answer. Replacing the chosen predecessor with the archived predecessor at each step makes the next prediction comparable.

### What worked

Mask 15 reproduced all 480 native predictions and the same external disagreement set. Disabling the four conversions removed only one disagreement in aggregate. The evidence includes scores for every position after the initial prefill.

### What didn't work

Turning off the conversions does not produce an unquantized reference. The checkpoint itself contains packed expert weights. The generic secondary-tree staging guard also rejected the primary clone, so I used its existing primary-tree workflow.

### What I learned

The first code disagreement has local odds above 17 to one. The math disagreement is much closer, around 1.14 to one. One blanket explanation would be misleading.

### What was tricky to build

The first token comes from prefill, where this API returns the ID only. I retained its prediction and counted only the remaining 477 positions for likelihood or margin calculations.

### What warrants a second pair of eyes

Review that the prior prediction is associated with the forced history, especially at and after the first divergence. Check the option bits in `01-build.sh` against the native loader.

### What should be done in the future

Inspect the independent unassisted vLLM scores. Compare a distinct arithmetic reference in GB10-046 and explicit answer checks in GB10-047.

### Code review instructions

Run `python3 00-fixture.py` and `python3 03-native.py 01-factors.txt.gz` from scripts. Check the native rank table, mask 0 and 15, and both sources in the CONTROL comparison.

### Technical details

GB10 at 32,768 capacity, 4,096 chunk, TP 1, 53/54/44 prompt tokens and 160 output tokens per case. Logs preserve four scores and two leading IDs without the overhead of exporting full per-token vocabularies to disk.
