---
Title: Compile sampling routing and activation policies to CUDA
Ticket: DC-028
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Specialize sampling, constrained decoding, expert ranking and activation edits without changing their defined semantics or access policy."
LastUpdated: 2026-12-20T18:53:43.550251209-05:00
WhatFor: "Build on DC-026, measure with DC-025 and use DC-027 for diagnostics."
WhenToUse: "Use before adding a generated policy at any of the three model sites."
---

# Compile sampling routing and activation policies to CUDA

Specialize sampling, constrained decoding, expert ranking and activation edits without changing their defined semantics or access policy. Build on DC-026, measure with DC-025 and use DC-027 for diagnostics.

## Start here

[Compiling inference policies into specialized CUDA kernels](design-doc/01-compiling-inference-policies-into-specialized-cuda-kernels.md) is the intern guide. The implementation work remains open. [Tasks](tasks.md) lists the deliverables and [the diary](reference/01-diary.md) records the source review, experiments and publication.

## Evidence

Moving a bias before the map changed the lower-ID greedy winner in one of 16 exactly representable pairs. The width-four grammar mask alone uses 124,160 bytes at this vocabulary size. Logical bytes in the script do not measure physical traffic. No NVRTC version of the full sampler was built.

Reproduce the [experiment](scripts/01-order-and-cost.py) from the repository root and compare it with [the saved output](scripts/02-results.txt).

```sh
s=$(echo ttmp/2026/12/20/DC-028*/scripts)
python3 "$s/01-order-and-cost.py"
```

## Work to complete

- Specify policy stages, specialize the programmed sampler and project grammar masks on device.
- Compile expert ranking across both routing paths and enforce authorized activation operations.
- Verify each site against equal inputs, validate prefix reuse and measure isolated and end-to-end cost.

## Related tickets

- [DC-025 — Reproduce inference baselines and profile Qwen4 on Spark](../DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/index.md)
- [DC-026 — Compile parallel operations and device state with CTK](../DC-026--compile-parallel-operations-and-device-state-with-ctk/index.md)
- [DC-027 — Program GPU probes and stream metrics into Relay](../DC-027--program-gpu-probes-and-stream-metrics-into-relay/index.md)
- [DC-029 — Evaluate GPU resident speculative decoding across rounds](../DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/index.md)
