---
Title: Size Qwen4 CUDA scratch for the actual verification batch
Ticket: GB10-043
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Ensure the native CUDA runner accommodates batched DFlash2 even with small prefill chunks, and reduce excess allocations for small services."
LastUpdated: 2026-12-14T13:11:24.213014112-05:00
WhatFor: ""
WhenToUse: ""
---

# Size Qwen4 CUDA scratch for the actual verification batch

A native batch can verify more rows than a user requests in a prefill chunk. Some scratch arrays currently size from that chunk alone. Others unconditionally allocate the maximum verification size. Follow both request types from CUDA loading through the proposal, verification and commit paths, then measure the smallest sufficient common bound. Use shape tests to expose the original issue without launching against undersized allocations.
