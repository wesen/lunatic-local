---
Title: Concurrent prompt reuse for Qwen4 on DGX Spark
Ticket: GB10-062
Status: active
Topics:
    - architecture
    - intern-guide
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Locate draft buffers and shared proposal state
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Save and restore shared prefix state
    - Path: repo://crates/cuda/tests/tp2_qwen4_hf_parity.rs
      Note: Expand the existing synthetic replay control
    - Path: repo://crates/serve/src/http.rs
      Note: Prepare tokens and report cache hits
    - Path: repo://crates/serve/src/lib.rs
      Note: Schedule and release concurrent requests
    - Path: repo://ttmp/2026/12/14/GB10-062--design-concurrent-prompt-reuse-for-qwen4-on-dgx-spark/scripts/01-checkpoints.py
      Note: Reproduce prefill counts
ExternalSources: []
Summary: A first implementation path for reusing exact prompt state across concurrent Qwen4 chat requests.
LastUpdated: 2026-12-14T20:39:47.529041016-05:00
WhatFor: ""
WhenToUse: ""
---
