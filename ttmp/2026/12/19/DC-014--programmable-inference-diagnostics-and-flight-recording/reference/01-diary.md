---
Title: Diary
Ticket: DC-014
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Implementation and validation history."
LastUpdated: 2026-12-19T22:52:22.161084694-05:00
WhatFor: ""
WhenToUse: ""
---

# Diary

## Step 1: Specify bounded diagnostic capture

Record bounded histories of resolved DFlash rounds and publish them on an operator-defined condition. Measure the cost, the retained evidence and every loss.

### Prompt Context

**User prompt (verbatim)**

> Ok, reate all the tickets, for each (use subagents if appropriate) Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable.
>
>
> then do 9 13 14 12 .
>
> ccommit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)

**Assistant interpretation** — Produce the DC-014 intern guide and deliver it to reMarkable. Implement and verify the ticket in the requested order.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — Guide delivery and ticket organization only.

### What I did

I located the runner event after verification and callback attempts and separated three counts. I worked out a request budget, an ordered trigger and the publication accounting.

### Why

A new contributor needs a reproducible test and a clear boundary between measured evidence and proposed changes.

### What worked

A full page contains 32 rows. At 32 eight-byte values per row this permits 8 KiB of numeric history per armed request and attachment. The source references, local links, ticket metadata and fenced examples passed review.

### What didn't work

Using produced length as retained input count makes one integrity check tautological. Delivery may also stop during a successful physical commit.

### What I learned

Record bounded histories of resolved DFlash rounds and publish them on an operator-defined condition. Measure the cost, the retained evidence and every loss.

### What was tricky to build

The implementation has to separate existing observations from the proposed experiment. Define bounded per-request recording with conditional capture, trigger reasons and explicit loss accounting on the private operator socket

### What warrants a second pair of eyes

Check that the trigger includes the current observation and that overwrite and publication loss are reported independently.

### What should be done in the future

Test a legal partial delivery and injected inconsistencies before timing armed and triggered states.

### Code review instructions

Start at [the guide](../design-doc/01-implementation-guide-for-programmable-inference-diagnostics-and-flight-recording.md). Cross-check its worked example against the files in RelatedFiles. Check that the trigger includes the current observation and that overwrite and publication loss are reported independently.

### Technical details

Cloud receipt from `remarquee upload bundle` with a depth-two table of contents. Physical device synchronization was not checked.

```text
OK: uploaded DC-014 Programmable inference diagnostics and flight recording.pdf -> /ai/2026/12/19/DC-014
```

## Step 2: Run bounded captures and separate loss modes

Implemented and measured verified history capture on resolved DFlash events.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Produce the DC-014 intern guide and deliver it to reMarkable. Implement and verify the ticket in the requested order.

**Inferred user intent** — Give a new contributor enough evidence to reproduce the result and understand the limits of the runtime.

**Commit (code)** — b250014

### What I did

Extended the CTK emitter, Rust instruction checker, frame and existing revision queue. Added diagnostics.ts and delivery.ts. The runner now reports retained inputs from device position advance. The scripts exercise normal, partial and faulty completion.

### Why

An operator needs earlier observations at the first anomaly. Emitting every row continuously adds traffic. An unconditional ring per engine would also mix unrelated requests.

### What worked

Fifteen registry tests passed with the compiler examples. Seven synthetic violations each published exactly two rows including their valid predecessor. Legal partial delivery did not fire the invariant. Spark delivered the same 64-token digest in all eight measured requests. Two completed captures retained 36 rows in each triggered pair with zero drops.

### What didn't work

An intentional queue test retained only the first row of a two-row capture and lost the second. The page carried the declared length and index. The three overwritten rows in the smaller ring test counted separately.

### What I learned

Two opposite orderings gave mean request times of 487.41 ms detached, 493.01 ms armed, 487.51 ms triggered without a concurrent reader and 491.02 ms with a reader. Two timings per mode are a functional contrast. More samples are needed to estimate overhead reliably.

### What was tricky to build

Trigger transfers the owned row vectors to the queue. Capture IDs are revision-local and request IDs are assigned by the snapshot. Recording stops with the request even if a newer revision is already active.

### What warrants a second pair of eyes

Inspect the budget at both the JSON boundary and the DSL. Verify the ordering of record and trigger and the distinction between callbacks and confirmed channel sends.

### What should be done in the future

Use DC-012 for continuous trace accounting and callback timing. A scalar history cannot resume a device computation.

### Code review instructions

Run `python3 ttmp/2026/12/19/DC-014*/scripts/faults.py`, `node tools/decoding-compiler/programs.test.mjs` and `cargo test --locked --offline -p inference-programs`. Compare [live evidence](../scripts/results.txt) with the [driver](../scripts/live14.py).

### Technical details

GB10, one slot, 4096 context, 512 chunk, private socket. One terminal round produced eight and attempted six callbacks. The armed pairs counted 248 rows evaluated, 118 rejected and four produced values without callbacks. The observer did not correct or mutate the round.
