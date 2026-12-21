---
Title: Diary
Ticket: DC-029
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigation and publication history for DC-029."
LastUpdated: 2026-12-20T18:54:00.951629595-05:00
WhatFor: "Trace the evidence and open work behind the guide."
WhenToUse: "Use before changing the verification loop or its state ownership."
---

# Diary

## Step 1. Estimate the recoverable time between consecutive rounds

I traced device acceptance, target state commitment and preparation of the next draft. I then charged only the second launch gap of each nonoverlapping pair within a warmed request. The deliverable is an implementation guide and a ticket-local, reproducible experiment. The engineering tasks remain open.

### Prompt Context

**User prompt (verbatim)**

> alright create all 5 tickets and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each)

**Assistant interpretation** — Write and deliver the guide for DC-029 as one of five related research tickets.

**Inferred user intent** — Give a new contributor a technically grounded starting point for the next stage of programmable inference.

### What I did

- Created the ticket, guide, tasks and diary under the repository's explicit `ttmp` root. Inspected source revision `5179ac4`.
- Read `crates/cuda/src/host.rs` and `crates/cuda/src/qwen4_runner.rs` with the other sources linked in the guide.
- Ran `python3 ttmp/2026/12/20/DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/scripts/01-pair-bound.py`. The output in `scripts/02-results.txt` was reproduced byte for byte during review.
- Recorded comprehension and technical issues in `various/01-guide-review.txt` before revising the complete draft.

### Why

The device already advances the cursor and prepares another proposal. The remaining host dependencies include callback delivery and dynamic shortlist updates.

### What worked

Across 244 traced graphs, 120 pairs had 2,522,080 ns of potentially removable delay. Only 92 pairs shared a realized width. The fixed-work gain bound for the recorded pairing is 0.039664 percent. The CPU completion-ownership test passed. Every graph sequence aligned with its archived record and the total time matched the earlier reducer.

### What didn't work

No execution failures in the final ticket experiment. A fixed-width pair would have a new schedule. Remeasure the opportunity on that control before investing in production code.

### What I learned

The field named d_accepted includes the bonus token. It advances the physical cursor by the produced count, which may exceed the delivered count.

### What was tricky to build

The record is reused each round. A paired graph needs two distinct output records, saved inputs and separate logical cursors. A second completed block may have no delivered IDs.

### What warrants a second pair of eyes

Review the graph-captured addresses and dynamic shortlist semantics before building a pair. The measured estimate belongs to the original schedule.

### What should be done in the future

Refresh the timing bound with matched traces and document the decision to prototype or stop. The remaining steps are listed in `tasks.md`.

### Code review instructions

Start with the worked example in [the guide](../design-doc/01-executing-bounded-speculative-rounds-on-the-gpu.md). Inspect [the probe](../scripts/01-pair-bound.py) and compare the saved output. An existing baseline check is `cargo test --offline --locked -p cuda --lib completion_tracks_writer_and_entry_position`.

### Technical details

Measure first with DC-025. Reuse DC-026 device state for a bounded experimental continuation. The source references in the design are relative to the repository root. All measurements in this checkpoint are local reductions, simulations or existing host tests. No production binary or service was changed.

## Step 2. Deliver the intern guide

Published the reviewed design as its own PDF. Only the investigation and publication tasks are complete.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Deliver a separate document for each ticket.

**Inferred user intent** — Make the design available for offline reading and annotation.

### Evidence and commits

The DC-029 guide was checked against source revision `5179ac4`. I ran `remarquee upload bundle` on the single guide with a two-level table of contents and non-interactive delivery. The command returned success.

```text
OK: uploaded DC-029 GPU speculative decoding.pdf -> /ai/2026/12/20/DC-029
```

### Noteworthy decisions or failures

The upload confirms delivery to the reMarkable cloud. Device synchronization was not checked. The guide contains the references and measured example needed to read it independently of the ticket.

### Remaining requirements and next action

Refresh the timing bound with matched traces and document the decision to prototype or stop.
