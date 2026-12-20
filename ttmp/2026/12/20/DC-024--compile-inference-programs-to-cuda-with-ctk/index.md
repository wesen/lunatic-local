---
Title: Compile inference programs to CUDA with CTK
Ticket: DC-024
Status: active
Topics:
    - architecture
    - analysis
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compile bounded per-logit expressions to CUDA on demand and reuse them safely across pinned Qwen4 inference modes."
LastUpdated: 2026-12-20T15:44:05.18946033-05:00
WhatFor: "Deliver the first CTK device backend and assess its correctness, residency and runtime cost."
WhenToUse: "Read before adding device-side inference hooks or modifying graph selection for generated code."
---

# Compile inference programs to CUDA with CTK

**Status.** The design and isolated DGX Spark experiment are complete. The engine implementation and live qualification remain open.

## Start here

Read [From CTK to GPU code for Qwen4 inference](design-doc/01-from-ctk-to-gpu-code-for-qwen4-inference.md). It follows a score transform through the current host compiler, the proposed device IR, CUDA compilation, the sampler, the mode cache and the workbench. It includes the source syntax, wire example, ABI, API calls and test plan.

- [Implementation tasks](tasks.md) track four engineering milestones.
- [Diary](reference/01-diary.md) records the source revision, commands, limitations and delivery.
- [Change history](changelog.md) records the ticket milestones.
- [Review notes](various/01-guide-review.txt) identify first-draft questions addressed in the guide.

## Evidence

[01-lower.mjs](scripts/01-lower.mjs) builds two CTK expressions with the pinned toolkit. [02-spark.py](scripts/02-spark.py) generates CUDA for those fixed examples and uses NVRTC to compile and launch the maps. The [GB10 receipt](scripts/03-spark.jsonl) records two compilations and three launches. All 1,542 score comparisons matched. The repeated A reused the previously loaded function. This establishes isolated compilation and execution. The experiment did not use model weights or CUDA graph replay.

## Completion criteria

An operator can deploy two checked score maps, warm them, switch between pinned revisions and inspect their execution. The generated pass must cover first, ordinary and speculative target draws, preserve downstream masking and sampling, and keep code alive through graph retirement. Compare the exact score fixtures and measure setup, warm cost and switching independently.

DC-007 supplies sampling semantics, DC-010 measures the opportunity for device control and DC-013 documents the limits of cross-shape comparisons. DC-017 through DC-020 supply the catalog, API, typed language and graph reuse. DC-022 and DC-023 supply the workbench.
