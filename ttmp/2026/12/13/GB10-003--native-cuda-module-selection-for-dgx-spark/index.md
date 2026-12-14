---
Title: Native CUDA module selection for DGX Spark
Ticket: GB10-003
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Select the correct native CUDA image on Linux AArch64 and verify device loading, build coverage and full-model behavior.
LastUpdated: 2026-12-13T20:00:37.253864627-05:00
WhatFor: ""
WhenToUse: ""
---

# Native CUDA module selection for DGX Spark

A native source build on the Spark should load all of Inkling’s modules without an out-of-tree patch. The parent is GB10-002. This ticket owns packaging, architecture mapping and the first unmodified timing control. Output equivalence belongs to GB10-004.

- [Build and loading analysis](analysis/01-building-and-loading-native-gb10-cuda-modules.md)
- [Investigation diary](reference/01-investigation-diary.md)
- [Reproduction scripts and raw evidence](scripts/)
