---
Title: Accelerate exact long-context Qwen4 pool selection on GB10
Ticket: GB10-039
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Measure and reduce the work of Qwen4 attention indexing for long single-user generation while preserving exact scores, stable ties and ordered token positions."
LastUpdated: 2026-12-14T12:25:04.964622655-05:00
WhatFor: ""
WhenToUse: ""
---

# Accelerate exact long-context Qwen4 pool selection on GB10

The native CUDA runner has a 512-pool budget at four tokens per pool. Read the numerical log for shapes and outcomes, then use the analysis for the CUDA implementation and references to the older FP16 path.
