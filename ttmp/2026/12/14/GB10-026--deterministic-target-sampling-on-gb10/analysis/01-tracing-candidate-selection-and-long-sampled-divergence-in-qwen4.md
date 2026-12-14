---
Title: Tracing candidate selection and long sampled divergence in Qwen4
Ticket: GB10-026
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_mtp.cu
      Note: Bound and refine candidate scores
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Global maximum and overflow cases
ExternalSources: []
Summary: Establish whether the 5684th token differs due to logits, randomness or sampling filters.
LastUpdated: 2026-12-14T00:02:00.160302363-05:00
WhatFor: ""
WhenToUse: ""
---
