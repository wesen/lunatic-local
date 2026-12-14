---
Title: How native DFlash2 can preserve the target sampler at each generated position
Ticket: GB10-024
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda.rs
      Note: Permanent sampled parity harness
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Sampled target rows, seed offsets and tail
ExternalSources: []
Summary: Keep one random draw per output position while allowing the native Qwen4 drafter to suggest useful continuations.
LastUpdated: 2026-12-13T23:35:46.164047976-05:00
WhatFor: ""
WhenToUse: ""
---
