---
Title: Investigation diary
Ticket: GB10-028
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Find which operations dominate a verified native Qwen4 round before changing the kernel schedule."
LastUpdated: 2026-12-14T00:17:11.147583404-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Account for the cost of a verified block

The JSONL response already agreed token for token with ordinary decoding. The remaining question was where a useful improvement could come from. I recorded both the amount of target work and the number of useful outputs that work produced.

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

**Assistant interpretation** — Test whether a shorter round or better proposals give the stronger improvement at the current operating point.

**Inferred user intent** — Make every performance claim traceable to an input, a specific implementation, a clock and a correctness test.

### What I did

I captured graph nodes, exported compact traces and matched them to per-round verifier data. A diagnostic build also saved every routed assignment. I profiled the GB10-029 candidate, ran an eight-row control and hashed both relevant upstream source directories at the published revision.

### Why

Kernel rankings over the whole process include initialization and prefill. They conceal the sharp rise in draft attention cost as the sliding window fills.

### What worked

The two traces reconcile 567 and 566 launches. Time attributed to long draft attention dropped from 6.2331 to 0.3346 ms at width sixteen. The eight-row and full-width controls both reproduce the 8,192 target IDs.

### What didn't work

An initial self-overwrite in the temporary harness produced `arams}.rs: command not found`. A later route join failed because Python and Rust format Booleans differently. Both diagnostics and the corrections are in V01–04. Limiting the width to eight reduced throughput from 216.898 to 184.976 tokens/s.

### What I learned

One must compare time per delivered token. The mean expert tile cost is close enough to a simple streaming estimate to motivate improving proposal quality first.

### What was tricky to build

Captured kernels overlap under dependent launch. I charged intervals once in start order, checked the span identity, and measured counting overhead separately by keeping routing diagnostics out of the timing run.

### What warrants a second pair of eyes

Check the use of width, the definition of a committed prefix, the inclusion of the bonus token and the proxy bytes per descriptor. The upstream comparison covers source and published timing only.

### What should be done in the future

Use GB10-029 for numerical checks and production measurements. Test a predictor using committed history in GB10-030.

### Code review instructions

Read the six V entries and replay `02-extract.py` on the optional retained SQLite trace. The smaller exports suffice for `03-account.py` and `04-analyze.py`. Check `06-budget.py` from the repository root.

### Technical details

Nsight Systems 2025.3.2, sm_121a, host-native Qwen4 with DFlash2. The ring implementation is `0caab80`. Profiles and diagnostics live in this ticket and require no telemetry feature in the release binary.
