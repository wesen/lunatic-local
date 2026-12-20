---
Title: Diary
Ticket: DC-006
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
LastUpdated: 2026-12-19T20:54:12.833707895-05:00
WhatFor: ""
WhenToUse: ""
---

# DC-006 engineering diary

## Step 1: Separate selection from execution eligibility

I followed width selection, model-side drafting and batch scheduling through their respective runners. Each site can offer a program only choices it can execute at the current state.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets with docmgr and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
> (for each ticket)

**Assistant interpretation** — Create an intern guide, implementation tasks and a separate reMarkable document for this ticket.

**Inferred user intent** — Enable a new contributor to investigate, implement and test a programmable inference engine from the existing checkout.

### What I did

Checked DflashRound, verify_span, generate_stream_spec, flush_pending_mtp and can_batched_spec. Replayed the recorded availability and moving averages.

### Why

A menu derived from initialized rows lets the policy choose while the engine retains control over attention mode, state transitions and graph bindings.

### What worked

The Python replay matched 111 decisions including 22 clamps. A constant width of eight disagreed on 48 decisions. The harness supplied 192 first blocks independently.

### What didn't work

`docmgr status --summary-only` initially reported `root=/home/manuel/code/others/llms/pi/mariozechner/pi-agent-core/ttmp`. I supplied this checkout's absolute root for each operation. The first doctor checks reported `Unknown vocabulary value for Topics` with the inherited vocabulary. I used its existing architecture and intern-guide topics without modifying the other repository.

### What I learned

The readiness check and the execution-width check answer different questions. Neither guarantees a particular number of committed positions.

### What was tricky to build

A burst can consume storage holding an unfinished MTP update. The guide keeps that dependency in the runner and treats ordinary tails separately from reversible mode changes.

### What warrants a second pair of eyes

Review action validity after slot reuse and verify group policy compatibility across request revisions.

### What should be done in the future

Start with [the first implementation task](../tasks.md). No runtime changes were made during this investigation.

### Code review instructions

Review the [guide](../design-doc/01-choosing-legal-speculative-actions-at-runtime.md) against `0a3d1c4`. Run this exercise from the repository root.

```sh
python3 ttmp/2026/12/19/DC-006--programmable-speculation-and-execution-scheduling/scripts/01-replay-choices.py
```

### Technical details

Single-precision comparisons and the recorded 2048 index boundary reproduce this fixture. General execution uses the loaded configuration.

## Step 2: Validate the handoff and publish the guide

The exercise and document checks passed. The cloud accepted a separate PDF with a table of contents for this ticket. Physical device sync was not measured.

### Prompt Context

See Step 1. This checkpoint covers publication of the design and keeps implementation open.

### Evidence and commits

- From the repository root, `docmgr doctor --root ./ttmp --ticket DC-006 --stale-after 30` passed with an explicit local root.
- File references and relative links resolved. Markdown code blocks and task counts passed the ticket audit.
- `OK: uploaded DC-006 Choosing legal speculative actions at runtime.pdf -> /ai/2026/12/19/DC-006`

### Noteworthy decisions or failures

The sandbox denied the initial Git index write with `index.lock': Read-only file system`. The approved staging command used the same five ticket directories. No runtime code was staged.

### Remaining requirements and next action

Use [the task list](../tasks.md) to start the implementation. Keep these checks separate from future live device qualification.
