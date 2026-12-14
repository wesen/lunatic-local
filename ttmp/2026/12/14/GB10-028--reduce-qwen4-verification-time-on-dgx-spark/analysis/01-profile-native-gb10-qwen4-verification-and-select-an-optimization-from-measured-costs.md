---
Title: Profile native GB10 Qwen4 verification and select an optimization from measured costs
Ticket: GB10-028
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cuda/cu/qwen4_dflash2.cu
      Note: Causal draft attention timing
    - Path: repo://crates/cuda/src/qwen4_runner.rs
      Note: Verification and expert dispatch
    - Path: repo://ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/04-analyze.py
      Note: Match descriptors to timed widths
ExternalSources: []
Summary: Find which operations dominate a verified native Qwen4 round before changing the kernel schedule.
LastUpdated: 2026-12-14T00:17:11.263725751-05:00
WhatFor: ""
WhenToUse: ""
---
