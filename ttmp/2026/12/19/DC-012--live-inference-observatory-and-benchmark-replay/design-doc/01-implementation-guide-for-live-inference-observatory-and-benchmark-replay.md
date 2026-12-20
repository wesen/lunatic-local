---
Title: Implementation guide for live inference observatory and benchmark replay
Ticket: DC-012
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/inference-programs/src/control.rs
      Note: Local attachment and streaming commands
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Event ordering and loss accounting
    - Path: repo://crates/serve/src/lib.rs
      Note: Output and scheduling boundary
    - Path: repo://ttmp/2026/12/19/DC-008--programmable-gpu-execution-and-expert-routing/scripts/live8.py
      Note: Forced event loss and routing example
ExternalSources: []
Summary: Join bounded inference events into reproducible request timelines and independently reproduce the two archived benchmark panels.
LastUpdated: 2026-12-19T22:53:14.767780327-05:00
WhatFor: "Reproduce benchmark panels and compare the decisions and deliveries of two live requests."
WhenToUse: "Start here before implementing or reviewing DC-012."
---

# Reading a live inference trace and reproducing a benchmark

## What you will be able to explain

The native DFlash baseline in the first DC-011 pilot delivered 96.778 completion tokens per second. A loaded program delegating to the same governor delivered 106.736. These are pooled rates over 26 measured requests per arm. Before attributing a 10.29 percent improvement to the program, count full prompt cache hits. The baseline had 13 and the program had 26. In the second experiment each arm had 26. Their rates were 105.394 and 105.387 respectively. The second comparison changes what we can infer from the first.

DC-012 gives an operator two ways to investigate such a result. A benchmark view preserves the denominator, workload, cache conditions and output comparison. A request view shows which decision the runtime took and what it subsequently delivered. The input domain is a local Qwen4 CUDA server with a private program socket and pinned attachments, primarily single-slot greedy DFlash2, plus the two checked-in DC-011 JSONL panels. Use the DC-013 fixed-membership experiment to study the separate two-slot case. Scope every equivalence claim to the execution path exercised.

## Read the data producers in execution order

A request begins when the server accepts prepared input. The model reuses an eligible prefix of a previous computation and evaluates the remaining prompt. A draft model proposes successors of an anchor token. The verifier evaluates a block of target rows and determines the longest usable prefix and a replacement or bonus token. The runner can emit several tokens before selecting another width. The application can stop accepting them during a callback. A request trace must distinguish the planned work, executed work, committed prefix and delivery.

```text
HTTP admission     request id, binding, prompt length, limit
       |
       v
prefill             cached tokens, prompt tokens, duration
       |
       +--> decision ----> verification ----> resolution
       |   menu, action    row count, graph   progress, callbacks
       |        ^                                   |
       |        +-----------------------------------+
       |
       +--> expert totals and request completion
                        |
                bounded event queue
                        |
           single drain owner -> JSONL -> readers
```

Read the following files in this order. Keep a copy of `crates/inference-programs/schema.json` open. It declares the field names accepted at each hook.

- `crates/serve/src/http.rs`, especially `enqueue_prepared`, creates the request binding. The worker in `crates/serve/src/lib.rs` enters it. `Request::finish` and `Drop` in `crates/inference-programs/src/lib.rs` record completion. A cancelled request may have no rounds.
- `crates/cuda/src/qwen4_runner.rs` holds the DFlash loop. Find `select_verify_width`, `verify_end` and `round_end`. The selector receives features and a menu. A native return delegates a choice to the runner. Record the actual width separately, including a shortened final launch.
- `Session::observe` and `Session::select` in `crates/inference-programs/src/lib.rs` execute verified programs. DC-009 makes a set of handlers share one attachment and request identity. Observe the actual decision at its producer. Installing another active selector would change ownership of the decision.
- `crates/inference-programs/src/control.rs` implements `list`, `inspect` and `drain`. Run `lunatic-local programs --socket PATH list` to discover revisions. Use `inspect NAME` to see counters and queue occupancy. Each `drain NAME` consumes a page. Running `watch` concurrently would take events away from the recorder.

## Define a recording contract

Version the trace independently from the compiled program. A trace describes the meaning of each scalar position in a row. A compiled program describes instructions. Reordering two emitted arguments changes a reader's interpretation even if every instruction still passes verification.

A local collector should store the run metadata once, followed by the event pages in receipt order and the final accounting. Keep prompt text and raw token values out of the default recording. Use a workload ID and a digest of normalized output for the comparison. Include the build identifier, model and draft identity, precision, device, context size, slot count, seed, sampling settings, cache preparation and attachment revisions. A short registry revision is meaningful only within the server run that issued it.

| Record | Minimum interpretation |
| --- | --- |
| Request and prefill | Correlate request ID with limit, prompt length, cached length and timings. |
| Width decision | Preserve absolute position, availability, policy revision, proposed action, native choice and selected width. Record the inputs required by the policy under study. |
| Verification and resolution | Join by request and position. Record width, matched count, produced count, graph path, callback count and next position. |
| Sampling | Associate sampling index and sampling mode with the request. Report an unavailable observation when a fused path skips the hook. |
| Expert dispatch | Attribute the observed layer, expert, rows and hits to the request. The current summaries cover several launches. |
| End and accounting | Include outcome, elapsed time, delivery count, revision, queue occupancy and lost records. |

The simplest display would tail the server log. It cannot recover a missing decision or distinguish an empty result from a dropped one. A single collector and durable file also allow an offline reader to render exactly the evidence that a live reader saw. Reuse the private socket and the program compiler. A second HTTP endpoint would duplicate authorization and introduce a new data path.

```text
record(run, attachment):
    capture metadata, revision and initial counters
    while the workload is active:
        page = drain(attachment)
        append page in order, preserving its loss counter
    after producers finish, drain the remaining pages
    capture final counters and revision
    reconcile generated, consumed, queued and lost rows
    mark incomplete whenever continuity cannot be established
```

Use the queue identity at quiescence. Initial occupancy plus generated rows equals drained rows plus final occupancy plus the increase in lost rows. Account for resets when a name changes revision. Do not sum repeated samples of a cumulative counter. A useful exercise is to reproduce the archived DC-008 saturation run in `scripts/live8.py` under that ticket. Of 18,264 attempted emissions, 256 remained queued and 18,008 were lost. Reading every retained row still gives an incomplete history.

## Build the request and comparison views

Render a chronological table with one row per resolved position. Show the selector input and answer alongside the launch, matches, callbacks, elapsed time and graph flag. Keep service records and route summaries in separate sections. A single layer filter is useful during interactive diagnosis because reporting every expert may consume the queue before the first completion arrives. Label the filter wherever totals appear.

Compare independent requests using matched workload identities. Internal request IDs generally differ across runs. Align at the first common absolute position and stop causal interpretation at the first unequal observation. A choice of four followed by eight and a choice of eight followed by four have identical action histograms. Their first decisions differ. After that point the draft histories may already differ.

```text
for each matched request:
    compare manifest, cache state and output identity
    walk the ordered decisions together
    report the first different input, proposal, launch or resolution
    if one trace ends early, report the missing side
    if either trace lost rows, qualify the comparison as incomplete
```

Replay a deterministic feedback controller by initializing its state once per request, evaluating each recorded view and updating only on resolved rounds. Compare its proposal with the captured proposal before advancing. This tests decision reproduction on observed inputs. A new choice changes later inputs, so measuring an alternative execution requires a fresh model run. The two-slot output difference in DC-006 also requires comparing actual tokens at the runner boundary. An HTTP digest establishes only that two final messages differ.

## Verify the implementation independently

Start in DC-011's `scripts` directory. Run `python3 02-reduce.py pilot.jsonl` and `python3 02-reduce.py paired.jsonl`. The first file has 234 rows and the second 312. Both contain 156 measured requests. Include only forward and reverse phases, pair by ID and phase, and keep all six arms. A throughput rate for a group is the sum of completion tokens divided by the sum of elapsed seconds. Averaging individual rates gives short requests disproportionate weight.

1. Build the new reducer without importing `02-reduce.py`. Compare counts, per-category rates, full hits and output identities against its output. All 156 measured identities match paired plain in each file. Preserve the original mismatches if you later introduce a negative control.
2. Exercise a missing decision, a changed proposal, a revision replacement and a full queue. Ensure the reader exposes each discontinuity. Compare a healthy trace from a warmed native run with one from an active policy.
3. Repeat an identical workload with no attachment, aggregate counters, unconsumed emissions and continuous draining. Measure end-to-end duration, callback intervals and observer cost separately. A duration inside the interpreter excludes transport and consumer work. Include any overflow even during continuous draining.
4. Document exactly which fields were unavailable. A request-level routing summary cannot establish which expert made a particular round slow. That attribution requires DC-011's per-launch labels.

**Later** — Cross-machine aggregation needs aligned clocks and a remote authorization design. The local collector and terminal reader suffice for these experiments.
