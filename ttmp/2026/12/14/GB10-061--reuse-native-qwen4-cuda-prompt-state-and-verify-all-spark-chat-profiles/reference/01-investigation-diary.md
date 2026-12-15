---
Title: Investigation diary
Ticket: GB10-061
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Preserve reusable prompt state across single-user CUDA chat requests and verify the decision surfaces."
LastUpdated: 2026-12-14T20:14:54.630679866-05:00
WhatFor: ""
WhenToUse: ""
---

## Step 1: Trace the active loaders and reject an inaccurate checkpoint

I traced the reset path upstream and in the deployed tree. Two models needed attention for different reasons. I measured the actual service before editing the native runner.

### Prompt Context

**User prompts (verbatim)**

> we need caching across all models, in case you disabled / m issed that. like, i think that's what base lunaroute does? Also, do we use separate weights than lunaroute-local ? And iirc they also serve a decision model with the same weights?

**Assistant interpretation** — Audit all five serving profiles and close the gaps in cross-request reuse.

**Inferred user intent** — Improve interactive latency without changing the selected weights or the decision behavior.

### What I did

I ran the SSE replay across the five profiles and compared the two scoring APIs. I added two lazy snapshots to native Qwen4 and used Flint's existing checkpoint API before the last chunk.

### Why

A repeat can reuse the final hidden row. An extension needs a state that still agrees with the common token history.

### What worked

The first native build reduced repeated first output to 37.742 ms. The unchanged dense, routed and Inkling profiles already reported hits.

### What didn't work

A concurrent test could not create a CUDA context. The isolated rerun passed. The first candidate also changed a SystemOne probability and the synthetic test disagreed on logits.

### What I learned

Similar text can conceal a different likelihood. The serving adapter determines whether an existing engine even gets an opportunity to restore state.

### What was tricky to build

The draft rings and recurrent state change during generation while earlier global attention rows remain live.

### What warrants a second pair of eyes

Check the cold control with a fresh reset and check that shared scoring cannot overwrite a live chat checkpoint.

### What should be done in the future

Require a matching score and rerun deployment probes.

### Code review instructions

Compare 01-base.txt with 03-candidate.txt, then locate native_prompt_restore in 04-build2.txt.

### Technical details

The baseline is c7f0b78. The first candidate binary digest starts d820a670. See C01 through C03 for the exact runs.
