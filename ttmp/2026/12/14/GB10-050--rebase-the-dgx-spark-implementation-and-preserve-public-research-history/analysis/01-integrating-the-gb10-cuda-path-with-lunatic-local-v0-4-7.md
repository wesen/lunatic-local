---
Title: Integrating the GB10 CUDA path with lunatic-local v0.4.7
Ticket: GB10-050
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Dispatch and sharded vocabulary semantics
    - Path: repo://crates/cuda/tests/qsc_parity.rs
      Note: Exercise every embedded compilation target
    - Path: repo://crates/serve/src/http.rs
      Note: Common reasoning handling for Responses and chat
ExternalSources: []
Summary: Keep replayable public history for the Spark work while integrating the changes in upstream main.
LastUpdated: 2026-12-14T15:15:56.017410017-05:00
WhatFor: ""
WhenToUse: ""
---
