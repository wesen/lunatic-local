---
Title: Recovering target and draft attention history for long Inkling conversations
Ticket: GB10-018
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/src/runner.rs
      Note: Order of regions, cache eligibility and prompt counters
    - Path: repo://crates/cuda/tests/mtp_spec.rs
      Note: Hit, miss and target-only snapshot transitions
ExternalSources: []
Summary: Reduce repeated long-prompt cost without changing the native draft or accepted tokens.
LastUpdated: 2026-12-13T22:28:33.083274753-05:00
WhatFor: ""
WhenToUse: ""
---
