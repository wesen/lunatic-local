---
Title: Diary
Ticket: DC-008
Status: active
Topics:
    - architecture
    - intern-guide
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigation and delivery history for the implementation guide."
LastUpdated: 2026-12-19T20:55:12.95407466-05:00
WhatFor: ""
WhenToUse: ""
---

# DC-008 engineering diary

## Step 1: Validate grouped expert work and identify safe observation sites

I traced both the fused and split routing paths. The distinction matters because a program that changes an expert ID after packing leaves dependent arrays inconsistent.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets with docmgr and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
> (for each ticket)

**Assistant interpretation** — Create an intern guide, implementation tasks and a separate reMarkable document for this ticket.

**Inferred user intent** — Enable a new contributor to investigate, implement and test a programmable inference engine from the existing checkout.

### What I did

Read launch_moe_and_shexp, Ink2MoePrepFusedArgs, ink2_moe_prep_fused and the device event API. Recomputed the historical GB10-028 counters.

### Why

An observer can run after packing. A routing transformation must precede selection and rebuild all dependent representations.

### What worked

The archived data contain 566 blocks. At width 16 the two measures differed in 5,071 of 8,600 layer records, adding 8,838 groups. Widths four and eight had no differences.

### What didn't work

`docmgr status --summary-only` initially reported `root=/home/manuel/code/others/llms/pi/mariozechner/pi-agent-core/ttmp`. I supplied this checkout's absolute root for each operation. The first doctor checks reported `Unknown vocabulary value for Topics` with the inherited vocabulary. I used its existing architecture and intern-guide topics without modifying the other repository.

### What I learned

Group rounding must occur per layer and per block. The estimated group count alone does not establish elapsed time.

### What was tricky to build

A captured graph can outlive the registry attachment. The design retains buffers through the final copy and retires captures before freeing their addresses.

### What warrants a second pair of eyes

Check the single-row descriptor specialization, storage for offsets and descriptors, graph invalidation and prompt state identity.

### What should be done in the future

Start with [the first implementation task](../tasks.md). No runtime changes were made during this investigation.

### Code review instructions

Review the [guide](../design-doc/01-observing-and-changing-expert-routing-on-dgx-spark.md) against `0a3d1c4`. Run this exercise from the repository root.

```sh
python3 ttmp/2026/12/19/DC-008--programmable-gpu-execution-and-expert-routing/scripts/01-route-groups.py
```

### Technical details

The Python probe reads 129 little-endian words per record and checks the recorded group count against the valid IDs for every layer. It reads Git objects at 46f3d82.

## Step 2: Validate the handoff and publish the guide

The exercise and document checks passed. The cloud accepted a separate PDF with a table of contents for this ticket. Physical device sync was not measured.

### Prompt Context

See Step 1. This checkpoint covers publication of the design and keeps implementation open.

### Evidence and commits

- From the repository root, `docmgr doctor --root ./ttmp --ticket DC-008 --stale-after 30` passed with an explicit local root.
- File references and relative links resolved. Markdown code blocks and task counts passed the ticket audit.
- `OK: uploaded DC-008 Observing and changing expert routing on DGX Spark.pdf -> /ai/2026/12/19/DC-008`

### Noteworthy decisions or failures

The sandbox denied the initial Git index write with `index.lock': Read-only file system`. The approved staging command used the same five ticket directories. No runtime code was staged.

### Remaining requirements and next action

Use [the task list](../tasks.md) to start the implementation. Keep these checks separate from future live device qualification.
