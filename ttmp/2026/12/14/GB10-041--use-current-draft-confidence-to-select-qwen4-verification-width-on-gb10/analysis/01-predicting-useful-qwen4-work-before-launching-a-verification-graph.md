---
Title: Predicting useful Qwen4 work before launching a verification graph
Ticket: GB10-041
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Existing optional confidence
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Width choice and measured segment
ExternalSources: []
Summary: Measure whether current proposal confidence adds information beyond the recent number of accepted tokens on a single GB10.
LastUpdated: 2026-12-14T12:43:13.862857732-05:00
WhatFor: ""
WhenToUse: ""
---
