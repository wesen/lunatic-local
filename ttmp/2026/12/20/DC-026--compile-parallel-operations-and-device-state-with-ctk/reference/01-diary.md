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
RelatedFiles:
    - Path: repo://crates/inference-programs/src/rows.rs
      Note: Shape and effect validation
    - Path: repo://tools/decoding-compiler/rows.mjs
      Note: Read-only expression and device state parser
ExternalSources: []
Summary: Investigation and publication history for DC-026.
LastUpdated: 2026-12-20T18:53:58.278884645-05:00
WhatFor: Trace the evidence and open work behind the guide.
WhenToUse: Use when extending the typed device language or graph owner.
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

## Step 3. Lower a row, a pair and a margin into checked effects

I implemented the typed syntax in the DC-026 and DC-027 examples. A program can map a read-only row, select a pair, compute their margin and update one count and an optional distribution. The code that owns the model verifies these shape transitions and destinations independently. This checkpoint stops at admission.

### Prompt Context

**User prompt (verbatim)**

> Implement, and commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After eac ticket,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).
>
> Use subagent if appropriate

**Assistant interpretation** — Implement DC-026, coordinate with DC-027 on the boundary to request statistics, then measure and publish the evidence.

**Inferred user intent** — Exercise actual GPU operations on the inference path and distinguish the overhead of measurement from changes in model behavior.

**Commit (code)** — `edbcda8` — DC-026 Lower typed score rows and independently verify device plans

### What I did

- Repeated `node ttmp/2026/12/20/DC-026*/scripts/01-reduction.mjs`. The lowering returned the two proposed instructions and the partition check passed all 12 cases.
- Reused the pointwise grammar in `logit.mjs` to parse scalar maps and read-only row expressions. The new parser in `rows.mjs` handles device state, pair and margin bindings, histogram observation and the optional thresholded event.
- Extended the same CTK module with typed stages and effect destinations. Each specialized handler emits a version-one instruction stream. The engine accepts an ordered subset of the instruction enum and verifies the declared destinations before creating a `RowPlan`. Global registry attachment is rejected because it shares statistics between requests.
- Added `programs/rows.inference`, the `tests/rows.json` wire fixture, compiler and Rust negative tests. Agreed on event fields and the publication interface with DC-027.

### Why

A separate row expression parser for clamps and multipliers would duplicate operand checking and rounding. The shared parser binds the field name to the handler and keeps the same operand representation. A two-word boundary preserves a binary64 value through JavaScript JSON, whose integer numbers cannot represent all 64-bit patterns exactly.

### What worked

- `node tools/decoding-compiler/inference.test.mjs` passed 13 tests, including byte identity for the DC-024 scalar fixture and distinct positive and negative zero parameters.
- `cargo test --offline --locked -p inference-programs --lib rows::tests` passed both row tests with DC-027 host edits in the working tree.
- The DataView probe `node -e 'const v=new DataView(new ArrayBuffer(8));v.setFloat64(0,0.25);console.log(v.getUint32(0),v.getUint32(4))'` returned `1070596096 0`, the high and low words used in the event fixture.

### What didn't work

An isolated operation probe using `node --input-type=module` tried `s.op('aCount',{args:1,attrs:{name:'str'}})` on a fresh CTK IR. CTK reported `TypeError: op aCount: attr 'name' would hide the value member 'name'`. Renaming the attribute to `dest` and passing `v.dest` to the target builder produced `[ 'n' ]`. The implementation uses that attribute. No failed production test remained.

### What I learned

CTK can extend an existing lowering after the scalar operations are registered. The deployment can describe a fixed sequence of typed operations without adding host registers for row-valued operands.

### What was tricky to build

The first source example counts the row between binding the pair and observing its margin. The lowered program orders the pure margin before all effects, so both forms have the same verifier. The declared state at the front of the handler is checked against every terminal write. The counter, upper open interval and all interior boundaries together consume the existing 256-bucket budget.

### What warrants a second pair of eyes

Check destination and event schema validation across the admission and catalog layers. A host map must never gain a second writer to device-owned counters. The server must reject a greedy mode lacking materialized FP32 scores.

### What should be done in the future

Generate the reduction and ordered fold. Bind and clear request storage outside captured graphs, then measure on the GPU before drawing performance conclusions.

### Code review instructions

Start with `tools/decoding-compiler/programs/rows.inference`. Run the compiler and compare its JSON with `crates/inference-programs/tests/rows.json`. Follow `parseRows`, `lowerChain`, `File::check` and `RowPlan::check`, then look at the malformed descriptors in `rows.rs`.

### Technical details

The checked order is state declaration, zero or more pointwise operations, top two, margin, count, optional histogram and optional detail. The source parser checks the complete row and scalar expression forms before building CTK operations. The worker rechecks the actual instructions. A separate language extension would be required for general expressions over multiple independent rows.
