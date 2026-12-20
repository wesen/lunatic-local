---
Title: Diary
Ticket: DC-009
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
LastUpdated: 2026-12-19T22:29:33.616363645-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Define state publication and a policy visibility test

Let one verified program observe a resolved round and use that observation to choose a later legal action. Compare its cost and visibility with the same policy written in Rust.

### Prompt Context

**User prompt (verbatim)**

> how does this align with our starting point / zip / md?
>
> can we augment this and validate / reprouce benchmarks / different approaches from the literature / research to validate how well this works? can this be merged into the tickets you showed?

**Assistant interpretation** — Map the December 19 archive to the current system and make the literature comparisons part of the proposed ticket.

**Inferred user intent** — Establish how much of the research claim is testable with this engine.

**Baseline revision** — `4582fd2` on `research/decoding-compiler`. This step defines the study. The open tasks track implementation and validation.

### What I did

Compared the archive's admission protocol with `Session`, `Frame` and the existing control socket. Linked a concrete semantic counterexample from DC-013.

### Why

Reading a speculative token before choosing a verifier can bias output even with individually correct implementations.

### What worked

Existing per-request snapshots and the observer interface give a place to pin a bundle. The finite test rejects the biased selection.

### What didn't work

Separate observer frames do not share a committed variable. Hook-local state cannot implement the proposed cross-hook example alone.

### What I learned

The smallest shared object is a committed request record with one declared writer.

### What was tricky to build

Counter lifetime and control-state lifetime differ. Keep pending speculative rows outside the committed store.

### What warrants a second pair of eyes

Which probability information a selection site can reveal without changing the conditional target.

### What should be done in the future

Add a capability declaration and replay the same controller against the host reference.

### Code review instructions

Read the registry snapshot and run DC-013's coupling script before adding state operations.

### Technical details

Proposal §§3.3 and 4.6. Pie and gpu_ext motivate the interface. Their latency claims do not transfer to a user-space interpreter.

## Step 2: Track one mutable record from admission to completion

Let a resolved round inform the next legal action without sharing state between requests.

### Prompt Context

**User prompt (verbatim)**

> Ok, reate all the tickets, for each (use subagents if appropriate) Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
>
> then do 9 13 14 12 .
>
> ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Produce the DC-009 intern guide and deliver it to reMarkable. Implement and verify the ticket in the requested order.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — Guide delivery and ticket organization only.

### What I did

I traced how Session::begin inherits a binding and how Request::drop sees completion. The handler pair in the guide records matched length and a latency histogram, then consults the prior resolution.

### Why

A new contributor needs a reproducible test and a clear boundary between measured evidence and proposed changes.

### What worked

A new snapshot is the correct place for a new state object. A clone within that request needs shared ownership. The source references, local links, ticket metadata and fenced examples passed review.

### What didn't work

Session cloning copied the frame at the starting revision. A worker update could disappear before completion. A global map would require separate cancellation cleanup.

### What I learned

Let a resolved round inform the next legal action without sharing state between requests.

### What was tricky to build

The implementation has to separate existing observations from the proposed experiment. Define the signed-off observation and update order for each hook and scope. Add typed shared state to verified bundles in the existing registry.

### What warrants a second pair of eyes

Check how a zero-match round differs from an uninitialized request and where a rejected draft could write state.

### What should be done in the future

Compare a standalone decision function with the replayed controller before evaluating a live run.

### Code review instructions

Start at [the guide](../design-doc/01-implementation-guide-for-stateful-programs-across-inference-hooks.md). Cross-check its worked example against the files in RelatedFiles. Check how a zero-match round differs from an uninitialized request and where a rejected draft could write state.

### Technical details

Cloud receipt from `remarquee upload bundle` with a depth-two table of contents. Physical device synchronization was not checked.

```text
OK: uploaded DC-009 Stateful programs across inference hooks.pdf -> /ai/2026/12/19/DC-009
```
