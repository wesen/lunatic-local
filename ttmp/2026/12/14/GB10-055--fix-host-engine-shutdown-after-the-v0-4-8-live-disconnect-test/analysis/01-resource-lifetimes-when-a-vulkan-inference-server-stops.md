---
Title: Resource lifetimes when a Vulkan inference server stops
Ticket: GB10-055
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/lib.rs
      Note: Vulkan backend lifetime order
    - Path: repo://crates/serve/tests/pure.rs
      Note: Upstream live disconnect regression
    - Path: repo://crates/vk/src/device.rs
      Note: Device and pool teardown
    - Path: repo://crates/vk/src/pipe.rs
      Note: RecordedCmd and buffer destructors
ExternalSources: []
Summary: A new default-feature regression finishes its HTTP request and then exits on signal 11. Trace the application resource lifetime and verify a minimal repair.
LastUpdated: 2026-12-14T17:45:31.439015916-05:00
WhatFor: ""
WhenToUse: ""
---
