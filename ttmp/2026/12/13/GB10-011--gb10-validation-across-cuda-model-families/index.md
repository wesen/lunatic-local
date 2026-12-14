---
Title: GB10 validation across CUDA model families
Ticket: GB10-011
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compare actual CUDA model paths on the same Spark and prepare a portable evidence record for future work."
LastUpdated: 2026-12-13T21:44:38.495045354-05:00
WhatFor: ""
WhenToUse: ""
---

# GB10 validation across CUDA model families

Use the native Inkling run as one cell of a larger test matrix. Cover the shared Qwen4 DFlash2 path, a dense Qwen3.5 GGUF, Qwen3.6 MoE and Flint NVFP4. Record every available checkpoint and observed limitation. The scope is one DGX Spark. Multi-GPU claims require separate hardware. Per-model milestones keep their own records.
