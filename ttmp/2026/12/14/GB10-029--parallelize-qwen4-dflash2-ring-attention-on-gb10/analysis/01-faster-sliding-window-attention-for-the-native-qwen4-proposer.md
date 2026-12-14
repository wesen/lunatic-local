---
Title: Faster sliding-window attention for the native Qwen4 proposer
Ticket: GB10-029
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Vectorized causal ring reduction
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Shape and SM dispatch
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Physical slot and wrap test
ExternalSources: []
Summary: Shorten Qwen4 draft attention by splitting the ring across cooperating threads. Confirm the final choices of the independent target.
LastUpdated: 2026-12-14T00:27:38.899023076-05:00
WhatFor: ""
WhenToUse: ""
---
