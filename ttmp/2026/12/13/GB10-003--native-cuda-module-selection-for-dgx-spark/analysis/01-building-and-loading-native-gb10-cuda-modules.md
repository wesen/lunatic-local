---
Title: Building and loading native GB10 CUDA modules
Ticket: GB10-003
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/build.rs
      Note: Cubin compilation defaults
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Compute capability mapping
    - Path: repo://crates/cuda/tests/kernels_smoke.rs
      Note: Device and ELF tests
ExternalSources: []
Summary: Select the correct native CUDA image on Linux AArch64 and verify device loading, build coverage and full-model behavior.
LastUpdated: 2026-12-13T19:36:07.584961394-05:00
WhatFor: ""
WhenToUse: ""
---
