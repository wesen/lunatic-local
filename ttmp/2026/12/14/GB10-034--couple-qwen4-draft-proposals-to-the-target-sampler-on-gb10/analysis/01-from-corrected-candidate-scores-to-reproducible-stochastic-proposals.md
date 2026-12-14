---
Title: From corrected candidate scores to reproducible stochastic proposals
Ticket: GB10-034
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/inkling2_mtp.cu
      Note: Target sampler
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Walk and acceptance
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Absolute seeds and target verification
ExternalSources: []
Summary: Estimate how much of the sampled throughput gap comes from a greedy draft and test shared random draws while preserving target outputs.
LastUpdated: 2026-12-14T11:45:23.550708146-05:00
WhatFor: ""
WhenToUse: ""
---
