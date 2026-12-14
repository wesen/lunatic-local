---
Title: Condition the next target draw on the committed output history
Ticket: GB10-025
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_ops.cu
      Note: Subtract penalties before the softmax
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Stage, commit and reset first appearances
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Causal and reordered-slot checks
    - Path: repo://crates/serve/src/http.rs
      Note: Parsing the coefficient into the sampling configuration
ExternalSources: []
Summary: Match the public Qwen4 sampler’s presence term across ordinary and speculative generation.
LastUpdated: 2026-12-13T23:55:11.784350554-05:00
WhatFor: ""
WhenToUse: ""
---
