---
Title: Evaluate GPU resident speculative decoding across rounds
Ticket: DC-029
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Test whether keeping successive speculative rounds on the GPU can reduce exposed host time while preserving state, delivery and cancellation."
LastUpdated: 2026-12-20T18:53:44.304562646-05:00
WhatFor: "Measure first with DC-025. Reuse DC-026 device state for a bounded experimental continuation."
WhenToUse: "Use before changing the verification loop or its state ownership."
---

# Evaluate GPU resident speculative decoding across rounds

Test whether keeping successive speculative rounds on the GPU can reduce exposed host time while preserving state, delivery and cancellation. Measure first with DC-025. Reuse DC-026 device state for a bounded experimental continuation.

## Start here

[Executing bounded speculative rounds on the GPU](design-doc/01-executing-bounded-speculative-rounds-on-the-gpu.md) is the intern guide. The implementation work remains open. [Tasks](tasks.md) lists the deliverables and [the diary](reference/01-diary.md) records the source review, experiments and publication.

## Evidence

Across 244 traced graphs, 120 pairs had 2,522,080 ns of potentially removable delay. Only 92 pairs shared a realized width. The fixed-work gain bound for the recorded pairing is 0.039664 percent. A fixed-width pair would have a new schedule. Remeasure the opportunity on that control before investing in production code.

Reproduce the [experiment](scripts/01-pair-bound.py) from the repository root and compare it with [the saved output](scripts/02-results.txt).

```sh
s=$(echo ttmp/2026/12/20/DC-029*/scripts)
python3 "$s/01-pair-bound.py"
```

## Work to complete

- Refresh the timing bound with matched traces and document the decision to prototype or stop.
- If justified, implement one bounded experimental multi-round graph with explicit state, delivery and cancellation rules.
- Compare every boundary with uninterrupted execution and publish performance and correctness evidence or a documented negative decision.

## Related tickets

- [DC-025 — Reproduce inference baselines and profile Qwen4 on Spark](../DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/index.md)
- [DC-026 — Compile parallel operations and device state with CTK](../DC-026--compile-parallel-operations-and-device-state-with-ctk/index.md)
- [DC-027 — Program GPU probes and stream metrics into Relay](../DC-027--program-gpu-probes-and-stream-metrics-into-relay/index.md)
- [DC-028 — Compile sampling routing and activation policies to CUDA](../DC-028--compile-sampling-routing-and-activation-policies-to-cuda/index.md)
