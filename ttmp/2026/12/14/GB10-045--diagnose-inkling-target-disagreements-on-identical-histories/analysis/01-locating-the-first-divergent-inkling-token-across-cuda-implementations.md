---
Title: Locating the first divergent Inkling token across CUDA implementations
Ticket: GB10-045
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_inkling.rs
      Note: Benchmark injection point
    - Path: repo://crates/cuda/src/runner.rs
      Note: Teacher-forced position and logits
    - Path: repo://crates/cuda/src/weights.rs
      Note: Optional dense and output projection conversions
ExternalSources: []
Summary: Check how often and why Inkling targets differ when both engines consume precisely the same tokens.
LastUpdated: 2026-12-14T13:32:36.841657798-05:00
WhatFor: ""
WhenToUse: ""
---
