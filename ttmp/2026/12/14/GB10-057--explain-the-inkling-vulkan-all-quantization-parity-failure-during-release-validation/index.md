---
Title: Explain the Inkling Vulkan all-quantization parity failure during release validation
Ticket: GB10-057
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Audit Inkling's CPU, sequential, batched and prefill arithmetic after the clean workspace test exposed low cosine agreement.
LastUpdated: 2026-12-14T18:38:46.104265687-05:00
WhatFor: ""
WhenToUse: ""
---

# Explain the Inkling Vulkan all-quantization parity failure during release validation

The integrated x86-64 Vulkan test returned cosine 0.516975. Identify precisely which stage and input distinguish the results and verify the fix against the unaffected execution paths. This does not measure Spark CUDA quality.
