---
Title: Reuse Qwen4 hyper-connection weights across verification rows on GB10
Ticket: GB10-038
Status: complete
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: Evaluate reuse of identical FP8 rows while preserving the existing warp reduction and split planes bit for bit.
LastUpdated: 2026-12-14T18:48:24.983343414-05:00
WhatFor: ""
WhenToUse: ""
---

# Reuse Qwen4 hyper-connection weights across verification rows on GB10

This experiment covers the Qwen4 8192-wide FP8 down projection in native CUDA verification. Start with the experiment log for commands and evidence. The analysis explains the indexing, cost model, result and implementation decision.
