---
Title: Finding and correcting divergent Qwen4 verification on the native FP8 and NVFP4 path
Ticket: GB10-020
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_hc_ple.cu
      Note: Per-row two-way FP32 partials
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Single-slot selection
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Partial-by-partial verification
ExternalSources: []
Summary: Pin the source of the default greedy response difference measured in GB10-015.
LastUpdated: 2026-12-13T22:38:14.907719529-05:00
WhatFor: ""
WhenToUse: ""
---
