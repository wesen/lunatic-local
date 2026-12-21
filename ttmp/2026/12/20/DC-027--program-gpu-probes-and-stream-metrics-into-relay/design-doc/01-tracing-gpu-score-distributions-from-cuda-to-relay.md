---
Title: Tracing GPU score distributions from CUDA to Relay
Ticket: DC-027
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner/activation.rs
      Note: Existing summary capture and readback
    - Path: repo://crates/inference-programs/src/catalog.rs
      Note: Event and result transport
    - Path: repo://crates/serve/src/http/inference.rs
      Note: Streaming lifecycle
    - Path: repo://tools/decoding-compiler/workbench/src/Inspector.tsx
      Note: Operator metrics view
    - Path: repo://tools/decoding-compiler/workbench/src/metrics.ts
      Note: Chart inputs and aggregation
ExternalSources: []
Summary: "Capture bounded GPU observations and report distributions, dropped samples and per-call provenance in Relay."
LastUpdated: 2026-12-20T18:53:58.987004039-05:00
WhatFor: "Guide a new contributor through the current code, decisions and qualification for DC-027."
WhenToUse: "Use to add read-only probes, client instrumentation or exports."
---

# Tracing GPU score distributions from CUDA to Relay

During a long reply, the verification graph may evaluate several candidate positions and deliver only one token. A researcher wants to know whether the model assigned very similar scores to its best two choices at those positions. A chat transcript cannot answer that question. This guide describes how to compute the observation while the scores are resident on the GPU, transport a bounded result and display it with the correct call and revision in Relay.

Start with a single **probe**, a read-only computation attached at a named point of execution. Its **margin** is the difference between the two largest scores for distinct token IDs in one projected row. A zero margin means a tie. A small margin is evidence about the score ordering at that site. It is neither a calibrated probability nor proof of a bad prediction.

The goal is a repeatable observation with a measurable cost. The proposal builds on the row compiler in DC-026. The end-to-end trace below explains which current components to reuse and what remains to be built.

## What the user should see

An **invocation** is a single model generation with its own program instances. A Relay **turn** may include several invocations, for example one to request a tool and another to interpret its result. Each invocation starts with exact mode and program references. A **revision** distinguishes two publications of a program with the same name. The view for one invocation must remain usable even after a later publication.

Assume an invocation evaluates four rows. The margins are 0, 0.25, 1 and 2 in score units. Choose boundaries 0.25 and 1 for this example so both equality cases occur. The intervals are left-closed and right-open, with the last interval extending upward. A margin exactly equal to a boundary belongs to the higher bin.

| Interval | Observed values | Count |
|---|---|---:|
| Less than 0.25 | 0 | 1 |
| At least 0.25 and below 1 | 0.25 | 1 |
| At least 1 | 1, 2 | 2 |

A predicate selecting margins below 0.25 emits one detail event. Even if the client elects to retain no individual detail, the histogram should still count four rows. If only the first target draw was delivered, keep the label **evaluated rows** on the histogram. A separate metric counts delivered IDs.

The proposed syntax extends DC-026's row observer. It is a sketch for the compiler author, not an accepted source file at revision `5179ac4`.

```text
program Margins {
  device counter rows
  device histogram gap(0.25, 1.0)
  on logits(r) {
    let d = margin(top2(r.values))
    rows += 1
    gap.observe(d)
    if d < 0.25 {
      emit closeChoice { row: r.row, gap: d }
    }
  }
}
```

The probe reads finite target scores immediately after projection, before any logit edit, grammar mask or sampling filter. This makes the site comparable when a mode changes its sampling policy. It summarizes raw target separation. A filtered winner may have a different margin.

## The system from device to browser

The producer and consumers run on different schedules. The CUDA stream orders operations on the device. The worker waits at a **fence**, a synchronization point that makes preceding results safe for the host to read. A separate HTTP task drains program events during generation. Relay's browser receives them later.

```text
target projection -> row reduction -> histogram + details
          |                                  |
          v                           same-stream copy
  map and sampler                            |
          |                                  v
          +------------ existing completion fence
                                  |
                       program instance statistics
                                  |
                  Output.drain() / Output.results()
                                  |
                   HTTP stream -> Relay invocation
                                  |
                  chart / Results / tile / HTML
```

The important boundary is the fence. An application reading the buffer before the device finishes can combine a partial count from this round with stale detail from the last. A program that reads the buffer only at request end cannot show progress while the model is writing a long tool body.

### Existing mechanisms to inspect

- `crates/cuda/src/qwen4_runner/activation.rs` already binds an approved descriptor, clears per-request storage and copies compact summaries in `finish_activations`. It demonstrates the ownership pattern for final totals. It does not provide per-round score observations.
- `crates/cuda/src/qwen4_runner.rs` contains `launch_sampled_head`, `program_token` and `run_df2_round`. These distinguish recording a launch from waiting for its results. A captured graph can replay many times without re-entering the recording code.
- `crates/inference-programs/src/lib.rs` implements `Stats::publish` and `Stats::add`. `catalog.rs` creates an instance for each bound program and implements `Output::drain` and `Output::results`.
- `crates/serve/src/http/inference.rs` attaches request IDs and sequence numbers. The stream drains events on text and tool fragments and once more before final results. It retains the completed summary for the caller.
- In `tools/decoding-compiler/workbench`, `server/turn.ts` follows a pinned mode through tool calls. `src/run.ts::reduceTurn` stores events, results and completion per invocation. `src/metrics.ts::instruments` prepares chart data. `src/Inspector.tsx` chooses call scope, renders panels and snapshots data for export.

## A measured aggregation problem

Run this Node experiment from the checkout root with the workbench dependencies present.

```sh
s=$(echo ttmp/2026/12/20/DC-027*/scripts)
node "$s/01-relay-merge.mjs"
```

It reads two actual DC-024 execution records with 49 and 57 projected rows. It creates a synthetic two-call answer whose results both have the name Margins, then invokes the current `instruments` function. The event list retains both invocation IDs. The generic result lookup returns 57. The total across both calls is 106. The generic lookup deliberately represents the latest call. A whole-turn histogram built from that lookup would omit 49 observations.

The same experiment estimates the payload scale. With 248,320 columns, copying all 106 FP32 rows would require 105,287,680 bytes. Even two 32-bit summary words per row would use only 848 bytes. This comparison describes logical sizes, excluding transport headers. The proposed design sends fixed counters and only selected detail. The experiment did not measure GPU transfer time or acquire genuine margins.

## Device design and ownership

Support the single-device, single-slot CUDA Qwen4 target with FP32 projected rows of the existing sampled or programmed head. Some native greedy paths use a fused argmax without a full FP32 score buffer. A probe cannot read scores that those paths never materialize. For the initial implementation, require an explicitly programmed head for a greedy observation. Use the unchanged-temperature control from DC-024 in both comparison arms. At binding report “logits probe requires materialized target scores” for an incompatible head. Silently changing the projection to obtain a measurement would confound the experiment.

Use a verified DC-026 reduction with fixed histogram boundaries and a bounded detail buffer. Each row contributes one summary to the ordered fold. Each head can generate at most one detail per evaluated row for this observer. Size that temporary queue by `MAX_VERIFY_W` and the number of approved producers, with checked products and a shared allocation budget. A growing vector indexed by generation length would make long runs progressively more expensive.

```text
at bind:
    assign invocation slots and zero total counters
at each recorded projection:
    compute margins in row order
    increment the matching cumulative bin for each row
    write details for matching rows to this head's page
    enqueue the page copy on the same stream
after the existing fence:
    join details to invocation, revision and head index
    publish in row order through the instance
at finalization:
    transfer cumulative totals once
    reconcile rows, bins and loss counters
```

Use separate storage for cumulative counters and per-head detail. Reset the page length inside the captured sequence. Reset cumulative counters once at bind, outside replay. In `runtime.rs` use the existing `DeviceBuffer`, `HostMappedBuffer` and `copy_dtoh_raw_async` interfaces. For one-row delivery consume the page after the synchronization in `program_token`. For verification consume it after the existing round fence. Keep the buffer alive until the last writer has finished, including a disconnected stream.

For example, the first page may contain one detail for four rows. A subsequent four-row projection with no matches must report page length zero. The device histogram now accounts for eight rows. Adding the cumulative values four and eight at the client would incorrectly count twelve. Only the final histogram enters the turn total.

A page copied for a head is an ordered snapshot of physical work. Give every detail a head ordinal and a zero-based row within that head. The compiler declares `row` and `gap` from the source. Add the host-derived `head` as reserved metadata for this channel when publishing, and validate the resulting field count in the device branch of `Resident::compile`. Derive the ordinal from actual completions, not graph capture. Preserve the current sampler's masks and random seeds. Expose neither the two winning token IDs nor the raw score arrays to the observer's output.

## Compiler, admission and transport

The source parser must recognize a declared device histogram and check that boundaries are finite and strictly increasing. The program's combined bucket count, including its open-ended final bin, must fit the existing statistic budget. Lower the predicate and output schema to the plan from DC-026. Recheck these constraints in Rust and validate the event fields and exported counts against that plan.

`Resident::compile` currently discovers channels by looking for `Op::Emit` and discovers maps and histograms in ordinary instructions. Extend that verification to declared device outputs. Reuse `Kind::Counter` and `Kind::Map` for the row count and bin-index counts, with immutable boundaries in the probe descriptor. Avoid an arbitrary JSON result channel. Expose the descriptor with the pinned publication so a client can interpret the bin indices after a mode is replaced.

Use the existing operator registration, publication and invocation APIs. Operators submit definitions through `POST /v1/programs` and compose them through `POST /v1/modes`. Clients can call only their granted modes through `POST /v1/infer`. A grant covers revisions of the mode name, so publish score observations under an explicitly authorized mode. Keep operator execution fields separate. The current start record provides references, and adding bin descriptors requires a change to `InvocationStream::run` and the client record types. The transport should use the current records with the following proposed contents.

```text
inference.start    mode pin, program pins, bin descriptors
program.event      Margins, closeChoice, head, row, gap
program.result     Margins, rows, gap bins, loss counters
inference.complete usage and timing
```

The outer stream sequence establishes transmission order. Program-local sequence and the head and row fields identify observation order. A client should not reconstruct kernel durations by subtracting event arrival times. The final drain handles a response with no further text.

### Account for incomplete observations

`Stats::publish` currently bounds pending events at 256 and increments `lost` when full. `Stats::add` counts rejected updates separately in `dropped` and marks saturated counters. Preserve those meanings. Count device-page omissions separately from host queue losses. A full event queue need not invalidate a complete histogram. Label which data are partial. On cancellation preserve the existing transport's terminal behavior and avoid treating an interrupted call as an empty completed one.

## Relay implementation and acceptance

Add a probe-specific aggregation in `instruments` alongside the generic latest-result map. For each selected invocation group results by program, exact revision, site and ordered boundaries. Add bin counts only for compatible groups. Sum counts before computing fractions. An unweighted mean of two fractions overweights the smaller call. Keep the program and invocation IDs on each event. An uncompleted invocation contributes live detail and a pending label.

Use the existing widget definition and field binding in `Inspector.tsx`. The following definition uses the current event binding syntax with the proposed channel. Each point represents one qualifying event. Its step is a display index, not a token position.

```json
{
  "kind": "chart",
  "title": "Small margins",
  "when": "events.closeChoice",
  "props": {
    "rows": "$events.closeChoice",
    "x": "step",
    "ys": ["gap"],
    "labels": ["Margin"]
  }
}
```

Use a separate count table or bin chart for the full population, since a thresholded event series omits most rows. In an all-calls view annotate or split the series by pinned revision just as for the bins. Add an evaluated-row count, a bin-count chart and a table of matching events. Expose call selection in all three. Reuse the Results YAML renderer and the existing tile and HTML export paths. Include units, revision, boundaries, call scope and losses in the export snapshot. Preserve the separate opt-in for including chat content.

Implement and validate in the following order.

1. Add a host fixture for the four margins above. Check exact-boundary assignments, duplicate boundaries, missing fields and budget overflow. Verify the descriptor from source through admission.
2. Attach the read-only reduction on the Spark. Compare with the same head without the observer. Check that score words, IDs, accepted counts and positions agree under direct and replay. Alternate revisions and cancel before a new bind to expose stale totals.
3. Exercise ordinary text, streamed tool arguments, a silent final drain and a slow consumer. Force a small test queue so a loss is deterministic. Check that bins still sum to rows when only detail was lost.
4. Extend `workbench/test/metrics.test.ts` with 49 and 57 rows, different bin revisions, a selected call and an interrupted call. Verify the same counts in the inspector, detached tile and offline HTML. Measure the cost separately for totals alone and event detail with DC-025.

The deliverable is a probe that a user can edit, bind, inspect and export while retaining a precise answer to what was counted. A correct number attached to the wrong invocation is a failed observation.

## Later

- Observing fused native argmax requires a reduction inside that kernel with separate arithmetic qualification.
- Per-expert and activation distributions require site-specific read contracts and sensitivity review.
- Cross-request dashboards require explicit retention and caller isolation beyond the current turn.
