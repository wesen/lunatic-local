---
Title: Diary
Ticket: DC-010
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
LastUpdated: 2026-12-19T22:29:58.982128631-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Make device continuation conditional on measured idle time

Measure the removable delay in the existing DFlash graph before building GPU-resident control. Make a negative result a complete E4 outcome.

### Prompt Context

**User prompt (verbatim)**

> how does this align with our starting point / zip / md?
>
> can we augment this and validate / reprouce benchmarks / different approaches from the literature / research to validate how well this works? can this be merged into the tickets you showed?

**Assistant interpretation** — Map the December 19 archive to the current system and make the literature comparisons part of the proposed ticket.

**Inferred user intent** — Establish how much of the research claim is testable with this engine.

**Baseline revision** — `4582fd2` on `research/decoding-compiler`. This step defines the study. The open tasks track implementation and validation.

### What I did

Mapped the DFlash acceptance and graph entry points to E4. Checked both the original chapter and ZIP design note.

### Why

The original plan conditions device control on profiling. A broad kernel compiler would answer a different question.

### What worked

The DC-003 reanalysis exposed a native control mean of 73 ns per round and preserved all 90 target sequences.

### What didn't work

No exposed idle interval can be derived from that stopwatch. Graph parity alone does not quantify removable time.

### What I learned

A 3% throughput improvement needs at least 2.91% of elapsed time to disappear for fixed output.

### What was tricky to build

Do not add overlapping GPU and CPU spans. Establish the causal predecessor first.

### What warrants a second pair of eyes

Cancellation budget and graph misses must be identical in the comparison.

### What should be done in the future

Collect the timeline before deciding whether to implement a bounded device choice.

### Code review instructions

Read `run_df2_round` and `launch_df2_round`. Repeat DC-008's `02-compare.py` before profiling.

### Technical details

One GB10 is sufficient for a local bound. It cannot reproduce a multi-GPU MPK claim.
