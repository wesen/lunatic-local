---
Title: Speculative continuations for repeated records with changing fields
Ticket: GB10-030
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Periodic proposal and pinned rows
    - Path: repo://ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/02-replay.py
      Note: Information available at each recorded anchor
    - Path: repo://ttmp/2026/12/14/GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding/scripts/05-compare.py
      Note: Paired token and time comparison
ExternalSources: []
Summary: Measure whether the native Qwen4 suffix table can exploit repeated spans with predictable differences while preserving independent verification of every token.
LastUpdated: 2026-12-14T00:44:14.451974821-05:00
WhatFor: ""
WhenToUse: ""
---
