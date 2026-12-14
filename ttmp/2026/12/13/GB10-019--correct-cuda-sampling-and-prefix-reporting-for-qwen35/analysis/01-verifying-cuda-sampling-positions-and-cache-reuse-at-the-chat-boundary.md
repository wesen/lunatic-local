---
Title: Verifying CUDA sampling positions and cache reuse at the chat boundary
Ticket: GB10-019
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/engine.rs
      Note: Restoration result for chat
    - Path: repo://crates/cuda/src/qwen35.rs
      Note: Row selection and sampled logits
    - Path: repo://crates/cuda/tests/tp2_qwen35_parity.rs
      Note: Screened graph regression and prefix counts
    - Path: repo://crates/serve/src/lib.rs
      Note: Service telemetry
ExternalSources: []
Summary: Trace repeated initial predictions on the CUDA Qwen35 path and report the true number of prefix tokens reused.
LastUpdated: 2026-12-13T22:32:39.664602027-05:00
WhatFor: ""
WhenToUse: ""
---
