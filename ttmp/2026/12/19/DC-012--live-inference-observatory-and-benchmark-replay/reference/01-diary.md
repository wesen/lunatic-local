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

## Step 2: Define a reproducible live observation

Reproduce benchmark panels and compare the decisions and deliveries of two live requests.

### Prompt Context

**User prompt (verbatim)**

> Ok, reate all the tickets, for each (use subagents if appropriate) Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
>
> then do 9 13 14 12 .
>
> ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Produce the DC-012 intern guide and deliver it to reMarkable. Implement and verify the ticket in the requested order.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — Guide delivery and ticket organization only.

### What I did

I followed the admission, prefill, width, verification and completion producers. I documented a single drain owner and separated request routing totals from the ordered round series.

### Why

A new contributor needs a reproducible test and a clear boundary between measured evidence and proposed changes.

### What worked

A capture needs both cache conditions and a loss identity. Final action histograms cannot identify which action differed first. The source references, local links, ticket metadata and fenced examples passed review.

### What didn't work

The pilot had 13 baseline and 26 delegated full hits. The archived unconsumed event queue also lost 18,008 rows.

### What I learned

Reproduce benchmark panels and compare the decisions and deliveries of two live requests.

### What was tricky to build

The implementation has to separate existing observations from the proposed experiment. Version and join decision, resolution, sampler, route and service records. Include dropped records, revisions, cache state and model manifests.

### What warrants a second pair of eyes

Review quiescence, cumulative losses and matching by workload. Internal request IDs only have meaning within a run.

### What should be done in the future

Build a collector, replay reader and panel reducer. Compare against both reports and retain incomplete traces.

### Code review instructions

Start at [the guide](../design-doc/01-implementation-guide-for-live-inference-observatory-and-benchmark-replay.md). Cross-check its worked example against the files in RelatedFiles. Review quiescence, cumulative losses and matching by workload. Internal request IDs only have meaning within a run.

### Technical details

Cloud receipt from `remarquee upload bundle` with a depth-two table of contents. Physical device synchronization was not checked.

```text
OK: uploaded DC-012 Live inference observatory and benchmark replay.pdf -> /ai/2026/12/19/DC-012
```
