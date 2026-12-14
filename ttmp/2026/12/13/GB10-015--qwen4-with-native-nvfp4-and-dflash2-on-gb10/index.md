---
Title: Qwen4 with native NVFP4 and DFlash2 on GB10
Ticket: GB10-015
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Verify the shared DFlash2 implementation against its original CUDA model family. Measure prompt, generation, acceptance and exactness independently."
LastUpdated: 2026-12-13T22:09:27.736921907-05:00
WhatFor: ""
WhenToUse: ""
---

# Qwen4 with native NVFP4 and DFlash2 on GB10

Use the GB10-011 RadixArk revisions, TP1, and the project's native safetensors CUDA route. Compare plain and draft controls under identical requests. Review the shared selector and proposal head after the Inkling changes, including a direct output-ID check and the service's channel behavior. Include a small concurrency check on the native server if the selected runner supports it.
