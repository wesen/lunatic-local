---
Title: Trace and qualify Qwen4 decoding on DGX Spark
Ticket: DC-001
Status: active
Topics:
    - inference
    - cuda
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Establish a reproducible baseline and identify which round exits permit safe continuation."
LastUpdated: 2026-12-19T19:57:25.79073306-05:00
WhatFor: ""
WhenToUse: ""
---

# Trace and qualify Qwen4 decoding on DGX Spark

Establish a reproducible baseline and identify which round exits permit safe continuation.

Use native HF Qwen4 with DFlash2, one CUDA device and one slot on bling. Cover greedy and seeded sampling. Extend perf_qwen4_cuda because the existing full-output parity check cannot expose stale state at a partial stop.

## Completion criteria

Publish reproducible traces and a matrix of qualified exits. Exclude any mode with unexplained divergence from live trials.

[Tasks](tasks.md) · [Diary](reference/01-diary.md)
