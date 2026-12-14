---
Title: A repeatable Spark validation matrix for local inference
Ticket: GB10-011
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/tests/flint_kernels.rs
      Note: Verify symbols for all built architectures
    - Path: repo://crates/cuda/tests/qsc_parity.rs
      Note: Verify symbols for all built architectures
    - Path: repo://crates/cuda/tests/tp_comm.rs
      Note: Verify symbols for all built architectures
    - Path: repo://ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/07-stream.py
      Note: Replay requests across multiple model families
    - Path: repo://ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/09-reduce.py
      Note: Reduce timings and compare responses
ExternalSources: []
Summary: Compare actual CUDA model paths on the same Spark and prepare a portable evidence record for future work.
LastUpdated: 2026-12-13T21:44:39.169122065-05:00
WhatFor: ""
WhenToUse: ""
---
