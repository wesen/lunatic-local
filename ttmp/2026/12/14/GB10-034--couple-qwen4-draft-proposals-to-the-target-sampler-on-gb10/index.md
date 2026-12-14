---
Title: Couple Qwen4 draft proposals to the target sampler on GB10
Ticket: GB10-034
Status: active
Topics:
    - architecture
    - intern-guide
DocType: index
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Estimate how much of the sampled throughput gap comes from a greedy draft and test shared random draws while preserving target outputs."
LastUpdated: 2026-12-14T11:45:23.283926863-05:00
WhatFor: ""
WhenToUse: ""
---

# Couple Qwen4 draft proposals to the target sampler on GB10

Scope this to one native Qwen4 sequence on GB10 with DFlash2. Begin with the same inputs and deterministic target draws as GB10-022. Recover every valid candidate score up to the first disagreement, test rank and penalty hypotheses, and compare the resulting verified stream to ordinary decoding. Keep selector instrumentation in this ticket.
