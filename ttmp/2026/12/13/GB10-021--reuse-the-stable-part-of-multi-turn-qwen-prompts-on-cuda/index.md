---
Title: Reuse the stable part of multi-turn Qwen prompts on CUDA
Ticket: GB10-021
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Reclaim shared work when a completed assistant turn no longer includes the fresh generation markers.
LastUpdated: 2026-12-14T11:19:14.473642731-05:00
WhatFor: ""
WhenToUse: ""
---

# Reuse the stable part of multi-turn Qwen prompts on CUDA

The GB10-019 Qwen server reports no reuse on the tested 6,833-token turn even after accounting is corrected. Verify token IDs, retain the established prompt contract and measure a chunk-level recurrent snapshot in the existing GPU prefix slots.
