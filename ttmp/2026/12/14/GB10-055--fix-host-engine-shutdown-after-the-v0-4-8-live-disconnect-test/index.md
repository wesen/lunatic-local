---
Title: Fix host engine shutdown after the v0.4.8 live disconnect test
Ticket: GB10-055
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "A new default-feature regression finishes its HTTP request and then exits on signal 11. Trace the application resource lifetime and verify a minimal repair."
LastUpdated: 2026-12-14T17:45:30.469023492-05:00
WhatFor: ""
WhenToUse: ""
---

# Fix host engine shutdown after the v0.4.8 live disconnect test

This release integration ticket covers shutdown of the existing Vulkan application backend during the new upstream server regression. Preserve the upstream test assertions and rerun the CPU-only, default and CUDA checks under GB10-054 and GB10-053. It has no CUDA speed claim.
