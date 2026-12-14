---
Title: Qwen4 context admission and available memory on a GB10
Ticket: GB10-023
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Native Qwen4 slot admission
    - Path: repo://crates/cuda/src/runner.rs
      Note: Inkling multi-slot budget
    - Path: repo://crates/cuda/src/runtime.rs
      Note: Scoped memory estimate
ExternalSources: []
Summary: Trace why two identical servers report different context capacities, then test the smallest reliable remedy.
LastUpdated: 2026-12-13T22:58:12.009310379-05:00
WhatFor: ""
WhenToUse: ""
---
