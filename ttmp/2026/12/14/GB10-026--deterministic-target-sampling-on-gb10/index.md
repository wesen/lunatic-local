---
Title: Deterministic target sampling on GB10
Ticket: GB10-026
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Establish whether the 5684th token differs due to logits, randomness or sampling filters."
LastUpdated: 2026-12-14T00:01:59.736816851-05:00
WhatFor: ""
WhenToUse: ""
---

# Deterministic target sampling on GB10

Trace positive-temperature native Qwen4 requests with the existing GPU sampler through greedy, finite top-k and nucleus filters. The original failure is GB10-024 run 03. Use fixed-distribution probes to separate arithmetic upstream of the sampler from candidate selection. Compare output quality and latency with the original implementation on the same Spark.
