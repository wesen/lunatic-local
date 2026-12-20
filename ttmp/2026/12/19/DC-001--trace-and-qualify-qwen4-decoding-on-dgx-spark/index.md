---
Title: Trace and qualify Qwen4 decoding on DGX Spark
Ticket: DC-001
Status: complete
Topics:
    - inference
    - cuda
DocType: index
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_qwen4_cuda/rounds.rs
      Note: Forced rejection and resume matrix
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: CUDA acceptance count
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Study controls and raw device checks
ExternalSources: []
Summary: Establish a reproducible baseline and identify which round exits permit safe continuation.
LastUpdated: 2026-12-19T20:08:18.815250944-05:00
WhatFor: ""
WhenToUse: ""
---

# Trace and qualify Qwen4 decoding on DGX Spark

Establish a reproducible baseline and identify which round exits permit safe continuation.

Use native HF Qwen4 with DFlash2, one CUDA device and one slot on bling. Cover greedy and seeded sampling. Extend perf_qwen4_cuda because the existing full-output parity check cannot expose stale state at a partial stop.

## Completion criteria

Publish reproducible traces and a matrix of qualified exits. Exclude any mode with unexplained divergence from live trials.

[Tasks](tasks.md) · [Diary](reference/01-diary.md)
