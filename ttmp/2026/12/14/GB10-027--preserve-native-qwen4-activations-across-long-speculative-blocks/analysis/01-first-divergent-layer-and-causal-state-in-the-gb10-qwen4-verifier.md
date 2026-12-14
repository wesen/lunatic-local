---
Title: First divergent layer and causal state in the GB10 Qwen4 verifier
Ticket: GB10-027
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_qsa.cu
      Note: Inspect split partials and softmax reduction
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Bound verification at the per-model QSA budget
ExternalSources: []
Summary: The first previously unequal output has the same seed but different target logits.
LastUpdated: 2026-12-14T00:07:35.409649006-05:00
WhatFor: ""
WhenToUse: ""
---
