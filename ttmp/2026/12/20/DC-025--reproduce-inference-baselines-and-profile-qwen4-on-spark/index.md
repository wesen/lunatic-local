---
Title: Reproduce inference baselines and profile Qwen4 on Spark
Ticket: DC-025
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://ttmp/2026/12/20/DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/scripts/06-relay.mjs
      Note: Live coding turns using the workbench engine
    - Path: repo://ttmp/2026/12/20/DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/scripts/08-browser.py
      Note: Artifact interaction checks
    - Path: repo://ttmp/2026/12/20/DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/scripts/measure.py
      Note: Paired workload and per-question comparison
    - Path: repo://ttmp/2026/12/20/DC-025--reproduce-inference-baselines-and-profile-qwen4-on-spark/scripts/panel.py
      Note: Pinned historical launcher
ExternalSources: []
Summary: Reproduce historical and current Qwen4 measurements under matching prompts, cache state and clocks. Locate the cost that a compiler change could remove.
LastUpdated: 2026-12-20T18:53:41.791088977-05:00
WhatFor: Start here before interpreting any subsequent performance claim.
WhenToUse: Use before running a new performance panel or attributing a throughput change.
---

# Reproduce inference baselines and profile Qwen4 on Spark

Reproduce historical and current Qwen4 measurements under matching prompts, cache state and clocks. Locate the cost that a compiler change could remove. Start here before interpreting any subsequent performance claim.

## Start here

[Measuring Qwen4 throughput on comparable workloads](design-doc/01-measuring-qwen4-throughput-on-comparable-workloads.md) is the intern guide. The implementation work remains open. [Tasks](tasks.md) lists the deliverables and [the diary](reference/01-diary.md) records the source review, experiments and publication.

## Evidence

The same stock runs yield 110.872 pooled HTTP tokens/s and 120.392 when individual rates are averaged. The DC-024 scale panel matched 144 out of 144 draft candidates per arm. The later breakdown gives 168.22 stock and 171.17 fitted for the single coding prompt across both orders. The paired.py client uses a private program socket. The Relay SDK is a different transport. Record both labels explicitly.

Reproduce the [experiment](scripts/01-clock-comparison.py) from the repository root and compare it with [the saved output](scripts/02-results.txt).

```sh
s=$(echo ttmp/2026/12/20/DC-025*/scripts)
python3 "$s/01-clock-comparison.py"
```

## Work to complete

- Freeze model and tokenizer identities, prompt sets, binaries, schedules and cache protocol.
- Reproduce the DC-011 held-out and DC-024 counting comparisons on matching revisions and check delivered IDs.
- Profile the dominant path, bound potential savings and publish uncertainty and failure records.
- Assess cold prompts and incremental coding turns with artifact checks.

## Related tickets

- [DC-026 — Compile parallel operations and device state with CTK](../DC-026--compile-parallel-operations-and-device-state-with-ctk/index.md)
- [DC-027 — Program GPU probes and stream metrics into Relay](../DC-027--program-gpu-probes-and-stream-metrics-into-relay/index.md)
- [DC-028 — Compile sampling routing and activation policies to CUDA](../DC-028--compile-sampling-routing-and-activation-policies-to-cuda/index.md)
- [DC-029 — Evaluate GPU resident speculative decoding across rounds](../DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/index.md)
