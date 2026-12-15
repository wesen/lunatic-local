---
Title: Preserving the GB10 batched hyper-connection reduction across prompt chunk limits
Ticket: GB10-058
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Select and allocate split-K partials together for the GB10 batch
ExternalSources: []
Summary: Keep the GB10 Qwen4 batched decode reduction independent of a prefill-only buffer limit.
LastUpdated: 2026-12-14T18:51:06.849311164-05:00
WhatFor: ""
WhenToUse: ""
---
