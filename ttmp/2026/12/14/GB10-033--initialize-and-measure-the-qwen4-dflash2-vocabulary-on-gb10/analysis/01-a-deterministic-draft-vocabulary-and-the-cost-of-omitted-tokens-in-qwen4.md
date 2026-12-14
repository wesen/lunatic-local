---
Title: A deterministic draft vocabulary and the cost of omitted tokens in Qwen4
Ticket: GB10-033
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_mtp.cu
      Note: Shared row gather
    - Path: repo://crates/cuda/src/qwen4_dflash2.rs
      Note: Small prior and rolling token set
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Prefill and speculative output
ExternalSources: []
Summary: Separate the draft vocabulary initialization defect from its effect on speculative acceptance and optimize the useful rows under the same target.
LastUpdated: 2026-12-14T11:34:41.992853504-05:00
WhatFor: ""
WhenToUse: ""
---
