---
Title: Explain the NInfer inference architecture and its Qwen4 performance on GB10
Ticket: GB10-044
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "An implementation-level account of the NInfer Qwen4 DFlash2 path on a single Spark, including measured effects and open performance questions."
LastUpdated: 2026-12-14T13:32:33.795767432-05:00
WhatFor: ""
WhenToUse: ""
---

# Explain the NInfer inference architecture and its Qwen4 performance on GB10

## Scope

Trace a request from the HTTP handler to the CUDA kernels and response at the exact public benchmark revision. Quantify where the system gets its throughput. Associate mechanisms with measurements only when a control exists. GB10-040 owns the same-device executable comparison. GB10-022 contains the public protocol and our full corpus baseline.
