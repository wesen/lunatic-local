---
Title: Implementation guide for programmable inference diagnostics and flight recording
Ticket: DC-014
Status: active
Topics:
    - architecture
    - analysis
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Post-resolution measurements
    - Path: repo://crates/inference-programs/src/control.rs
      Note: Private operator socket
    - Path: repo://crates/inference-programs/src/lib.rs
      Note: Event queue and request frame
    - Path: repo://tools/decoding-compiler/programs.mjs
      Note: Verified recorder instructions
ExternalSources: []
Summary: Design a bounded recorder for DFlash round history, conditionally publish diagnostic evidence and account for work and losses.
LastUpdated: 2026-12-19T22:53:14.301844366-05:00
WhatFor: "Record bounded histories of resolved DFlash rounds and publish them on an operator-defined condition. Measure the cost, the retained evidence and every loss."
WhenToUse: "Start here before implementing or reviewing DC-014."
---

# DC-014 / Diagnosing a decoding round while the server runs

A request that returns 64 tokens can execute more than 64 predictions. An operator investigating slow responses needs to know which computations ran, which results the engine retained and how much of the result reached the delivery callback. Recording every activation or every expert choice in a text file can change the workload substantially. The recorder in this chapter retains recent scalar observations and publishes them only when an operator-defined condition occurs.

This design starts with `ccef9d1` and uses the request-local state developed in DC-009. It covers a single CUDA Qwen4 text request with DFlash, including a terminal partial round. The records describe what the engine measured. They do not contain prompt strings, generated token IDs, hidden vectors or a GPU checkpoint. Replay of observations can diagnose a scheduling decision. It cannot resume a model.

## The measurement point

Open `crates/cuda/src/qwen4_runner.rs` and read `generate_pinned`. A round begins with an anchor, the most recently emitted token whose model input still needs to be processed. The device verifies a block containing that anchor and candidate inputs. Each matched candidate permits another input to survive. The first differing prediction supplies a replacement. A full match supplies a bonus prediction. The device also advances the model state. The server callback can stop earlier.

```text
select -> verify -> device commit -> callback attempts
                        |                    |
             position, produced        callback_count
                        |                    |
                        +------ round_end ---+
                                    |
                           retain in request
                                    |
                           condition true?
                            /           \
                       continue       publish
```

Inspect `RoundTrace` and `crates/inference-programs/schema.json`. The following fields define distinct observations.

- `width` is the number of rows actually evaluated. The request can ask for a larger regular shape than the available context permits.
- `matched` counts accepted candidates. `produced` includes the correction or bonus. For this DFlash convention the equality is `produced = matched + 1`.
- `retained_inputs` counts device input positions advanced. Measure it independently as `next_position - position`. Copying the produced count into both fields would make a consistency test tautological.
- `callback_count` counts attempted callbacks. `request_end.sent` counts successful service channel sends on the instrumented path. A client may disconnect after either event.
- `elapsed_us` measures the host-observed round interval including the callback loop. `control_ns` measures a smaller host section. Neither field directly measures exclusive kernel time.

Take a real magnitude from DC-005. The 64-output exercise observed 66 samples, 18 verifications and two predictions without callbacks. The initial sample occurs before the first round. A subsequent width-eight round might produce three outputs and offer only one. In that case five evaluated rows were outside the retained output and two produced predictions were outside the callback sequence. The two quantities answer different questions.

## Separating invariants from triggers

A **trigger** is an operator-defined reason to inspect recent behavior. A delivery gap is a good trigger even though it is permitted on a terminal round. An **invariant** is a property that the declared execution mode promises. A violated invariant should be recorded separately from an unusual yet legal observation. For a successful DFlash resolution verify the following.

```text
1 <= produced <= width
matched + 1 == produced
0 <= callback_count <= produced
next_position == position + retained_inputs
retained_inputs == produced
```

Check the assumptions before applying these rules to another backend. The model-side early-stop convention can retain a different prefix. Where an incorrect continuation could corrupt execution, the engine must enforce its own bounds before publishing state. Diagnostic code only observes and reports. It must never perform a corrective write or make an extra random draw.

## A small programming interface

At the starting revision `emit` immediately appends an event to a revision's queue. A reader calls `programs drain NAME` to consume a page or `watch NAME` to poll. A trigger needs access to earlier observations which may have occurred before the operator started reading. The following proposed operations extend the same restricted language. The example uses the round index and physical counts to make each row interpretable.

```ts
const work = counter("rows")
const missed = counter("uncalled")

on("round_end", r => {
  work.add(r.width)
  missed.add(r.produced - r.callback_count)
  remember(r.position, r.width, r.matched,
           r.produced, r.callback_count,
           r.retained_inputs, r.elapsed_us)
  if (r.produced > r.callback_count) {
    trigger("delivery_gap")
  }
})
```

Implement `remember` as one bounded append in the current request's frame. The order of the statements puts the triggering record in the snapshot. `trigger` accepts a reason literal verified at admission. Publishing the remembered rows through the existing queue reuses the same consumer, sequence and revision boundaries. Include a capture identifier, reason, request ID and relative ordering. A consumer can then tell whether consecutive rows describe the same trigger.

Choose capacity from the event and request budgets. Existing events carry at most 32 scalar arguments and the revision queue holds 256 events. For a fixed history of at most 32 rows the largest retained numeric payload is 32 × 32 × 8 bytes, or 8 KiB before metadata. It occupies at most one current drain page when the queue is empty. Allocate history only after an armed program records data. Cap the number of append and trigger instructions per invocation so the existing instruction bound also bounds publication work. An oldest-row eviction is expected during normal recording. Count it separately from records lost because the publication queue was full.

## Implementation and lifetime

The parser and emitter in `tools/decoding-compiler/programs.mjs` already lower argument lists for `emit`. Reuse that traversal for remembered values. Validate the resulting artifact again in `crates/inference-programs/src/lib.rs`. A hand-written file must not acquire a capability that a source file lacks. Restrict recording to resolved events, reuse scalar register checks and the existing name grammar for reasons, and retain the aggregate instruction ceiling. The alternative is an unconditional external collector. That is simpler for short investigations, but incurs continuous publication and cannot reconstruct overwritten pre-trigger rows.

```text
remember(values):
    if request history full:
        evict earliest and increment overwritten
    append owned scalar values

trigger(reason):
    assign a revision-local snapshot number
    publish recent observations in oldest-first order
    account for all unavailable queue capacity
    retire this captured interval
```

Three different lifetimes matter. The frame belongs to one request and one attachment revision. The aggregated counters belong to the revision across many requests. The operator sees the live revision through the private socket. Replacing an attachment pins the old code for existing requests without moving their history into the new one. An operator who needs the last old capture must plan the collection before replacing its name. Never retain a pointer into a reusable CUDA buffer or into a transient register array.

A useful accounting program can accumulate rows, predictions, matches, callback attempts and elapsed time. For an interval of several requests compute total delivered work over total time. Averaging individual round rates gives a different result. The first target draw and ordinary tail are outside the sum of speculative rounds. Record them using `sample_end` and `request_end` when reconciling a complete request. Count expert assignments from `expert_dispatch.hits` only once per layer and expert. Summing its repeated layer row count would overstate work.

## Exercises and acceptance tests

Begin with `cargo test --locked --offline -p inference-programs` and the Node compiler tests. Read the DC-008 exercise `scripts/live8.py` for a reproducible example of attaching a program, filling a queue and draining it. Use a private owned socket directory. The socket controls active inference programs and should stay on the authorized operator host.

1. Construct a short sequence of valid observations. Include a full match, a first mismatch and a partial terminal delivery. Check the exact retained order and reason. Insert a deliberately wrong retained count in an offline fixture and require an invariant diagnostic without changing production state.
2. Run more records than fit in one history and verify that the retained suffix and overwrite count agree. Trigger while the publication queue is saturated. Reconcile published, drained, queued and lost rows. DC-008 recorded 18,264 events with no reader and retained only 256. A loss counter is essential to interpreting that trace.
3. Cancel a request before the next trigger, reuse its slot and check the first captured ID. Replace the program between admission and resolution. The old request may finish under the old revision, but no later request may see its unpublished history.
4. Compare disabled, armed but silent, and deliberately triggered conditions on the same warmed prompts. Use the DC-011 immediate prime protocol. Include an undrained and a continuously drained run. Record message equality, delivery counts, callback timing when available and host duration. Report the total overhead including delivery to the operator.

**Later** — Capturing actual device state for restart requires an explicit ownership, confidentiality and restoration protocol. Per-layer GPU timing requires measurements at device boundaries. Neither can be inferred from this scalar recorder.
