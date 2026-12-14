---
Title: Validating hybrid dense Qwen inference from GGUF to streaming
Ticket: GB10-013
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen35.rs
      Note: Direct measurement API
    - Path: repo://crates/cuda/cu/qsc_gemv.cu
      Note: Bound and refine the tied Q6_K projection
    - Path: repo://crates/cuda/src/qsc_cuda.rs
      Note: Dispatch the repacked greedy output head
    - Path: repo://crates/cuda/src/qwen35.rs
      Note: Qwen CUDA prefill and generation
ExternalSources: []
Summary: Validate the 4B dense hybrid on the same Spark, quantify representative operations and distinguish shared CUDA behavior from model-specific work.
LastUpdated: 2026-12-13T21:58:21.167445621-05:00
WhatFor: ""
WhenToUse: ""
---
