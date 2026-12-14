---
Title: Measuring Flint routed expert inference, prefix restoration and generation on GB10
Ticket: GB10-017
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_flint.rs
      Note: Direct parity and cache tests
    - Path: repo://crates/cuda/cu/flint_ops.cu
      Note: Attention and router implementation
    - Path: repo://crates/cuda/src/flint.rs
      Note: Worker, recurrent use of attention storage and grouped evaluation
ExternalSources: []
Summary: Verify Flint inference on one GB10 and preserve a regression baseline for shared expert kernels.
LastUpdated: 2026-12-13T22:26:04.932557955-05:00
WhatFor: ""
WhenToUse: ""
---
