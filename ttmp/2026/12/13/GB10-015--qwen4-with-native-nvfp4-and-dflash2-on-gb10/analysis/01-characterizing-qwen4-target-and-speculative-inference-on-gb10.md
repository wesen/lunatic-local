---
Title: Characterizing Qwen4 target and speculative inference on GB10
Ticket: GB10-015
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda.rs
      Note: Native GPU test and benchmark
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Qwen4 generation and target verification
ExternalSources: []
Summary: Verify the shared DFlash2 implementation against its original CUDA model family. Measure prompt, generation, acceptance and exactness independently.
LastUpdated: 2026-12-13T22:09:28.029634396-05:00
WhatFor: ""
WhenToUse: ""
---
