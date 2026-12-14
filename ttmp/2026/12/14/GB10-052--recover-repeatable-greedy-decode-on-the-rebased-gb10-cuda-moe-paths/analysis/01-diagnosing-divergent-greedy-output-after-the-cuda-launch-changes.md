---
Title: Diagnosing divergent greedy output after the CUDA launch changes
Ticket: GB10-052
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/flint_ops.cu
      Note: Normalized BF16 producer and launch trigger
    - Path: repo://crates/cuda/cu/qsc_gemv.cu
      Note: Scalar BF16 F32 F16 matrix vector kernels
    - Path: repo://crates/cuda/src/qsc_cuda.rs
      Note: QSC launch options and routing conditions
    - Path: repo://crates/cuda/tests/qsc_parity.rs
      Note: Captured producer and consumer regression
ExternalSources: []
Summary: Test numerical stability and causal effects of the release update on two mixture-of-experts models.
LastUpdated: 2026-12-14T16:17:19.111403953-05:00
WhatFor: ""
WhenToUse: ""
---
