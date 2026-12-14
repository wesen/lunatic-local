---
Title: Tied Qwen output projections on CUDA
Ticket: GB10-014
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Fix the missing output tensor on dense Qwen checkpoints whose vocabulary projection uses the input table.
LastUpdated: 2026-12-13T22:37:30.297278774-05:00
WhatFor: ""
WhenToUse: ""
---

# Tied Qwen output projections on CUDA

GB10-013 reproduced the failure seven times on a public Q4_K_M file. Use the existing sidecar and upload functions. Keep independent output matrices authoritative, including when testing the split vocabulary path. This ticket concerns selection of the vocabulary matrix, leaving broader performance questions to GB10-013.
