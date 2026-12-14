---
Title: Comparing one Spark across two public tests
Ticket: GB10-006
Status: active
Topics:
    - architecture
    - intern-guide
DocType: analysis
Intent: long-term
Owners: []
RelatedFiles:
    - Path: repo://crates/serve/src/lib.rs
      Note: Renderer and reasoning effort
    - Path: repo://ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/01-types.py
      Note: Streaming client and literal prompt reader
    - Path: repo://ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/03-summary.py
      Note: Independent validation of clocks and digests
ExternalSources: []
Summary: Reproduce the single-user medians used in public GB10 reports and compare exact native output, including per-category variation.
LastUpdated: 2026-12-13T20:18:17.546990039-05:00
WhatFor: ""
WhenToUse: ""
---
