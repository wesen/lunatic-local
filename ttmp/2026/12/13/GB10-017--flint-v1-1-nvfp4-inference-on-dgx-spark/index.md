---
Title: Flint v1.1 NVFP4 inference on DGX Spark
Ticket: GB10-017
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Verify Flint inference on one GB10 and preserve a regression baseline for shared expert kernels."
LastUpdated: 2026-12-13T22:26:04.697262163-05:00
WhatFor: ""
WhenToUse: ""
---

# Flint v1.1 NVFP4 inference on DGX Spark

Use ggml-org/Flint-v1.1-GGUF with the public NVFP4 weights pinned in GB10-011. Evaluate the existing TP1 CUDA path and compare with an independent local runtime where it can load the file. Save evidence for later modifications of expert routing and combination in GB10-016.
