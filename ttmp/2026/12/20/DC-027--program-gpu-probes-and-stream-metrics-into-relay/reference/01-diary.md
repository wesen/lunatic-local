---
Title: Diary
Ticket: DC-027
Status: active
Topics:
    - architecture
    - analysis
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Investigation and publication history for DC-027."
LastUpdated: 2026-12-20T18:53:59.146487154-05:00
WhatFor: "Trace the evidence and open work behind the guide."
WhenToUse: "Use to add read-only probes, client instrumentation or exports."
---

# Diary

## Step 1. Follow probe data into the workbench

I traced the current event and result paths, including tool-body streaming, then fed synthetic per-probe results derived from real row counts to the actual Relay reducer. The deliverable is an implementation guide and a ticket-local, reproducible experiment. The engineering tasks remain open.

### Prompt Context

**User prompt (verbatim)**

> alright create all 5 tickets and Create  a detailed analysis / design / implementation guide that is for a new intern, explaining all the parts of the system needed to understand what it is, with prose paragraphs and bullet point sand pseudocode and diagrams and api references and file references. It should be very clear and technical. Store in the ticket and the nupload to remarkable. (for each)

**Assistant interpretation** — Write and deliver the guide for DC-027 as one of five related research tickets.

**Inferred user intent** — Give a new contributor a technically grounded starting point for the next stage of programmable inference.

### What I did

- Created the ticket, guide, tasks and diary under the repository's explicit `ttmp` root. Inspected source revision `5179ac4`.
- Read `crates/cuda/src/qwen4_runner/activation.rs` and `crates/inference-programs/src/catalog.rs` with the other sources linked in the guide.
- Ran `node ttmp/2026/12/20/DC-027--program-gpu-probes-and-stream-metrics-into-relay/scripts/01-relay-merge.mjs`. The output in `scripts/02-results.txt` was reproduced byte for byte during review.
- Recorded comprehension and technical issues in `various/01-guide-review.txt` before revising the complete draft.

### Why

A turn-wide histogram must combine only compatible bins and revisions. Replacing the latest-result convention globally would change existing widgets.

### What worked

The two invocations provided 49 and 57 rows. The generic latest-result lookup returned 57. The sum was 106 and both event IDs survived. The three current metrics tests passed. The fixture exercised instruments directly and kept the input synthetic.

### What didn't work

No execution failures in the final ticket experiment. The proposed schema adds a descriptor to the start record. There is no GPU margin capture in this experiment.

### What I learned

Existing Relay events preserve both call IDs. It is the generic result lookup that overwrites the earlier named value.

### What was tricky to build

Live detail and cumulative counts need different reset points. A second empty page must not replay an old detail. A cumulative snapshot must never be added to its predecessor.

### What warrants a second pair of eyes

Inspect the current event and export schema checks, capability of the pinned mode and incomplete-call presentation.

### What should be done in the future

Implement checked probe bindings, per-request device accumulators and bounded transfers at existing fences. The remaining steps are listed in `tasks.md`.

### Code review instructions

Start with the worked example in [the guide](../design-doc/01-tracing-gpu-score-distributions-from-cuda-to-relay.md). Inspect [the probe](../scripts/01-relay-merge.mjs) and compare the saved output. An existing baseline check is `cd tools/decoding-compiler/workbench && node test/metrics.test.ts`.

### Technical details

DC-026 provides device reductions. DC-025 defines the workload and clock controls. The source references in the design are relative to the repository root. All measurements in this checkpoint are local reductions, simulations or existing host tests. No production binary or service was changed.

## Step 2. Deliver the intern guide

Published the reviewed design as its own PDF. Only the investigation and publication tasks are complete.

### Prompt Context

**User prompt** — See Step 1.

**Assistant interpretation** — Deliver a separate document for each ticket.

**Inferred user intent** — Make the design available for offline reading and annotation.

### Evidence and commits

The DC-027 guide was checked against source revision `5179ac4`. I ran `remarquee upload bundle` on the single guide with a two-level table of contents and non-interactive delivery. The command returned success.

```text
OK: uploaded DC-027 GPU instrumentation in Relay.pdf -> /ai/2026/12/20/DC-027
```

### Noteworthy decisions or failures

The upload confirms delivery to the reMarkable cloud. Device synchronization was not checked. The guide contains the references and measured example needed to read it independently of the ticket.

### Remaining requirements and next action

Implement checked probe bindings, per-request device accumulators and bounded transfers at existing fences.

## Step 3. Admit the probe and publish invocation-local observations

The initial implementation isolates device totals from host writes and event backpressure. The existing transport can carry these observations. It needed a pinned descriptor on the start and a second copy on the retained result. This checkpoint covers the host and transport. The GPU producer and Relay binding are being qualified separately.

### Prompt Context

**User prompt (verbatim)**

> Implement, and commit at appropriate intervals and keep a detailed diary as you work (using the diary format from the skill)
>
> After eac ticket,  write a detailed project report for the obsidian vault as a deep dive technical analysis blog post using a textbook writing style (no analogies, see skill).
>  Commit and push the bsidian vault when done (go-go-parc vault).
>
> Use subagent if appropriate

**Assistant interpretation** — Implement the DC-027 observation path alongside DC-026, keep evidence in this ticket and prepare the technical report.

**Inferred user intent** — Author, inspect and compare actual GPU measurements inside the existing inference workbench.

### What I did

- Read DC-026 and DC-027 and agreed on `Session::publish_probe(head, details, lost)` and `Session::finish_probe(rows, bins, saturated)`. The checked row plan from `edbcda8` carries the binary64 boundary bits.
- Added the demo `programs/margins.inference`. Running `node tools/decoding-compiler/inference.mjs tools/decoding-compiler/programs/margins.inference` produced counter, map and logits channel declarations. Concatenating the demo and `scripts/03-live.inference` before passing them through the same compiler produced `04-live.json`.
- Changed `Resident::compile`, `Program::instance` and `Output::results`. Updated the stream start and tested all three drains. Confirmed the SDK forwards new fields without a separate parser.
- Wrote `scripts/05-live.py` to exercise a cold observer, switch to a zero factor, switch back, republish, interrupt, reuse, and measure matched greedy pairs with and without detail. The zero factor forces ties without modifying the sampled scores.

### Why

Allocating bins on final readback lets earlier host writes exhaust the 256-bucket limit. Reserving the slots when binding the instance prevents that. The same descriptor accompanies retained results because the existing invocation lookup omits the start record.

### What worked

`cargo test --locked --offline -p inference-programs --lib probe::` passed four tests. The slow-consumer fixture fills the actual queue and causes one host event loss, two injected page omissions and four rejected host statistic writes, while preserving all rows. `cd tools/decoding-compiler && python3 -m unittest test_infer` passed four tests. `cargo +1.90.0 test --locked --offline -p serve --lib logits_pages_drain_on_text_tool_and_silent_completion` passed the text, tool and final-drain test.

### What didn't work

`cargo test --locked --offline -p serve --lib logits_pages_drain_on_text_tool_and_silent_completion` first overlapped the DC-026 module commit and reported `no method named probe found for struct Program`. After restoring the module, the default Rust 1.88 build failed in the existing model crate with `Some errors have detailed explanations: E0133, E0658` during AVX-512 compilation. `rustup toolchain list` showed an installed 1.90.0 toolchain. Using it passed without changes to the model.

### What I learned

The ordered event queue already stores f64 values. No bit conversion is needed for the detail payload. The final counts remain integers throughout the host path.

### What was tricky to build

The device plan has an independent instruction family. The ordinary event verifier looks for host emits, and aggregate discovery looks for Add and Histogram. The catalog now checks the exact device channel, destinations and result types separately and continues to validate every host instruction in the bundle.

### What warrants a second pair of eyes

Review the correlation of page ordinal, completed head and row at the CUDA fence. The event queue has one loss counter for all handlers in an instance. Its losses cannot be attributed to individual channels.

### What should be done in the future

Connect the workbench widgets and run both direct and replay qualification once the GPU code and exclusive benchmark slot are available.

### Code review instructions

Read `crates/inference-programs/src/probe.rs`, then the verifier and result packaging in `catalog.rs`. Repeat the focused Rust tests with Rust 1.90.0. Inspect the compiled demo and the two synthetic margins at equality in the host fixture.

### Technical details

Each probe owns one request-local counter and any declared bins. Finalization checks the bin extent and uses checked integer addition for reconciliation. Detail loss alone does not invalidate a distribution. The driver follows the DC-024 32-output protocol with three AB and three BA repetitions and independent loopback service state.
