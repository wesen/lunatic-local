---
Title: Preserving the Qwen4 decode reduction while reusing FP8 weights
Ticket: GB10-038
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_hc_ple.cu
      Note: FP8 reference reduction
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Existing decode and verification dispatch
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Partial plane parity test
ExternalSources: []
Summary: Evaluate reuse of identical FP8 rows while preserving the existing warp reduction and split planes bit for bit.
LastUpdated: 2026-12-14T12:16:14.556382459-05:00
WhatFor: ""
WhenToUse: ""
---
