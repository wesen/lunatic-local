---
Title: How Qwen4 sizes batched speculative rows and controls peak memory
Ticket: GB10-043
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Commit scratch uses the caller-supplied maximum
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Native loader, projection scratch and batch extension
ExternalSources: []
Summary: Ensure the native CUDA runner accommodates batched DFlash2 even with small prefill chunks, and reduce excess allocations for small services.
LastUpdated: 2026-12-14T13:11:24.706517504-05:00
WhatFor: ""
WhenToUse: ""
---
