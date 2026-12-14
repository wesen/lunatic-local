---
Title: Keeping Qwen recurrent state at the last reusable prompt chunk
Ticket: GB10-021
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/engine.rs
      Note: TP2 sampled handoff
    - Path: repo://crates/cuda/src/qwen35.rs
      Note: Checkpoint selection
    - Path: repo://crates/cuda/tests/tp2_qwen35_parity.rs
      Note: Edited and sampled continuations
ExternalSources: []
Summary: Reclaim shared work when a completed assistant turn no longer includes the fresh generation markers.
LastUpdated: 2026-12-13T22:49:13.995490851-05:00
WhatFor: ""
WhenToUse: ""
---
