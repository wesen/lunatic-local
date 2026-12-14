---
Title: Exact greedy Qwen4 DFlash2 verification on GB10
Ticket: GB10-020
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Pin the source of the default greedy response difference measured in GB10-015."
LastUpdated: 2026-12-13T22:38:14.702756317-05:00
WhatFor: ""
WhenToUse: ""
---

# Exact greedy Qwen4 DFlash2 verification on GB10

Use the public RadixArk safetensors checkpoints and one NVIDIA GB10. The original three-question control matched 2/3 in default mode, 1/3 with BF16 KV and 3/3 with weight conversion disabled. Reproduce on additional questions. Keep numerical checks separate from performance. Preserve independent plain inference as the comparison.
