---
Title: Noncausal ring attention for the Inkling DFlash2 proposal model
Ticket: GB10-036
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Paired query reduction for both model families
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Dispatch by exact device and model shape
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Swapped slots and causal or noncausal references
ExternalSources: []
Summary: Test if the GB10-029 paired-query attention reduction also helps the noncausal five-layer Inco drafter used by Inkling-2-Mini.
LastUpdated: 2026-12-14T11:57:56.095672834-05:00
WhatFor: ""
WhenToUse: ""
---
