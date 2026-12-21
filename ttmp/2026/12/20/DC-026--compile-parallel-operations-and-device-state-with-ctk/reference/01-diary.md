---
Title: Diary
Ticket: DC-026
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigation and publication history for DC-026."
LastUpdated: 2026-12-20T18:53:58.278884645-05:00
WhatFor: "Trace the evidence and open work behind the guide."
WhenToUse: "Use when extending the typed device language or graph owner."
---

# Diary

## Step 1. Lower a partitioned reduction through the pinned toolkit

I traced the existing logit map through CTK, admission and CUDA graph ownership. A new descriptor experiment exercises the CTK interfaces without changing the installed language. The deliverable is an implementation guide and a ticket-local, reproducible experiment. The engineering tasks remain open.

### Prompt Context

**User prompt (verbatim)**

> alright create all 5 tickets and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each)

**Assistant interpretation** — Write and deliver the guide for DC-026 as one of five related research tickets.

**Inferred user intent** — Give a new contributor a technically grounded starting point for the next stage of programmable inference.

### What I did

- Created the ticket, guide, tasks and diary under the repository's explicit `ttmp` root. Inspected source revision `5179ac4`.
- Read `tools/decoding-compiler/logit.mjs` and `tools/decoding-compiler/inference.mjs` with the other sources linked in the guide.
- Ran `node ttmp/2026/12/20/DC-026--compile-parallel-operations-and-device-state-with-ctk/scripts/01-reduction.mjs`. The output in `scripts/02-results.txt` was reproduced byte for byte during review.
- Recorded comprehension and technical issues in `various/01-guide-review.txt` before revising the complete draft.

### Why

A pure producer can be fused into the consumer load. A per-row state update requires an explicit order and a separate lifetime from the compiled module.

### What worked

The builder emitted a multiplier of 0.5 and best2. All 12 partition tests agreed with sorting. The smallest two winning IDs were 6 and 13, including at 248,320 columns. The compiler test file passed and all four mode-graph host tests passed. The experiment used the toolkit at 77ed3c7.

### What didn't work

No execution failures in the final ticket experiment. The descriptor is an authoring experiment. The device-side reduction, fold and memory checks are proposed work.

### What I learned

Selecting two distinct IDs under a total order admits an exact partition test. The same argument would not establish floating-point summation equivalence.

### What was tricky to build

The tied input forces comparisons by both score and ID. The design separates the per-invocation zeroing of counters from graph replay.

### What warrants a second pair of eyes

Review the read-only versus destructive stage contract and the number of counters that can be admitted before allocation.

### What should be done in the future

Extend CTK row semantics, frontend specialization and independent admission with checked shapes and effects. The remaining steps are listed in `tasks.md`.

### Code review instructions

Start with the worked example in [the guide](../design-doc/01-designing-parallel-inference-programs-with-ctk-and-cuda.md). Inspect [the probe](../scripts/01-reduction.mjs) and compare the saved output. An existing baseline check is `cargo test --offline --locked -p cuda --lib mode_graphs::tests`.

### Technical details

DC-025 supplies performance controls. Start the compiler work with the DC-024 fixture. The source references in the design are relative to the repository root. All measurements in this checkpoint are local reductions, simulations or existing host tests. No production binary or service was changed.

## Step 2. Deliver the intern guide

Published the reviewed design as its own PDF. Only the investigation and publication tasks are complete.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Deliver a separate document for each ticket.

**Inferred user intent** — Make the design available for offline reading and annotation.

### Evidence and commits

The DC-026 guide was checked against source revision `5179ac4`. I ran `remarquee upload bundle` on the single guide with a two-level table of contents and non-interactive delivery. The command returned success.

```text
OK: uploaded DC-026 Parallel CTK programs.pdf -> /ai/2026/12/20/DC-026
```

### Noteworthy decisions or failures

The upload confirms delivery to the reMarkable cloud. Device synchronization was not checked. The guide contains the references and measured example needed to read it independently of the ticket.

### Remaining requirements and next action

Extend CTK row semantics, frontend specialization and independent admission with checked shapes and effects.
