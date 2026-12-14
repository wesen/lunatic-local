---
Title: Tracing Inkling from native checkpoint values to token probabilities
Ticket: GB10-046
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/weights.rs
      Note: Layout and gate serialization
    - Path: repo://crates/model/src/inkling.rs
      Note: GGUF arithmetic and loop semantics
    - Path: repo://ttmp/2026/12/14/GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts/00-fixed.json
      Note: Three shared prompts and six histories
    - Path: repo://ttmp/2026/12/14/GB10-046--verify-the-inkling-forward-pass-against-independent-checkpoint-arithmetic/scripts/02-math.py
      Note: Independent checkpoint arithmetic
ExternalSources: []
Summary: Use the published checkpoint and explicit numerical operations to evaluate disagreements independently of either fast decoder.
LastUpdated: 2026-12-14T13:39:54.250480372-05:00
WhatFor: ""
WhenToUse: ""
---
