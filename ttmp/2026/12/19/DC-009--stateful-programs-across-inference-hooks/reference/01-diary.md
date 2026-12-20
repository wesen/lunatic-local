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

## Step 3: Execute stateful decisions through the request binding

Implemented version-two bundles and verified shared state through replay, Spark generation, cancellation and reuse.

### Prompt Context

**User prompt** — See Step 2.

**Assistant interpretation** — Produce the DC-009 intern guide and deliver it to reMarkable. Implement and verify the ticket in the requested order.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — 053ca4c

### What I did

Extended the Compiler Toolkit lowering and registry. One immutable revision now owns checked handlers and one set of statistics. Each snapshot allocates one shared frame per attachment. Request bindings carry these frames through the worker and runner. Added feedback.ts, a host replay example, bundle admission tests and a live driver.

### Why

Copying the mutable frame at a binding boundary made completion observe an earlier history. Different requests also need independent state when the registry revision is the same.

### What worked

Node compiler checks and eleven Rust tests passed. The host rule and the interpreter agreed on 303 recorded decisions over 196 requests, including 52 choices of four. Replay timed 188 ns per pair for the host and 1,615 ns for the interpreter in this release run. The six warmed Spark calls all reused 36 prompt tokens and produced the same 64-token message digest.

### What didn't work

Replay filled the map and reported 52 discarded updates. The retained histograms matched host values. In the live control all four explicit requests for width four per attached pair already coincided with native. This workload cannot establish an adaptive benefit.

### What I learned

Each primed and measured pair yielded 36 histogram observations with zero drop. Request 13 ended cancelled after one delivered token. Request 14 generated all 64 tokens and the original digest after slot reuse.

### What was tricky to build

The interpreter locks a frame before its revision statistics. Registry publication never waits for a handler. An admission failure cannot partially publish the selectors in a bundle.

### What warrants a second pair of eyes

Check that no draft, verify or tentative transform can provide a shared input to a selector. Review the difference between replacement of a live name and destruction of an older pinned revision.

### What should be done in the future

Use a workload with genuinely different actions for an adaptive study. The current exact microsecond histogram needs coarser bins for long runs.

### Code review instructions

Read decode, Program::run and Session::select in crates/inference-programs/src/lib.rs. Run `cargo test --locked --offline -p inference-programs` and `node tools/decoding-compiler/programs.test.mjs`. Compare `scripts/results.txt` to `scripts/live9.py`.

### Technical details

`cargo run --release -p inference-programs --example feedback -- /tmp/dc-feedback.json` consumed DC-001's dc1-qual.log. Spark ran Qwen4 with DFlash2 on port 18764, one slot, context 4096 and chunk 512. Two opposite orderings used immediate primes. The timing includes revision counters and snapshots. This small run measures instrumentation only.
