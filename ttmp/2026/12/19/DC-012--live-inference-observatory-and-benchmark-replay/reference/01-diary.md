---
Title: Diary
Ticket: DC-012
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
LastUpdated: 2026-12-19T22:30:18.402641566-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Define a replay record that exposes experiment confounders

Connect operator-visible events with experiment records so a reviewer can reproduce both an aggregate benchmark and the first divergent decision.

### Prompt Context

**User prompt (verbatim)**

> how does this align with our starting point / zip / md?
>
> can we augment this and validate / reprouce benchmarks / different approaches from the literature / research to validate how well this works? can this be merged into the tickets you showed?

**Assistant interpretation** — Map the December 19 archive to the current system and make the literature comparisons part of the proposed ticket.

**Inferred user intent** — Establish how much of the research claim is testable with this engine.

**Baseline revision** — `4582fd2` on `research/decoding-compiler`. This step defines the study. The open tasks track implementation and validation.

### What I did

Compared the existing queue format with the DC-008 flood and the first DC-011 cross-workload pilot.

### Why

A dashboard must preserve enough information to challenge the comparison displayed.

### What worked

DC-008 separates hits, grouped work and event loss. The benchmark reducer detected cache imbalance in all 26 initial blocks.

### What didn't work

First-run full prefix hits differed between stock and attached policies, obscuring policy cost. The route records currently aggregate over a request.

### What I learned

A recording needs a workload, cache state and a loss counter even when final outputs agree.

### What was tricky to build

Independent readers consume each other's queue entries. Use one recorder with read-only replay.

### What warrants a second pair of eyes

Ensure time and identity joins never fabricate a missing per-launch sample.

### What should be done in the future

Start with independent aggregate replay and add the live view to that record format.

### Code review instructions

Compare the DC-011 reducer to the two recorded panels, then exercise a deliberately backlogged queue.

### Technical details

The benchmark spans HTTP request to response. Inter-token p95 needs timestamped deliveries and cannot be inferred from total time.
