---
Title: Long-context pool scoring and deterministic selection for Qwen4 CUDA
Ticket: GB10-039
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_ops.cu
      Note: Prior grid stride implementation
    - Path: repo://crates/cuda/cu/qwen4_qsa.cu
      Note: Original native indexer
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Dynamic visible length and captured grid
ExternalSources: []
Summary: Measure and reduce the work of Qwen4 attention indexing for long single-user generation while preserving exact scores, stable ties and ordered token positions.
LastUpdated: 2026-12-14T12:25:05.632957346-05:00
WhatFor: ""
WhenToUse: ""
---
