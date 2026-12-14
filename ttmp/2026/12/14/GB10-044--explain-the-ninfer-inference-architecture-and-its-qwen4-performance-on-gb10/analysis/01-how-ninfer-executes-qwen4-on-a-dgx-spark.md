---
Title: How NInfer executes Qwen4 on a DGX Spark
Ticket: GB10-044
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: GB10 target and projection dispatch
    - Path: repo://ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/routes.bin.gz
      Note: Independent recorded route sequences
    - Path: repo://ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/00-pin.sh
      Note: Read-only upstream source pin
    - Path: repo://ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/01-budget.py
      Note: Recompute published budgets
    - Path: repo://ttmp/2026/12/14/GB10-044--explain-the-ninfer-inference-architecture-and-its-qwen4-performance-on-gb10/scripts/02-routes.py
      Note: Test cost features against actual local expert IDs
ExternalSources: []
Summary: An implementation-level account of the NInfer Qwen4 DFlash2 path on a single Spark, including measured effects and open performance questions.
LastUpdated: 2026-12-14T13:32:34.099750678-05:00
WhatFor: ""
WhenToUse: ""
---
