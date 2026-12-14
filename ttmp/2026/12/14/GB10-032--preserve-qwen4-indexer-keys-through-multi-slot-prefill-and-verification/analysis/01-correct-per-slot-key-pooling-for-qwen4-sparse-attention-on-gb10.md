---
Title: Correct per-slot key pooling for Qwen4 sparse attention on GB10
Ticket: GB10-032
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_qsa.cu
      Note: Raw-key writes and compressed pools
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Capacity charged at admission
    - Path: repo://crates/cuda/tests/qwen4_kernels.rs
      Note: Overlapping partial-group test
ExternalSources: []
Summary: Keep raw indexer keys distinct until the completed pools consume them, including speculative rows in a physical slot.
LastUpdated: 2026-12-14T10:59:28.866662997-05:00
WhatFor: ""
WhenToUse: ""
---
