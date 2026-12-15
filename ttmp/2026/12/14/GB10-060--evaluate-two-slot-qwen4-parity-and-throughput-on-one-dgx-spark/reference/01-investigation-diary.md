---
Title: Investigation diary
Ticket: GB10-060
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Test whether the narrow GB10-031 improvement generalizes to other prompts without changing the ordinary single-user path."
LastUpdated: 2026-12-14T19:21:40.00998056-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Register a fifteen-prompt transfer test for a two-slot arithmetic policy

Two repeated prompts in GB10-031 favored FP32 recurrent state, rowwise HC and an eight-position draft. I registered a separate experiment using independent inputs before considering a change to the default worker.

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

**Assistant interpretation** — Measure the exact-match, memory and throughput consequences of the two-slot intervention on diverse requests.

**Inferred user intent** — Use gains that transfer beyond the original test prompts and keep the one-user path unaffected.

### What I did

I staged the single-device archive at `1336786`, generated cases from the pinned GB10-022 manifest and reused the GB10-031 direct probe. I scheduled the paired runs after the NInfer comparisons.

### Why

The control matrix contains repeated rows. A policy that agrees with those rows can still change other prompts, especially at close logits.

### What worked

The fixture generator preserved all fifteen role lists and the probe parsed. Synthetic checks accepted the intended rates, identified a one-token difference and rejected an incomplete pair.

### What didn't work

The number of distinct prompts is odd. Pairing the final prompt with the first means one observation is repeated. The reducer reports both distinct prompt and per-row counts.

### What I learned

The reference worker uses the same tokenizer and template, and the seeds must vary by generated position without depending on the slot.

### What was tricky to build

The two physical slots exchange assignments on the reverse pass. The reducer must compare each row by pair and original prompt name even after the exchange.

### What warrants a second pair of eyes

Inspect the fixed 128-token worker cap and the difference between a direct generation interval and an HTTP throughput measurement.

### What should be done in the future

Check the slot comparisons before interpreting rates. Any mismatch must remain visible in the transfer report.

### Code review instructions

Start with the exact input JSON hash, `00-cases.py` and `02-run.sh`. Then run `03-check.py` before using the reducer on real data.

### Technical details

Each policy and mode is represented by 4,064 intervals in two slot assignments. These are paired observations across fifteen prompts. The recurrent state differential is 60 MiB for two slots.
