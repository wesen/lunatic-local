---
Title: Compile parallel operations and device state with CTK
Ticket: DC-026
Status: complete
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/logit_jit/rows.rs
      Note: Trusted reduction and counter fold
    - Path: repo://crates/cuda/src/logit_jit/rows/tests.rs
      Note: Device qualification and matched intervals
    - Path: repo://crates/cuda/src/qwen4_runner/rows.rs
      Note: Invocation storage and completion ordering
    - Path: repo://ttmp/2026/12/20/DC-026--compile-parallel-operations-and-device-state-with-ctk/scripts/04-device.txt
      Note: Spark device evidence
ExternalSources: []
Summary: Lower parallel row operations, associative reductions and request-local device state through CTK. Fuse compatible operations and validate the generated plan.
LastUpdated: 2026-12-20T19:39:08.089931636-05:00
WhatFor: DC-025 supplies performance controls. Start the compiler work with the DC-024 fixture.
WhenToUse: Use when extending the typed device language or graph owner.
---

# Compile parallel operations and device state with CTK

Lower parallel row operations, associative reductions and request-local device state through CTK. Fuse compatible operations and validate the generated plan. DC-025 supplies performance controls. Start the compiler work with the DC-024 fixture.

## Start here

[Designing parallel inference programs with CTK and CUDA](design-doc/01-designing-parallel-inference-programs-with-ctk-and-cuda.md) is the intern guide. The typed row observer is implemented for materialized, single-slot Qwen4 HF CUDA projections. [Tasks](tasks.md) lists the deliverables and [the diary](reference/01-diary.md) records the source review, experiments and publication.

## Evidence

The builder emitted a multiplier of 0.5 and best2. All 12 partition tests agreed with sorting. The smallest two winning IDs were 6 and 13, including at 248,320 columns. This initial authoring experiment predates the production implementation.

Reproduce the [experiment](scripts/01-reduction.mjs) from the repository root and compare it with [the saved output](scripts/02-results.txt).

```sh
s=$(echo ttmp/2026/12/20/DC-026*/scripts)
node "$s/01-reduction.mjs"
```

## Implemented and measured

The typed `on logits` observer applies a private multiply and clamp chain, finds the best two distinct token IDs and computes a binary64 margin. The request owns its row counter, optional histogram and threshold event page. The device runner rejects the native greedy head when no FP32 score buffer exists.

- The frontend and Rust verifier landed in `edbcda8`, the runtime in `0cc2691` and the isolated checks in `159e9b4` and `3b1ffd7`.
- [Device evidence](scripts/04-device.txt) covers 4,380 exact summaries and 218,203,560 unchanged score and guard words. Run [the timing analysis](scripts/05-intervals.py) on the saved output. [The device runner](scripts/03-device.sh) executes new work on a CUDA-enabled Spark.
- In the shared DC-027 comparison, graph and direct execution matched across 40 completed calls per policy. Histogram observation added a median paired 4.050 ms on the graph counting workload. Fusion saved 8.480 µs at eight rows and cost 184.608 µs at sixteen rows on ascending synthetic scores. See diary Step 6 for controls, measurement scope and limitations.

## Related tickets

- [DC-025 — Reproduce inference baselines and profile Qwen4 on Spark](../DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/index.md)
- [DC-027 — Program GPU probes and stream metrics into Relay](../DC-027--program-gpu-probes-and-stream-metrics-into-relay/index.md)
- [DC-028 — Compile sampling routing and activation policies to CUDA](../DC-028--compile-sampling-routing-and-activation-policies-to-cuda/index.md)
- [DC-029 — Evaluate GPU resident speculative decoding across rounds](../DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/index.md)
