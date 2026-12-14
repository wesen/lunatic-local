---
Title: Measuring Inkling prefill and long context behavior on a single Spark
Ticket: GB10-012
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/cli/src/bin/perf_inkling.rs
      Note: Prefill timer and long retrieval driver
    - Path: repo://crates/cuda/src/runner.rs
      Note: Saved prefixes and speculative commit timing
    - Path: repo://crates/serve/src/lib.rs
      Note: Assistant message boundaries
ExternalSources: []
Summary: Verify the optimized release against long input, sliding-window and reset cases using the same device.
LastUpdated: 2026-12-13T21:52:48.607985213-05:00
WhatFor: ""
WhenToUse: ""
---
