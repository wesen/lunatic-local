---
Title: Diary
Ticket: DC-013
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Experiment design and reproducibility notes."
LastUpdated: 2026-12-19T22:29:07.12203233-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Check two exact couplings and reject an information leak

Specify the output and machine-state contract that qualifies each policy. Reproduce the two-slot discrepancy and identify the first transition where execution differs.

### Prompt Context

**User prompt (verbatim)**

> how does this align with our starting point / zip / md?
>
> can we augment this and validate / reprouce benchmarks / different approaches from the literature / research to validate how well this works? can this be merged into the tickets you showed?

**Assistant interpretation** — Map the December 19 archive to the current system and make the literature comparisons part of the proposed ticket.

**Inferred user intent** — Establish how much of the research claim is testable with this engine.

**Baseline revision** — `4582fd2` on `research/decoding-compiler`. This step defines the study. The open tasks track implementation and validation.

### What I did

Added `scripts/01-coupling.mjs` using the checked-in calculus. Ran it and `node tools/decoding-compiler/calculus/test.ts`.

### Why

A finite law test distinguishes sampler validity from greedy string equality and performance.

### What worked

All 15 existing tests passed. Two different couplings preserved ordinary completion across all 62 entries. Expected output lengths at the root were 15/8 and 41/12.

### What didn't work

A deliberately chosen post-selection rule changed the root probability to 3/4. The flow check rejected it as required. The two-slot discrepancy remains unexplained.

### What I learned

Individual correctness of two kernels does not license a choice after observing a private draw.

### What was tricky to build

The hit flag carries information beyond the transcript. Test both values, including terminal entries.

### What warrants a second pair of eyes

An exact binary law cannot establish CUDA state equivalence or block verification on an arbitrary vocabulary.

### What should be done in the future

Extend the finite test to the block algorithm and run the independent continuation test at each controlled stop.

### Code review instructions

Run `node scripts/01-coupling.mjs` inside this ticket. Review the joint marginal checks, `seal` and the negative control.

### Technical details

The four-token horizon admits three proposals plus a bonus. Both kernels share the same fair draft marginal. The negative control redraws only on a zero draft.
