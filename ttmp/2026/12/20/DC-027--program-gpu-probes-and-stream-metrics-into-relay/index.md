---
Title: Program GPU probes and stream metrics into Relay
Ticket: DC-027
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Capture bounded GPU observations and report distributions, dropped samples and per-call provenance in Relay."
LastUpdated: 2026-12-20T18:53:42.923916483-05:00
WhatFor: "DC-026 provides device reductions. DC-025 defines the workload and clock controls."
WhenToUse: "Use to add read-only probes, client instrumentation or exports."
---

# Program GPU probes and stream metrics into Relay

Capture bounded GPU observations and report distributions, dropped samples and per-call provenance in Relay. DC-026 provides device reductions. DC-025 defines the workload and clock controls.

## Start here

[Tracing GPU score distributions from CUDA to Relay](design-doc/01-tracing-gpu-score-distributions-from-cuda-to-relay.md) is the intern guide. The implementation work remains open. [Tasks](tasks.md) lists the deliverables and [the diary](reference/01-diary.md) records the source review, experiments and publication.

## Evidence

The two invocations provided 49 and 57 rows. The generic latest-result lookup returned 57. The sum was 106 and both event IDs survived. The proposed schema adds a descriptor to the start record. There is no GPU margin capture in this experiment.

Reproduce the [experiment](scripts/01-relay-merge.mjs) from the repository root and compare it with [the saved output](scripts/02-results.txt).

```sh
s=$(echo ttmp/2026/12/20/DC-027*/scripts)
node "$s/01-relay-merge.mjs"
```

## Work to complete

- Implement checked probe bindings, per-request device accumulators and bounded transfers at existing fences.
- Integrate observations with catalog results and streaming, including precise loss accounting.
- Implement Relay aggregation, charts, tiles and HTML exports and qualify isolation, parity and cost.

## Related tickets

- [DC-025 — Reproduce inference baselines and profile Qwen4 on Spark](../DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/index.md)
- [DC-026 — Compile parallel operations and device state with CTK](../DC-026--compile-parallel-operations-and-device-state-with-ctk/index.md)
- [DC-028 — Compile sampling routing and activation policies to CUDA](../DC-028--compile-sampling-routing-and-activation-policies-to-cuda/index.md)
- [DC-029 — Evaluate GPU resident speculative decoding across rounds](../DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/index.md)
