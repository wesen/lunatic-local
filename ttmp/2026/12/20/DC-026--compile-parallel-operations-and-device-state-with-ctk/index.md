---
Title: Compile parallel operations and device state with CTK
Ticket: DC-026
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Lower parallel row operations, associative reductions and request-local device state through CTK. Fuse compatible operations and validate the generated plan."
LastUpdated: 2026-12-20T18:53:42.332532568-05:00
WhatFor: "DC-025 supplies performance controls. Start the compiler work with the DC-024 fixture."
WhenToUse: "Use when extending the typed device language or graph owner."
---

# Compile parallel operations and device state with CTK

Lower parallel row operations, associative reductions and request-local device state through CTK. Fuse compatible operations and validate the generated plan. DC-025 supplies performance controls. Start the compiler work with the DC-024 fixture.

## Start here

[Designing parallel inference programs with CTK and CUDA](design-doc/01-designing-parallel-inference-programs-with-ctk-and-cuda.md) is the intern guide. The implementation work remains open. [Tasks](tasks.md) lists the deliverables and [the diary](reference/01-diary.md) records the source review, experiments and publication.

## Evidence

The builder emitted a multiplier of 0.5 and best2. All 12 partition tests agreed with sorting. The smallest two winning IDs were 6 and 13, including at 248,320 columns. The descriptor is an authoring experiment. The device-side reduction, fold and memory checks are proposed work.

Reproduce the [experiment](scripts/01-reduction.mjs) from the repository root and compare it with [the saved output](scripts/02-results.txt).

```sh
s=$(echo ttmp/2026/12/20/DC-026*/scripts)
node "$s/01-reduction.mjs"
```

## Work to complete

- Extend CTK row semantics, frontend specialization and independent admission with checked shapes and effects.
- Generate fused maps and reductions, allocate bounded state and bind it before graph capture.
- Qualify exact reductions, resets, shape changes, code reuse and device cost.

## Related tickets

- [DC-025 — Reproduce inference baselines and profile Qwen4 on Spark](../DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/index.md)
- [DC-027 — Program GPU probes and stream metrics into Relay](../DC-027--program-gpu-probes-and-stream-metrics-into-relay/index.md)
- [DC-028 — Compile sampling routing and activation policies to CUDA](../DC-028--compile-sampling-routing-and-activation-policies-to-cuda/index.md)
- [DC-029 — Evaluate GPU resident speculative decoding across rounds](../DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/index.md)
