---
Title: Correct CUDA sampling and prefix reporting for Qwen35
Ticket: GB10-019
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Trace repeated initial predictions on the CUDA Qwen35 path and report the true number of prefix tokens reused.
LastUpdated: 2026-12-13T23:32:21.089120871-05:00
WhatFor: ""
WhenToUse: ""
---

# Correct CUDA sampling and prefix reporting for Qwen35

GB10-013 measured consistent greedy JSON-array, code and prose responses, but at temperature 0.7 and seed 37 the statement about database indexes repeated the first word. Check the actual logits and position, keep the reproduction, and compare direct and HTTP execution. Follow the same interface used by GB10-018 for cache telemetry.
