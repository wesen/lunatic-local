---
Title: Measuring inference with attachable probes
Ticket: DC-005
Status: active
Topics:
    - architecture
    - intern-guide
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda/rounds.rs
      Note: Qualification and timing harness
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Proposal producer
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Physical progress and callback accounting
    - Path: repo://crates/serve/src/lib.rs
      Note: Queue cancellation and output delivery
    - Path: repo://ttmp/2026/12/19/DC-002--compile-checked-decoding-rounds-with-ctk-and-rust/scripts/compiled.log
      Note: Archived traces for replay
ExternalSources: []
Summary: "Expose inference events to read-only programs with bounded aggregation, loss reporting and live inspection."
LastUpdated: 2026-12-19T20:53:34.240846417-05:00
WhatFor: "An operator can distinguish requested work, executed work, callbacks and visible output, and can measure the overhead of doing so."
WhenToUse: "Requires DC-004. DC-008 supplies device-side expert observations. Host replay and delivery instrumentation can proceed first."
---

# DC-005 / Measuring inference with attachable probes

A Qwen4 trace reports that a round produced fifteen tokens. The client had room for six. How many tokens should a throughput graph count? The answer depends on where the measurement was made. A device utilization study needs to know what the target evaluated. A generation study needs to know what the model advanced. An application studies what it could actually send.

This chapter designs a read-only program interface for all three questions. A **probe** is a small program attached to a named event. It receives a bounded view of that event and may update its own counters or publish a selected record. It has no authority to change the decision, consume model randomness or request another evaluation.

The initial domain is one Qwen4 single-slot CUDA request at a time, with other requests potentially waiting in the service queue. The host supports greedy and sampled generation and DFlash2 when enabled. The service also supplies lifecycle events for queued requests. A backend advertises the observations it can produce. DC-008 supplies the expert events on the GPU.

## Four counts from one round

Start with a case recorded by the DC-002 harness. Prefill processed a 38-token prompt and emitted the first output. The request allowed 18 outputs. Previous rounds delivered another eleven. At input position 49 the runner could use an extended proposal of sixteen input rows.

```text
input position 49         remaining output budget 6
       |
       v
target verifies 16 rows   anchor + 15 proposed tokens
       |
       v
14 proposals match        14 matches + correction = 15
       |
       v
device position 64        retained 15 inputs
       |
       v
callback loop stops       6 calls, 9 outputs undelivered
```

The **anchor** is the last output token, still pending as a model input. The target consumes it before the drafts. A mismatch supplies the correcting token. When every draft matches, the final row supplies a bonus token instead. Both cases give one more produced token than matched drafts. At a partial stop, the device may have advanced beyond the delivered history. A probe records that fact. It must never move the position counter to try to correct it.

The example has four useful quantities. The target did 16 rows of work, the kernel produced 15 IDs, the callback saw six IDs and a text renderer may publish fewer than six visible tokens. A stop ID, a text stop sequence or a disconnected reader can change the last count. In a streaming response, count published bytes or accepted stream writes where they actually occur. The server cannot know that a remote human saw the bytes.

## Run an investigation before modifying the engine

Run the following from the repository root at `0a3d1c4` with Python 3.

```sh
python3 ttmp/2026/12/19/DC-005*/scripts/01-audit-rounds.py
```

The program scans the `TRACE` records in DC-002's `scripts/compiled.log`. It prints aggregate values and checks prefix accounting. This fixture includes injected blocks, subsequent natural rounds and four baseline requests with unmodified proposals.

| Observation | Count |
|---|---:|
| All recorded rounds | 303 |
| Width shortened | 62 |
| Direct launches | 62 |
| Produced more than reached the callback | 161 |
| Total difference in IDs | 883 |
| Injected first rounds | 192 |
| Partial among injected first rounds | 88 |

The study deliberately exercises early stops. The fraction 88 out of 192 describes coverage of a test matrix. It cannot estimate how often real users stop a request. Likewise a direct launch need not imply clamping. The runner can disable graph replay for other reasons. Keep the fields independent even when the two counts happen to agree.

## Reading the implementation

Open `crates/cuda/src/qwen4_runner.rs`. Locate `RoundTrace` and `RoundStudy`, then follow `generate_inner`. The benchmark records `emitted - before` as `delivered` after the callback loop. That loop increments the counter before checking the callback's return value. The field can include the final stop token. In contrast, `panel` in `crates/cli/src/bin/perf_qwen4_cuda/rounds.rs` subtracts a final recognized stop ID from the trial's delivered count. Name the probe's first quantity `callback_count` to prevent accidental aggregation with the second.

The normal chat path passes no study. Refactor shared measurement at the existing points where facts become available. Reuse the DC-004 borrowed view. Keep benchmark-only draft injection and trace retention outside serving. Avoid allocating a vector of per-token records in every request just to service a counter.

Follow the other end of delivery through `crates/serve/src/lib.rs`. There `QueuedGenReq`, `prune_gone`, `pop_next`, `drain_generation_queue` and `run_generation` determine when work actually starts and whether a reader remains. The existing `done_line` and `dropped_line` summaries account for queue outcomes. HTTP response construction lives in `crates/serve/src/http.rs`. Ending inference and finishing stream writes are separate observations.

## Proposed hook reference

The table defines intended information and **publication time**, the first moment when a probe can use it. Give every event a request identifier, program revision, event kind and monotonic sequence within the request. Include a round index only for events that belong to one. Do not use reusable slot numbers as request identities.

- **request_start** occurs when the queue accepts the request. Record model identifier, token counts, time origin and allowed sampling parameters. A request pruned before execution still has a terminal event.
- **prefill_end** follows `prefill_first`. Report prompt length, checkpoint hit length, elapsed host time and whether the first output was produced. A one-token request can finish here with zero speculative rounds.
- **draft_end** describes a ready proposal, its span and optional confidence summary. The first proposal is prepared after prefill. Later proposals can be prepared inside the preceding round's graph. Attribute the proposal to the decision that could consume it, and separately record its producer. An unused prepared block is still work.
- **verify_end** follows completion of `run_df2_round` at the existing synchronization. Expose requested width, executed width, context mode, graph use, matched count, produced count and input positions. Exclude tentative token IDs from the standard schema.
- **sample_end** describes an output selected by the target. Include logical position, sampling mode and available statistics. Include the prefill output. Distinguish resolved model outputs from callback attempts. Restrict token IDs to explicitly permitted diagnostics.
- **round_end** follows completion of the callback loop. Add retained inputs, callback count, remaining budget at entry and elapsed time. Keep the original `RoundTrace` names in the archived reader.
- **expert_dispatch** exposes per-layer summaries for a device submission through DC-008. Track the originating request, round and layer even if the result arrives later. Mark the capability absent until its producer is available.
- **request_end** closes the generation record once. Distinguish queue departure, model completion, output limit, cancellation and failure where the service can identify them. Preserve an unknown reason where a Boolean callback supplies insufficient information.

### Event ordering and incomplete requests

An event timestamp records when the fact was observed. It need not measure how long its GPU producer ran. The existing `control_ns` measures host preparation and choice. The recorded `elapsed_us` includes other work and callback processing. They overlap. Adding them would double-count part of the round.

```text
request_start
   +--- pruned -----------------------> request_end
   |
   +--- prefill_end -> sample_end
               |           |
               |           +-- stop --> request_end
               v
       draft_end -> verify_end
                        |
                resolved samples
                        |
                    round_end
                        |
              continue or request_end
```

In this event stream, a resolved sample means an ID retained in the target's produced prefix. For each speculative round publish one such event per produced ID after resolving the prefix, even when callbacks stop early. For the opening example expect fifteen sample events and six callback attempts. The separately reported committed history of an application stops at its output boundary. DC-007 keeps that shorter history separate from speculative work.

A probe can count resolved samples after the host knows the prefix. It must not label discarded predictions from unaccepted draft histories as visible output. The service owns request closure even when the runner returns early. Use a single request record shared by the queue and active generator, transfer responsibility on dequeue and complete it at the final generation outcome. Deferred device summaries carry a correlation key and a completion marker. A reader can then tell whether the device totals are final.

## Writing and reading a probe

DC-004 defines the restricted authoring syntax, the checked instruction interpreter and revision lifetime. Extend the same map operation list with fixed counters, histograms and filtered event emission. A histogram counts occurrences in declared ranges. For acceptance, integer keys from zero through maximum width minus one represent all possible matched lengths exactly.

```ts
// Proposed source in acceptance.ts
const byWidth = histogramMap("matches", "width", "matched")
const missing = counter("uncalled")

on("round_end", r => {
    byWidth[r.width].observe(r.matched)
    if (r.produced > r.callback_count) {
        missing.add(r.produced - r.callback_count)
        emit(r.width, r.produced, r.callback_count)
    }
})
```

In the opening example this increments bin fourteen under width sixteen, adds nine to `uncalled` and emits one event. Running this on the qualification fixture should give a counter of 883, not 161. The latter is the number of event records before transport loss.

### Proposed runtime API

```text
RequestPrograms.observe(event_view)
Counter.add(unsigned_delta)
Histogram.observe(value)
EventSink.try_emit(schema_id, scalars)
Registry.inspect(name, revision) -> counters and losses
Registry.watch(name, revision) -> stream of records
```

For the first implementation add event types to the proposed `crates/inference-programs/src/` crate, implement the subscription check at the existing runner callbacks and keep delivery to watchers in `crates/serve/src/`. The command in `crates/cli/src/main.rs` can display a snapshot or subscribe to events. The proposed operator sequence for the example is

```sh
lunatic-local programs attach acceptance.ts
lunatic-local programs inspect acceptance
lunatic-local programs watch acceptance
lunatic-local programs detach acceptance
```

Run the watcher in a separate terminal while issuing the request. Use the DC-004 local operator connection for `programs inspect` and `programs watch`. Counters persist within their revision. Keep keys bounded by the enrolled schema. For latency, allow explicit bucket boundaries in declared units and include overflow. Derive useful boundaries from the measured distribution for the target workload. Do not turn prompt text or unbounded user IDs into persistent labels.

A slow watcher must not delay a GPU submission. Use a bounded channel per observed producer with nonblocking publication, then drain on a worker. Reserve storage at attachment from the operator's memory budget and maximum encoded record size. Keep an independent count of lost records. A ring of individual events alone loses even simple totals under pressure. Updating counters locally makes the totals independent of reader speed.

```text
on resolved round:
    if no subscribers for this kind: return
    construct scalar view from already available values
    run each read-only program for this request
        update bounded maps
        if program selected a record:
            assign sequence before enqueue
            if queue has no space: increment lost
watcher:
    read batches without taking the engine lock
    report revision, sequences and cumulative loss
```

Do not request a device transfer merely because a schema contains an optional measurement. Enable extra computation only for subscriptions that consume it. A complete draft-duration measurement inside a captured graph requires timed device instrumentation. Leave it absent until that measurement is implemented and quantify the overhead separately.

## Implementation and review plan

1. **Define the event views.** In the shared runtime add field definitions, availability and required permissions. Bind `RoundTrace.delivered` to `callback_count` in the fixture reader. Run the audit script, record expectations and add a separate stop-token case.
2. **Wire the producers.** Start with prefill, verification and round completion in CUDA. Bind queue departures and generation termination in the service. Add tests for pruning, cancellation during decoding, a one-token limit and an ordinary non-speculative request.
3. **Implement aggregation and transport.** Add the histogram and event helpers to admission and execution together. Attach the example and a second observer counting clamped widths. Force a full queue by pausing the reader. Verify counter totals and the identity between selected, enqueued and dropped records after draining.
4. **Qualify on Spark.** Reuse `perf_qwen4_cuda --study-policies` workloads and the production service path. Warm each prompt and reverse measurement order. Compare detached, counting and streaming runs with identical prompts and seeds. Measure total duration, time to first output, callback gaps, dropped records and allocated bytes. Check token IDs and physical progress in every case.
5. **Hand the results to an operator.** Ship width, acceptance, delivery gap and request latency probes. Add the expert workload example when DC-008 advertises the event. Document the difference between a request still running, a deferred device summary and a lost event.

The useful acceptance demonstration is a live question. Attach the example, run a short request, read both the counter and the event, then detach it. Explain from the same record why fifteen outputs appeared in the kernel trace and only six reached the callback.

## Later

- Cross-host clocks and distributed event ordering need a common request identity across servers.
- Full vocabulary dumps require a separate cost and data-access decision. Scalar probes suffice for the measurements here.
