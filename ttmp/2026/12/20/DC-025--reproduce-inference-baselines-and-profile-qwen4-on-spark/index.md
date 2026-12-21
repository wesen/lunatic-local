---
Title: Reproduce inference baselines and profile Qwen4 on Spark
Ticket: DC-025
Status: complete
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
LastUpdated: 2026-12-20T19:38:36.838990342-05:00
WhatFor: Start here before interpreting any subsequent performance claim.
WhenToUse: Use before running a new performance panel or attributing a throughput change.
---

# Reproduce inference baselines and profile Qwen4 on Spark

Reproduce historical and current Qwen4 measurements under matching prompts, cache state and clocks. Locate the cost that a compiler change could remove. Start here before interpreting any subsequent performance claim.

## Start here

[Measuring Qwen4 throughput on comparable workloads](design-doc/01-measuring-qwen4-throughput-on-comparable-workloads.md) is the intern guide. Read [the runbook](scripts/03-runbook.md) to reproduce the measurements or audit the saved records. [Tasks](tasks.md) lists the deliverables and [the diary](reference/01-diary.md) records the source review, experiments and publication.

## Results

The new 5179ac4 panel produced 60.67 ordinary, 110.44 stock DFlash2 and 115.75 fitted-selector tokens/s on the held-out first turns. All 364 outputs matched both the 65568f6 rebuild and the DC-011 archive. The stock build difference measured −1.78 percent in a sequential comparison, while the fitted policy improved the 5179ac4 stock rate by 4.81 percent. The latter comparison changes the policy within one build. Neither establishes a general speedup from GPU compilation.

The fresh builds used identical verification plans. Relative to the archive, the rebuild changed eight plans. Both orders of question 105 changed at position 267 for the lookahead, no-route, route and shuffled arms. The archived width was four and the rebuilt width eight. The output IDs agreed. This distinction matters for comparing internal work at fixed user-visible output.

The warmed counting control reached a median 161.81 tokens/s and score scaling 161.26. The corresponding mixed typed controls produced 106.29 and 106.99 pooled tokens/s. The independent CUPTI trace gave a 0.0808 percent ceiling for removing all exposed gaps between the measured graph launches.

Live Relay creation took 13.532 seconds and revision took 18.276. All five invocations matched their replayed sequences. Both artifacts failed Backspace in the offline browser. Legal entry, givens, row, column and box validation passed. The second version retained and toggled pencil marks. The preserved source shows why deletion failed.

## Evidence

- [Runbook and interpretation](scripts/03-runbook.md)
- [Per-question report with comparison failures and plan differences](scripts/report.json)
- [Graph and direct timing bounds](scripts/gaps/results.txt)
- [Browser outcomes](scripts/typed/browser.jsonl)
- [Initial clock comparison](scripts/01-clock-comparison.py) and [saved arithmetic](scripts/02-results.txt)

The project report is in go-go-parc at `Projects/2026/12/20/PROJECT REPORT - DC-025 - Measuring Qwen4 from verification rounds to a working program.md`, published on main in `ae10d81e`.

## Related tickets

- [DC-026 — Compile parallel operations and device state with CTK](../DC-026--compile-parallel-operations-and-device-state-with-ctk/index.md)
- [DC-027 — Program GPU probes and stream metrics into Relay](../DC-027--program-gpu-probes-and-stream-metrics-into-relay/index.md)
- [DC-028 — Compile sampling routing and activation policies to CUDA](../DC-028--compile-sampling-routing-and-activation-policies-to-cuda/index.md)
- [DC-029 — Evaluate GPU resident speculative decoding across rounds](../DC-029--evaluate-gpu-resident-speculative-decoding-across-rounds/index.md)
