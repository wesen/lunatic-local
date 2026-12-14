---
Title: Investigation diary
Ticket: GB10-054
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Review v0.4.8 CUDA and server changes against the measured Spark kernels and keep both pre-integration baselines addressable."
LastUpdated: 2026-12-14T17:27:27.065988849-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Preserve the published v0.4.7 baselines while inspecting v0.4.8

Upstream moved by another eight commits during the measurement campaign. I checked both histories and saved the current branch heads under two additional v0.4.7 names before any integration.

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

**Assistant interpretation** — Review the new upstream release before shipping a result measured against an earlier base.

**Inferred user intent** — Keep the public branch recoverable while learning from each upstream change that affects Spark.

### What I did

Fetched only the public upstream main reference, reviewed the diff, simulated the merge in the object store, verified the historical scan and pushed both snapshots.

### Why

The CUDA code and API handlers changed in the new release. Keeping old experiments pinned makes them interpretable. A new integrated build needs a measured baseline of its own.

### What worked

The tree comparison outside ttmp was empty. The archives returned exactly the original object IDs. No upstream edit changes the native single-slot Qwen4 projection or selection source files.

### What didn't work

A clean textual merge is impossible in four files. Upstream extended the stream driver while the Spark work expanded reasoning parsing. An unchanged signature on one side alone would hide a regression.

### What I learned

The most visible conflicts lie in HTTP and tests. The large CUDA additions concentrate on a different model packaging and parallel configuration.

### What was tricky to build

Preserving both public heads while keeping ticket history out of the code branch requires checking the filtered commit graph as well as the tree.

### What warrants a second pair of eyes

Review the two hashes in [00-freeze.txt](../scripts/00-freeze.txt) and the overlap list in [00-review.txt](../scripts/00-review.txt). Pay particular attention to guard lifetime and delimiters.

### What should be done in the future

Combine cancellation and reasoning, then run the host tests, real device tests and the paired request probes. Keep the main corpus pinned to a named release.

### Code review instructions

Run [00-review.sh](../scripts/00-review.sh) from the project root. Inspect the exact base in A01. Read each conflict before accepting a side.

### Technical details

Public 0.4.7 snapshot branches gb10-spark-v047 and gb10-research-v047. New target 9ce565ee775e8e487afc2bd94ff631d555b9a2e9. Thirteen shared files, four conflicted files, eight conflict regions.
