---
Title: Investigation diary
Ticket: GB10-058
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Keep the GB10 Qwen4 batched decode reduction independent of a prefill-only buffer limit."
LastUpdated: 2026-12-14T18:51:06.090792139-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Decouple the HC down reduction from prompt capacity

With an identical third proposal block the native verifier could still disagree across two prompt chunk sizes. I used the default reduction as the reference for the single-device Spark batch and reserved the partial output needed to keep it.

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
>
> how much until we're good enough?

**Assistant interpretation** — Repair the new chunk control failure without giving back the memory savings from GB10-043.

**Inferred user intent** — Make chunk tuning independent of the arithmetic of the tested multi-slot batch.

### What I did

I wrote the shape test, captured a failing 32-row example, implemented `8b837d6` and reran the host checks. I then staged two archived builds with the same probes and an inverse patch isolating the change.

### Why

At the default chunk four partial sums fit to 512 rows. An extra buffer capped at 2,048 small rows is much cheaper than reserving the entire output vocabulary for every slot.

### What worked

Both extracted host tests passed after the change. The Spark crate also passed the same two native tests before building the instrumented binaries.

### What didn't work

The previous criterion at 32 rows selected one split for the minimum chunk. A Git patch check from inside a nested directory was insufficient to confirm the path, so the script verifies the complete file digest after applying it at the archive root.

### What I learned

The capacity of a temporary partial product can set its floating-point reduction order even for requests shorter than either chunk.

### What was tricky to build

I retained the separate rowwise path for single-slot verification, the ordinary prompt dispatch and the previous limits on other hardware. Only a non-sharded multi-slot SM121a worker uses the new ceiling for a batch.

### What warrants a second pair of eyes

Check the three calls to `launch_hc_mix` and the partial allocation. A single caller using a different limit would weaken the reasoning about the buffer bound.

### What should be done in the future

Verify every observed step, returned vector and allocation against the reference and check that the old implementation still reproduces its failure.

### Code review instructions

Read H01 and the red and green transcripts. Then compare the inverse patch and the two source object IDs enforced by `01-trial.sh`.

### Technical details

HC uses 260 float values per partial on this model. The ceiling costs at most 2,129,920 bytes of storage, including the part that already existed.
