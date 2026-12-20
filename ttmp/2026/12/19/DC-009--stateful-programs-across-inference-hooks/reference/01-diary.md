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
