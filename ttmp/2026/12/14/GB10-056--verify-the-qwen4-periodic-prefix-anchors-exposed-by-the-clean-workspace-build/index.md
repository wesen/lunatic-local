---
Title: Verify the Qwen4 periodic prefix anchors exposed by the clean workspace build
Ticket: GB10-056
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Explain a missed periodic checkpoint on Vulkan during the v0.4.8 qualification."
LastUpdated: 2026-12-14T18:08:27.821836088-05:00
WhatFor: ""
WhenToUse: ""
---

# Verify the Qwen4 periodic prefix anchors exposed by the clean workspace build

The full host tests in GB10-053 reached the shared-prefix assertion. Determine whether the new cache policy or the GPU port invalidated it. Retain the exact inputs and test expected outcomes against cold inference.
