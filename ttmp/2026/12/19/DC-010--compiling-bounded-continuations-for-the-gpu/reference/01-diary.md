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

## Step 2: Specify the host delay measurement

Measure the host delay that a GPU continuation could remove and decide whether to build it.

### Prompt Context

**User prompt (verbatim)**

> Ok, reate all the tickets, for each (use subagents if appropriate) Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
>
> then do 9 13 14 12 .
>
> ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Produce the DC-010 intern guide and deliver it to reMarkable.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — Guide delivery and ticket organization only.

### What I did

I traced the graph boundary, feature reads and the distinction between an on-CPU timer and exposed GPU delay. The guide explains how to derive a study decision from the removable fraction.

### Why

A new contributor needs a reproducible test and a clear boundary between measured evidence and proposed changes.

### What worked

Native compiler replay covered 111 decisions. The archived DC-003 comparison preserved 90 raw output identities. Neither measurement establishes an E4 speedup. The source references, local links, ticket metadata and fenced examples passed review.

### What didn't work

The recorded 73 ns mean policy section excludes device synchronization and other host work. It cannot bound the inter-launch gap.

### What I learned

Measure the host delay that a GPU continuation could remove and decide whether to build it.

### What was tricky to build

The implementation has to separate existing observations from the proposed experiment. Trace exposed host delay, GPU idle time and graph coverage for identical warmed decisions, including cancellation work.

### What warrants a second pair of eyes

Check timer domains, concurrency and overlap before subtracting host duration from the critical path.

### What should be done in the future

Collect warmed matched traces and apply the feasibility criterion before attempting a device continuation.

### Code review instructions

Start at [the guide](../design-doc/01-implementation-guide-for-compiling-bounded-continuations-for-the-gpu.md). Cross-check its worked example against the files in RelatedFiles. Check timer domains, concurrency and overlap before subtracting host duration from the critical path.

### Technical details

Cloud receipt from `remarquee upload bundle` with a depth-two table of contents. Physical device synchronization was not checked.

```text
OK: uploaded DC-010 Compiling bounded continuations for the GPU.pdf -> /ai/2026/12/19/DC-010
```
