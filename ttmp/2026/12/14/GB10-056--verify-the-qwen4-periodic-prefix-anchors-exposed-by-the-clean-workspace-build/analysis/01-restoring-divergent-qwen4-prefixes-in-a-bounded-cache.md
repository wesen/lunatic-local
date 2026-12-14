---
Title: Restoring divergent Qwen4 prefixes in a bounded cache
Ticket: GB10-056
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/model/src/qwen4_gpu.rs
      Note: Checkpoint cadence and restore criteria
    - Path: repo://crates/model/src/qwen4_prefill.rs
      Note: Prefill capacity
    - Path: repo://crates/model/tests/qwen4_q4km.rs
      Note: Four-slot branching oracle
    - Path: repo://crates/vk/src/device.rs
      Note: Device information counts and dispatch limit
    - Path: repo://crates/vk/tests/probe.rs
      Note: Driver limits regression
ExternalSources: []
Summary: Explain a missed periodic checkpoint on Vulkan during the v0.4.8 qualification.
LastUpdated: 2026-12-14T18:08:30.839373928-05:00
WhatFor: ""
WhenToUse: ""
---
