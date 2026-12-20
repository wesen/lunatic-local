---
Title: Diary
Ticket: DC-004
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
LastUpdated: 2026-12-19T20:52:36.349605176-05:00
WhatFor: ""
WhenToUse: ""
---

# DC-004 engineering diary

## Step 1: Admit a live observer without rebuilding the server

A change of controller raised a more basic question. How should an observer receive an event in production when only the benchmark currently supplies a study? I traced that split and described a request-owned program revision.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets with docmgr and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
> (for each ticket)

**Assistant interpretation** — Create an intern guide, implementation tasks and a separate reMarkable document for this ticket.

**Inferred user intent** — Enable a new contributor to investigate, implement and test a programmable inference engine from the existing checkout.

### What I did

Compared chat_stream_with_prediction and study_rounds at their calls to generate_inner. Used tk.ir and tk.std.verifySSA in the ticket's Node exercise.

### Why

A hard-coded Rust counter would answer a single question. Replacing the question while the model stays loaded needs a runtime-owned attachment.

### What worked

The CTK exercise counted widths 1, 2, 3, 4, 8, 12 and 16 as 10, 10, 42, 20, 93, 46 and 82. A separate Rust socket-pair and Arc ownership probe printed held=1 next=2.

### What didn't work

`docmgr status --summary-only` initially reported `root=/home/manuel/code/others/llms/pi/mariozechner/pi-agent-core/ttmp`. I supplied this checkout's absolute root for each operation. The first doctor checks reported `Unknown vocabulary value for Topics` with the inherited vocabulary. I used its existing architecture and intern-guide topics without modifying the other repository. The local parser probe with `node -e 'console.log(require.resolve("typescript"))'` would require a project dependency. The guarded lookup returned `MODULE_NOT_FOUND`. The guide specifies the new dependency.

### What I learned

A controller's requested widths understate the domain of the actual measurement.

### What was tricky to build

The loader must validate artifact sizes and effects even when the authoring tool has already checked a source file. A request pins a revision so a replacement does not split its counters across generations.

### What warrants a second pair of eyes

Review the field permission table, maximum work per helper and lifetime of old maps.

### What should be done in the future

Start with [the first implementation task](../tasks.md). No runtime changes were made during this investigation.

### Code review instructions

Review the [guide](../design-doc/01-loading-verified-inference-programs-in-a-running-server.md) against `0a3d1c4`. Run this exercise from the repository root.

```sh
node ttmp/2026/12/19/DC-004--inference-program-language-compiler-and-runtime/scripts/01-count-widths.mjs
```

### Technical details

The proposed execution representation is a portable instruction array. Node v24.18.0 imported the existing toolkit. A separate TypeScript 5.9.3 parser recognized a call and arrow function without diagnostics.

## Step 2: Validate the handoff and publish the guide

The exercise and document checks passed. The cloud accepted a separate PDF with a table of contents for this ticket. Physical device sync was not measured.

### Prompt Context

See Step 1. This checkpoint covers publication of the design and keeps implementation open.

### Evidence and commits

- From the repository root, `docmgr doctor --root ./ttmp --ticket DC-004 --stale-after 30` passed with an explicit local root.
- File references and relative links resolved. Markdown code blocks and task counts passed the ticket audit.
- `OK: uploaded DC-004 Loading verified inference programs in a running server.pdf -> /ai/2026/12/19/DC-004`

### Noteworthy decisions or failures

The sandbox denied the initial Git index write with `index.lock': Read-only file system`. The approved staging command used the same five ticket directories. No runtime code was staged.

### Remaining requirements and next action

Use [the task list](../tasks.md) to start the implementation. Keep these checks separate from future live device qualification.
