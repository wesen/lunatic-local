---
Title: Diary
Ticket: DC-018
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/http/inference.rs
      Note: Authorization, SSE and result inspection
    - Path: repo://tools/decoding-compiler/infer.py
      Note: Python streaming client
    - Path: repo://ttmp/2026/12/20/DC-018--programmable-inference-streams-and-client-sdk/scripts/live18.py
      Note: Concurrent client and disconnect check
    - Path: repo://ttmp/2026/12/20/DC-018--programmable-inference-streams-and-client-sdk/various/spark.jsonl
      Note: Spark comparison
ExternalSources: []
Summary: Serve authorized, multiplexed text and program streams through the generation queue and a Python client.
LastUpdated: 2026-12-20T11:02:38.81306811-05:00
WhatFor: Implementation, training and independent review of DC-018
WhenToUse: Before editing or validating this part of programmable inference
---

## Step 1: Define the implementation boundary and deliver the guide

Serve authorized, multiplexed text and program streams through the generation queue and a Python client. I created the ticket, linked its source files, and uploaded its intern guide before implementation.

### Prompt Context

**User prompt (verbatim)**

> Ok, create the tickets, Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each ticket).
>
> Then mplement the tickets, commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After each ticket is finished,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).

**Assistant interpretation** — Implement and measure DC-018, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — Design checkpoint against `d5e4754`

### What I did

Traced the queue, Job, token sender and the lifecycle of Request through generation.

### Why

One endpoint must return program records with text from the same run.

### What worked

Existing prompt preparation and cancellation already operate on the same queue element.

### What didn't work

The token sender alone does not prove that the terminal hook has run.

### What I learned

A separate completion signal can establish that the worker has finished all writes.

### What was tricky to build

UTF-8 fragments and delivery counts have different units.

### What warrants a second pair of eyes

Check that private summaries cannot be fetched by another caller.

### What should be done in the future

Implement the listed tasks, run the acceptance experiments and publish the measured results.

### Code review instructions

Start with `ttmp/2026/12/20/DC-018--programmable-inference-streams-and-client-sdk/design-doc/01-implementation-guide-for-programmable-inference-streams-and-client-sdk.md` and follow the linked files. Compare the guide to baseline `d5e4754`.

### Technical details

Ran `docmgr` against the repository ttmp root. `remarquee upload bundle` confirmed `OK: uploaded` under `/ai/2026/12/20/DC-018`.

## Step 2: Wire the mode catalog to the generation queue

I added an optional inference access policy and a single streaming route through the existing HTTP server. The worker signals completion after the request destructor runs.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Implement and measure DC-018, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — 20a9d47

### What I did

Reused the profile digest calculation, prompt preparation, sampling parser, Unicode decoder and SSE sender. Added operator-only install, removal and warmup. Built the Python standard-library SDK and documented installation and invocation in `tools/decoding-compiler/INFERENCE.md`.

### Why

A single owner must perform the terminal hook before exposing the projected counters. Queue admission must pin the authorized selection before any worker executes it.

### What worked

The local port probe parsed a loopback URL with `http.client` and `urlsplit`. The server compiled in both the local default build and the CUDA release on bling. Thirty server library tests and thirty pure integration tests passed.

### What didn't work

A simple token stream alone cannot distinguish a failed worker from a successful short completion. The explicit completion channel resolves this ambiguity.

### What I learned

The same SSE channel already handles bounded sends and immediate response-drop cancellation. A separate HTTP engine path would duplicate those behaviors.

### What was tricky to build

Separated event ordering from program-local hook sequences. The terminal records kept for inspection use the same sequence numbers as the transport.

### What warrants a second pair of eyes

Inspect the scope of `Access::allows`, caller identity in `Inference::summary` and the permit held for the stream lifetime. The surrounding server still has other routes with their own access rules.

### What should be done in the future

Test a slower transport and longer running streams if moving beyond local experiments.

### Code review instructions

Trace `Inference::invoke` through `enqueue_prepared`, the single-slot case in `drain_generation_queue` and `InvocationStream::run`. Check the owner's result records before the final send.

### Technical details

Ran `cargo +1.90.0 test --offline --locked -p serve --lib --test pure` and `python3 -B tools/decoding-compiler/test_infer.py -v`. The three SDK tests cover stream decoding, errors and pinning.

## Step 3: Verify concurrent streams, private results and disconnect recovery

I tested an isolated GB10 service with separate operator and client identities. I compared inline and installed observer output against an empty selection and an updated mode.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Implement and measure DC-018, preserving enough evidence for independent review.

**Inferred user intent** — Deliver a usable programmable inference API, technical guides, measured evidence and permanent project reports.

**Commit (code)** — 20a9d47

### What I did

Used `scripts/live18.py` against the single-slot release server. Exercised denied access, mismatched event arity, mode removal with a dependency, and another caller attempting to inspect a retained invocation.

### Why

A normal demonstration with one operator could succeed even if a reader could obtain another caller's results.

### What worked

All five completed 32-token invocations shared a text digest. The inline measurement, pinned old mode and post-cancel control each had 32 named events. The empty latest mode had none. The interrupted request stopped after one token.

### What didn't work

The interrupted request cannot serve as a normal completed result. The independent server log recorded `gone=1`. No end-to-end summary of partial results was exposed for it.

### What I learned

Both concurrent HTTP calls can own their mode pins while only one generation executes. Caching 35 prompt tokens did not copy event state.

### What was tricky to build

The cold prompt after cancellation had zero cached tokens. The generation remained equal to the earlier baseline. Avoid treating cache-hit differences as observer costs.

### What warrants a second pair of eyes

Check the retained usage against `request_end.sent`. Review the negative authorization assertions and ensure no bearer header is logged.

### What should be done in the future

Broaden the functional matrix if serving additional architectures. Check compatible hooks independently per engine.

### Code review instructions

Compare `various/spark.jsonl` and `various/cancel.txt` with the calls in `scripts/live18.py`. Use the documented test grants and disposable credentials.

### Technical details

The private access file admitted two clients granted only Audit and a distinct operator. The test policy used a capacity of 32 to accommodate the fixture documents. The existing Qwen4 DFlash2 process stayed in place.

### Project report publication

I rendered the report diagram with Mermaid, checked the staged note and pushed only the new report in go-go-parc commit `f0f32e1`. The remote main branch matched that commit. The report is stored at `Projects/2026/12/20/PROJECT REPORT - DC-018 - Streaming text and private program results from Qwen4.md`.
